"""Speech-to-text with faster-whisper, running locally on the CPU."""
import os
import re
import threading
import time

import numpy as np

RATE = 16000
MIN_SECONDS = 0.3
MIN_RMS = 0.004

# Whisper's well-known inventions on near-silent clips.
HALLUCINATIONS = {"thank you.", "thank you", "thanks for watching!", "thanks for watching.",
                  "you", ".", "bye.", "subtitles by the amara.org community"}


# Spoken Hindustani is often detected as Urdu; heyjet writes it as Hindi.
_AS = {"en": "en", "hi": "hi", "ur": "hi"}


def pick_language(probs: list[tuple[str, float]]) -> str:
    """Whisper's language guess, restricted to English or Hindi (the languages heyjet serves)."""
    scores: dict[str, float] = {}
    for code, p in probs:
        if code in _AS:
            scores[_AS[code]] = scores.get(_AS[code], 0.0) + p
    return max(scores, key=scores.get) if scores else "en"


def word_hint(vocabulary) -> str | None:
    """Whisper's prompt, written as a normal sentence. A bare list ("heyjet, Pixory") makes Whisper
    imitate it and drop capitals and punctuation from everything it writes."""
    words = [w for w in vocabulary if w]
    return f"Hello, I'm dictating. Names that come up: {', '.join(words)}." if words else None


def drop_loops(text: str) -> str:
    """Whisper on near-silence sometimes repeats one invented sentence ("I'm going to be a
    little bit more." x4). Three or more copies of a single sentence is that, not speech."""
    parts = [x.strip().lower() for x in re.split(r"(?<=[.!?])\s+", text) if x.strip()]
    return "" if len(parts) >= 3 and len(set(parts)) == 1 else text


def is_speech(audio: np.ndarray) -> bool:
    if audio.size < RATE * MIN_SECONDS:
        return False
    return float(np.sqrt(np.mean(np.square(audio)))) >= MIN_RMS


class Transcriber:
    def __init__(self, model: str = "base"):
        self.model_name = model
        self._model = None
        self._lock = threading.Lock()
        self._busy = threading.Lock()  # one transcription at a time (dictation and meeting notes share the model)

    def load(self):
        with self._lock:
            if self._model is None:
                from faster_whisper import WhisperModel  # heavy import, keep it off the startup path
                self._model = WhisperModel(self.model_name, device="cpu", compute_type="int8",
                                           cpu_threads=os.cpu_count() or 4)
                # first call pays a one-off warm-up; do it now, not on the user's first dictation
                list(self._model.transcribe(np.zeros(RATE, dtype=np.float32), beam_size=1)[0])
        return self._model

    def transcribe(self, audio: np.ndarray, language: str = "auto",
                   vocabulary: list[str] = ()) -> tuple[str, str]:
        """Returns (text, detected language code). Empty text for silence."""
        if not is_speech(audio):
            return "", ""
        model = self.load()
        with self._busy:
            return self._transcribe(model, audio, language, vocabulary)

    def _transcribe(self, model, audio, language, vocabulary) -> tuple[str, str]:
        if language == "auto":
            language = pick_language(model.detect_language(audio)[2])
        segments, info = model.transcribe(
            audio, language=language, beam_size=1,
            temperature=0.0,  # no fallback re-decodes: they multiply latency on noisy audio
            vad_filter=True, condition_on_previous_text=False,
            initial_prompt=word_hint(vocabulary))
        text = " ".join(s.text.strip() for s in segments).strip()
        text = drop_loops(text)
        if text.lower() in HALLUCINATIONS:
            return "", info.language
        return text, info.language


class Live:
    """Transcribes a dictation while it is still being spoken: each time a pause follows at
    least MIN_S of new audio, the finished part is transcribed in the background. When the key
    is released only the tail is left, so long dictations no longer wait on Whisper."""

    MIN_S = 4.0      # never transcribe pieces shorter than this (Whisper needs context)
    PAUSE_S = 0.5    # a cut needs this much quiet, so words are never split
    FRAME_S = 0.05
    POLL_S = 0.3
    PREVIEW_S = 1.0      # at most one preview of the words in progress per second
    PREVIEW_MIN_S = 1.0  # ...once there's at least this much new speech
    PREVIEW_MAX_S = 10.0  # a preview only re-reads the latest stretch

    def __init__(self, transcriber, language: str = "auto", vocabulary=(), *, on_piece=None, on_preview=None):
        """on_piece(text): a sentence is final. on_preview(text): everything said so far, the
        latest words still a guess (for showing, never for typing)."""
        self.tr, self.language, self.vocabulary = transcriber, language, list(vocabulary)
        self.on_piece, self.on_preview = on_piece, on_preview
        self._last_preview = float("-inf")
        self.done = 0            # samples already transcribed
        self.parts: list[str] = []
        self.lang = ""           # found by the first piece, kept for the rest
        self._lock = threading.Lock()
        self._stop = threading.Event()

    def start(self, snapshot) -> "Live":
        def poll():
            while not self._stop.wait(self.POLL_S):
                try:
                    self.step(snapshot())
                except Exception:
                    return  # finish() still transcribes everything that's left
        threading.Thread(target=poll, daemon=True, name="heyjet-live-stt").start()
        return self

    def _cut(self, audio: np.ndarray) -> int | None:
        region = audio[self.done:]
        f = int(self.FRAME_S * RATE)
        n = len(region) // f
        if len(region) < self.MIN_S * RATE or n == 0:
            return None
        rms = np.sqrt(np.mean(np.square(region[:n * f].reshape(n, f)), axis=1))
        quiet = rms < max(0.003, 0.25 * float(np.percentile(rms, 75)))
        need, run, best = int(self.PAUSE_S / self.FRAME_S), 0, None
        for i in range(n):
            run = run + 1 if quiet[i] else 0
            if run >= need:
                cut = (i - run + 1 + need // 2) * f  # inside the pause, after the speech before it
                if cut >= self.MIN_S * RATE:
                    best = cut
        return None if best is None else self.done + best

    def _take(self, piece: np.ndarray) -> str:
        text, lang = self.tr.transcribe(piece, self.lang or self.language, self.vocabulary)
        if text:
            self.parts.append(text)
        if lang and not self.lang:
            self.lang = lang
        return text

    def step(self, audio: np.ndarray, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        with self._lock:
            if self._stop.is_set():
                return
            cut = self._cut(audio)
            if cut is not None:
                text = self._take(audio[self.done:cut])
                self.done = cut
                self._last_preview = now
                if text and self.on_piece:
                    self.on_piece(text)
                if self.on_preview:
                    self.on_preview(" ".join(self.parts))
            elif (self.on_preview and now - self._last_preview >= self.PREVIEW_S
                  and len(audio) - self.done >= self.PREVIEW_MIN_S * RATE):
                self._last_preview = now
                guess, _ = self.tr.transcribe(audio[self.done:][-int(self.PREVIEW_MAX_S * RATE):],
                                              self.lang or self.language, self.vocabulary)
                if guess:
                    self.on_preview(" ".join(self.parts + [guess]))

    def finish(self, audio: np.ndarray) -> tuple[str, str]:
        self._stop.set()
        with self._lock:  # waits for a piece still being transcribed
            tail = audio[self.done:]
            if tail.size:
                self._take(tail)
            return " ".join(self.parts).strip(), self.lang
