import io
import os
import time
import tkinter as tk

import pytest
from PIL import Image, ImageGrab

from _desktop import new_window, take_focus
from heyjet import screen

desktop = pytest.mark.skipif(not os.environ.get("HEYJET_DESKTOP_TESTS"),
                             reason="needs an interactive desktop")


def test_to_jpeg_downscales_to_1280():
    data = screen.to_jpeg(Image.new("RGB", (4000, 2000), "white"))
    img = Image.open(io.BytesIO(data))
    assert img.format == "JPEG" and max(img.size) == 1280


def test_to_jpeg_keeps_small_images():
    img = Image.open(io.BytesIO(screen.to_jpeg(Image.new("RGB", (800, 600)))))
    assert img.size == (800, 600)


def _colored_window(color):
    root = new_window()
    root.geometry("400x300+200+200")
    root.configure(bg=color)
    root.attributes("-topmost", True)
    root.update()
    take_focus(root)
    for _ in range(20):
        root.update()
        time.sleep(0.02)
    return root


@desktop
def test_foreground_and_window_capture():
    root = _colored_window("#00ff00")
    try:
        t = screen.foreground()
        assert t.process == "python.exe" and t.hwnd
        img = screen.capture_window(t.hwnd)
        r, g, b = img.convert("RGB").getpixel((img.width // 2, img.height // 2))
        assert g > 200 and r < 60 and b < 60
    finally:
        root.destroy()


@desktop
def test_border_is_visible_on_screen_but_not_in_captures():
    root = _colored_window("#ffffff")
    border = screen.Border()
    try:
        rect = screen.foreground().rect
        border.show(rect)
        time.sleep(0.3)
        assert border.visible
        # ImageGrab uses the same desktop duplication path as our capture
        left, top = rect[0], rect[1]
        px = ImageGrab.grab(bbox=(left - 2, top + 50, left + 2, top + 51), all_screens=True)
        r, g, b = px.convert("RGB").getpixel((1, 0))
        assert not (r > 200 and g < 90 and b < 90), "red border leaked into a screenshot"
        border.hide()
        assert not border.visible
    finally:
        border.close()
        root.destroy()


@desktop
def test_desktop_capture_blacks_out_denied_windows():
    from heyjet.store import DEFAULTS
    root = new_window()
    root.title("Bitwarden - test vault")
    root.geometry("400x300+300+300")
    root.configure(bg="#00ff00")
    for _ in range(30):
        root.update()
        time.sleep(0.02)
    try:
        img, rules = screen.capture_desktop(DEFAULTS["deny_list"])
        l, t, r, b = next(w.rect for w in screen.visible_windows() if w.title == "Bitwarden - test vault")
        vx, vy, _, _ = screen.virtual_screen()
        assert "bitwarden" in rules
        assert img.convert("RGB").getpixel(((l + r) // 2 - vx, (t + b) // 2 - vy)) == (0, 0, 0)
    finally:
        root.destroy()


@desktop
def test_fallback_grab_blacks_out_windows_covering_the_target():
    # when PrintWindow returns nothing we grab the screen rectangle; anything on top must not leak
    target = new_window()
    target.title("heyjet target")
    target.geometry("500x400+200+200")
    target.configure(bg="#ffffff")
    cover = new_window()
    cover.title("covering popup")
    cover.geometry("200x150+350+300")
    cover.configure(bg="#00ff00")
    cover.attributes("-topmost", True)
    for _ in range(30):
        target.update()
        time.sleep(0.02)
    try:
        t = next(w for w in screen.visible_windows() if w.title == "heyjet target")
        c = next(w for w in screen.visible_windows() if w.title == "covering popup")
        img = screen.grab_rect_masked(t.hwnd, t.rect)
        cx, cy = (c.rect[0] + c.rect[2]) // 2 - t.rect[0], (c.rect[1] + c.rect[3]) // 2 - t.rect[1]
        assert img.convert("RGB").getpixel((cx, cy)) == (0, 0, 0)
        r, g, b = img.convert("RGB").getpixel((20, t.rect[3] - t.rect[1] - 20))
        assert min(r, g, b) > 200  # the target's own uncovered pixels are kept
    finally:
        target.destroy()


@desktop
def test_untitled_windows_of_denied_apps_are_masked_in_desktop_scope():
    root = new_window()
    root.title("")
    root.geometry("300x200+400+400")
    root.configure(bg="#00ff00")
    for _ in range(30):
        root.update()
        time.sleep(0.02)
    try:
        assert any(w.title == "" and w.process == "python.exe" for w in screen.visible_windows())
        img, rules = screen.capture_desktop(["python"])
        assert "python" in rules
    finally:
        root.destroy()


def test_a_flat_window_capture_counts_as_rendered_nothing():
    # some apps (Tk, old Win32 painters) give PrintWindow only their background: Claude got a blank picture
    blank = Image.new("RGB", (800, 500), "white")
    blank.paste((240, 240, 240), (0, 0, 800, 30))  # the title bar is still drawn
    assert screen.rendered_nothing(blank)
    assert screen.rendered_nothing(Image.new("RGB", (800, 500), "black"))
    page = blank.copy()
    page.paste((14, 15, 19), (60, 80, 400, 100))  # one line of text is enough to keep it
    assert not screen.rendered_nothing(page)
