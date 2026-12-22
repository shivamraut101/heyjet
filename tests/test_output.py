"""Desktop round-trip tests: they focus a real window and send real keystrokes.

Run with HEYJET_DESKTOP_TESTS=1 (skipped otherwise, so CI and normal runs stay quiet).
"""
import os
import time
import tkinter as tk

import struct

import pytest

from _desktop import new_window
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
    root.focus_force()
    e.focus_force()
    root.update()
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
