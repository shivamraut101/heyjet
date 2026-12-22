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
VK_C, VK_V = 0x43, 0x56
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
        wVk=vk, dwFlags=KEYEVENTF_KEYUP if up else 0, dwExtraInfo=INJECTED_TAG)))


def send_keys(*events: tuple[int, bool]) -> None:
    arr = (INPUT * len(events))(*(_key(vk, up) for vk, up in events))
    user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


def chord(*vks: int) -> None:
    """Press keys in order, release in reverse, after releasing any held modifiers."""
    held = [vk for vk in (VK_SHIFT, VK_MENU, VK_LWIN, VK_RWIN)
            if user32.GetAsyncKeyState(vk) & 0x8000 and vk not in vks]
    send_keys(*[(vk, True) for vk in held],
              *[(vk, False) for vk in vks], *[(vk, True) for vk in reversed(vks)])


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
