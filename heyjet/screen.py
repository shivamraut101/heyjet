"""Seeing the screen: the foreground window, captures, and the red "heyjet is looking" border."""
import ctypes
import io
import threading
from ctypes import wintypes as w
from dataclasses import dataclass

from PIL import Image, ImageGrab

from . import privacy, win32

user32, gdi32, kernel32 = win32.user32, ctypes.WinDLL("gdi32"), win32.kernel32

# Coordinates must be physical pixels on every monitor, whatever the display scaling.
try:
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
except (AttributeError, OSError):
    pass

MAX_SIDE = 1280
JPEG_QUALITY = 70
WDA_EXCLUDEFROMCAPTURE = 0x11


@dataclass
class Target:
    hwnd: int
    title: str
    process: str
    rect: tuple[int, int, int, int]

    @property
    def app(self) -> str:
        return f"{self.title} ({self.process})" if self.process else self.title


def foreground() -> Target:
    hwnd = win32.foreground_hwnd()
    return Target(hwnd, win32.window_title(hwnd), win32.process_name(win32.window_pid(hwnd)),
                  win32.window_rect(hwnd))


def to_jpeg(img: Image.Image) -> bytes:
    img = img.convert("RGB")
    if max(img.size) > MAX_SIDE:
        img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=JPEG_QUALITY)
    return buf.getvalue()


# --- capture ----------------------------------------------------------------
class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", w.DWORD), ("biWidth", w.LONG), ("biHeight", w.LONG),
                ("biPlanes", w.WORD), ("biBitCount", w.WORD), ("biCompression", w.DWORD),
                ("biSizeImage", w.DWORD), ("biXPelsPerMeter", w.LONG), ("biYPelsPerMeter", w.LONG),
                ("biClrUsed", w.DWORD), ("biClrImportant", w.DWORD)]


for fn, args, res in [
    (user32.GetDC, (w.HWND,), w.HDC), (user32.ReleaseDC, (w.HWND, w.HDC), ctypes.c_int),
    (user32.PrintWindow, (w.HWND, w.HDC, w.UINT), w.BOOL),
    (gdi32.CreateCompatibleDC, (w.HDC,), w.HDC), (gdi32.DeleteDC, (w.HDC,), w.BOOL),
    (gdi32.CreateCompatibleBitmap, (w.HDC, ctypes.c_int, ctypes.c_int), w.HBITMAP),
    (gdi32.SelectObject, (w.HDC, w.HGDIOBJ), w.HGDIOBJ), (gdi32.DeleteObject, (w.HGDIOBJ,), w.BOOL),
    (gdi32.GetDIBits, (w.HDC, w.HBITMAP, w.UINT, w.UINT, ctypes.c_void_p,
                       ctypes.POINTER(BITMAPINFOHEADER), w.UINT), ctypes.c_int),
]:
    fn.argtypes, fn.restype = args, res

PW_RENDERFULLCONTENT = 2


def capture_window(hwnd: int) -> Image.Image:
    """The window's own pixels (PrintWindow), so overlapping windows never leak in.
    Falls back to grabbing its screen rectangle if the app renders nothing for PrintWindow."""
    full = w.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(full))
    vis = win32.window_rect(hwnd)
    width, height = full.right - full.left, full.bottom - full.top
    img = None
    if width > 0 and height > 0:
        screen_dc = user32.GetDC(0)
        mem = gdi32.CreateCompatibleDC(screen_dc)
        bmp = gdi32.CreateCompatibleBitmap(screen_dc, width, height)
        old = gdi32.SelectObject(mem, bmp)
        try:
            if user32.PrintWindow(hwnd, mem, PW_RENDERFULLCONTENT):
                hdr = BITMAPINFOHEADER(biSize=ctypes.sizeof(BITMAPINFOHEADER), biWidth=width,
                                       biHeight=-height, biPlanes=1, biBitCount=32)
                buf = ctypes.create_string_buffer(width * height * 4)
                if gdi32.GetDIBits(mem, bmp, 0, height, buf, ctypes.byref(hdr), 0):
                    img = Image.frombuffer("RGB", (width, height), buf.raw, "raw", "BGRX", 0, 1)
        finally:
            gdi32.SelectObject(mem, old)
            gdi32.DeleteObject(bmp)
            gdi32.DeleteDC(mem)
            user32.ReleaseDC(0, screen_dc)
    if img is not None:
        # trim the invisible resize border DWM adds around the visible frame
        img = img.crop((vis[0] - full.left, vis[1] - full.top,
                        vis[2] - full.left, vis[3] - full.top))
        if not rendered_nothing(img):
            return img
    return grab_rect_masked(hwnd, vis)


