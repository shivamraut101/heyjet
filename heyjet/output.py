"""Putting text into the focused app, and reading what is selected there."""
import threading
import time

import pyperclip

from . import win32

RESTORE_AFTER = 0.4  # s: apps read the clipboard asynchronously after Ctrl+V


def _get_clipboard() -> str | None:
    try:
        return pyperclip.paste()
    except pyperclip.PyperclipException:
        return None  # non-text content or clipboard busy


def paste(text: str) -> str:
    """Paste `text` at the cursor. Returns "pasted", or "clipboard" when the target app
    is elevated (Windows blocks our keystrokes there) and the user must press Ctrl+V."""
    hwnd = win32.foreground_hwnd()
    if hwnd and win32.is_more_elevated(win32.window_pid(hwnd)):
        pyperclip.copy(text)
        return "clipboard"
    previous = _get_clipboard()
    pyperclip.copy(text)
    time.sleep(0.03)
    win32.chord(win32.VK_CONTROL, win32.VK_V)

    def restore():
        time.sleep(RESTORE_AFTER)
        # only restore if nobody else changed the clipboard in the meantime
        if previous is not None and _get_clipboard() == text:
            pyperclip.copy(previous)
    threading.Thread(target=restore, daemon=True).start()
    return "pasted"


def read_selection(timeout: float = 0.6) -> str:
    """Copy the current selection (Ctrl+C) and return it; the clipboard is put back after."""
    previous = _get_clipboard()
    sentinel = f"⁣heyjet{time.time_ns()}"
    pyperclip.copy(sentinel)
    win32.chord(win32.VK_CONTROL, win32.VK_C)
    got = ""
    end = time.time() + timeout
    while time.time() < end:
        time.sleep(0.03)
        now = _get_clipboard()
        if now and now != sentinel:
            got = now
            break
    pyperclip.copy(previous if previous is not None else "")
    return got.strip()
