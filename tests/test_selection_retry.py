"""read_selection retries the copy: a physically held Shift auto-repeats ~30x a second, and a repeat
landing inside the injected Ctrl+Insert turns it into Ctrl+Shift+Insert, which copies nothing."""
from heyjet import output


def test_read_selection_tries_the_copy_again_when_the_first_one_is_lost(monkeypatch):
    clip = {"text": "", "seq": 0}
    tries = []

    def chord(*vks):
        tries.append(vks)
        if len(tries) >= 2:  # the first copy is swallowed by a Shift repeat; the second lands
            clip["text"], clip["seq"] = "hey. this is wrong. fix it today.", clip["seq"] + 1

    monkeypatch.setattr(output, "_snapshot", lambda: None)
    monkeypatch.setattr(output.win32, "set_text", lambda t: clip.update(text=t))
    monkeypatch.setattr(output.win32, "clipboard_sequence", lambda: clip["seq"])
    monkeypatch.setattr(output.win32, "get_text", lambda: clip["text"])
    monkeypatch.setattr(output.win32, "chord", chord)
    assert output.read_selection() == "hey. this is wrong. fix it today."
    assert len(tries) == 2