def rendered_nothing(img: Image.Image) -> bool:
    """True when PrintWindow gave only a flat colour below the title bar (some apps, e.g. Tk, paint
    nothing else for it). Then the masked screen grab is used instead, so Claude never gets a blank."""
    w, h = img.size
    body = img.crop((0, min(h - 1, max(1, h // 12)), w, h))
    return all(lo == hi for lo, hi in body.getextrema())


def grab_rect_masked(hwnd: int, rect: tuple[int, int, int, int]) -> Image.Image:
    """Grab a window's screen rectangle with every window stacked above it blacked out,
    so popups, toasts or another app's content covering it never leak into the capture."""
    l, t, r, b = rect
    above = [(w.rect[0] - l, w.rect[1] - t, w.rect[2] - l, w.rect[3] - t)
             for w in _windows_above(hwnd)]
    return privacy.mask(ImageGrab.grab(bbox=rect, all_screens=True), above)


def _windows_above(hwnd: int) -> list["Target"]:
    """Visible windows higher in the z-order than `hwnd` (EnumWindows walks top to bottom).
    Windows already excluded from capture (our pill and border) are skipped."""
    out: list[Target] = []

    def cb(h, _):
        if h == hwnd:
            return False
        if (user32.IsWindowVisible(h) and not user32.IsIconic(h) and not win32.is_cloaked(h)
                and not _excluded_from_capture(h)):
            out.append(Target(h, "", "", win32.window_rect(h)))
        return True
    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return out


SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79


def virtual_screen() -> tuple[int, int, int, int]:
    x, y = user32.GetSystemMetrics(SM_XVIRTUALSCREEN), user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    return (x, y, x + user32.GetSystemMetrics(SM_CXVIRTUALSCREEN),
            y + user32.GetSystemMetrics(SM_CYVIRTUALSCREEN))


EnumWindowsProc = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
user32.EnumWindows.argtypes = (EnumWindowsProc, w.LPARAM)


def visible_windows() -> list[Target]:
    out: list[Target] = []

    def cb(hwnd, _):
        # untitled windows count too: a password manager's mini window may have no title
        if user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd) and not win32.is_cloaked(hwnd):
            out.append(Target(hwnd, win32.window_title(hwnd), win32.process_name(win32.window_pid(hwnd)),
                              win32.window_rect(hwnd)))
        return True
    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return out


def capture_desktop(deny_list: list[str]) -> tuple[Image.Image, list[str]]:
    """Whole virtual desktop with every denied window blacked out. Returns (image, rules hit)."""
    vx, vy, _, _ = virtual_screen()
    hidden, rules = [], []
    for t in visible_windows():
        rule = privacy.deny_rule(t.title, t.process, deny_list)
        if rule:
            l, tp, r, b = t.rect
            hidden.append((l - vx, tp - vy, r - vx, b - vy))
            rules.append(rule)
    img = ImageGrab.grab(all_screens=True)
    return privacy.mask(img, hidden), rules


# --- the red border -------------------------------------------------------------
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", w.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", w.HINSTANCE), ("hIcon", w.HICON),
                ("hCursor", w.HANDLE), ("hbrBackground", w.HBRUSH), ("lpszMenuName", w.LPCWSTR),
                ("lpszClassName", w.LPCWSTR)]


user32.DefWindowProcW.argtypes = (w.HWND, w.UINT, w.WPARAM, w.LPARAM)
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.RegisterClassW.argtypes = (ctypes.POINTER(WNDCLASSW),)
user32.CreateWindowExW.argtypes = (w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID)
user32.CreateWindowExW.restype = w.HWND
user32.SetWindowPos.argtypes = (w.HWND, w.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, w.UINT)
user32.ShowWindow.argtypes = (w.HWND, ctypes.c_int)
user32.SetLayeredWindowAttributes.argtypes = (w.HWND, w.COLORREF, w.BYTE, w.DWORD)
user32.SetWindowDisplayAffinity.argtypes = (w.HWND, w.DWORD)
user32.GetWindowDisplayAffinity.argtypes = (w.HWND, ctypes.POINTER(w.DWORD))
user32.PostThreadMessageW.argtypes = (w.DWORD, w.UINT, w.WPARAM, w.LPARAM)
kernel32.GetModuleHandleW.argtypes = (w.LPCWSTR,)
kernel32.GetModuleHandleW.restype = w.HMODULE
user32.GetMessageW.argtypes = (ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT)
user32.TranslateMessage.argtypes = (ctypes.POINTER(w.MSG),)
user32.DispatchMessageW.argtypes = (ctypes.POINTER(w.MSG),)
user32.DispatchMessageW.restype = ctypes.c_ssize_t
user32.RegisterClassW.restype = w.ATOM
user32.GetSystemMetrics.argtypes = (ctypes.c_int,)
gdi32.CreateSolidBrush.argtypes = (w.COLORREF,)
gdi32.CreateSolidBrush.restype = w.HBRUSH

WS_POPUP = 0x80000000
WS_EX_TOPMOST, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x8, 0x80, 0x08000000
WS_EX_TRANSPARENT, WS_EX_LAYERED = 0x20, 0x80000
HWND_TOPMOST = w.HWND(-1)
SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x10, 0x40
SW_HIDE = 0
LWA_ALPHA = 2
WM_QUIT = 0x12
BORDER_COLOR = 0x00303BFF  # COLORREF is 0x00BBGGRR -> #FF3B30
THICKNESS = 4


def _excluded_from_capture(hwnd: int) -> bool:
    v = w.DWORD()
    return bool(user32.GetWindowDisplayAffinity(hwnd, ctypes.byref(v))) and v.value == WDA_EXCLUDEFROMCAPTURE


def exclude_from_capture(hwnd: int) -> bool:
    """Keep one of our own windows out of every screenshot (Windows 10 2004+)."""
    return bool(user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE))


