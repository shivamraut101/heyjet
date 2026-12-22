"""Desktop round-trip tests: they focus a real window and send real keystrokes.

Run with HEYJET_DESKTOP_TESTS=1 (skipped otherwise, so CI and normal runs stay quiet).
"""
import ctypes
import os
import time
import tkinter as tk

import struct

import pytest

from _desktop import new_window, take_focus
from heyjet import win32
from heyjet.output import paste, read_selection

# a valid 2x2 32-bit DIB: BITMAPINFOHEADER + 16 bytes of pixels
DIB = struct.pack("<IiiHHIIiiII", 40, 2, 2, 1, 32, 0, 16, 0, 0, 0, 0) + bytes([0x10, 0x20, 0x30, 0]) * 4

pytestmark = pytest.mark.skipif(not os.environ.get("HEYJET_DESKTOP_TESTS"),
                                reason="needs an interactive desktop")


def _window():
    root = new_window()
    root.attributes("-topmost", True)
    e = tk.Entry(root, width=60)
    e.pack()
    root.update()
    take_focus(root, e)
    return root, e


def _pump(root, seconds):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.02)


def test_paste_types_text_and_restores_clipboard():
    win32.set_text("original clipboard", private=False)
    root, e = _window()
    try:
        assert paste("héllo नमस्ते 6 pm") == "pasted"
        _pump(root, 0.8)
        assert e.get() == "héllo नमस्ते 6 pm"
        assert win32.get_text() == "original clipboard"
    finally:
        root.destroy()


def test_read_selection_returns_selected_text_and_restores_clipboard():
    win32.set_text("keep me", private=False)
    root, e = _window()
    try:
        e.insert(0, "read this aloud")
        e.select_range(0, "end")
        root.update()
        got = []
        import threading
        threading.Thread(target=lambda: got.append(read_selection())).start()
        _pump(root, 1.0)
        assert got == ["read this aloud"]
        assert win32.get_text() == "keep me"
    finally:
        root.destroy()


def test_paste_restores_an_image_on_the_clipboard():
    from heyjet import win32
    dib = bytes(40) + b"\x10\x20\x30\x00" * 4  # header-sized blob is enough to round-trip
    win32.clipboard_restore([(8, dib)])  # CF_DIB
    root, e = _window()
    try:
        assert paste("after the image") == "pasted"
        _pump(root, 0.8)
        assert e.get() == "after the image"
        assert dict(win32.clipboard_snapshot()).get(8, b"")[:len(dib)] == dib
    finally:
        root.destroy()


def test_read_selection_restores_an_image_on_the_clipboard():
    from heyjet import win32
    dib = bytes(40) + b"\x01\x02\x03\x00" * 4
    win32.clipboard_restore([(8, dib)])
    root, e = _window()
    try:
        e.insert(0, "read me")
        e.select_range(0, "end")
        root.update()
        got = []
        import threading
        threading.Thread(target=lambda: got.append(read_selection())).start()
        _pump(root, 1.0)
        assert got == ["read me"]
        assert dict(win32.clipboard_snapshot()).get(8, b"")[:len(dib)] == dib
    finally:
        root.destroy()


def test_our_temporary_text_is_kept_out_of_clipboard_history():
    win32.set_text("secret dictation", private=True)
    fmt = win32.user32.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing")
    assert fmt in dict(win32.clipboard_snapshot())


def test_reading_the_selection_while_ctrl_win_shift_are_held_never_opens_start():
    """Found in end-to-end testing: copying the selection lifted Win in Windows' view while you
    still held it, so your release looked like a lone Win press and opened Start/Search."""
    import threading
    from heyjet.hotkeys import Hotkeys

    def raw(vk, up):
        i = win32.INPUT(type=1, u=win32._INPUTUNION(ki=win32.KEYBDINPUT(wVk=vk, dwFlags=2 if up else 0)))
        win32.user32.SendInput(1, ctypes.byref(i), ctypes.sizeof(i))

    root, e = _window()
    e.insert(0, "hello selection"); e.select_range(0, "end"); root.update()
    title = win32.window_title(win32.foreground_hwnd())
    hk = Hotkeys({"dictate": "ctrl+win", "dictate_screen": "ctrl+win+shift"}, lambda m: None, lambda m: None)
    hk.start()
    try:
        got = []
        raw(0xA2, False); raw(0x5B, False); _pump(root, 0.2); raw(0xA0, False)
        threading.Thread(target=lambda: got.append(read_selection())).start()
        for _ in range(30):
            raw(0x5B, False); _pump(root, 0.033)  # Win auto-repeats while held
        raw(0xA0, True); raw(0x5B, True); raw(0xA2, True)
        _pump(root, 1.0)
        after = win32.window_title(win32.foreground_hwnd())
        if after != title:
            raw(0x1B, False); raw(0x1B, True)
        assert got == ["hello selection"]
        assert after == title, f"Start/Search opened ({after!r})"
    finally:
        hk.stop()
        root.destroy()
