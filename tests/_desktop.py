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
