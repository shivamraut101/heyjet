from PIL import Image, ImageDraw, ImageFont

from heyjet.privacy import deny_rule, find_secrets, redact
from heyjet.store import DEFAULTS

DENY = DEFAULTS["deny_list"]


def test_password_managers_private_windows_and_banks_are_denied():
    assert deny_rule("Bitwarden", "bitwarden.exe", DENY)
    assert deny_rule("New InPrivate tab - Microsoft Edge", "msedge.exe", DENY)
    assert deny_rule("HDFC NetBanking - Google Chrome", "chrome.exe", DENY)
    assert deny_rule("Vault", "keepassxc.exe", DENY)  # process name counts too


def test_ordinary_windows_are_allowed():
    assert deny_rule("Inbox - Gmail - Google Chrome", "chrome.exe", DENY) is None
    assert deny_rule("main.py - heyjet - Visual Studio Code", "code.exe", DENY) is None


def test_rules_match_whole_words_only():
    assert deny_rule("Hotpot recipes - Chrome", "chrome.exe", DENY) is None  # not "otp"


def test_user_rule_added():
    assert deny_rule("Salary sheet.xlsx - Excel", "excel.exe", DENY + ["salary"]) == "salary"


def test_card_numbers_need_luhn():
    assert find_secrets("Card 4111 1111 1111 1111")
    assert not find_secrets("Order 1234 5678 9012 3455")


def test_api_keys_and_tokens():
    assert find_secrets("ANTHROPIC_API_KEY=sk-ant-abc123def456ghi789")
    assert find_secrets("ghp_" + "a1B2" * 9)
    assert find_secrets("AKIAIOSFODNN7EXAMPLE")
    assert find_secrets("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abc")
    assert find_secrets("-----BEGIN OPENSSH PRIVATE KEY-----")


def test_indian_ids_and_codes():
    assert find_secrets("Your OTP is 482913")
    assert find_secrets("PAN: ABCDE1234F")
    assert find_secrets("Aadhaar 2345 6789 0123")
    assert find_secrets("Password: hunter2")
    assert find_secrets("CVV 123")


def test_ordinary_text_is_not_secret():
    for s in ["Meeting at 5pm", "Total: 1,299.00", "Call me on Friday", "Version 2.4.1",
              "Page 12 of 40", "def password_reset_view(request):"]:
        assert not find_secrets(s), s


def _image(lines):
    img = Image.new("RGB", (900, 70 * len(lines) + 40), "white")
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype("arial.ttf", 36)
    for i, line in enumerate(lines):
        d.text((20, 20 + 70 * i), line, fill="black", font=font)
    return img


def _dark_fraction(img, box):
    region = img.crop(box).convert("L")
    px = list(region.tobytes())
    return sum(p < 40 for p in px) / len(px)


def test_redact_blacks_out_secret_lines_only():
    img = _image(["Meeting at 5pm tomorrow", "Your OTP is 482913"])
    out, n = redact(img)
    assert n == 1
    assert _dark_fraction(out, (22, 96, 340, 122)) > 0.95  # OTP text area is covered
    assert _dark_fraction(out, (20, 20, 380, 60)) < 0.4    # meeting line is just text


def test_redact_clean_image_untouched():
    img = _image(["Nothing secret here"])
    out, n = redact(img)
    assert n == 0
    assert out.tobytes() == img.tobytes()


SCREEN_LINES = [  # (text on screen, must it be blacked out?)
    ("Team sync moved to Friday at 5 pm", False),
    ("Card: 4111 1111 1111 1111   exp 09/29", True),
    ("Your OTP is 482913. Do not share it.", True),
    ("PAN ABCDE1234F", True),
    ("Aadhaar 2345 6789 0123", True),
    ("ANTHROPIC_API_KEY=sk-ant-api03-Zx9Qw8Er7Ty6Ui5Op4As", True),
    ("token: ghp_a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8", True),
    ("password: Hunter2-correct-horse", True),
    ("Forgot password? Reset it here", False),
    ("Ship the onboarding update on the 3rd", False),
]


def test_real_ocr_blacks_out_every_kind_of_secret_and_leaves_the_rest():
    font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 22)
    img = Image.new("RGB", (900, 40 + 44 * len(SCREEN_LINES)), "white")
    d = ImageDraw.Draw(img)
    for i, (line, _) in enumerate(SCREEN_LINES):
        d.text((24, 24 + 44 * i), line, fill="black", font=font)
    out, n = redact(img)
    assert n >= 0, "Windows OCR unavailable"
    missed, overblocked = [], []
    for i, (line, secret) in enumerate(SCREEN_LINES):
        band = out.crop((24, 28 + 44 * i, 24 + int(font.getlength(line)), 46 + 44 * i)).convert("L")
        dark = sum(1 for p in band.getdata() if p < 40) / (band.width * band.height)
        if secret and dark < 0.85:
            missed.append(line)
        if not secret and dark > 0.5:
            overblocked.append(line)
    assert not missed, f"not blacked out: {missed}"
    assert not overblocked, f"blacked out for no reason: {overblocked}"


def test_text_ocr_could_not_read_is_found_but_read_text_and_photos_are_not():
    import numpy as np
    from heyjet.privacy import unread_text_boxes
    font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 22)
    img = Image.new("RGB", (900, 400), "white")
    d = ImageDraw.Draw(img)
    d.text((24, 20), "This line was read by OCR", fill="black", font=font)
    d.text((24, 80), "4111 1111 1111 1111", fill="black", font=font)      # OCR skips this one
    rng = np.random.default_rng(1)
    img.paste(Image.fromarray(rng.integers(0, 255, (200, 300, 3), dtype=np.uint8)), (500, 150))  # a photo
    read = [("This line was read by OCR", [(24, 26, 300, 22)])]
    boxes = unread_text_boxes(img, read)
    assert len(boxes) == 1
    x0, y0, x1, y1 = boxes[0]
    assert y0 < 90 < y1 and x0 <= 30 and x1 >= 200     # the unread card number, and only that
