"""heyjet's look in one place: colours and the mark (app icon, tray, taskbar, sidebar, README).

The mark is "the Held Key": you summon heyjet by holding a key, so the mark is that key,
pressed, with its light on. The light is heyjet's body language wherever the mark appears:
it hops corner to corner clockwise while you speak and anticlockwise while heyjet speaks.
The whole key turns red, with a white light, while heyjet looks at your screen (loud, and only
for seconds); a red light on the white key means a meeting is being recorded (calm, for an
hour if need be); grey = paused.
Volt blue, white and ink; Archivo is the brand typeface.
"""
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

VOLT = (61, 90, 254)       # #3D5AFE  the brand blue: the light, everything you click
SKY_TOP = (124, 150, 255)  # #7C96FF  the tile's gradient: soft periwinkle at the top...
SKY_BOTTOM = (56, 82, 240) # #3852F0  ...deepening to blue at the bottom
INK = (14, 15, 19)         # #0E0F13  text, the pill
WHITE = (255, 255, 255)    # the key's face
KEYSIDE = (196, 200, 214)  # #C4C8D6  the key's side
SEEING = (255, 59, 48)     # #FF3B30  "heyjet is looking at your screen" and "recording"
SEEING_SIDE = (196, 42, 33)  # #C42A21  the red key's base
STONE = (150, 153, 162)    # paused

FACE = (9, 10, 55, 46)     # the key's top, in a 64-unit box: a big, friendly key
SIDE = (9, 10, 55, 54)     # the key's body, showing below the top
LIGHT = (41.5, 16, 49.5, 24)  # the light on the key
UNLIT = (214, 218, 230)    # the light while off (only in the animation)
# where the light can sit, in hop order: clockwise from its resting place (top right)
CORNERS = [(41.5, 16), (41.5, 33), (14.5, 33), (14.5, 16)]  # top-right, bottom-right, bottom-left, top-left
CLOCKWISE = [0, 1, 2, 3]       # you are speaking
ANTICLOCKWISE = [0, 3, 2, 1]   # heyjet is speaking
FONT = Path(__file__).parent / "ui" / "fonts" / "Archivo.ttf"


