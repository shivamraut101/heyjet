from heyjet.voice import pick_voice, split_sentences


def test_split_sentences_keeps_punctuation_and_drops_empties():
    assert split_sentences("Hi there. How are you?  Fine!") == ["Hi there.", "How are you?", "Fine!"]


def test_split_handles_hindi_danda():
    assert split_sentences("नमस्ते। आप कैसे हैं?") == ["नमस्ते।", "आप कैसे हैं?"]


def test_long_sentence_is_chunked_at_commas():
    s = ", ".join(["this is a fairly long clause"] * 12) + "."
    parts = split_sentences(s)
    assert len(parts) > 1 and all(len(p) <= 220 for p in parts)
    assert " ".join(parts).replace("  ", " ") == s


def test_pick_voice_by_script():
    settings = {"voice_en": "af_heart", "voice_hi": "hf_alpha"}
    assert pick_voice("Hello there", settings) == ("af_heart", "en-us")
    assert pick_voice("नमस्ते दोस्त", settings) == ("hf_alpha", "hi")
