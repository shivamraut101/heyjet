"""Putting text into the focused app, and reading what is selected there.

The user's clipboard (every format: text, images, rich text, files) is saved first and put
back afterwards, unless something else changed the clipboard in the meantime.
"""
import threading
import time

from . import win32

RESTORE_AFTER = 0.4  # s: apps read the clipboard asynchronously after Ctrl+V


def _snapshot():
    try:
        return win32.clipboard_snapshot()
    except OSError:
        return None


def paste(text: str) -> str:
    """Paste `text` at the cursor. Returns "pasted", or "clipboard" when the target app
    is elevated (Windows blocks our keystrokes there) and the user must press Ctrl+V."""
    hwnd = win32.foreground_hwnd()
    if hwnd and win32.is_more_elevated(win32.window_pid(hwnd)):
        win32.set_text(text)
        return "clipboard"
    saved = _snapshot()
    win32.set_text(text)
    ours = win32.clipboard_sequence()
    time.sleep(0.03)
    win32.chord(win32.VK_CONTROL, win32.VK_V)

    def restore():
        time.sleep(RESTORE_AFTER)
        if saved is not None and win32.clipboard_sequence() == ours:
            win32.clipboard_restore(saved, private=True)  # already in history once
    threading.Thread(target=restore, daemon=True).start()
    return "pasted"


def read_selection(timeout: float = 0.6) -> str:
    """Copy the current selection and return it; the clipboard is put back after.
    Uses Ctrl+Insert, not Ctrl+C: in a terminal with nothing selected Ctrl+C interrupts the
    running program, Ctrl+Insert never does."""
    saved = _snapshot()
    win32.set_text("")
    before = win32.clipboard_sequence()
    got = ""
    # A held Shift auto-repeats ~30x a second; a repeat landing inside the injected Ctrl+Insert makes it
    # Ctrl+Shift+Insert, which copies nothing. So try again if the clipboard didn't change.
    for _ in range(3):
        win32.chord(win32.VK_CONTROL, win32.VK_INSERT)
        end = time.time() + timeout / 3
        while time.time() < end and win32.clipboard_sequence() == before:
            time.sleep(0.03)
        if win32.clipboard_sequence() != before:
            time.sleep(0.03)  # let the app finish writing every format
            got = win32.get_text() or ""
            break
    if saved is not None:
        win32.clipboard_restore(saved, private=True)
    return got.strip()
