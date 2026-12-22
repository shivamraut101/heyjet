"""Windows: the floating pill and the main window (pywebview), plus the tray icon."""
import ctypes
import json
import os
import threading
import time
from ctypes import wintypes as w
from pathlib import Path

import webview

from . import screen, store, win32

UI_DIR = Path(__file__).parent / "ui"
PILL_TITLE = "heyjet-pill"
SHOW_STATES = {"listening", "thinking", "done", "notice", "error", "answer", "reading", "confirm"}
BROWSERS = {"google chrome", "microsoft edge", "mozilla firefox", "brave", "opera", "arc"}

u = win32.user32
u.FindWindowW.argtypes = (w.LPCWSTR, w.LPCWSTR)
u.FindWindowW.restype = w.HWND
u.MonitorFromWindow.argtypes = (w.HWND, w.DWORD)
u.MonitorFromWindow.restype = w.HMONITOR
u.GetDpiForWindow.argtypes = (w.HWND,)
u.LoadImageW.argtypes = (w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT)
u.LoadImageW.restype = w.HANDLE
u.SendMessageW.argtypes = (w.HWND, w.UINT, w.WPARAM, w.LPARAM)
u.SetForegroundWindow.argtypes = (w.HWND,)
u.GetShellWindow.restype = w.HWND


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("rcMonitor", w.RECT), ("rcWork", w.RECT), ("dwFlags", w.DWORD)]


u.GetMonitorInfoW.argtypes = (w.HMONITOR, ctypes.POINTER(MONITORINFO))
GWL_EXSTYLE, WS_EX_TOOLWINDOW, WS_EX_APPWINDOW = -20, 0x80, 0x40000
u.GetWindowLongW.argtypes = (w.HWND, ctypes.c_int)
u.SetWindowLongW.argtypes = (w.HWND, ctypes.c_int, ctypes.c_long)
SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x10, 0x40
HWND_TOPMOST = w.HWND(-1)
OFFSCREEN = -20000


def friendly_app(title: str) -> str:
    """'Inbox - Gmail - Google Chrome' -> 'Gmail'; 'main.py - heyjet - Visual Studio Code' -> 'Visual Studio Code'."""
    parts = [p.strip() for p in title.replace(" — ", " - ").split(" - ") if p.strip()]
    if not parts:
        return ""
    if len(parts) >= 2 and parts[-1].lower() in BROWSERS:
        return parts[-2]
    return parts[-1]


def work_area_of_foreground() -> tuple[int, int, int, int]:
    mon = u.MonitorFromWindow(win32.foreground_hwnd(), 2)  # MONITOR_DEFAULTTONEAREST
    mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    u.GetMonitorInfoW(mon, ctypes.byref(mi))
    r = mi.rcWork
    return r.left, r.top, r.right, r.bottom


class LevelPump:
    """Mic levels arrive inside the audio callback, which must never wait on the GUI thread
    (a stalled callback drops audio, i.e. words). set() only stores the latest value; a
    separate thread forwards it at most `fps` times a second."""

    def __init__(self, send, fps: int = 30):
        self._send, self._period = send, 1 / fps
        self._value: float | None = None
        self._wake = threading.Event()
        self._running = True
        threading.Thread(target=self._run, daemon=True, name="heyjet-levels").start()

    def set(self, value: float) -> None:
        self._value = value
        self._wake.set()

    def _run(self) -> None:
        while self._running:
            self._wake.wait()
            self._wake.clear()
            v, self._value = self._value, None
            if v is not None:
                try:
                    self._send(v)
                except Exception:
                    pass
            time.sleep(self._period)

    def stop(self) -> None:
        self._running = False
        self._wake.set()


