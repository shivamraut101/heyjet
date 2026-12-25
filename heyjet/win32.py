"""The handful of Win32 calls heyjet needs, via ctypes (no pywin32 dependency)."""
import ctypes
import os
from ctypes import wintypes as w

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")

ULONG_PTR = ctypes.c_size_t

# --- keyboard input -------------------------------------------------------
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
VK_CONTROL, VK_SHIFT, VK_MENU, VK_LWIN, VK_RWIN = 0x11, 0x10, 0x12, 0x5B, 0x5C
VK_C, VK_V, VK_INSERT = 0x43, 0x56, 0x2D
_EXTENDED = {VK_INSERT}  # nav-cluster keys; without the flag Windows may read them as numpad
INJECTED_TAG = 0x4A455400  # "JET\0": marks our own synthetic keys so the hook ignores them


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", w.WORD), ("wScan", w.WORD), ("dwFlags", w.DWORD),
                ("time", w.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("mouseData", w.DWORD), ("dwFlags", w.DWORD),
                ("time", w.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", w.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = (w.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = ctypes.c_short


def _key(vk: int, up: bool) -> INPUT:
    return INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(
        wVk=vk, dwFlags=(KEYEVENTF_KEYUP if up else 0) | (1 if vk in _EXTENDED else 0),
        dwExtraInfo=INJECTED_TAG)))


def send_keys(*events: tuple[int, bool]) -> None:
    arr = (INPUT * len(events))(*(_key(vk, up) for vk, up in events))
    user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


MASK_VK = 0xE8  # an unassigned key: tapping it while Win/Alt are down stops their release opening Start or a menu


def chord(*vks: int) -> None:
    """Press keys in order, release in reverse, with any modifiers you're holding lifted first and
    put back after. Without putting them back, Windows sees your physical Win release as a lone
    Win press and opens Start/Search (found in end-to-end testing: Ctrl + Win + Shift held while
    heyjet copied your selection)."""
    held = [vk for vk in (VK_CONTROL, VK_SHIFT, VK_MENU, VK_LWIN, VK_RWIN) if user32.GetAsyncKeyState(vk) & 0x8000]
    send_keys(*[(vk, True) for vk in held if vk not in vks],
              *[(vk, False) for vk in vks], *[(vk, True) for vk in reversed(vks)])
    if held:
        send_keys(*[(vk, False) for vk in held], (MASK_VK, False), (MASK_VK, True))


# --- windows & processes --------------------------------------------------
user32.GetForegroundWindow.restype = w.HWND
user32.GetWindowTextLengthW.argtypes = (w.HWND,)
user32.GetWindowTextW.argtypes = (w.HWND, w.LPWSTR, ctypes.c_int)
user32.GetWindowThreadProcessId.argtypes = (w.HWND, ctypes.POINTER(w.DWORD))
user32.IsWindowVisible.argtypes = (w.HWND,)
user32.IsIconic.argtypes = (w.HWND,)
user32.GetWindowRect.argtypes = (w.HWND, ctypes.POINTER(w.RECT))
kernel32.OpenProcess.restype = w.HANDLE
kernel32.OpenProcess.argtypes = (w.DWORD, w.BOOL, w.DWORD)
kernel32.QueryFullProcessImageNameW.argtypes = (w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD))
kernel32.CloseHandle.argtypes = (w.HANDLE,)
kernel32.GetCurrentProcess.restype = w.HANDLE
advapi32.OpenProcessToken.argtypes = (w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE))
advapi32.GetTokenInformation.argtypes = (w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD,
                                         ctypes.POINTER(w.DWORD))
dwmapi.DwmGetWindowAttribute.argtypes = (w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD)

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TOKEN_QUERY = 0x0008
TokenElevation = 20
DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14


def foreground_hwnd() -> int:
    return user32.GetForegroundWindow() or 0


def window_title(hwnd: int) -> str:
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def window_pid(hwnd: int) -> int:
    pid = w.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def process_name(pid: int) -> str:
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        size = w.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
        return ""
    finally:
        kernel32.CloseHandle(h)


def _token_elevated(process_handle) -> bool | None:
    tok = w.HANDLE()
    if not advapi32.OpenProcessToken(process_handle, TOKEN_QUERY, ctypes.byref(tok)):
        return None
    try:
        val, n = w.DWORD(), w.DWORD()
        if not advapi32.GetTokenInformation(tok, TokenElevation, ctypes.byref(val),
                                            ctypes.sizeof(val), ctypes.byref(n)):
            return None
        return bool(val.value)
    finally:
        kernel32.CloseHandle(tok)


def is_more_elevated(pid: int) -> bool:
    """True if `pid` runs elevated and we don't: Windows then drops our synthetic keystrokes."""
    if _token_elevated(kernel32.GetCurrentProcess()):
        return False
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return True
    try:
        e = _token_elevated(h)
        return True if e is None else e
    finally:
        kernel32.CloseHandle(h)


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    """Visible bounds (left, top, right, bottom), without the invisible resize border."""
    r = w.RECT()
    if dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(r),
                                    ctypes.sizeof(r)) != 0:
        user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def is_cloaked(hwnd: int) -> bool:
    v = w.DWORD()
    dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(v), ctypes.sizeof(v))
    return bool(v.value)


