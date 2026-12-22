"""Desktop round-trip tests: they focus a real window and send real keystrokes.

Run with HEYJET_DESKTOP_TESTS=1 (skipped otherwise, so CI and normal runs stay quiet).
"""
import os
import time
import tkinter as tk

import pyperclip
import pytest

from heyjet.output import paste, read_selection

pytestmark = pytest.mark.skipif(not os.environ.get("HEYJET_DESKTOP_TESTS"),
                                reason="needs an interactive desktop")


def _window():
    root = tk.Tk()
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
    pyperclip.copy("original clipboard")
    root, e = _window()
    try:
        assert paste("héllo नमस्ते 6 pm") == "pasted"
        _pump(root, 0.8)
        assert e.get() == "héllo नमस्ते 6 pm"
        assert pyperclip.paste() == "original clipboard"
    finally:
        root.destroy()


def test_read_selection_returns_selected_text_and_restores_clipboard():
    pyperclip.copy("keep me")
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
        assert pyperclip.paste() == "keep me"
    finally:
        root.destroy()
