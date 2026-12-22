import numpy as np

from heyjet.stt import Transcriber, is_speech


def test_silence_is_not_speech():
    assert is_speech(np.zeros(16000, dtype=np.float32)) is False


def test_too_short_is_not_speech():
    tone = (0.2 * np.sin(np.linspace(0, 200, 3200))).astype(np.float32)  # 0.2 s
    assert is_speech(tone) is False


def test_audible_second_is_speech():
    tone = (0.2 * np.sin(np.linspace(0, 2000, 16000))).astype(np.float32)
    assert is_speech(tone) is True


def test_transcribe_silence_returns_empty_without_loading_model():
    t = Transcriber("small")
    assert t.transcribe(np.zeros(16000, dtype=np.float32)) == ("", "")
    assert t._model is None
