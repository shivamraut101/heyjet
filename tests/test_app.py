import numpy as np
import pytest

from heyjet.app import App
from heyjet.brain import BrainError
from heyjet.screen import Target
from heyjet.store import DEFAULTS

SPEECH = np.ones(16000, dtype=np.float32) * 0.1


class FakeUi:
    def __init__(self):
        self.events = []

    def state(self, name, **data):
        self.events.append((name, data))

    def names(self):
        return [n for n, _ in self.events]


class FakeRecorder:
    def __init__(self, audio=SPEECH):
        self.audio = audio
        self.started = 0

    def start(self):
        self.started += 1

    def stop(self):
        return self.audio


class FakeTranscriber:
    def __init__(self, text="hello there", lang="en"):
        self.text, self.lang = text, lang

    def transcribe(self, audio, language="auto", vocabulary=()):
        return self.text, self.lang


class FakeBrain:
    def __init__(self, reply="Cleaned.", error=False):
        self.reply, self.error, self.calls = reply, error, []

    def ask(self, mode, text, app, image=None, **kw):
        self.calls.append((mode, text, app, image, kw))
        if self.error:
            raise BrainError("boom")
        return self.reply

    def end_chat(self):
        self.ended = getattr(self, "ended", 0) + 1


class FakeBorder:
    def __init__(self):
        self.shown, self.visible = [], False

    def show(self, rect):
        self.shown.append(rect)
        self.visible = True

    def hide(self):
        self.visible = False


class FakeScreen:
    def __init__(self, title="Inbox - Gmail", process="chrome.exe"):
        self.target = Target(1, title, process, (0, 0, 100, 100))
        self.captured = 0

    def foreground(self):
        return self.target

    def capture_window(self, hwnd):
        self.captured += 1
        from PIL import Image
        return Image.new("RGB", (10, 10))

    def capture_desktop(self, deny_list):
        self.captured += 1
        from PIL import Image
        return Image.new("RGB", (10, 10)), []

    def to_jpeg(self, img):
        return b"jpeg"

    def virtual_screen(self):
        return (0, 0, 100, 100)


class FakeVoice:
    def __init__(self):
        self.said, self.speaking = [], False

    def speak(self, text, settings):
        self.said.append(text)

    def stop(self):
        self.speaking = False


def make(**over):
    pasted = []
    parts = dict(ui=FakeUi(), settings={**DEFAULTS}, recorder=FakeRecorder(),
                 transcriber=FakeTranscriber(), brain=FakeBrain(), voice=FakeVoice(),
                 border=FakeBorder(), screen=FakeScreen(),
                 redact=lambda img: (img, 0), paste=lambda t: pasted.append(t) or "pasted",
                 read_selection=lambda: "selected words", log=False, background=False)
    parts.update(over)
    app = App(**parts)
    return app, parts, pasted


def press(app, mode):
    app.on_down(mode)
    app.on_up(mode)


def test_short_clean_dictation_skips_claude():
    app, p, pasted = make()
    press(app, "dictate")
    assert pasted == ["hello there"]
    assert p["brain"].calls == []
    assert p["ui"].names()[0] == "listening" and "done" in p["ui"].names()


def test_messy_dictation_goes_through_claude():
    app, p, pasted = make(transcriber=FakeTranscriber("um so uh meet at 5 no wait 6"))
    press(app, "dictate")
    assert pasted == ["Cleaned."]
    assert p["brain"].calls[0][0] == "dictate"


def test_hindi_with_roman_script_always_uses_claude():
    app, p, pasted = make(transcriber=FakeTranscriber("नमस्ते", "hi"))
    press(app, "dictate")
    assert p["brain"].calls and pasted == ["Cleaned."]


def test_claude_failure_pastes_raw_text_with_notice():
    app, p, pasted = make(transcriber=FakeTranscriber("um like this is long enough to need claude"),
                          brain=FakeBrain(error=True))
    press(app, "dictate")
    assert pasted == ["um like this is long enough to need claude"]
    assert any(n == "notice" and "Claude" in d["text"] for n, d in p["ui"].events)


def test_silence_pastes_nothing_and_goes_idle():
    app, p, pasted = make(transcriber=FakeTranscriber(""))
    press(app, "dictate")
    assert pasted == []
    assert p["ui"].names()[-1] == "idle"