def mark(size: int = 64, *, paused: bool = False, recording: bool = False, seeing: bool = False,
         press: float = 0.0, light: tuple | None = None, glow: float = 0.0,
         at: tuple[float, float] | None = None) -> Image.Image:
    """press: 0 = at rest, 1 = held down; glow: 0..1, a ring of light around the lamp;
    at: the light's top-left corner (64-unit box), default its resting place."""
    s = 8  # supersample
    k = size * s / 64
    img = Image.new("RGBA", (size * s, size * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    lamp = light or (WHITE if seeing else STONE if paused else SEEING if recording else VOLT)
    face, base = (SEEING, SEEING_SIDE) if seeing else (WHITE, KEYSIDE)
    dy = 4.5 * press  # the face sinks into the key's body
    top, bottom = ((170, 172, 180), (140, 143, 152)) if paused else (SKY_TOP, SKY_BOTTOM)
    full = size * s
    grad = Image.new("RGBA", (1, full))
    for y in range(full):  # a soft vertical hue of blue
        t = y / (full - 1)
        grad.putpixel((0, y), tuple(int(top[c] * (1 - t) + bottom[c] * t) for c in range(3)) + (255,))
    shape = Image.new("L", (full, full), 0)
    ImageDraw.Draw(shape).rounded_rectangle((1 * k, 1 * k, 63 * k, 63 * k), radius=19 * k, fill=255)
    img.paste(grad.resize((full, full)), (0, 0), shape)
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))  # the key sits on the tile, softly
    ImageDraw.Draw(shadow).rounded_rectangle(tuple(v * k for v in (SIDE[0], SIDE[1] + 2.5, SIDE[2], SIDE[3] + 2.5)),
                                             radius=13 * k, fill=(10, 20, 80, 70))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(2.2 * k)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(tuple(v * k for v in SIDE), radius=13 * k, fill=base + (255,))
    x0, y0, x1, y1 = FACE
    d.rounded_rectangle((x0 * k, (y0 + dy) * k, x1 * k, (y1 + dy) * k), radius=13 * k, fill=face + (255,))
    lx0, ly0, lx1, ly1 = LIGHT
    if at:
        lx0, ly0 = at
        lx1, ly1 = lx0 + (LIGHT[2] - LIGHT[0]), ly0 + (LIGHT[3] - LIGHT[1])
    if glow > 0:
        r = 3.5 + 4 * glow
        cx, cy = (lx0 + lx1) / 2, (ly0 + ly1) / 2 + dy
        ring = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(ring).ellipse(((cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k),
                                     fill=lamp + (int(90 * (1 - glow)),))
        img.alpha_composite(ring)
        d = ImageDraw.Draw(img)
    d.ellipse((lx0 * k, (ly0 + dy) * k, lx1 * k, (ly1 + dy) * k), fill=lamp + (255,))
    return img.resize((size, size), Image.LANCZOS)


def _ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


MOVE = 0.45  # share of each hop spent gliding; the rest is a calm pause in the corner


def light_path(order, t: float) -> tuple[float, float]:
    """The light's position at t (in hops; 1.0 = one corner further along `order`):
    a smooth glide to the next corner, then a pause. No overshoot: controlled, deliberate."""
    i, frac = int(t) % 4, t - int(t)
    (x0, y0), (x1, y1) = CORNERS[order[i]], CORNERS[order[(i + 1) % 4]]
    e = _ease(min(1.0, frac / MOVE))
    return x0 + (x1 - x0) * e, y0 + (y1 - y0) * e


def animate(path, *, height: int = 140, word: str = "heyjet", background=(255, 255, 255)) -> None:
    """The brand in three seconds: hold the key and speak (the light hops clockwise) while the
    words appear; let go, heyjet answers (the light hops back anticlockwise); rest."""
    font = ImageFont.truetype(str(FONT), int(height * 0.46))
    font.set_variation_by_axes([800, 108])
    size = int(height * 0.72)
    pad = (height - size) // 2
    text_x = pad + size + int(height * 0.16)
    width = text_x + int(font.getlength(word)) + int(height * 0.35)
    frames, durations = [], []
    HOP = 6  # frames per corner
    for f in range(84):
        if f < 4:                                   # at rest, light off
            press, light, at = 0.0, UNLIT, None
        elif f < 4 + 5 * HOP:                       # held: you speak, clockwise
            press, light = _ease((f - 4) / 4), None
            at = light_path(CLOCKWISE, (f - 4) / HOP)
        elif f < 4 + 5 * HOP + 4:                   # let go
            press, light, at = 1 - _ease((f - 4 - 5 * HOP) / 4), None, None
        elif f < 4 + 5 * HOP + 4 + 4 * HOP:         # heyjet answers, anticlockwise
            press, light = 0.0, None
            at = light_path(ANTICLOCKWISE, (f - 8 - 5 * HOP) / HOP)
        else:
            press, light, at = 0.0, None, None
        typed = 0 if f < 7 else min(len(word), (f - 7) // 3 + 1)
        canvas = Image.new("RGBA", (width, height), background + (255,))
        canvas.alpha_composite(mark(size, press=press, light=light, at=at), (pad, pad))
        d = ImageDraw.Draw(canvas)
        baseline = height // 2
        d.text((text_x, baseline), word[:typed], fill=INK + (255,), font=font, anchor="lm")
        if f >= 7 and ((f // 6) % 2 == 0 or typed < len(word)):
            cx = text_x + int(font.getlength(word[:typed])) + int(height * 0.03)
            d.rounded_rectangle((cx, baseline - height * 0.2, cx + max(2, height // 40), baseline + height * 0.2),
                                radius=2, fill=VOLT + (255,))
        frames.append(canvas.convert("RGB"))
        durations.append(1000 if f == 83 else 40)
    pal = [fr.quantize(colors=96, method=Image.Quantize.MEDIANCUT) for fr in frames]
    pal[0].save(path, save_all=True, append_images=pal[1:], duration=durations, loop=0, optimize=True)


def tray_frames(order, *, recording: bool = False, seeing: bool = False, steps: int = 4) -> list[Image.Image]:
    """Tray-icon frames of the light hopping one lap around the key (`steps` per corner)."""
    return [mark(64, recording=recording, seeing=seeing, at=light_path(order, i / steps)) for i in range(4 * steps)]


def key_css(px: float, sel: str) -> str:
    """CSS for the live key in the app at `px` pixels, with the mark's exact proportions."""
    k = px / 64
    name = re.sub(r"[^a-z0-9]+", "-", sel.lower()).strip("-")
    f = lambda v: f"{v * k:.2f}px"  # noqa: E731
    lw = LIGHT[2] - LIGHT[0]
    def hop(order):  # each quarter: hold in a corner, then glide to the next for MOVE of the quarter
        held = []
        for q, i in enumerate(order):
            at = f"left: {f(CORNERS[i][0])}; top: {f(CORNERS[i][1])};"
            held.append(f"{q * 25:g}%, {(q + 1) * 25 - 25 * MOVE:g}%{', 100%' if q == 0 else ''} {{ {at} }}")
        return " ".join(held)
    return (f"{sel} {{ width: {px}px; height: {px}px; border-radius: {f(19)}; }}\n"
            f"{sel}::before {{ left: {f(SIDE[0])}; top: {f(SIDE[1])}; width: {f(SIDE[2] - SIDE[0])}; "
            f"height: {f(SIDE[3] - SIDE[1])}; border-radius: {f(13)}; }}\n"
            f"{sel} .face {{ left: {f(FACE[0])}; top: {f(FACE[1])}; width: {f(FACE[2] - FACE[0])}; "
            f"height: {f(FACE[3] - FACE[1])}; border-radius: {f(13)}; }}\n"
            f"{sel} .lamp, {sel} .light {{ left: {f(LIGHT[0])}; top: {f(LIGHT[1])}; width: {f(lw)}; height: {f(lw)}; }}\n"
            f"@keyframes {name}-cw {{ {hop(CLOCKWISE)} }}\n"
            f"@keyframes {name}-ccw {{ {hop(ANTICLOCKWISE)} }}")


def write_assets(repo: Path) -> None:
    """Regenerate every brand file from mark(): run `python -m heyjet.brand` after changing it."""
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    mark(256).save(repo / "heyjet/ui/heyjet.ico", sizes=[(n, n) for n in sizes],
                   append_images=[mark(n) for n in sizes[:-1]])
    mark(128).save(repo / "heyjet/ui/mark.png")
    (repo / "docs/brand").mkdir(parents=True, exist_ok=True)
    mark(512).save(repo / "docs/brand/mark-512.png")
    mark(192).save(repo / "docs/brand/mark.png")
    animate(repo / "docs/brand/mark-animated.gif")
    k = 34 / 64  # the pill's key: its light's corners, for the script that follows your voice
    corners = ", ".join(f"[{x * k:.2f}, {y * k:.2f}]" for x, y in CORNERS)
    pill = repo / "heyjet/ui/pill.html"
    html = pill.read_text(encoding="utf-8")
    html = re.sub(r"  /\* corners:start.*?/\* corners:end \*/", lambda _m: (
        f"  /* corners:start (generated by heyjet/brand.py) */\n  const CORNERS = [{corners}];\n"
        f"  const CLOCKWISE = {CLOCKWISE}, MOVE = {MOVE};\n  /* corners:end */"), html, flags=re.S)
    pill.write_text(html, encoding="utf-8")
    for page, keys in (("pill.html", [(34, ".key")]), ("main.html", [(42, ".mark .key"), (30, ".legend .key")])):
        path = repo / "heyjet/ui" / page
        html = path.read_text(encoding="utf-8")
        block = "  /* key:start (generated by heyjet/brand.py) */\n" + "\n".join(
            "  " + line for px, sel in keys for line in key_css(px, sel).splitlines()) + "\n  /* key:end */"
        html = re.sub(r"  /\* key:start.*?/\* key:end \*/", lambda _m: block, html, flags=re.S)
        path.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    write_assets(Path(__file__).resolve().parent.parent)
