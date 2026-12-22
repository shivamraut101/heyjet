import pytest

from heyjet.hotkeys import KeyState, key_name, parse

F9, F10, SPACE, LCTRL, LSHIFT, ESC = 0x78, 0x79, 0x20, 0xA2, 0xA0, 0x1B


def test_parse_single_and_combo():
    assert parse("f9") == (frozenset(), F9)
    assert parse("Ctrl+Shift+Space") == (frozenset({"ctrl", "shift"}), SPACE)


def test_parse_rejects_unknown_key():
    with pytest.raises(ValueError):
        parse("ctrl+banana")


def test_key_name_roundtrip():
    assert key_name(frozenset({"ctrl"}), SPACE) == "ctrl+space"
    assert parse(key_name(frozenset({"shift", "ctrl"}), F10)) == (frozenset({"ctrl", "shift"}), F10)


def test_hold_key_fires_down_once_and_up_and_is_suppressed():
    ks = KeyState({"dictate": "f9"})
    assert ks.event(F9, True) == (True, [("down", "dictate")])
    assert ks.event(F9, True) == (True, [])          # auto-repeat swallowed
    assert ks.event(F9, False) == (True, [("up", "dictate")])


def test_unbound_keys_pass_through():
    ks = KeyState({"dictate": "f9"})
    assert ks.event(0x41, True) == (False, [])


def test_combo_needs_its_modifiers():
    ks = KeyState({"ask": "ctrl+space"})
    assert ks.event(SPACE, True) == (False, [])
    ks.event(SPACE, False)
    assert ks.event(LCTRL, True) == (False, [])      # modifiers themselves are never swallowed
    assert ks.event(SPACE, True) == (True, [("down", "ask")])
    assert ks.event(LCTRL, False) == (False, [])
    assert ks.event(SPACE, False) == (True, [("up", "ask")])  # up still matches after ctrl released


def test_plain_key_binding_ignored_when_modifier_held():
    ks = KeyState({"dictate": "f9"})
    ks.event(LSHIFT, True)
    assert ks.event(F9, True) == (False, [])


def test_escape_reports_but_passes_through():
    ks = KeyState({"dictate": "f9"})
    assert ks.event(ESC, True) == (False, [("escape", None)])


def test_capture_next_key_for_rebinding():
    ks = KeyState({"dictate": "f9"})
    got = []
    ks.capture_next(got.append)
    ks.event(LCTRL, True)
    assert ks.event(F10, True) == (True, [])
    assert got == ["ctrl+f10"]
    assert ks.event(F10, False) == (True, [])        # its key-up is swallowed too


@pytest.mark.skipif(not __import__("os").environ.get("HEYJET_DESKTOP_TESTS"), reason="needs a desktop")
def test_real_hook_sees_physical_style_keys_and_ignores_our_own():
    import time

    from heyjet import win32
    from heyjet.hotkeys import Hotkeys
    got = []
    hk = Hotkeys({"dictate": "f9"}, lambda m: got.append(("down", m)), lambda m: got.append(("up", m)))
    hk.start()
    try:
        import ctypes
        raw = (win32.INPUT * 2)(*(win32.INPUT(type=1, u=win32._INPUTUNION(ki=win32.KEYBDINPUT(
            wVk=F9, dwFlags=f))) for f in (0, win32.KEYEVENTF_KEYUP)))  # untagged: like a real keyboard
        win32.user32.SendInput(2, raw, ctypes.sizeof(win32.INPUT))
        win32.send_keys((F9, False), (F9, True))  # tagged: must be ignored
        time.sleep(0.3)
        assert got == [("down", "dictate"), ("up", "dictate")]
    finally:
        hk.stop()


def test_stale_hold_is_released_when_auto_repeat_stops():
    # A held key auto-repeats; key-ups sent to elevated windows or the lock screen never reach
    # a low-level hook. Swallowed keys don't update GetAsyncKeyState, so silence is the signal.
    ks = KeyState({"dictate": "f9"})
    ks.event(F9, True, now=0.0)
    assert ks.release_stale(now=0.45, first_repeat=0.5, gap=0.35) == []  # waiting for first repeat
    ks.event(F9, True, now=0.5)                                          # repeats begin
    ks.event(F9, True, now=0.53)
    assert ks.release_stale(now=0.8, first_repeat=0.5, gap=0.35) == []
    assert ks.release_stale(now=0.9, first_repeat=0.5, gap=0.35) == [("up", "dictate")]
    assert ks.event(F9, True, now=2.0) == (True, [("down", "dictate")])  # next press works


def test_hold_without_any_repeat_is_released_after_first_repeat_window():
    ks = KeyState({"dictate": "f9"})
    ks.event(F9, True, now=0.0)
    ks.event(F9, True, now=0.5)           # this keyboard is known to auto-repeat
    ks.event(F9, False, now=0.6)
    ks.event(F9, True, now=1.0)
    assert ks.release_stale(now=2.3, first_repeat=0.5, gap=0.35) == [("up", "dictate")]