def test_second_trigger_while_busy_is_ignored():
    app, p, pasted = make()
    app.on_down("dictate")
    app.on_down("ask")
    assert p["recorder"].started == 1
    assert any(n == "notice" for n, _ in p["ui"].events)
    app.on_up("dictate")
    assert pasted == ["hello there"]


def test_screen_mode_captures_shows_border_and_hides_it_after():
    app, p, pasted = make()
    press(app, "dictate_screen")
    assert p["screen"].captured == 1
    assert p["border"].shown and not p["border"].visible
    assert p["brain"].calls[0][3] == b"jpeg"


def test_denied_window_is_never_captured():
    app, p, pasted = make(screen=FakeScreen("Bitwarden", "bitwarden.exe"))
    press(app, "dictate_screen")
    assert p["screen"].captured == 0
    assert not p["border"].shown
    assert p["brain"].calls[0][3] is None  # still answered, text only
    assert any(n == "notice" and "not shared" in d["text"] for n, d in p["ui"].events)


def test_border_hidden_even_when_claude_fails():
    app, p, pasted = make(brain=FakeBrain(error=True))
    press(app, "dictate_screen")
    assert p["border"].shown and not p["border"].visible


def test_failed_ocr_still_sends_but_is_flagged():
    app, p, pasted = make(redact=lambda img: (img, -1))
    press(app, "dictate_screen")
    assert p["brain"].calls[0][3] == b"jpeg"


def test_ask_speaks_and_shows_answer_without_pasting():
    app, p, pasted = make(transcriber=FakeTranscriber("what is this page"), brain=FakeBrain("It's your inbox."))
    press(app, "ask")
    assert pasted == []
    assert p["voice"].said == ["It's your inbox."]
    assert any(n == "answer" and d["text"] == "It's your inbox." for n, d in p["ui"].events)


def test_ask_follow_up_carries_previous_turn():
    app, p, _ = make(transcriber=FakeTranscriber("what is this"), brain=FakeBrain("A chart."))
    press(app, "ask")
    press(app, "ask")
    assert p["brain"].calls[1][4]["context"] == [("what is this", "A chart.")]


def test_read_key_speaks_selection_and_second_tap_stops():
    app, p, _ = make()
    app.on_down("read")
    assert p["voice"].said == ["selected words"]
    p["voice"].speaking = True
    app.on_down("read")
    assert p["voice"].speaking is False


def test_paused_app_ignores_keys():
    app, p, pasted = make()
    app.paused = True
    press(app, "dictate")
    assert p["recorder"].started == 0 and pasted == []


@pytest.mark.parametrize("status", ["clipboard"])
def test_elevated_target_tells_user_to_paste(status):
    app, p, _ = make(paste=lambda t: status)
    press(app, "dictate")
    assert any(n == "notice" and "Ctrl+V" in d["text"] for n, d in p["ui"].events)


def test_digitally_silent_mic_tells_user_to_pick_another():
    # virtual mics (e.g. Camo when its app is closed) deliver exact zeros
    app, p, pasted = make(recorder=FakeRecorder(np.zeros(16000, dtype=np.float32)),
                          transcriber=FakeTranscriber(""))
    press(app, "dictate")
    assert pasted == []
    assert any(n == "error" and "microphone" in d["text"].lower() for n, d in p["ui"].events)


class BrokenRecorder(FakeRecorder):
    def stop(self):
        raise RuntimeError("device unplugged")


def test_mic_failure_on_release_does_not_leave_app_stuck():
    app, p, pasted = make(recorder=BrokenRecorder())
    press(app, "dictate_screen")
    assert any(n == "error" for n, _ in p["ui"].events)
    assert not p["border"].visible
    app.recorder = FakeRecorder()
    press(app, "dictate")
    assert pasted == ["hello there"]


