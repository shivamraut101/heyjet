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


# Spoken Hindustani is often detected as Urdu; heyjet writes it as Hindi.
_AS = {"en": "en", "hi": "hi", "ur": "hi"}


def pick_language(probs: list[tuple[str, float]]) -> str:
    """Whisper's language guess, restricted to English or Hindi (the languages heyjet serves)."""
    scores: dict[str, float] = {}
    for code, p in probs:
        if code in _AS:
            scores[_AS[code]] = scores.get(_AS[code], 0.0) + p
    return max(scores, key=scores.get) if scores else "en"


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
            initial_prompt=(", ".join(vocabulary) or None))
        text = " ".join(s.text.strip() for s in segments).strip()
        if text.lower() in HALLUCINATIONS:
            return "", info.language
        return text, info.language
