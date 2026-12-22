import pytest

from heyjet.keyrules import PRESETS, check


@pytest.mark.parametrize("key", ["a", "space", "enter", "tab", "backspace", "5", ",", "esc",
                                 "ctrl", "alt", "shift", "win",
                                 "ctrl+c", "ctrl+v", "ctrl+z", "alt+tab", "alt+f4", "win+l", "win+h", "win+d",
                                 "shift+a"])
def test_keys_that_would_break_typing_or_windows_are_refused(key):
    level, why = check(key, "dictate")
    assert level == "block" and why


@pytest.mark.parametrize("key", ["f5", "f11", "f12", "f1", "capslock", "ctrl+win+alt+shift"])
def test_risky_keys_are_allowed_with_a_warning(key):
    level, why = check(key, "dictate")
    assert level == "warn" and why


@pytest.mark.parametrize("key", ["f9", "ctrl+win", "ctrl+win+shift", "alt+win", "ctrl+shift+space", "pause"])
def test_good_keys_pass(key):
    assert check(key, "dictate") == ("ok", "")


def test_a_key_held_by_another_action_is_reported():
    level, why = check("f9", "ask", {"dictate": "f9", "ask": "f8"})
    assert level == "swap" and "Dictate" in why


def test_presets_are_complete_and_clean():
    for name, keys in PRESETS.items():
        assert set(keys) == {"dictate", "dictate_screen", "ask", "read"}
        assert all(check(k, m)[0] in ("ok", "warn") for m, k in keys.items()), name
