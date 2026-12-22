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
    t = Transcriber("base")
    assert t.transcribe(np.zeros(16000, dtype=np.float32)) == ("", "")
    assert t._model is None


def test_auto_language_only_chooses_english_or_hindi():
    from heyjet.stt import pick_language
    assert pick_language([("ko", 0.6), ("hi", 0.25), ("en", 0.1)]) == "hi"
    assert pick_language([("ja", 0.5), ("en", 0.3), ("hi", 0.2)]) == "en"
    assert pick_language([("fr", 0.7), ("de", 0.3)]) == "en"  # neither listed: default English


def test_urdu_counts_as_hindi():
    # spoken Hindustani is often detected as Urdu; it should be written as Hindi, not Urdu script
    from heyjet.stt import pick_language
    assert pick_language([("ur", 0.6), ("en", 0.3)]) == "hi"
