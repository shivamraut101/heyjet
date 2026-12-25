"""Global hold-to-talk keys through a low-level keyboard hook (WH_KEYBOARD_LL).

Bound keys are swallowed so the focused app never sees them (F10 would open
menus, F7 toggles caret browsing). Our own synthetic keystrokes (paste, copy)
carry a tag and pass straight through.
"""
import ctypes
import queue
import threading
import time
import traceback
from ctypes import wintypes as w

from . import win32

MODS = {"ctrl": (0xA2, 0xA3, 0x11), "shift": (0xA0, 0xA1, 0x10),
        "alt": (0xA4, 0xA5, 0x12), "win": (0x5B, 0x5C)}
_MOD_OF = {vk: m for m, vks in MODS.items() for vk in vks}
ESC = 0x1B

NAMES: dict[str, int] = {f"f{i}": 0x6F + i for i in range(1, 25)}
NAMES.update({chr(c).lower(): c for c in range(0x41, 0x5B)})
NAMES.update({str(d): 0x30 + d for d in range(10)})
NAMES.update({"space": 0x20, "tab": 0x09, "enter": 0x0D, "backspace": 0x08, "esc": ESC,
              "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23, "pageup": 0x21,
              "pagedown": 0x22, "pause": 0x13, "scrolllock": 0x91, "capslock": 0x14,
              "printscreen": 0x2C, "apps": 0x5D, "`": 0xC0, ";": 0xBA, "'": 0xDE, ",": 0xBC,
              ".": 0xBE, "/": 0xBF, "\\": 0xDC, "[": 0xDB, "]": 0xDD, "-": 0xBD, "=": 0xBB})
_NAME_OF = {vk: n for n, vk in NAMES.items()}
MOD_ORDER = ("ctrl", "shift", "alt", "win")


MASK_VK = win32.MASK_VK  # tapped while a chord is held so Win/Alt release opens no menu


def parse(binding: str) -> tuple[frozenset, int | None]:
    """"ctrl+shift+space" -> ({ctrl, shift}, VK_SPACE); "ctrl+win" (modifiers only) -> ({ctrl, win}, None)."""
    parts = [p.strip().lower() for p in binding.split("+") if p.strip()]
    if not parts:
        raise ValueError("empty key binding")
    if all(p in MODS for p in parts):
        return frozenset(parts), None
    *mods, key = parts
    bad = [m for m in mods if m not in MODS]
    if bad or key not in NAMES:
        raise ValueError(f"unknown key in {binding!r}")
    return frozenset(mods), NAMES[key]


def key_name(mods: frozenset, vk: int | None) -> str:
    tail = [] if vk is None else [_NAME_OF.get(vk, f"vk{vk}")]
    return "+".join([m for m in MOD_ORDER if m in mods] + tail)