def test_late_screenshot_is_discarded_and_cannot_touch_the_next_request():
    import threading
    gate = threading.Event()

    class SlowScreen(FakeScreen):
        def capture_window(self, hwnd):
            gate.wait(5)
            return super().capture_window(hwnd)

    app, p, pasted = make(screen=SlowScreen(), background=True)
    app.SHOT_WAIT = 0.1
    app.background = True
    done = threading.Event()
    p["ui"].state = (lambda orig: lambda n, **d: (orig(n, **d), n in ("done", "idle", "error") and done.set()))(p["ui"].state)
    app.on_down("dictate_screen")
    app.on_up("dictate_screen")
    assert done.wait(5)
    assert p["brain"].calls[0][3] is None          # nothing sent: capture didn't finish in time
    gate.set()                                     # the slow capture finishes after the request
    import time
    time.sleep(0.3)
    assert app._shot is None
    assert not p["border"].visible


# --- v2 feature 1: voice editing of the selection --------------------------------------
def counting_selection(text):
    calls = []
    return calls, (lambda: calls.append(1) or text)


def test_screen_dictation_sends_the_selection_for_editing():
    _, sel = counting_selection("teh quick fox")
    app, p, pasted = make(read_selection=sel, brain=FakeBrain("The quick fox."))
    press(app, "dictate_screen")
    assert p["brain"].calls[0][4]["selection"] == "teh quick fox"
    assert pasted == ["The quick fox."]  # pasting over the still-selected text replaces it


def test_plain_dictation_never_touches_the_selection():
    calls, sel = counting_selection("anything")
    app, p, _ = make(read_selection=sel)
    press(app, "dictate")
    assert calls == []


def test_ask_gets_the_selection_as_context():
    _, sel = counting_selection("ephemeral")
    app, p, _ = make(read_selection=sel, transcriber=FakeTranscriber("what does this mean"))
    press(app, "ask")
    assert p["brain"].calls[0][4]["selection"] == "ephemeral"


def test_selection_in_a_denied_window_is_never_read():
    calls, sel = counting_selection("secret")
    app, p, _ = make(read_selection=sel, screen=FakeScreen("Bitwarden", "bitwarden.exe"))
    press(app, "dictate_screen")
    assert calls == []
    assert p["brain"].calls[0][4].get("selection") is None


def test_selection_holding_a_secret_is_not_shared():
    _, sel = counting_selection("my password: hunter2")
    app, p, _ = make(read_selection=sel)
    press(app, "dictate_screen")
    assert p["brain"].calls[0][4].get("selection") is None
    assert any(n == "notice" and "selection" in d["text"].lower() for n, d in p["ui"].events)


# --- v2 feature 2: follow-up chat ------------------------------------------------------
class CountingBrain(FakeBrain):
    def ask(self, mode, text, app, image=None, **kw):
        super().ask(mode, text, app, image, **kw)
        return f"answer {len(self.calls)}"


def test_follow_up_remembers_the_last_eight_turns():
    app, p, _ = make(transcriber=FakeTranscriber("and then?"), brain=CountingBrain())
    for _ in range(10):
        press(app, "ask")
    ctx = p["brain"].calls[-1][4]["context"]
    assert len(ctx) == 8 and ctx[-1] == ("and then?", "answer 9")


def test_conversation_resets_after_ten_idle_minutes():
    app, p, _ = make(transcriber=FakeTranscriber("what is this"))
    press(app, "ask")
    app._asks = type(app._asks)(((q, a, t - 601) for q, a, t in app._asks), maxlen=app._asks.maxlen)
    press(app, "ask")
    assert p["brain"].calls[1][4]["context"] == []


def test_a_slow_conversation_is_kept_while_turns_keep_coming():
    # memory expires 10 min after the LAST turn, not 10 min after each turn was asked
    app, p, _ = make(transcriber=FakeTranscriber("go on"), brain=CountingBrain())
    press(app, "ask")
    press(app, "ask")
    q, a, t = app._asks[0]
    app._asks[0] = (q, a, t - 900)  # first turn is old, but the second one is fresh
    press(app, "ask")
    assert len(p["brain"].calls[-1][4]["context"]) == 2


def test_saying_new_chat_forgets_the_conversation():
    app, p, _ = make(transcriber=FakeTranscriber("what is this"))
    press(app, "ask")
    app.transcriber = FakeTranscriber("New chat.")
    press(app, "ask")
    assert len(p["brain"].calls) == 1  # nothing to ask
    assert any(n == "notice" and "new chat" in d["text"].lower() for n, d in p["ui"].events)
    app.transcriber = FakeTranscriber("what is that")
    press(app, "ask")
    assert p["brain"].calls[-1][4]["context"] == []