class Border:
    """Four thin, click-through, never-focused red bars around a rectangle.
    They are excluded from capture, so the border can stay up while we take the screenshot."""

    def __init__(self):
        self.visible = False
        self._bars: list[int] = []
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True, name="heyjet-border")
        self._thread.start()
        self._ready.wait(3)

    def _run(self):
        self._tid = kernel32.GetCurrentThreadId()
        self._proc = WNDPROC(lambda h, m, wp, lp: user32.DefWindowProcW(h, m, wp, lp))
        hinst = kernel32.GetModuleHandleW(None)
        cls = WNDCLASSW(lpfnWndProc=self._proc, hInstance=hinst,
                        hbrBackground=gdi32.CreateSolidBrush(BORDER_COLOR),
                        lpszClassName="heyjetBorder")
        user32.RegisterClassW(ctypes.byref(cls))
        ex = WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_LAYERED
        for _ in range(4):
            h = user32.CreateWindowExW(ex, "heyjetBorder", "heyjet border", WS_POPUP,
                                       0, 0, 1, 1, None, None, hinst, None)
            user32.SetLayeredWindowAttributes(h, 0, 255, LWA_ALPHA)
            exclude_from_capture(h)
            self._bars.append(h)
        self._ready.set()
        msg = w.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def show(self, rect: tuple[int, int, int, int]) -> None:
        l, t, r, b = rect
        k = THICKNESS
        boxes = [(l - k, t - k, r - l + 2 * k, k), (l - k, b, r - l + 2 * k, k),
                 (l - k, t, k, b - t), (r, t, k, b - t)]
        for h, (x, y, cx, cy) in zip(self._bars, boxes):
            user32.SetWindowPos(h, HWND_TOPMOST, x, y, cx, cy, SWP_NOACTIVATE | SWP_SHOWWINDOW)
        self.visible = True

    def hide(self) -> None:
        for h in self._bars:
            user32.ShowWindow(h, SW_HIDE)
        self.visible = False

    def close(self) -> None:
        self.hide()
        user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