def test_never_cut_a_hold_short_before_auto_repeat_has_been_seen():
    # if this keyboard or input path never auto-repeats, ending holds early would break every
    # dictation; only act once repeats are known to arrive
    ks = KeyState({"dictate": "f9"})
    ks.event(F9, True, now=0.0)
    assert ks.release_stale(now=30.0, first_repeat=0.5, gap=0.35) == []


def test_disabled_state_passes_every_key_through():
    ks = KeyState({"dictate": "f9"})
    ks.enabled = False
    assert ks.event(F9, True) == (False, [])
    assert ks.event(F9, False) == (False, [])
    ks.enabled = True
    assert ks.event(F9, True) == (True, [("down", "dictate")])


# --- modifier-only holds, e.g. Ctrl + Win ---------------------------------------------
LWIN, LALT, RIGHT, LETTER_D = 0x5B, 0xA4, 0x27, 0x44
CHORDS = {"dictate": "ctrl+win", "dictate_screen": "ctrl+win+shift", "ask": "alt+win", "read": "alt+win+shift"}


def test_parse_and_name_a_modifier_only_hold():
    assert parse("Win+Ctrl") == (frozenset({"ctrl", "win"}), None)
    assert key_name(frozenset({"win", "ctrl"}), None) == "ctrl+win"


def test_ctrl_win_hold_starts_and_ends_without_swallowing_the_modifiers():
    ks = KeyState(CHORDS)
    assert ks.event(LCTRL, True) == (False, [])
    swallow, acts = ks.event(LWIN, True)
    assert swallow is False and acts == [("down", "dictate"), ("mask", None)]
    assert ks.event(LWIN, True) == (False, [])                 # auto-repeat: nothing new
    assert ks.event(LWIN, False) == (False, [("up", "dictate")])
    assert ks.event(LCTRL, False) == (False, [])


def test_adding_shift_switches_to_screen_mode_without_restarting():
    ks = KeyState(CHORDS)
    ks.event(LCTRL, True); ks.event(LWIN, True)
    assert ks.event(LSHIFT, True) == (False, [("switch", "dictate_screen")])
    assert ks.event(LSHIFT, False) == (False, [("up", "dictate_screen")])


def test_a_real_windows_shortcut_cancels_and_passes_through():
    ks = KeyState(CHORDS)
    ks.event(LCTRL, True); ks.event(LWIN, True)
    assert ks.event(RIGHT, True) == (False, [("cancel", "dictate")])  # Win+Ctrl+Right still switches desktop
    assert ks.event(LWIN, False) == (False, [])


def test_escape_cancels_a_chord_hold():
    ks = KeyState(CHORDS)
    ks.event(LALT, True); ks.event(LWIN, True)
    assert ks.event(ESC, True) == (False, [("cancel", "ask"), ("escape", None)])


def test_chord_doesnt_start_while_another_key_is_down():
    ks = KeyState(CHORDS)
    ks.event(LETTER_D, True)
    ks.event(LCTRL, True)
    assert ks.event(LWIN, True) == (False, [])


def test_capturing_a_modifier_only_hold_for_rebinding():
    ks = KeyState(CHORDS)
    got = []
    ks.capture_next(got.append)
    ks.event(LCTRL, True); ks.event(LWIN, True)
    ks.event(LWIN, False); ks.event(LCTRL, False)
    assert got == ["ctrl+win"]


@pytest.mark.skipif(not __import__("os").environ.get("HEYJET_DESKTOP_TESTS"), reason="needs an interactive desktop")
def test_releasing_win_never_opens_start_even_when_heyjet_is_busy():
    """Found in end-to-end testing: the 'don't open Start' key waited in the event queue behind a
    slow handler, Win was released first, and the Start/Search panel opened."""
    import ctypes
    import time

    from heyjet import win32
    from heyjet.hotkeys import Hotkeys
    u = win32.user32

    def fg():
        b = ctypes.create_unicode_buffer(200)
        u.GetWindowTextW(u.GetForegroundWindow(), b, 200)
        return b.value

    def raw(vk, up):
        i = win32.INPUT(type=1, u=win32._INPUTUNION(ki=win32.KEYBDINPUT(wVk=vk, dwFlags=2 if up else 0)))
        u.SendInput(1, ctypes.byref(i), ctypes.sizeof(i))

    hk = Hotkeys({"dictate": "ctrl+win"}, lambda m: time.sleep(1.5), lambda m: None)  # a busy heyjet
    hk.start()
    try:
        time.sleep(0.3)
        before = fg()
        raw(0xA2, False); raw(0x5B, False); time.sleep(0.2); raw(0x5B, True); raw(0xA2, True)
        time.sleep(2.5)
        after = fg()
        if after != before and after in ("Search", "Start"):
            raw(0x1B, False); raw(0x1B, True)  # close it again
        assert after == before, f"Start/Search opened ({after!r})"
    finally:
        hk.stop()
