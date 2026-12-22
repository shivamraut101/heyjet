"""heyjet's look in one place: colours and the mark (app icon, tray, taskbar).

The mark: a plum speech bubble (you talk to it: the "hey") carrying a soft honey jet with a
little contrail (it gets on with it: the "jet"). Drawn large and scaled down so edges stay smooth.
"""
from PIL import Image, ImageDraw

PLUM = (42, 30, 59)        # #2A1E3B  ink, the pill, primary buttons
HONEY = (255, 194, 75)     # #FFC24B  the jet, the waveform, highlights
LILAC = (199, 181, 230)    # #C7B5E6  contrail, quiet accents on plum
MIST = (246, 241, 250)     # #F6F1FA  app background
SEEING = (255, 59, 48)     # #FF3B30  only ever means "heyjet is looking at your screen"
STONE = (154, 146, 168)    # paused

# the jet, in a 64-unit box: tip, left wing, notch, right wing
def _fit(points, scale=0.78, center=(31, 27)):
    cx, cy = center
    return [(cx + (x - 30) * scale, cy + (y - 28) * scale) for x, y in points]


JET = _fit([(46, 12), (16, 25), (29, 30), (33, 43)])
TRAIL = [tuple(_fit(seg)) for seg in [((23, 36), (17, 42)), ((18, 32), (14, 36))]]
BUBBLE = (1, 1, 63, 53)              # body of the bubble
TAIL = [(9, 46), (8, 63), (25, 52)]  # its tail, bottom left


def mark(size: int = 64, *, paused: bool = False, recording: bool = False, contrail: bool | None = None) -> Image.Image:
    s = 8  # supersample
    k = size * s / 64
    img = Image.new("RGBA", (size * s, size * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(tuple(v * k for v in BUBBLE), radius=16 * k, fill=PLUM + (255,))
    d.polygon([(x * k, y * k) for x, y in TAIL], fill=PLUM + (255,))
    jet = [(x * k, y * k) for x, y in JET]
    color = (STONE if paused else HONEY) + (255,)
    d.polygon(jet, fill=color)
    d.line(jet + [jet[0]], fill=color, width=int(5 * k), joint="curve")  # soft, rounded corners
    for x, y in jet:
        r = 2.5 * k
        d.ellipse((x - r, y - r, x + r, y + r), fill=color)
    if contrail if contrail is not None else size >= 24:
        for (a, b) in TRAIL:
            d.line([(a[0] * k, a[1] * k), (b[0] * k, b[1] * k)], fill=LILAC + (255,), width=int(4 * k))
            for x, y in (a, b):
                r = 2 * k
                d.ellipse((x * k - r, y * k - r, x * k + r, y * k + r), fill=LILAC + (255,))
    if recording:
        d.ellipse((40 * k, 0, 64 * k, 24 * k), fill=SEEING + (255,), outline=(255, 255, 255, 255), width=int(3 * k))
    return img.resize((size, size), Image.LANCZOS)


def write_ico(path) -> None:
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    big = mark(256)
    big.save(path, sizes=[(n, n) for n in sizes], append_images=[mark(n) for n in sizes[:-1]])


def svg(size: int = 64) -> str:
    """The mark as SVG (README, the app's sidebar), same geometry as mark()."""
    hexa = lambda c: "#%02X%02X%02X" % c  # noqa: E731
    pts = lambda ps: " ".join(f"{x:.1f},{y:.1f}" for x, y in ps)  # noqa: E731
    trail = "".join(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}"/>' for a, b in TRAIL)
    x0, y0, x1, y1 = BUBBLE
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 64 64" '
            f'role="img" aria-label="heyjet">'
            f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" rx="16" fill="{hexa(PLUM)}"/>'
            f'<polygon points="{pts(TAIL)}" fill="{hexa(PLUM)}"/>'
            f'<polygon points="{pts(JET)}" fill="{hexa(HONEY)}" stroke="{hexa(HONEY)}" stroke-width="5" '
            f'stroke-linejoin="round"/>'
            f'<g stroke="{hexa(LILAC)}" stroke-width="4" stroke-linecap="round">{trail}</g></svg>')