# --- clipboard ------------------------------------------------------------------------
# Every format is saved and restored (text, rich text, images, file lists), so pasting or
# reading aloud never destroys what the user had copied.
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
_GDI_FORMATS = {2, 3, 9, 14, 0x80, 0x82, 0x83, 0x8E}  # handles that aren't HGLOBAL memory

user32.OpenClipboard.argtypes = (w.HWND,)
user32.EnumClipboardFormats.argtypes = (w.UINT,)
user32.EnumClipboardFormats.restype = w.UINT
user32.GetClipboardData.argtypes = (w.UINT,)
user32.GetClipboardData.restype = w.HANDLE
user32.SetClipboardData.argtypes = (w.UINT, w.HANDLE)
user32.SetClipboardData.restype = w.HANDLE
user32.RegisterClipboardFormatW.argtypes = (w.LPCWSTR,)
user32.RegisterClipboardFormatW.restype = w.UINT
user32.GetClipboardSequenceNumber.restype = w.DWORD
kernel32.GlobalAlloc.argtypes = (w.UINT, ctypes.c_size_t)
kernel32.GlobalAlloc.restype = w.HGLOBAL
kernel32.GlobalLock.argtypes = (w.HGLOBAL,)
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = (w.HGLOBAL,)
kernel32.GlobalSize.argtypes = (w.HGLOBAL,)
kernel32.GlobalSize.restype = ctypes.c_size_t
kernel32.GlobalFree.argtypes = (w.HGLOBAL,)


class _Clipboard:
    def __enter__(self):
        import time
        for _ in range(50):  # another app may hold it for a moment
            if user32.OpenClipboard(None):
                return self
            time.sleep(0.01)
        raise OSError("clipboard is busy")

    def __exit__(self, *exc):
        user32.CloseClipboard()


def clipboard_snapshot() -> list[tuple[int, bytes]]:
    out = []
    with _Clipboard():
        fmt = 0
        while fmt := user32.EnumClipboardFormats(fmt):
            if fmt in _GDI_FORMATS:
                continue
            h = user32.GetClipboardData(fmt)
            if not h:
                continue
            p = kernel32.GlobalLock(h)
            if not p:
                continue
            try:
                out.append((fmt, ctypes.string_at(p, kernel32.GlobalSize(h))))
            finally:
                kernel32.GlobalUnlock(h)
    return out


_PRIVATE = ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory",
            "CanUploadToCloudClipboard")


def clipboard_restore(items: list[tuple[int, bytes]], private: bool = False) -> None:
    """Replace the clipboard with `items`. private=True keeps it out of Win+V history and the
    cloud clipboard (used for our temporary text, and when putting back what was there)."""
    if private:
        flags = {user32.RegisterClipboardFormatW(n) for n in _PRIVATE}
        items = [(f, d) for f, d in items if f not in flags] + [(f, bytes(4)) for f in flags]
    with _Clipboard():
        user32.EmptyClipboard()
        for fmt, data in items:
            h = kernel32.GlobalAlloc(GMEM_MOVEABLE, max(1, len(data)))
            p = kernel32.GlobalLock(h)
            ctypes.memmove(p, data, len(data))
            kernel32.GlobalUnlock(h)
            if not user32.SetClipboardData(fmt, h):
                kernel32.GlobalFree(h)


def set_text(text: str, private: bool = True) -> None:
    """Put text on the clipboard. private=True keeps it out of Win+V history and cloud clipboard."""
    items = [(CF_UNICODETEXT, (text + "\0").encode("utf-16-le"))]
    if private:
        for name in ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory",
                     "CanUploadToCloudClipboard"):
            items.append((user32.RegisterClipboardFormatW(name), b"\0\0\0\0"))
    clipboard_restore(items)


def get_text() -> str | None:
    with _Clipboard():
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return None
        p = kernel32.GlobalLock(h)
        try:
            return ctypes.wstring_at(p) if p else None
        finally:
            kernel32.GlobalUnlock(h)


def clipboard_sequence() -> int:
    return user32.GetClipboardSequenceNumber()


def own_window(title: str) -> int:
    """The top-level window with this title that belongs to *this* process, or 0. FindWindow
    alone can return another process's window with the same title (explorer keeps a ghost of a
    window whose app stopped responding), and heyjet would then move that one."""
    import os
    found = []
    pid, buf = os.getpid(), ctypes.create_unicode_buffer(len(title) + 2)

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(hwnd, _):
        owner = w.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.GetWindowTextW(hwnd, buf, len(buf)) and buf.value == title:
            found.append(hwnd)
            return False
        return True

    user32.EnumWindows(each, 0)
    return found[0] if found else 0