def test_new_topic_followed_by_a_question_asks_it_fresh():
    app, p, _ = make(transcriber=FakeTranscriber("what is this"))
    press(app, "ask")
    app.transcriber = FakeTranscriber("New topic, what's the capital of France?")
    press(app, "ask")
    mode, text, *_rest, kw = p["brain"].calls[-1]
    assert text == "what's the capital of France?" and kw["context"] == []


def test_answer_card_shows_earlier_turns():
    app, p, _ = make(transcriber=FakeTranscriber("go on"), brain=CountingBrain())
    press(app, "ask")
    press(app, "ask")
    last = [d for n, d in p["ui"].events if n == "answer"][-1]
    assert last["earlier"] == [{"q": "go on", "a": "answer 1"}]


# --- v2 feature 3: learning words ---------------------------------------------------------
def test_learned_replacements_fix_whisper_before_pasting():
    s = {**DEFAULTS, "replacements": {"jet brains": "JetBrains"}}
    app, p, pasted = make(settings=s, transcriber=FakeTranscriber("open jet brains"))
    press(app, "dictate")
    assert pasted == ["open JetBrains"]


def test_saying_remember_teaches_a_word_instead_of_typing():
    s = {**DEFAULTS, "vocabulary": [], "replacements": {}}
    app, p, pasted = make(settings=s, transcriber=FakeTranscriber("Remember pick story, spelled P I X O R Y."))
    press(app, "dictate")
    assert pasted == [] and p["brain"].calls == []
    assert s["vocabulary"] == ["Pixory"] and s["replacements"] == {"pick story": "Pixory"}
    assert any(n == "learned" and "Pixory" in d["text"] for n, d in p["ui"].events)


def test_claude_is_told_the_vocabulary():
    s = {**DEFAULTS, "vocabulary": ["Pixory"]}
    app, p, _ = make(settings=s, transcriber=FakeTranscriber("um so pixory is great"))
    press(app, "dictate")
    assert p["brain"].calls[0][4]["vocabulary"] == ["Pixory"]


# --- v2 feature 4: actions with approval ------------------------------------------------
import json as _json


def action_reply(say, action):
    return _json.dumps({"say": say, "action": action})


def make_actor(reply, ran=None, **over):
    ran = [] if ran is None else ran

    def run(a, **kw):
        ran.append(a)
        return {"say": "Done it."}
    app, p, pasted = make(transcriber=FakeTranscriber("open youtube"), brain=FakeBrain(reply), **over)
    app.run_action = run
    return app, p, ran


def test_an_action_is_only_proposed_until_confirmed():
    app, p, ran = make_actor(action_reply("Opening YouTube.", {"type": "open_url", "url": "youtube.com"}))
    press(app, "ask")
    assert ran == []
    confirm = [d for n, d in p["ui"].events if n == "confirm"][-1]
    assert confirm["action"] == "Open youtube.com" and confirm["text"] == "Opening YouTube."
    assert app.pending


def test_tapping_the_ask_key_again_confirms():
    app, p, ran = make_actor(action_reply("Opening YouTube.", {"type": "open_url", "url": "youtube.com"}))
    press(app, "ask")
    press(app, "ask")
    assert ran == [{"type": "open_url", "url": "https://youtube.com"}]
    assert p["recorder"].started == 1  # the confirming tap didn't start a new recording
    assert not app.pending
    assert any(n == "answer" and d["text"] == "Done it." for n, d in p["ui"].events)


def test_escape_cancels_a_proposed_action():
    app, p, ran = make_actor(action_reply("Opening YouTube.", {"type": "open_url", "url": "youtube.com"}))
    press(app, "ask")
    app.on_escape()
    press(app, "ask")  # a new question, not a confirmation
    assert ran == [] and p["recorder"].started == 2
    assert any(n == "notice" and "Cancelled" in d["text"] for n, d in p["ui"].events)


def test_a_proposed_action_expires():
    app, p, ran = make_actor(action_reply("Opening YouTube.", {"type": "open_url", "url": "youtube.com"}))
    press(app, "ask")
    app.pending["at"] -= app.CONFIRM_SECONDS + 1
    press(app, "ask")
    assert ran == []


