import io
import os
import time
import tkinter as tk

import pytest
from PIL import Image, ImageGrab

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
    root = tk.Tk()
    root.geometry("400x300+200+200")
    root.configure(bg=color)
    root.attributes("-topmost", True)
    root.update()
    root.focus_force()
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
