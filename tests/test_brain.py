import base64

from heyjet.brain import build_message, clean_reply, needs_claude


def test_short_clean_phrase_skips_claude():
    assert needs_claude("Sounds good, see you at five.") is False


def test_fillers_or_corrections_need_claude():
    assert needs_claude("um meet at 5 no wait 6") is True
    assert needs_claude("Let's go with the blue one, scratch that, the red one") is True


def test_long_text_needs_claude():
    assert needs_claude(" ".join(["word"] * 13)) is True


def test_filler_must_be_whole_word():
    # "umbrella" contains "um", "likely" contains "like" — neither is a filler
    assert needs_claude("Bring the umbrella, rain is likely.") is False


def test_clean_reply_strips_quotes_and_preambles():
    assert clean_reply('"Hello."\n') == "Hello."
    assert clean_reply("Here's the cleaned text: Hi") == "Hi"
    assert clean_reply("```\nfoo bar\n```") == "foo bar"
    assert clean_reply("Cleaned text:\nSee you at 6.") == "See you at 6."


def test_clean_reply_keeps_inner_quotes():
    assert clean_reply('He said "yes" twice.') == 'He said "yes" twice.'


def test_build_message_with_image():
    msg = build_message("dictate", "hi there", "Gmail — Chrome", b"\xff\xd8jpeg")
    assert msg["type"] == "user"
    blocks = msg["message"]["content"]
    img = [b for b in blocks if b["type"] == "image"][0]
    assert img["source"] == {"type": "base64", "media_type": "image/jpeg",
                             "data": base64.b64encode(b"\xff\xd8jpeg").decode()}
    text = [b for b in blocks if b["type"] == "text"][0]["text"]
    assert "Gmail" in text and "hi there" in text


def test_build_message_without_image_has_no_image_block():
    blocks = build_message("dictate", "hi", "Notepad")["message"]["content"]
    assert [b["type"] for b in blocks] == ["text"]


def test_ask_message_includes_recent_context():
    text = build_message("ask", "and the second one?", "Chrome",
                         context=[("what are these two links", "One is docs, one is pricing.")]
                         )["message"]["content"][-1]["text"]
    assert "what are these two links" in text and "pricing" in text


def test_hindi_script_instruction():
    roman = build_message("dictate", "x", "a", script="roman")["message"]["content"][-1]["text"]
    deva = build_message("dictate", "x", "a", script="devanagari")["message"]["content"][-1]["text"]
    assert "Roman" in roman and "Devanagari" in deva


def test_failing_to_start_claude_raises_brain_error(monkeypatch):
    # the app falls back to pasting raw text only on BrainError; anything else loses the dictation
    import pytest

    from heyjet.brain import Brain, BrainError

    def boom(self):
        raise OSError("claude.exe vanished")
    monkeypatch.setattr(Brain, "_spawn", boom)
    with pytest.raises(BrainError):
        Brain().ask("dictate", "hi", "Notepad")


def test_selection_turns_dictation_into_an_edit_of_that_text():
    from heyjet.brain import build_message
    msg = build_message("dictate", "make this shorter", "Notepad", selection="A long rambling sentence.")
    prompt = msg["message"]["content"][-1]["text"]
    assert "A long rambling sentence." in prompt and "make this shorter" in prompt
    assert "replace" in prompt.lower()


def test_ask_includes_the_selection():
    from heyjet.brain import build_message
    prompt = build_message("ask", "what does this mean", "Edge", selection="ephemeral")["message"]["content"][-1]["text"]
    assert "ephemeral" in prompt


def test_ask_prompt_offers_only_the_allowed_actions_as_json():
    from heyjet.actions import SPEC
    from heyjet.brain import build_message
    prompt = build_message("ask", "open youtube", "Edge")["message"]["content"][-1]["text"]
    assert '"say"' in prompt and '"action"' in prompt
    for kind in SPEC:
        assert kind in prompt


def test_ask_can_carry_a_document():
    from heyjet.brain import build_message
    prompt = build_message("ask", "when do we ship?", "Edge", document=("notes.md", "Ship on 3rd."))["message"]["content"][-1]["text"]
    assert "notes.md" in prompt and "Ship on 3rd." in prompt


def test_notes_prompt_carries_the_transcript():
    from heyjet.brain import build_message
    prompt = build_message("notes", "[00:01] Me: ship Friday", "meeting")["message"]["content"][-1]["text"]
    assert "[00:01] Me: ship Friday" in prompt and "Action items" in prompt


def test_dictate_with_screen_writes_the_text_when_asked_to():
    # "what should be written here? write something interesting" was pasted word for word
    msg = build_message("dictate", "what should I write here", "Chrome", b"x")
    prompt = msg["message"]["content"][-1]["text"]
    assert "what should I write here" in prompt.split("Transcript:")[0]
    assert "do not add content" not in prompt


def test_plain_dictation_still_keeps_the_users_words():
    prompt = build_message("dictate", "hi", "Chrome")["message"]["content"][-1]["text"]
    assert "do not add content" in prompt


def test_about_me_goes_with_dictate_with_screen_only():
    me = "Shivam, full-stack dev, built 3 Shopify stores"
    screen = build_message("dictate", "what should I write here", "Chrome", b"x", about_me=me)
    assert me in screen["message"]["content"][-1]["text"]
    plain = build_message("dictate", "hi", "Chrome", about_me=me)
    assert me not in plain["message"]["content"][-1]["text"]
    assert "About the user" not in build_message("dictate", "hi", "Chrome", b"x")["message"]["content"][-1]["text"]
