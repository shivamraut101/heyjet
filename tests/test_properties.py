"""Property-based tests: rules that must hold for any input, checked on thousands of random cases."""
import json

import numpy as np
from hypothesis import HealthCheck, example, given, settings, strategies as st

from heyjet import actions, keyrules, vocab
from heyjet.hotkeys import KeyState, _MOD_OF
from heyjet.meeting import Chunker
from heyjet.stt import RATE, Live

FAST = settings(max_examples=400, deadline=None, suppress_health_check=[HealthCheck.too_slow])

# --- keyboard hook ---------------------------------------------------------------------
F9, F8, F7, LCTRL, LWIN, LSHIFT, LALT, A, ESC, RIGHT = 0x78, 0x77, 0x76, 0xA2, 0x5B, 0xA0, 0xA4, 0x41, 0x1B, 0x27
KEYS = [F9, F8, F7, LCTRL, LWIN, LSHIFT, LALT, A, ESC, RIGHT]
BINDINGS = [
    {"dictate": "ctrl+win", "dictate_screen": "ctrl+win+shift", "ask": "alt+win", "read": "alt+win+shift"},
    {"dictate": "f9", "dictate_screen": "f10", "ask": "f8", "read": "f7"},
    {"dictate": "ctrl+win", "dictate_screen": "f9", "ask": "ctrl+f8", "read": "f7"},
]


@FAST
@given(st.sampled_from(BINDINGS), st.lists(st.tuples(st.sampled_from(KEYS), st.booleans()), max_size=60))
def test_keyboard_never_sticks_never_eats_modifiers_and_balances(bindings, presses):
    ks = KeyState(bindings)
    held, holding = set(), set()

    def feed(vk, down):
        swallow, acts = ks.event(vk, down)
        if vk in _MOD_OF or vk in (A, ESC, RIGHT):
            assert not swallow, f"swallowed {hex(vk)}"
        for kind, mode in acts:
            if kind == "down":
                holding.add(mode)
            elif kind == "switch":
                holding.clear(); holding.add(mode)
            elif kind in ("up", "cancel"):
                holding.discard(mode)

    for vk, down in presses:
        if not down and vk not in held:
            continue  # a real keyboard never releases a key it didn't press
        (held.add if down else held.discard)(vk)
        feed(vk, down)
    for vk in list(held):  # let go of everything
        feed(vk, False)
    assert holding == set(), f"still holding {holding}"
    assert not ks._active and ks._chord is None and not ks._held_mods


# --- live transcription -----------------------------------------------------------------
class Ranges:
    def __init__(self):
        self.lengths = []

    def transcribe(self, audio, language="auto", vocabulary=()):
        self.lengths.append(len(audio))
        return f"p{len(self.lengths)}", "en"


def speech(seconds, loud):
    n = int(RATE * seconds)
    return (0.2 * np.sin(np.arange(n) * 0.3)).astype(np.float32) if loud else np.zeros(n, np.float32)


@FAST
@given(st.lists(st.tuples(st.floats(0.1, 6.0), st.booleans()), min_size=1, max_size=8), st.floats(0.2, 2.0))
def test_live_transcribes_every_sample_exactly_once(segments, step_s):
    audio = np.concatenate([speech(s, loud) for s, loud in segments])
    tr = Ranges()
    live = Live(tr, "auto", [])
    n = 0
    while n < len(audio):
        n = min(len(audio), n + int(RATE * step_s))
        live.step(audio[:n])
    live.finish(audio)
    assert sum(tr.lengths) == len(audio)  # nothing skipped, nothing twice


# --- meeting chunker ----------------------------------------------------------------------
@FAST
@given(st.lists(st.tuples(st.floats(0.1, 30.0), st.booleans()), min_size=1, max_size=8))
def test_chunker_pieces_are_bounded_and_never_pure_silence(segments):
    c = Chunker(RATE, min_s=3, max_s=20, pause_s=0.6)
    out, t = [], 0.0
    for s, loud in segments:
        block = speech(s, loud)
        out += c.feed(block, t)
        t += s
    out += c.flush()
    for start, piece in out:
        assert len(piece) <= 20 * RATE + int(RATE * 0.1)
        assert float(np.abs(piece).max()) > 0  # silence-only pieces are dropped
    assert [s for s, _ in out] == sorted(s for s, _ in out)


# --- word learning --------------------------------------------------------------------------
words = st.lists(st.sampled_from(["jet", "brains", "Jet", "JetBrains", "pixory", "Pixory", "the", "teh", "use",
                                  "daily", "open", "see", "you", "meet", "at", "five", "6"]), min_size=1, max_size=10)


@FAST
@given(words, words)
@example(["use", "jet", "daily"], ["use", "Jet", "brains", "daily"])  # found in testing: "Jet brains brains"
def test_learned_fixes_are_small_and_applying_them_twice_changes_nothing(a, b):
    pairs = vocab.learn_from_edit(" ".join(a), " ".join(b))
    for old, new in pairs:
        assert 1 <= len(old.split()) <= vocab.MAX_WORDS and 1 <= len(new.split()) <= vocab.MAX_WORDS
    reps = {old: new for old, new in pairs}
    once = vocab.apply(" ".join(a), reps)
    assert vocab.apply(once, reps) == once  # a fix never fires on its own result


@FAST
@given(st.text(max_size=80))
def test_remember_parser_never_crashes(text):
    vocab.parse_remember(text)


# --- what Claude may ask heyjet to do -------------------------------------------------------
json_values = st.recursive(st.none() | st.booleans() | st.integers() | st.text(max_size=40),
                           lambda c: st.lists(c, max_size=3) | st.dictionaries(st.text(max_size=10), c, max_size=4),
                           max_leaves=10)


@FAST
@given(st.dictionaries(st.sampled_from(["say", "action", "type", "url", "x"]), json_values, max_size=4),
       st.dictionaries(st.sampled_from(["type", "url", "name", "query", "path", "question", "title", "text", "cmd"]),
                       json_values | st.sampled_from(list(actions.SPEC) + ["run_command", "delete"]), max_size=5))
def test_hostile_replies_never_produce_an_unknown_or_malformed_action(reply, action):
    if action:
        reply = {**reply, "action": action}
    say, a = actions.parse_reply(json.dumps(reply))
    assert isinstance(say, str)
    if a is not None:
        assert a["type"] in actions.SPEC
        assert set(a) == {"type", *actions.SPEC[a["type"]]}
        assert all(isinstance(a[f], str) and a[f] for f in actions.SPEC[a["type"]])
        if a["type"] == "open_url":
            assert a["url"].startswith(("http://", "https://"))


@FAST
@given(st.text(max_size=30), st.sampled_from(["dictate", "ask"]))
def test_key_rules_always_give_a_verdict(binding, mode):
    level, why = keyrules.check(binding, mode, {"dictate": "f9", "ask": "f8"})
    assert level in ("ok", "warn", "block", "swap")
    assert level == "ok" or why
