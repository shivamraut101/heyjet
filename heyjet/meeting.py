"""Meeting notes: record your mic ("Me") and what the PC plays ("Others"), transcribe while the
meeting runs, then have Claude write the notes. Nothing but the final text leaves the PC."""
import os
import queue
import threading
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from . import brain as brain_mod

RATE = 16000
NOTES_DIR = Path.home() / "Documents" / "heyjet notes"
BLOCK_S = 0.5


class Chunker:
    """Cuts a live stream into utterance-sized pieces: at the first pause once `min_s` is
    reached, and never longer than `max_s`. Pieces with no real sound are dropped."""

    FRAME_S = 0.1

    def __init__(self, rate=RATE, min_s=3.0, max_s=20.0, pause_s=0.6, threshold=0.01):
        self.rate, self.min_n, self.max_n = rate, int(min_s * rate), int(max_s * rate)
        self.pause_n, self.threshold = int(pause_s * rate), threshold
        self._reset()

    def _reset(self):
        self.buf, self.n, self.start, self.quiet_n, self.voiced_n = [], 0, None, 0, 0

    def feed(self, block: np.ndarray, t: float) -> list[tuple[float, np.ndarray]]:
        out, frame = [], int(self.rate * self.FRAME_S)
        for i in range(0, len(block), frame):
            f = block[i:i + frame]
            if self.start is None:
                self.start = t + i / self.rate
            self.buf.append(f)
            self.n += len(f)
            if float(np.sqrt(np.mean(np.square(f)))) >= self.threshold:
                self.quiet_n, self.voiced_n = 0, self.voiced_n + len(f)
            else:
                self.quiet_n += len(f)
            if (self.n >= self.min_n and self.quiet_n >= self.pause_n) or self.n >= self.max_n:
                out += self._emit()
        return out

    def _emit(self):
        if not self.buf:
            return []
        piece = (self.start, np.concatenate(self.buf))
        voiced = self.voiced_n >= 0.3 * self.rate
        self._reset()
        return [piece] if voiced else []

    def flush(self):
        return self._emit()


def transcript_text(lines) -> str:
    return "\n".join(f"[{int(t) // 60:02d}:{int(t) % 60:02d}] {who}: {text}" for t, who, text in sorted(lines))


def system_sources(mic_name: str = ""):
    """Your microphone and the default speaker's loopback, as 16 kHz mono block iterators."""
    import warnings

    import soundcard as sc
    # WASAPI loopback reports a "discontinuity" whenever the PC goes quiet: harmless, and noisy in the log
    warnings.filterwarnings("ignore", category=sc.SoundcardRuntimeWarning)

    def stream(get_device):
        def gen(stop):
            with get_device().recorder(samplerate=RATE, channels=1) as rec:
                while not stop.is_set():
                    yield rec.record(numframes=int(RATE * BLOCK_S))[:, 0].astype(np.float32)
        return gen

    def mic():
        if mic_name:
            try:
                return sc.get_microphone(mic_name)
            except IndexError:
                pass
        return sc.default_microphone()

    def loopback():
        return sc.get_microphone(id=str(sc.default_speaker().name), include_loopback=True)

    return {"Me": stream(mic), "Others": stream(loopback)}


class Meeting:
    def __init__(self, transcriber, brain, *, sources=None, notes_dir=None, open_note=os.startfile,
                 language="auto", mic_name=""):
        self.transcriber, self.brain = transcriber, brain
        self.sources = sources if sources is not None else system_sources(mic_name)
        self.notes_dir = Path(notes_dir or NOTES_DIR)
        self.open_note, self.language = open_note, language
        self.lines: list[tuple[float, str, str]] = []
        self.errors: list[str] = []
        self._stop = threading.Event()
        self._q: queue.Queue = queue.Queue()
        self._threads: list[threading.Thread] = []
        self.started_at: datetime | None = None

    def start(self) -> None:
        self.started_at, self._t0 = datetime.now(), time.monotonic()
        self._worker = threading.Thread(target=self._transcribe, daemon=True, name="heyjet-meeting-stt")
        self._worker.start()
        for name, src in self.sources.items():
            t = threading.Thread(target=self._capture, args=(name, src), daemon=True, name=f"heyjet-meeting-{name}")
            t.start()
            self._threads.append(t)

    @property
    def seconds(self) -> int:
        return int(time.monotonic() - self._t0) if self.started_at else 0

    def _capture(self, name, src) -> None:
        import ctypes
        ctypes.windll.ole32.CoInitializeEx(None, 0)  # soundcard talks to WASAPI through COM, per thread
        chunker, sample_clock = Chunker(RATE), 0.0
        try:
            for block in src(self._stop):
                dur = len(block) / RATE
                # a loopback stream can deliver nothing while the PC is silent: the wall clock keeps order
                t = max(sample_clock, time.monotonic() - self._t0 - dur)
                for piece in chunker.feed(block, t):
                    self._q.put((name, *piece))
                sample_clock = t + dur  # the source itself ends once stop is set
        except Exception as e:
            self.errors.append(f"{name}: {e}")
        for piece in chunker.flush():
            self._q.put((name, *piece))

    def _transcribe(self) -> None:
        while (item := self._q.get()) is not None:
            name, start, audio = item
            try:
                text, _ = self.transcriber.transcribe(audio, self.language)
            except Exception as e:
                self.errors.append(f"transcribe: {e}")
                continue
            if text:
                self.lines.append((start, name, text))

    def stop(self, summarize: bool = True) -> Path | None:
        """Finish recording, write the note and open it. None if nothing was said.
        summarize=False skips Claude (used when heyjet is quitting)."""
        self._stop.set()
        for t in self._threads:
            t.join(5)
        self._q.put(None)
        self._worker.join()
        if not self.lines:
            return None
        transcript = transcript_text(self.lines)
        try:
            if not summarize:
                raise brain_mod.BrainError("heyjet was closed during the meeting")
            notes = self.brain.ask("notes", transcript, "meeting", timeout=180)
        except brain_mod.BrainError as e:
            notes = f"_No summary: {e}. The full transcript is below._"
        minutes = max(1, round(self.seconds / 60))
        title = f"Meeting {self.started_at:%Y-%m-%d %H%M}"
        self.notes_dir.mkdir(parents=True, exist_ok=True)
        path, n = self.notes_dir / f"{title}.md", 1
        while path.exists():
            n += 1
            path = self.notes_dir / f"{title} ({n}).md"
        path.write_text(f"# Meeting, {self.started_at:%d %b %Y, %H:%M} ({minutes} min)\n\n{notes.strip()}\n\n"
                        f"## Transcript\n\n" + transcript.replace("\n", "\n\n") + "\n", encoding="utf-8")
        if summarize:
            self.open_note(str(path))
        return path
