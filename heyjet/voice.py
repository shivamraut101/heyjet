"""Kokoro text-to-speech, local and stoppable.

Sentences are synthesised one ahead of playback, so the first words start
after ~0.8 s instead of after the whole answer has been generated.
"""
import queue
import re
import threading
import urllib.request

import sounddevice as sd

from . import store

MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = ("kokoro-v1.0.onnx", "voices-v1.0.bin")
MAX_CHUNK = 220
_DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def split_sentences(text: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"(?<=[.!?।])\s+", text.strip()) if p.strip()]
    out = []
    for p in parts:
        while len(p) > MAX_CHUNK:  # very long sentence: break at the last comma that fits
            cut = p.rfind(", ", 0, MAX_CHUNK)
            cut = cut + 1 if cut > 0 else p.rfind(" ", 0, MAX_CHUNK)
            if cut <= 0:
                cut = MAX_CHUNK
            out.append(p[:cut].strip())
            p = p[cut:].strip()
        if p:
            out.append(p)
    return out


def pick_voice(text: str, settings: dict) -> tuple[str, str]:
    if _DEVANAGARI.search(text):
        return settings.get("voice_hi", "hf_alpha"), "hi"
    return settings.get("voice_en", "af_heart"), "en-us"


def models_dir():
    return store.DATA_DIR / "models"


def have_model() -> bool:
    return all((models_dir() / f).exists() for f in FILES)


def download_model(progress=lambda fraction: None) -> None:
    d = models_dir()
    d.mkdir(parents=True, exist_ok=True)
    for i, name in enumerate(FILES):
        target = d / name
        if target.exists():
            continue
        tmp = target.with_suffix(".part")
        with urllib.request.urlopen(MODEL_URL + name, timeout=30) as r, tmp.open("wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while chunk := r.read(1 << 20):
                f.write(chunk)
                done += len(chunk)
                if total:
                    progress((i + done / total) / len(FILES))
        tmp.replace(target)
    progress(1.0)


class Voice:
    def __init__(self, on_state=lambda speaking: None):
        self.on_state = on_state
        self._kokoro = None
        self._load_lock = threading.Lock()
        self._gen = 0  # bumping this cancels whatever is speaking
        self.speaking = False

    def _engine(self):
        with self._load_lock:
            if self._kokoro is None:
                if not have_model():
                    download_model()
                from kokoro_onnx import Kokoro
                d = models_dir()
                self._kokoro = Kokoro(str(d / FILES[0]), str(d / FILES[1]))
        return self._kokoro

    def load(self) -> None:
        self._engine()

    def speak(self, text: str, settings: dict) -> None:
        self.stop()
        self._gen += 1
        threading.Thread(target=self._run, args=(self._gen, text, settings), daemon=True).start()

    def _run(self, gen: int, text: str, settings: dict) -> None:
        sentences = split_sentences(text)
        if not sentences:
            return
        voice, lang = pick_voice(text, settings)
        speed = float(settings.get("speech_speed", 1.0))
        q: queue.Queue = queue.Queue(maxsize=2)

        def produce():
            try:
                k = self._engine()
                for s in sentences:
                    if gen != self._gen:
                        break
                    q.put(k.create(s, voice=voice, speed=speed, lang=lang))
            except Exception as e:  # missing model, bad voice name...
                q.put(e)
            q.put(None)
        threading.Thread(target=produce, daemon=True).start()

        self.speaking = True
        self.on_state(True)
        try:
            while gen == self._gen:
                item = q.get()
                if item is None or isinstance(item, Exception):
                    break
                audio, rate = item
                sd.play(audio, rate)
                sd.wait()
        finally:
            if gen == self._gen:
                self.speaking = False
                self.on_state(False)

    def stop(self) -> None:
        if self.speaking:
            self._gen += 1
            sd.stop()
            self.speaking = False
            self.on_state(False)

    def close(self) -> None:
        """Call before exit: PortAudio crashes if the interpreter dies mid-playback."""
        self._gen += 1
        sd.stop()
