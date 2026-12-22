"""Speech-to-text with faster-whisper, running locally on the CPU."""
import os
import threading

import numpy as np

RATE = 16000
MIN_SECONDS = 0.3
MIN_RMS = 0.004

# Whisper's well-known inventions on near-silent clips.
HALLUCINATIONS = {"thank you.", "thank you", "thanks for watching!", "thanks for watching.",
                  "you", ".", "bye.", "subtitles by the amara.org community"}


def is_speech(audio: np.ndarray) -> bool:
    if audio.size < RATE * MIN_SECONDS:
        return False
    return float(np.sqrt(np.mean(np.square(audio)))) >= MIN_RMS


class Transcriber:
    def __init__(self, model: str = "base"):
        self.model_name = model
        self._model = None
        self._lock = threading.Lock()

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
        segments, info = model.transcribe(
            audio, language=None if language == "auto" else language, beam_size=1,
            vad_filter=True, condition_on_previous_text=False,
            initial_prompt=(", ".join(vocabulary) or None))
        text = " ".join(s.text.strip() for s in segments).strip()
        if text.lower() in HALLUCINATIONS:
            return "", info.language
        return text, info.language
