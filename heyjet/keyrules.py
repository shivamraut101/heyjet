"""Which keys make good heyjet keys, which never can, and which come with a catch.

check() returns ("ok", ""), ("warn", why), ("block", why) or ("swap", why): the Settings page
refuses blocked keys, keeps warned ones but says what you give up, and swaps duplicates.
"""
from .hotkeys import MODS, parse

NAMES = {"dictate": "Dictate", "dictate_screen": "Dictate with screen", "ask": "Ask", "read": "Read aloud"}

PRESETS = {
    "ctrl_win": {"dictate": "ctrl+win", "dictate_screen": "ctrl+win+shift", "ask": "alt+win", "read": "alt+win+shift"},
    "function": {"dictate": "f9", "dictate_screen": "f10", "ask": "f8", "read": "f7"},
    "capslock": {"dictate": "capslock", "dictate_screen": "shift+capslock", "ask": "ctrl+capslock", "read": "alt+capslock"},
}

TYPING = set("abcdefghijklmnopqrstuvwxyz0123456789") | {"space", "enter", "tab", "backspace", "delete", "`", ";",
                                                     "'", ",", ".", "/", "\\", "[", "]", "-", "="}
RESERVED = {  # Windows or nearly every app already owns these
    "ctrl+alt+delete": "Windows reserves it", "win+l": "Windows uses it to lock your PC",
    "win+h": "it's Windows' own voice typing", "win+d": "Windows uses it to show the desktop",
    "win+e": "Windows uses it to open File Explorer", "win+r": "Windows uses it for Run",
    "win+tab": "Windows uses it for Task View", "win+v": "it's clipboard history", "win+.": "it's the emoji panel",
    "alt+tab": "it switches windows", "alt+f4": "it closes windows", "ctrl+esc": "it opens Start",
    "ctrl+shift+esc": "it opens Task Manager", "win+i": "it opens Windows Settings", "win+s": "it opens Search",
}
EDITING = {"c": "copy", "v": "paste", "x": "cut", "z": "undo", "y": "redo", "a": "select all", "s": "save",
           "f": "find", "p": "print", "w": "close tab", "t": "new tab", "n": "new window"}
WARN = {
    "f1": "F1 opens Help in most apps; it won't, while heyjet runs.",
    "f5": "F5 refreshes web pages; it won't, while heyjet runs.",
    "f11": "F11 makes browsers full screen; it won't, while heyjet runs.",
    "f12": "F12 opens developer tools and Save As; it won't, while heyjet runs.",
    "capslock": "Caps Lock will stop switching capitals. Great if you never use it.",
}


def check(binding: str, mode: str, current: dict | None = None) -> tuple[str, str]:
    try:
        mods, vk = parse(binding)
    except ValueError:
        return "block", "heyjet doesn't know that key."
    b = binding.lower()
    parts = b.split("+")
    key = parts[-1]
    if vk is None and len(mods) == 1:
        return "block", "On its own it's part of too many shortcuts. Combine keys, like Ctrl + Win."
    if not mods and key == "esc":
        return "block", "Esc stops heyjet speaking and cancels actions."
    if not mods and key in TYPING or mods == {"shift"} and key in TYPING:
        return "block", "You type with this key, so heyjet would eat it."
    if b in RESERVED:
        return "block", RESERVED[b][0].upper() + RESERVED[b][1:] + "."
    if mods == {"ctrl"} and key in EDITING:
        return "block", f"It's {EDITING[key]} in every app."
    if mods == {"win"} and vk is not None:
        return "block", "Windows uses Win + a key for its own shortcuts."
    for other, k in (current or {}).items():
        if other != mode and k and k.lower() == b:
            return "swap", f"{NAMES.get(other, other)} uses this key. They'll swap."
    if len(mods) + (vk is not None) >= 4:
        return "warn", "Four keys at once gets tiring for long dictation."
    if not mods and key in WARN:
        return "warn", WARN[key]
    return "ok", ""


def friendly(binding: str) -> str:
    return " + ".join(p.upper() if len(p) <= 3 and p not in MODS else p.title() for p in binding.split("+"))
