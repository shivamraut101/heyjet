"""Settings, history and privacy log, kept as plain files in %APPDATA%\\heyjet."""
import copy
import json
import os
import time
from pathlib import Path

DATA_DIR = Path(os.environ.get("HEYJET_HOME") or Path(os.environ.get("APPDATA", Path.home())) / "heyjet")

DEFAULTS = {
    # Ctrl + Win works on every keyboard with no Fn key; the F-key preset is one click away
    "keys": {"dictate": "ctrl+win", "dictate_screen": "ctrl+win+shift", "ask": "alt+win", "read": "alt+win+shift"},
    "microphone": "",            # "" = Windows default input
    "whisper_model": "base",      # base ~1 s, small ~3 s per 5 s clip on a 12-thread CPU
    "language": "auto",          # auto | en | hi
    "hindi_script": "roman",     # roman | devanagari
    "voice_en": "af_heart",
    "voice_hi": "hf_alpha",
    "speech_speed": 1.0,
    "capture_scope": "window",   # window | desktop
    "deny_list": [
        "1password", "bitwarden", "keepass", "lastpass", "dashlane", "proton pass", "enpass",
        "inprivate", "incognito", "private browsing",
        "windows security", "credential", "sign in to", "login", "log in",
        "bank", "netbanking", "paypal", "paytm", "phonepe", "google pay", "razorpay", "stripe",
        "otp", "authenticator",
    ],
    "history": True,
    "live_typing": False,        # type each finished sentence at the cursor while you speak (F9-style keys)
    "vocabulary": ["heyjet"],    # words Whisper and Claude should spell exactly (its own name isn't a dictionary word)
    "replacements": {},          # learned fixes: "jet brains" -> "JetBrains"
    "start_with_windows": False,
    "about_me": "",              # sent to Claude only with dictate-with-screen, to write things for you
}

SETTINGS = DATA_DIR / "settings.json"
HISTORY = DATA_DIR / "history.jsonl"
PRIVACY = DATA_DIR / "privacy.jsonl"


def load_settings() -> dict:
    s = copy.deepcopy(DEFAULTS)
    try:
        saved = json.loads(SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return s
    if isinstance(saved, dict):
        keys = {**s["keys"], **(saved.get("keys") or {})}
        s.update(saved)
        s["keys"] = keys
    return s


def save_settings(s: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = SETTINGS.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(SETTINGS)  # atomic: a crash mid-write never leaves half a settings file


def _append(path: Path, entry: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.time(), **entry}, ensure_ascii=False) + "\n")


def _read(path: Path, limit: int) -> list[dict]:
    # ponytail: reads the whole file; rotate it if history ever reaches many MB
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in reversed(lines):
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
        if len(out) >= limit:
            break
    return out


def append_history(entry: dict) -> None:
    _append(HISTORY, entry)


def read_history(limit: int = 200) -> list[dict]:
    return _read(HISTORY, limit)


def update_history(ts: float, **fields) -> bool:
    """Change one history entry (found by its timestamp) in place."""
    try:
        lines = HISTORY.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    found = False
    for i, line in enumerate(lines):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("ts") == ts:
            lines[i] = json.dumps({**e, **fields}, ensure_ascii=False)
            found = True
            break
    if found:
        tmp = HISTORY.with_suffix(".tmp")
        tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        tmp.replace(HISTORY)
    return found


def clear_history() -> None:
    HISTORY.unlink(missing_ok=True)


def append_privacy(entry: dict) -> None:
    _append(PRIVACY, entry)


def read_privacy(limit: int = 200) -> list[dict]:
    return _read(PRIVACY, limit)