def test_other_keys_cancel_a_proposed_action():
    app, p, ran = make_actor(action_reply("Opening YouTube.", {"type": "open_url", "url": "youtube.com"}))
    press(app, "ask")
    press(app, "dictate")
    assert ran == [] and not app.pending


def test_found_files_go_into_the_conversation_so_you_can_open_one():
    app, p, _ = make_actor(action_reply("Looking.", {"type": "find_files", "query": "resume"}))
    app.run_action = lambda a, **kw: {"say": "I found 1 file.", "files": [r"C:\Users\me\Documents\Resume.pdf"]}
    press(app, "ask")
    press(app, "ask")
    q, a, _t = app._asks[-1]
    assert r"C:\Users\me\Documents\Resume.pdf" in a
    shown = [d for n, d in p["ui"].events if n == "answer"][-1]
    assert "Resume.pdf" in shown["text"]


def test_read_file_sends_the_document_to_claude_and_speaks_the_answer():
    app, p, _ = make_actor(action_reply("Reading it.", {"type": "read_file", "query": "notes", "question": "when?"}))
    app.run_action = lambda a, **kw: {"say": "", "document": ("notes.md", "Ship on 3rd.")}
    press(app, "ask")
    p["brain"].reply = action_reply("On the 3rd.", None)
    press(app, "ask")
    mode, text, *_r, kw = p["brain"].calls[-1]
    assert kw["document"] == ("notes.md", "Ship on 3rd.") and text == "when?"
    assert p["voice"].said[-1] == "On the 3rd."


def test_plain_json_answer_is_spoken_without_an_action():
    app, p, ran = make_actor(action_reply("It's sunny.", None))
    press(app, "ask")
    assert p["voice"].said == ["It's sunny."] and not app.pending


def test_buttons_on_the_card_confirm_or_cancel():
    app, p, ran = make_actor(action_reply("Opening YouTube.", {"type": "open_url", "url": "youtube.com"}))
    press(app, "ask")
    app.confirm(False)
    assert ran == [] and not app.pending
    press(app, "ask")
    app.confirm(True)
    assert len(ran) == 1


# --- v2 feature 7: transcribing while talking -------------------------------------------
def test_dictation_transcribes_live_when_running_for_real():
    import threading

    class SnapRecorder(FakeRecorder):
        def snapshot(self):
            return self.audio

    app, p, pasted = make(recorder=SnapRecorder(), background=True)
    done = threading.Event()
    p["ui"].state = (lambda orig: lambda n, **d: (orig(n, **d), n in ("done", "error") and done.set()))(p["ui"].state)
    app.on_down("dictate")
    app.on_up("dictate")
    assert done.wait(5)
    assert pasted == ["hello there"] and app._timing.get("live") is True


# --- chord holds: switching mode mid-hold, and cancelling -------------------------------
def test_adding_shift_mid_hold_turns_dictation_into_screen_dictation():
    app, p, pasted = make()
    app.on_down("dictate")
    app.on_switch("dictate_screen")
    app.on_up("dictate_screen")
    assert p["recorder"].started == 1                 # one continuous recording
    assert p["screen"].captured == 1 and p["brain"].calls[0][3] == b"jpeg"
    assert pasted == ["Cleaned."]


def test_cancelled_hold_does_nothing_and_frees_heyjet():
    app, p, pasted = make()
    app.on_down("dictate")
    app.on_cancel("dictate")
    app.on_up("dictate")                              # the key-up that follows is ignored
    assert pasted == [] and p["brain"].calls == []
    assert p["ui"].names()[-1] == "idle"
    press(app, "dictate")
    assert pasted == ["hello there"]


# --- live words: preview in the pill, and "type as I speak" -----------------------------
class SnapRecorder(FakeRecorder):
    def snapshot(self):
        return self.audio


def long_speech():
    t = np.linspace(0, 2000 * 5, RATE_ * 5)
    talk = (0.2 * np.sin(t)).astype(np.float32)
    return np.concatenate([talk, np.zeros(RATE_, np.float32), talk[: RATE_ * 2]])


RATE_ = 16000


