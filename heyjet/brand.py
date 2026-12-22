"""heyjet's look in one place: colours and the mark (app icon, tray, taskbar, sidebar, README).

The mark is "the Held Key": you summon heyjet by holding a key, so the mark is that key,
pressed, with its light on. The light is heyjet's body language wherever the mark appears:
it hops corner to corner clockwise while you speak and anticlockwise while heyjet speaks;
blue = ready, red = seeing your screen or recording a meeting, grey = paused.
Volt blue, white and ink; Archivo is the brand typeface.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

VOLT = (61, 90, 254)       # #3D5AFE  the brand: tile, light, everything you click
INK = (14, 15, 19)         # #0E0F13  text, the pill
WHITE = (255, 255, 255)    # the key's face
KEYSIDE = (196, 200, 214)  # #C4C8D6  the key's side
SEEING = (255, 59, 48)     # #FF3B30  "heyjet is looking at your screen" and "recording"
STONE = (150, 153, 162)    # paused

FACE = (13, 15, 51, 46)    # the key's top, in a 64-unit box
SIDE = (13, 15, 51, 52)    # the key's body, showing below the top
LIGHT = (38, 21, 45, 28)   # the light on the key
UNLIT = (214, 218, 230)    # the light while off (only in the animation)
# where the light can sit, in hop order: clockwise from its resting place (top right)
CORNERS = [(38, 21), (38, 34), (19, 34), (19, 21)]  # top-right, bottom-right, bottom-left, top-left
CLOCKWISE = [0, 1, 2, 3]       # you are speaking
ANTICLOCKWISE = [0, 3, 2, 1]   # heyjet is speaking
FONT = Path(__file__).parent / "ui" / "fonts" / "Archivo.ttf"


def mark(size: int = 64, *, paused: bool = False, recording: bool = False,
         press: float = 0.0, light: tuple | None = None, glow: float = 0.0,
         at: tuple[float, float] | None = None) -> Image.Image:
    """press: 0 = at rest, 1 = held down; glow: 0..1, a ring of light around the lamp;
    at: the light's top-left corner (64-unit box), default its resting place."""
    s = 8  # supersample
    k = size * s / 64
    img = Image.new("RGBA", (size * s, size * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    tile = STONE if paused else VOLT
    lamp = light or (STONE if paused else SEEING if recording else VOLT)
    dy = 3.5 * press  # the face sinks into the key's body
    d.rounded_rectangle((1 * k, 1 * k, 63 * k, 63 * k), radius=15 * k, fill=tile + (255,))
    d.rounded_rectangle(tuple(v * k for v in SIDE), radius=9 * k, fill=KEYSIDE + (255,))
    x0, y0, x1, y1 = FACE
    d.rounded_rectangle((x0 * k, (y0 + dy) * k, x1 * k, (y1 + dy) * k), radius=9 * k, fill=WHITE + (255,))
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


def _bounce(t: float) -> float:
    """ease-out with a little overshoot: the light lands in a corner with a bounce"""
    t = max(0.0, min(1.0, t)) - 1
    return 1 + 2.7 * t ** 3 + 1.7 * t ** 2


def light_path(order, t: float) -> tuple[float, float]:
    """The light's position at t (in hops; 1.0 = one corner further along `order`)."""
    i, frac = int(t) % 4, t - int(t)
    (x0, y0), (x1, y1) = CORNERS[order[i]], CORNERS[order[(i + 1) % 4]]
    e = _bounce(min(1.0, frac * 1.6))  # move fast, then rest in the corner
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


def tray_frames(order, *, recording: bool = False, steps: int = 4) -> list[Image.Image]:
    """Tray-icon frames of the light hopping one lap around the key (`steps` per corner)."""
    return [mark(64, recording=recording, at=light_path(order, i / steps)) for i in range(4 * steps)]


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


if __name__ == "__main__":
    write_assets(Path(__file__).resolve().parent.parent)