class Api:
    """Methods callable from the pages as window.pywebview.api.<name>()."""

    def __init__(self, ui: "Ui"):
        self._ui = ui

    # pill
    def hide_pill(self):
        self._ui.hide_pill()

    def confirm(self, yes):
        if self._ui.on_confirm:
            self._ui.on_confirm(bool(yes))

    def pill_resize(self, width, height):
        self._ui.resize_pill(width, height)

    # main window
    def get_settings(self):
        return store.load_settings()

    def save_settings(self, s):
        store.save_settings(s)
        if self._ui.on_settings:
            self._ui.on_settings(s)
        return True

    def get_history(self):
        return store.read_history(300)

    def clear_history(self):
        store.clear_history()
        return True

    def learn_edit(self, ts, edited):
        """The user corrected a dictation in History: keep the edit and learn its word swaps."""
        from . import vocab
        entry = next((e for e in store.read_history(1000) if e.get("ts") == ts), None)
        if not entry:
            return []
        pairs = vocab.learn_from_edit(entry.get("text", ""), edited)
        store.update_history(ts, text=edited, edited=True)
        if pairs:
            s = store.load_settings()
            vocab.learn(s, pairs)
            store.save_settings(s)
            if self._ui.on_settings:
                self._ui.on_settings(s)
        return [{"heard": h, "meant": m} for h, m in pairs]

    def get_privacy(self):
        return store.read_privacy(300)

    def get_status(self):
        return self._ui.status

    def get_meeting(self):
        return self._ui.meeting_status

    def list_microphones(self):
        from .audio import list_microphones
        try:
            return list_microphones()
        except Exception:
            return []

    def check_key(self, binding, mode):
        from .keyrules import check
        level, why = check(binding, mode, store.load_settings().get("keys", {}))
        return {"level": level, "why": why}

    def get_presets(self):
        from .keyrules import PRESETS
        return PRESETS

    def capture_key(self, mode):
        if self._ui.on_capture_key:
            self._ui.on_capture_key(mode)

    def test_voice(self, text):
        if self._ui.on_test_voice:
            self._ui.on_test_voice(text)

    def mic_test(self, on):
        if self._ui.on_mic_test:
            self._ui.on_mic_test(bool(on))

    def meeting(self, on):
        if self._ui.on_meeting:
            self._ui.on_meeting(bool(on))

    def set_paused(self, paused):
        if self._ui.on_pause:
            self._ui.on_pause(bool(paused))

    def open_data_folder(self):
        os.startfile(store.DATA_DIR)

    def copy(self, text):
        win32.set_text(text, private=False)  # the user asked to copy: let it reach Win+V history
        return True