class KeyState:
    """Pure key logic: feed it (vk, is_down) events, get (swallow?, actions) back."""

    def __init__(self, bindings: dict[str, str]):
        self.enabled = True  # False while paused: every key passes through untouched
        self.repeats_seen = False  # set once a held key auto-repeats through the hook
        self.set_bindings(bindings)
        self._held_mods: set[int] = set()
        self._active: dict[int, str] = {}   # vk -> mode currently held down
        self._seen: dict[int, tuple[float, float]] = {}  # vk -> (pressed at, last down/repeat)
        self._capture = None
        self._captured_vk: int | None = None
        self._chord: str | None = None      # mode held by a modifier-only binding (e.g. ctrl+win)
        self._others: set[int] = set()      # non-modifier keys currently down
        self._cap_peak: frozenset = frozenset()  # modifiers seen while capturing a new binding

    def set_bindings(self, bindings: dict[str, str]) -> None:
        table = {}
        for mode, b in bindings.items():
            try:
                table[parse(b)] = mode
            except ValueError:
                continue  # a bad binding disables just that mode
        self._table = table

    def capture_next(self, callback) -> None:
        self._capture = callback

    def _mods(self) -> frozenset:
        return frozenset(_MOD_OF[vk] for vk in self._held_mods)

    def release_stale(self, now: float, first_repeat: float, gap: float) -> list:
        """Release holds whose key-up was missed (it went to an elevated window or the lock
        screen, which a low-level hook never sees). A physically held key auto-repeats, and
        swallowed keys never update GetAsyncKeyState, so a stop in the repeats is the signal:
        none within `first_repeat` + `gap` of the press, or none within `gap` once repeating."""
        out = []
        for vk, (pressed, last) in list(self._seen.items()):
            if last == pressed and not self.repeats_seen:
                continue  # never cut a hold short until auto-repeat is known to reach us
            limit = first_repeat + gap if last == pressed else gap
            if now - last > limit:
                self._seen.pop(vk, None)
                mode = self._active.pop(vk, None)
                if mode:
                    out.append(("up", mode))
        return out

    def _modifier(self, vk: int, down: bool) -> tuple[bool, list]:
        """Modifiers are never swallowed (your other shortcuts keep working); they can still
        start, switch or end a modifier-only hold such as ctrl+win."""
        (self._held_mods.add if down else self._held_mods.discard)(vk)
        if self._capture:
            if down:
                self._cap_peak = self._cap_peak | {_MOD_OF[vk]}
            elif self._cap_peak:  # released with no other key: the binding is the modifiers alone
                cb, self._capture, peak = self._capture, None, self._cap_peak
                self._cap_peak = frozenset()
                cb(key_name(peak, None))
            return False, []
        if not self.enabled:
            return False, []
        if not down:
            if self._chord:
                mode, self._chord = self._chord, None
                return False, [("up", mode)]
            return False, []
        mode = self._table.get((self._mods(), None))
        if self._chord:
            if mode and mode != self._chord:  # e.g. ctrl+win, then shift: same recording, now with screen
                self._chord = mode
                return False, [("switch", mode)]
            return False, []
        if mode and not self._others and not self._active:
            self._chord = mode
            return False, [("down", mode), ("mask", None)]
        return False, []

    def event(self, vk: int, down: bool, now: float | None = None) -> tuple[bool, list]:
        if now is None:
            now = time.monotonic()
        if vk in _MOD_OF:
            return self._modifier(vk, down)
        (self._others.add if down else self._others.discard)(vk)
        pre = []
        if down and self._chord:  # ctrl+win+right etc.: you meant a Windows shortcut, so step aside
            pre, self._chord = [("cancel", self._chord)], None
        swallow, acts = self._key(vk, down, now)
        return swallow, pre + acts

    def _key(self, vk: int, down: bool, now: float) -> tuple[bool, list]:
        if not self.enabled and not self._active:
            return False, []
        if down and self._capture:
            cb, self._capture = self._capture, None
            self._cap_peak = frozenset()
            self._captured_vk = vk
            cb(key_name(self._mods(), vk))
            return True, []
        if not down and vk == self._captured_vk:
            self._captured_vk = None
            return True, []
        if vk in self._active:
            if down:
                self._seen[vk] = (self._seen.get(vk, (now, now))[0], now)
                self.repeats_seen = True
                return True, []                      # auto-repeat while held
            self._seen.pop(vk, None)
            return True, [("up", self._active.pop(vk))]
        if down:
            mode = self._table.get((self._mods(), vk))
            if mode:
                self._active[vk] = mode
                self._seen[vk] = (now, now)
                return True, [("down", mode)]
            if vk == ESC:
                return False, [("escape", None)]
        return False, []


# --- the actual hook --------------------------------------------------------------
WH_KEYBOARD_LL = 13
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x100, 0x101, 0x104, 0x105
WM_QUIT = 0x12


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", w.DWORD), ("scanCode", w.DWORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("dwExtraInfo", win32.ULONG_PTR)]


HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, w.WPARAM, w.LPARAM)
u = win32.user32
u.SetWindowsHookExW.argtypes = (ctypes.c_int, HOOKPROC, w.HINSTANCE, w.DWORD)
u.SetWindowsHookExW.restype = w.HHOOK
u.CallNextHookEx.argtypes = (w.HHOOK, ctypes.c_int, w.WPARAM, w.LPARAM)
u.CallNextHookEx.restype = ctypes.c_ssize_t
u.UnhookWindowsHookEx.argtypes = (w.HHOOK,)
u.GetMessageW.argtypes = (ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT)
u.PostThreadMessageW.argtypes = (w.DWORD, w.UINT, w.WPARAM, w.LPARAM)
u.SystemParametersInfoW.argtypes = (w.UINT, w.UINT, ctypes.c_void_p, w.UINT)


class Hotkeys:
    def __init__(self, bindings: dict[str, str], on_down, on_up, on_escape=lambda: None,
                 on_switch=lambda mode: None, on_cancel=lambda mode: None):
        self.state = KeyState(bindings)
        self.on_down, self.on_up, self.on_escape = on_down, on_up, on_escape
        self.on_switch, self.on_cancel = on_switch, on_cancel
        self._events: queue.Queue = queue.Queue()
        self._tid = 0
        self._ready = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._watchdog, daemon=True, name="heyjet-keys-watchdog").start()
        threading.Thread(target=self._dispatch, daemon=True, name="heyjet-keys-dispatch").start()
        threading.Thread(target=self._hook_loop, daemon=True, name="heyjet-keys").start()
        self._ready.wait(3)

    def _watchdog(self) -> None:
        # Windows' "repeat delay" setting: 0..3 -> 250..1000 ms before a held key repeats
        delay = w.UINT()
        u.SystemParametersInfoW(0x0016, 0, ctypes.byref(delay), 0)  # SPI_GETKEYBOARDDELAY
        first_repeat = 0.25 * (delay.value + 1)
        while True:
            time.sleep(0.1)
            if self.state._active:
                for a in self.state.release_stale(time.monotonic(), first_repeat, gap=0.35):
                    self._events.put(a)

    def set_enabled(self, on: bool) -> None:
        self.state.enabled = on

    def _dispatch(self) -> None:
        # handlers run here, never inside the hook: Windows unhooks slow hooks silently
        while True:
            kind, mode = self._events.get()
            try:
                if kind == "down":
                    self.on_down(mode)
                elif kind == "up":
                    self.on_up(mode)
                elif kind == "escape":
                    self.on_escape()
                elif kind == "switch":
                    self.on_switch(mode)
                elif kind == "cancel":
                    self.on_cancel(mode)
                elif kind == "call":
                    mode()
            except Exception:  # keep the keys working, but never fail silently: this goes to heyjet.log
                traceback.print_exc()

    def _hook_loop(self) -> None:
        self._tid = win32.kernel32.GetCurrentThreadId()

        def proc(code, wparam, lparam):
            if code == 0:
                k = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                if k.dwExtraInfo != win32.INJECTED_TAG and wparam in (WM_KEYDOWN, WM_KEYUP,
                                                                     WM_SYSKEYDOWN, WM_SYSKEYUP):
                    swallow, actions = self.state.event(k.vkCode, wparam in (WM_KEYDOWN, WM_SYSKEYDOWN))
                    for a in actions:
                        if a[0] == "mask":  # right now, never behind a slow handler: Win's release must not open Start
                            win32.send_keys((MASK_VK, False), (MASK_VK, True))
                        else:
                            self._events.put(a)
                    if swallow:
                        return 1
            return u.CallNextHookEx(None, code, wparam, lparam)

        self._proc = HOOKPROC(proc)  # keep a reference or ctypes frees it
        self._hook = u.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, None, 0)
        self._ready.set()
        msg = w.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        u.UnhookWindowsHookEx(self._hook)

    def set_bindings(self, bindings: dict[str, str]) -> None:
        self.state.set_bindings(bindings)

    def capture_next(self, callback) -> None:
        """Next key pressed (with modifiers) is reported as a binding string instead of acting."""
        self.state.capture_next(lambda name: self._events.put(("call", lambda: callback(name))))

    def stop(self) -> None:
        if self._tid:
            u.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
