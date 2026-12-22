"""One Tk interpreter shared by every desktop test.

Creating many tk.Tk() interpreters in one process intermittently fails on Windows while
reading Tcl's own init files; Toplevel windows of a single hidden root don't.
"""
import tkinter as tk

_root = None


def new_window() -> tk.Toplevel:
    global _root
    if _root is None:
        _root = tk.Tk()
        _root.withdraw()
    return tk.Toplevel(_root)


def take_focus(win: tk.Toplevel, widget=None, tries: int = 10) -> None:
    """Bring `win` to the front, or skip the test. Keys must never reach the user's own apps:
    Windows sometimes refuses a focus change (foreground lock) and the keys go elsewhere."""
    import time

    import pytest

    from heyjet import win32
    title = f"heyjet-test-{id(win)}"
    win.title(title)
    for _ in range(tries):
        win.deiconify()
        win.lift()
        win.focus_force()
        (widget or win).focus_force()
        win.update()
        time.sleep(0.05)
        if win32.window_title(win32.foreground_hwnd()) == title:
            return
    win.destroy()
    pytest.skip("Windows refused to focus the test window; not sending keys elsewhere")
