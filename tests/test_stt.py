import numpy as np

from heyjet.stt import Transcriber, drop_loops, is_speech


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


# --- v2 feature 7: transcribe while still talking ---------------------------------------
from heyjet.stt import RATE, Live


def _tone(s, level=0.2):
    return (level * np.sin(np.linspace(0, 2000 * s, int(RATE * s)))).astype(np.float32)


def _quiet(s):
    return np.zeros(int(RATE * s), dtype=np.float32)


class RecordingTranscriber:
    def __init__(self):
        self.calls = []

    def transcribe(self, audio, language="auto", vocabulary=()):
        self.calls.append((round(len(audio) / RATE, 1), language))
        return f"part{len(self.calls)}", "hi"


def test_finished_sentences_are_transcribed_before_the_key_is_released():
    tr = RecordingTranscriber()
    audio = np.concatenate([_tone(5), _quiet(1), _tone(3)])
    live = Live(tr, "auto", [])
    live.step(audio[: int(RATE * 5.8)])        # 5 s of talk, then a pause: the first sentence is done
    assert len(tr.calls) == 1 and tr.calls[0][1] == "auto"
    text, lang = live.finish(audio)            # key released: only the rest is left
    assert text == "part1 part2" and lang == "hi"
    assert tr.calls[1][1] == "hi"              # the language found first is kept
    assert tr.calls[0][0] + tr.calls[1][0] == 9.0


def test_no_cut_in_the_middle_of_speech_or_too_early():
    tr = RecordingTranscriber()
    live = Live(tr, "auto", [])
    live.step(_tone(8))                                  # no pause yet
    live.step(np.concatenate([_tone(2), _quiet(1)]))     # a pause, but under the minimum length
    assert tr.calls == []


def test_a_short_dictation_is_one_transcription():
    tr = RecordingTranscriber()
    text, _ = Live(tr, "en", []).finish(_tone(3))
    assert text == "part1" and tr.calls == [(3.0, "en")]


def test_finished_sentences_and_previews_are_reported_while_talking():
    tr = RecordingTranscriber()
    pieces, previews = [], []
    live = Live(tr, "auto", [], on_piece=pieces.append, on_preview=previews.append)
    audio = np.concatenate([_tone(5), _quiet(1), _tone(3)])
    live.step(audio[: int(RATE * 2.0)], now=0.0)     # 2 s in, no pause yet: a preview of the words so far
    assert previews == ["part1"] and pieces == []
    live.step(audio[: int(RATE * 2.5)], now=0.5)     # too soon for another preview
    assert len(previews) == 1
    live.step(audio[: int(RATE * 5.8)], now=3.0)     # a pause: the first sentence is final
    assert pieces == ["part2"]
    text, _ = live.finish(audio)
    assert text == "part2 part3"                     # previews never become part of the text


def test_the_word_hint_is_a_proper_sentence():
    # found in testing: a bare word list as Whisper's prompt ("heyjet") made it drop all capitals
    # and punctuation; a written sentence keeps both and still spells the words right
    from heyjet.stt import word_hint
    hint = word_hint(["heyjet", "Pixory"])
    assert hint[0].isupper() and hint.rstrip().endswith(".") and "heyjet" in hint and "Pixory" in hint
    assert word_hint([]) is None


def test_a_sentence_whisper_repeats_over_and_over_is_dropped():
    # 0.85 s of near-silence came back as this, four times, and got pasted
    loop = "I'm going to be a little bit more. " * 4
    assert drop_loops(loop.strip()) == ""
    assert drop_loops("Yes. Yes. Let's do it.") == "Yes. Yes. Let's do it."
