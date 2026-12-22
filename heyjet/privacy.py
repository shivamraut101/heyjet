"""What never leaves the machine.

Two layers, both applied before a screenshot is encoded:
1. deny_rule(): whole windows (password managers, private browsing, banking, ...) are
   never captured; in desktop scope they are blacked out.
2. redact(): Windows' built-in OCR reads the capture, and any line that looks like a
   secret (card, OTP, API key, PAN, Aadhaar, password field...) is covered with a black box.
"""
import asyncio
import io
import re

from PIL import Image, ImageDraw

_SECRET_PATTERNS = [
    re.compile(p, f) for p, f in [
        (r"\b(otp|one[- ]time (?:password|code)|verification code|security code|passcode|code is|pin)\b\D{0,20}\d{4,8}\b", re.I),
        (r"\b(cvv2?|cvc)\b\D{0,5}\d{3,4}\b", re.I),
        (r"\b(a/c|acct|account)\b\D{0,15}\d{9,18}\b", re.I),
        (r"\b(password|passwd|pwd|passcode|secret|api[ _-]?key|access[ _-]?token|token)\b\s*[:=]", re.I),
        (r"\b[A-Z]{5}\d{4}[A-Z]\b", 0),                                         # PAN
        (r"(?<!\d)(?<!\d )(?<!\d-)[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?![ -]?\d)", 0),  # Aadhaar
        (r"\bsk-[A-Za-z0-9_-]{16,}", 0),                                        # OpenAI/Anthropic style
        (r"\bgh[pousr]_[A-Za-z0-9]{30,}", 0),                                   # GitHub
        (r"\bgithub_pat_[A-Za-z0-9_]{20,}", 0),
        (r"\bAKIA[0-9A-Z]{16}\b", 0),                                           # AWS
        (r"\bxox[abprs]-[A-Za-z0-9-]{10,}", 0),                                 # Slack
        (r"\bAIza[0-9A-Za-z_-]{30,}", 0),                                       # Google API key
        (r"\beyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]+", 0),                           # JWT
        (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", 0),
    ]
]
_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")


def _luhn(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def find_secrets(line: str) -> bool:
    if any(p.search(line) for p in _SECRET_PATTERNS):
        return True
    return any(_luhn(re.sub(r"\D", "", m.group())) for m in _CARD.finditer(line))


def deny_rule(title: str, process: str, deny_list: list[str]) -> str | None:
    """The deny-list rule that matches this window (whole words, case-insensitive), or None."""
    hay = f"{title}\n{process.removesuffix('.exe')}".lower()
    for rule in deny_list:
        r = rule.strip().lower()
        if r and re.search(r"(?<!\w)" + re.escape(r).replace(r"\ ", r"\s+") + r"(?!\w)", hay):
            return rule
    # process names glue words together ("keepassxc", "1password"): prefix match on them too
    proc = process.lower()
    for rule in deny_list:
        r = rule.strip().lower().replace(" ", "")
        if len(r) >= 5 and proc.startswith(r):
            return rule
    return None


async def _ocr_lines(png: bytes):
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError("no OCR language installed")
    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream)
    writer.write_bytes(png)
    await writer.store_async()
    writer.detach_stream()
    stream.seek(0)
    bitmap = await (await BitmapDecoder.create_async(stream)).get_software_bitmap_async()
    result = await engine.recognize_async(bitmap)
    return [(line.text, [(wd.bounding_rect.x, wd.bounding_rect.y,
                          wd.bounding_rect.width, wd.bounding_rect.height) for wd in line.words])
            for line in result.lines]


def ocr_lines(img: Image.Image):
    """[(text, [(x, y, w, h) per word])] in `img` pixel coordinates."""
    from winrt.windows.media.ocr import OcrEngine
    limit = OcrEngine.max_image_dimension
    scale = min(1.0, limit / max(img.size))
    src = img if scale == 1.0 else img.resize((int(img.width * scale), int(img.height * scale)))
    buf = io.BytesIO()
    src.convert("RGB").save(buf, "PNG")
    lines = asyncio.run(_ocr_lines(buf.getvalue()))
    return [(t, [(x / scale, y / scale, w / scale, h / scale) for x, y, w, h in words])
            for t, words in lines]


def unread_text_boxes(img: Image.Image, lines) -> list[tuple[int, int, int, int]]:
    """Text-shaped strips OCR didn't read. Windows OCR silently skips some text (a card number
    like 4111 1111 1111 1111, long keys after a label), and text heyjet can't read is text it
    can't check, so these get blacked out too. Text-shaped: rows of sharp edges 8-48 px tall
    and at least 4x as wide, with letter-like edge density (photos and big images don't fit)."""
    import numpy as np
    a = np.asarray(img.convert("L"), dtype=np.int16)
    edge = np.abs(np.diff(a, axis=1)) > 60
    for _, words in lines:  # what OCR did read is accounted for
        for x, y, w, h in words:
            edge[max(0, int(y - 4)):int(y + h + 4), max(0, int(x - 4)):int(x + w + 4)] = False
    inky = edge.sum(axis=1) >= 4
    boxes, y, rows = [], 0, len(inky)
    while y < rows:
        if not inky[y]:
            y += 1
            continue
        top = y
        while y < rows and inky[y]:
            y += 1
        h = y - top
        if not 8 <= h <= 48:
            continue
        xs = np.flatnonzero(edge[top:y].any(axis=0))
        if not xs.size:
            continue
        runs, start, prev = [], xs[0], xs[0]
        for x in xs[1:]:
            if x - prev > 2 * h:
                runs.append((start, prev))
                start = x
            prev = x
        runs.append((start, prev))
        for x0, x1 in runs:
            if x1 - x0 >= 4 * h and 0.04 <= edge[top:y, x0:x1 + 1].mean() <= 0.6:
                boxes.append((int(x0) - 4, top - 4, int(x1) + 4, y + 4))
    return boxes


def redact(img: Image.Image) -> tuple[Image.Image, int]:
    """Black out secret-looking lines, and any text OCR couldn't read. Returns (image, count);
    count is -1 if OCR failed, in which case the image is returned unchanged and the caller
    must log it."""
    try:
        lines = ocr_lines(img)
    except Exception:
        return img, -1
    try:
        unread = unread_text_boxes(img, lines)
    except Exception:
        unread = []
    hits: set[int] = set()
    for i, (text, _) in enumerate(lines):
        if find_secrets(text):
            hits.add(i)
        elif i + 1 < len(lines) and find_secrets(text + " " + lines[i + 1][0]) \
                and not find_secrets(lines[i + 1][0]):
            hits.update((i, i + 1))  # label and value on separate lines ("OTP" / "482913")
    if not hits and not unread:
        return img, 0
    out = img.copy()
    draw = ImageDraw.Draw(out)
    for box in unread:
        draw.rectangle(box, fill="black")
    for i in hits:
        words = lines[i][1]
        if not words:
            continue
        x0 = min(x for x, y, w, h in words) - 6
        y0 = min(y for x, y, w, h in words) - 6
        x1 = max(x + w for x, y, w, h in words) + 6
        y1 = max(y + h for x, y, w, h in words) + 6
        draw.rectangle((x0, y0, x1, y1), fill="black")
    return out, len(hits) + len(unread)


def mask(img: Image.Image, rects: list[tuple[int, int, int, int]]) -> Image.Image:
    """Black out whole rectangles (denied windows inside a desktop capture)."""
    if not rects:
        return img
    out = img.copy()
    draw = ImageDraw.Draw(out)
    for r in rects:
        draw.rectangle(r, fill="black")
    return out