def test_type_as_i_speak_pastes_sentences_during_the_hold_and_only_the_tail_after():
    s = {**DEFAULTS, "keys": {**DEFAULTS["keys"], "dictate": "f9"}, "live_typing": True}
    audio = long_speech()
    app, p, pasted = make(settings=s, recorder=SnapRecorder(audio), transcriber=FakeTranscriber("um so this is long enough to need claude"))
    app.on_down("dictate")
    app._live.step(audio[: int(RATE_ * 5.8)], now=10.0)    # first sentence finished while still holding
    assert pasted == ["um so this is long enough to need claude "]
    app.on_up("dictate")
    assert pasted[-1] == "um so this is long enough to need claude"  # the tail, at the cursor
    assert p["brain"].calls == []                                    # typed live: no clean-up


def test_type_as_i_speak_is_off_for_keys_that_hold_ctrl_or_win():
    s = {**DEFAULTS, "live_typing": True}  # default keys: ctrl+win
    audio = long_speech()
    app, p, pasted = make(settings=s, recorder=SnapRecorder(audio))
    app.on_down("dictate")
    app._live.step(audio[: int(RATE_ * 5.8)], now=10.0)
    assert pasted == []                    # pasting now would be Win+Ctrl+V


def test_the_pill_shows_your_words_while_you_talk():
    audio = long_speech()
    app, p, _ = make(recorder=SnapRecorder(audio))
    app.on_down("dictate")
    app._live.step(audio[: int(RATE_ * 2.0)], now=1.0)
    assert any(n == "partial" and d["text"] == "hello there" for n, d in p["ui"].events)


def test_a_written_draft_waits_on_a_card_until_you_say_type_it():
    app, p, pasted = make(transcriber=FakeTranscriber("what should I write here"),
                          brain=FakeBrain("DRAFT:\nI'd love to build storefronts at Fishwife."))
    press(app, "dictate_screen")
    assert pasted == []
    card = [d for n, d in p["ui"].events if n == "confirm"][-1]
    assert card["text"] == "I'd love to build storefronts at Fishwife." and card["go"] == "Type it"
    app.confirm(True)
    assert pasted == ["I'd love to build storefronts at Fishwife."]


def test_tapping_the_screen_key_again_types_the_draft():
    app, p, pasted = make(transcriber=FakeTranscriber("write a reply"), brain=FakeBrain("DRAFT: Friday works."))
    press(app, "dictate_screen")
    press(app, "dictate_screen")
    assert pasted == ["Friday works."] and p["recorder"].started == 1


def test_a_cancelled_draft_types_nothing():
    app, p, pasted = make(transcriber=FakeTranscriber("write a reply"), brain=FakeBrain("DRAFT: Friday works."))
    press(app, "dictate_screen")
    app.on_escape()
    assert pasted == [] and not app.pending


def test_heyjet_asks_when_it_needs_a_fact_and_uses_your_answer():
    app, p, pasted = make(transcriber=FakeTranscriber("fill in my notice period"),
                          brain=FakeBrain("QUESTION: What is your notice period?"))
    press(app, "dictate_screen")
    assert pasted == [] and p["voice"].said == ["What is your notice period?"]
    p["transcriber"].text, p["brain"].reply = "two weeks", "DRAFT: Two weeks."
    press(app, "dictate_screen")
    sent = p["brain"].calls[-1][1]
    assert "fill in my notice period" in sent and "What is your notice period?" in sent and "two weeks" in sent


def test_plain_dictation_with_screen_still_types_at_once():
    app, p, pasted = make(brain=FakeBrain("We're on at 6."))
    press(app, "dictate_screen")
    assert pasted == ["We're on at 6."] and not app.pending


def test_drafts_are_rewritten_by_the_stronger_model():
    class Two(FakeBrain):
        def ask(self, mode, text, app, image=None, **kw):
            super().ask(mode, text, app, image, **kw)
            return "DRAFT: Sonnet's version." if kw.get("model") == "sonnet" else "DRAFT: Haiku's version."
    app, p, pasted = make(transcriber=FakeTranscriber("what should I write here"), brain=Two())
    press(app, "dictate_screen")
    assert [c[4].get("model") for c in p["brain"].calls] == [None, "sonnet"]
    assert [d for n, d in p["ui"].events if n == "confirm"][-1]["text"] == "Sonnet's version."