class Ui:
    def __init__(self):
        self.api = Api(self)
        self.on_settings = self.on_capture_key = self.on_test_voice = None
        self.on_mic_test = self.on_pause = self.on_confirm = self.on_meeting = None
        self.on_activity = None  # (who is speaking: "you" / "heyjet" / None, seeing the screen?) for the tray
        self.meeting_status = {"on": False}
        self.status = {"stage": "starting", "detail": "Loading speech models…"}
        self._pill_hwnd = 0
        self._pill_visible = False
        self._pill_css = (240, 44)
        self._levels = LevelPump(self._send_level)
        self._pill_ready = threading.Event()
        self.pill = webview.create_window(
            PILL_TITLE, url=str(UI_DIR / "pill.html"), js_api=self.api,
            width=240, height=44, frameless=True, easy_drag=False, shadow=True, focus=False,
            on_top=True, background_color="#0E0F13", resizable=False, min_size=(40, 20),
            x=OFFSCREEN, y=OFFSCREEN)  # WebView2 only paints while WinForms thinks it's shown: park it off-screen
        self.main = webview.create_window(
            "heyjet", url=str(UI_DIR / "main.html"), js_api=self.api, width=1000, height=680,
            min_size=(760, 520), hidden=True, background_color="#F5F6F8")
        self._prev_foreground = win32.foreground_hwnd()
        self.pill.events.shown += self._give_focus_back
        self.pill.events.loaded += lambda: (self._give_focus_back(), self._pill_ready.set())
        self.main.events.closing += self._on_main_closing
        self.pill.events.closing += lambda: self.quitting  # Alt+F4 would destroy it for good
        self.quitting = False

    # --- pill ---------------------------------------------------------------------
    def _give_focus_back(self) -> None:
        """pywebview activates every window it creates; the pill must never hold focus."""
        hwnd = self._hwnd()
        if hwnd and win32.foreground_hwnd() == hwnd:
            prev = self._prev_foreground
            if not prev or prev == hwnd or not u.IsWindowVisible(prev):
                prev = u.GetShellWindow()  # the desktop: harmless, and not us
            u.SetForegroundWindow(prev)

    def _hwnd(self) -> int:
        if not self._pill_hwnd:
            self._pill_hwnd = u.FindWindowW(None, PILL_TITLE) or 0
            if self._pill_hwnd:
                ex = u.GetWindowLongW(self._pill_hwnd, GWL_EXSTYLE)
                # no taskbar button: WinForms also sets APPWINDOW, which would force one anyway
                u.SetWindowLongW(self._pill_hwnd, GWL_EXSTYLE, (ex | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW)
                # the taskbar only notices the new style when the window is shown again
                u.ShowWindow(self._pill_hwnd, 0)  # SW_HIDE
                u.ShowWindow(self._pill_hwnd, 4)  # SW_SHOWNOACTIVATE
                pref = w.DWORD(2)  # DWMWCP_ROUND: Windows 11 anti-aliased corners
                win32.dwmapi.DwmSetWindowAttribute(self._pill_hwnd, 33, ctypes.byref(pref), 4)
                if not os.environ.get("HEYJET_SHOW_IN_CAPTURE"):  # for README screenshots only
                    screen.exclude_from_capture(self._pill_hwnd)  # never in our own screenshots
        return self._pill_hwnd

    def _place_pill(self, show: bool) -> None:
        hwnd = self._hwnd()
        if not hwnd:
            return
        scale = (u.GetDpiForWindow(hwnd) or 96) / 96
        cw, ch = self._pill_css
        pw, ph = int(cw * scale), int(ch * scale)
        l, t, r, b = work_area_of_foreground()
        x, y = l + (r - l - pw) // 2, b - ph - int(28 * scale)
        u.SetWindowPos(hwnd, HWND_TOPMOST, x, y, pw, ph, SWP_NOACTIVATE)

    def show_pill(self) -> None:
        if not self._pill_visible:
            self._place_pill(True)
            self._pill_visible = True

    def hide_pill(self) -> None:
        hwnd = self._hwnd()
        if hwnd:
            u.SetWindowPos(hwnd, HWND_TOPMOST, OFFSCREEN, OFFSCREEN, 0, 0, SWP_NOACTIVATE | 0x1)  # SWP_NOSIZE
        self._pill_visible = False

    def resize_pill(self, width: int, height: int) -> None:
        self._pill_css = (max(40, int(width)), max(20, int(height)))
        if self._pill_visible:
            self._place_pill(False)

    def _send_level(self, value: float) -> None:
        if self._pill_visible and self._pill_ready.is_set():
            self.pill.evaluate_js(f"heyjet.state('level', {{value: {float(value):.3f}}})")

    # --- UiSink -----------------------------------------------------------------------
    def state(self, name: str, **data) -> None:
        if name == "learned":  # shown like a notice; the Settings page reloads its word list
            self.push_main("settingsChanged", {})
            name = "notice"
        if name == "level":
            self._levels.set(data.get("value", 0.0))  # never blocks the audio callback
            return
        if self.on_activity:
            if name == "listening":
                self.on_activity("you", bool(data.get("screen")))
            elif name == "reading" or (name == "speaking" and data.get("on")):
                self.on_activity("heyjet", False)
            elif name in ("thinking", "done", "idle", "error") or (name == "speaking" and not data.get("on")):
                self.on_activity(None, False)
        if name == "listening" and data.get("app"):
            data["app"] = friendly_app(data["app"])
        if not self._pill_ready.wait(5):
            return
        if name in SHOW_STATES:
            self.show_pill()
        try:
            self.pill.evaluate_js(f"heyjet.state({json.dumps(name)}, {json.dumps(data, ensure_ascii=False)})")
        except Exception:
            pass
        if name in ("done", "answer") and self.main_visible():
            self.push_main("historyChanged", {})

    # --- main window --------------------------------------------------------------------
    def main_visible(self) -> bool:
        return getattr(self, "_main_shown", False)

    def open_main(self) -> None:
        fg = win32.foreground_hwnd()
        if fg and fg not in (self._hwnd(), u.FindWindowW(None, "heyjet")):
            self._prev_foreground = fg  # where focus returns when the window is closed
        self._main_shown = True
        self.main.show()
        self.main.restore()
        self._style_main()

    def _style_main(self) -> None:
        """Light caption tinted like the rail, and our icon instead of Python's."""
        hwnd = u.FindWindowW(None, "heyjet")
        if not hwnd:
            return
        for attr, value in ((20, 0), (35, 0x00F8F6F5), (36, 0x00130F0E)):  # dark mode off, caption, ink text
            v = w.DWORD(value)
            win32.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), 4)
        icon = u.LoadImageW(None, str(UI_DIR / "heyjet.ico"), 1, 0, 0, 0x10 | 0x40)  # IMAGE_ICON, LOADFROMFILE|DEFAULTSIZE
        if icon:
            for which in (0, 1):  # ICON_SMALL, ICON_BIG
                u.SendMessageW(hwnd, 0x80, which, icon)

    def _on_main_closing(self):
        if self.quitting:
            return True
        self._main_shown = False

        def hide():
            self.main.hide()
            time.sleep(0.15)
            self._give_focus_back()  # Windows would otherwise activate the off-screen pill
        threading.Thread(target=hide, daemon=True).start()
        return False  # keep running in the tray

    def push_main(self, event: str, data) -> None:
        try:
            self.main.evaluate_js(f"window.heyjetEvent && heyjetEvent({json.dumps(event)}, "
                                  f"{json.dumps(data, ensure_ascii=False)})")
        except Exception:
            pass

    def set_status(self, stage: str, detail: str = "") -> None:
        self.status = {"stage": stage, "detail": detail}
        self.push_main("status", self.status)

    def quit(self) -> None:
        self.quitting = True
        for win in (self.pill, self.main):
            try:
                win.destroy()
            except Exception:
                pass


def tray_icon_image(paused: bool = False, recording: bool = False):
    """heyjet's mark for the tray: grey jet when paused, red dot while recording a meeting."""
    from .brand import mark
    return mark(64, paused=paused, recording=recording)
