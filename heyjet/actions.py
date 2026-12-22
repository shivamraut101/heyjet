"""The few things heyjet may do for you, each shown first and done only when you confirm.

Claude never runs anything: it can only *suggest* one of the actions below in its JSON
reply. Anything else, or anything malformed, is dropped and the answer is just spoken.
"""
import difflib
import json
import os
import re
import subprocess
import time
import zipfile
from pathlib import Path
from urllib.parse import urlparse

from . import privacy

HOME = Path.home()
SEARCH_ROOTS = [HOME / d for d in ("Desktop", "Documents", "Downloads", "OneDrive")]
NOTES_DIR = HOME / "Documents" / "heyjet notes"
SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".venv", "venv", "AppData", "$RECYCLE.BIN"}
# open_file opens only these (an allowlist: on most PCs opening .py, .chm or .application *runs* it)
DOCUMENTS = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".odp", ".rtf", ".txt",
             ".md", ".csv", ".tsv", ".json", ".xml", ".yaml", ".yml", ".log", ".png", ".jpg", ".jpeg", ".gif",
             ".webp", ".bmp", ".svg", ".heic", ".mp3", ".wav", ".m4a", ".flac", ".ogg", ".mp4", ".mov", ".mkv",
             ".avi", ".webm", ".epub", ".zip"}
RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(10)), *(f"LPT{i}" for i in range(10))}
TEXT = {".txt", ".md", ".csv", ".tsv", ".json", ".log", ".py", ".js", ".ts", ".html", ".css",
        ".xml", ".yaml", ".yml", ".ini", ".toml", ".sql", ".java", ".c", ".cpp", ".cs", ".go", ".rs"}
READ_LIMIT = 50_000      # characters of a file sent to Claude
SEARCH_BUDGET = 3.0      # seconds spent walking folders
MAX_FOUND = 8

# type -> required string fields
SPEC = {"open_url": ("url",), "open_app": ("name",), "find_files": ("query",), "open_file": ("path",),
        "read_file": ("query", "question"), "save_note": ("title", "text")}


def _web_url(url: str) -> str | None:
    url = url.strip()
    if not re.match(r"^[a-z][a-z0-9+.-]*:", url, re.I):
        url = "https://" + url
    p = urlparse(url)
    return url if p.scheme in ("http", "https") and p.netloc else None


def parse_reply(text: str) -> tuple[str, dict | None]:
    """Claude's reply -> (what to say, a validated action or None)."""
    try:
        d = json.loads(text)
    except ValueError:
        return text, None
    if not isinstance(d, dict):
        return text, None
    say = str(d.get("say") or "").strip()
    a = d.get("action")
    if not isinstance(a, dict) or not isinstance(a.get("type"), str) or a["type"] not in SPEC:
        return say, None
    fields = SPEC[a["type"]]
    if not all(isinstance(a.get(f), str) and a[f].strip() for f in fields):
        return say, None
    action = {"type": a["type"], **{f: a[f].strip() for f in fields}}
    if action["type"] == "open_url":
        action["url"] = _web_url(action["url"])
        if not action["url"]:
            return say, None
    return say, action


def describe(a: dict) -> str:
    t = a["type"]
    if t == "open_url":
        return "Open " + urlparse(a["url"]).netloc.removeprefix("www.")
    if t == "open_app":
        return f"Open {a['name']}"
    if t == "find_files":
        return f"Look for files named “{a['query']}”"
    if t == "open_file":
        return f"Open {Path(a['path']).name}"
    if t == "read_file":
        if a.get("path"):
            return f"Send “{Path(a['path']).name}” to Claude"
        return f"Find “{a['query']}” and send it to Claude"
    return f"Save a note called “{a['title']}”"


# --- apps -------------------------------------------------------------------------------
_apps_cache: list[tuple[str, str]] | None = None


def start_apps() -> list[tuple[str, str]]:
    """(name, AppID) of everything in the Start menu, including Store apps."""
    global _apps_cache
    if _apps_cache is None:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"],
            capture_output=True, text=True, encoding="utf-8", timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        items = json.loads(out or "[]")
        items = items if isinstance(items, list) else [items]
        _apps_cache = [(i["Name"], i["AppID"]) for i in items if i.get("Name") and i.get("AppID")]
    return _apps_cache


NICKNAMES = {"vs code": "visual studio code", "vscode": "visual studio code", "code": "visual studio code",
             "word": "word", "excel": "excel", "powerpoint": "powerpoint", "terminal": "terminal",
             "edge": "microsoft edge", "files": "file explorer", "explorer": "file explorer",
             "calculator": "calculator", "teams": "microsoft teams"}


def pick_app(apps: list[tuple[str, str]], name: str) -> tuple[str, str] | None:
    q = name.lower().strip()
    q = NICKNAMES.get(q, q)
    lower = [(n.lower(), (n, i)) for n, i in apps]
    for test in (lambda n: n == q, lambda n: n.startswith(q), lambda n: q in n):
        hits = sorted((app for n, app in lower if test(n)), key=lambda a: len(a[0]))
        if hits:
            return hits[0]
    close = difflib.get_close_matches(q, [n for n, _ in lower], n=1, cutoff=0.6)
    return dict(lower)[close[0]] if close else None


# --- files ------------------------------------------------------------------------------
def find_files(query: str, roots=None) -> list[str]:
    """Files whose name contains every word of the query, newest first."""
    words = [w for w in re.split(r"\W+", query.lower()) if w]
    if not words:  # "." or "  " would otherwise match every file
        return []
    found, end = [], time.monotonic() + SEARCH_BUDGET
    for root in roots or SEARCH_ROOTS:
        for dirpath, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            for f in files:
                if all(w in f.lower() for w in words):
                    found.append(os.path.join(dirpath, f))
            if time.monotonic() > end:
                break
    found.sort(key=lambda p: os.path.getmtime(p) if os.path.exists(p) else 0, reverse=True)
    return found[:MAX_FOUND]


def read_text(path: str) -> str | None:
    ext = Path(path).suffix.lower()
    try:
        if ext == ".docx":
            with zipfile.ZipFile(path) as z:
                xml = z.read("word/document.xml").decode("utf-8", "ignore")
            xml = re.sub(r"</w:p>", "\n", xml)
            return re.sub(r"<[^>]+>", "", xml)
        if ext in TEXT:
            return Path(path).read_text(encoding="utf-8", errors="replace")
    except (OSError, KeyError, zipfile.BadZipFile):
        return None
    return None


def _hide_secrets(text: str) -> str:
    return "\n".join("[hidden by heyjet]" if privacy.find_secrets(line) else line
                     for line in text.splitlines())


def _safe_name(title: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", title)
    name = re.sub(r"\s+", " ", name).strip(" .")[:80].strip(" .") or "Note"
    if name.split(".")[0].upper() in RESERVED_NAMES:  # CON, NUL, COM1...: Windows devices, not files
        name = f"Note {name}"
    return name


def prepare(a: dict, *, roots=None) -> dict | None:
    """Settle what an action will touch *before* you're asked, so you approve exactly that.
    read_file picks its file now; None means there's nothing to ask about."""
    if a["type"] != "read_file":
        return a
    for path in find_files(a["query"], roots):
        text = read_text(path)
        if text and text.strip():
            return {**a, "path": path}
    return None


# --- doing it ---------------------------------------------------------------------------
def run(a: dict, *, launch=os.startfile, roots=None, notes_dir=None) -> dict:
    """Do the action. Returns {"say": ...} and, for read_file, {"document": (name, text)};
    find_files also returns {"files": [...]}."""
    t = a["type"]
    if t == "open_url":
        launch(a["url"])
        return {"say": describe(a) + "."}
    if t == "open_app":
        app = pick_app(start_apps(), a["name"])
        if not app:
            return {"say": f"I couldn't find an app called {a['name']}."}
        launch(f"shell:AppsFolder\\{app[1]}")
        return {"say": f"Opening {app[0]}."}
    if t == "find_files":
        files = find_files(a["query"], roots)
        if not files:
            return {"say": f"I found no files named “{a['query']}”.", "files": []}
        return {"say": f"I found {len(files)} file{'s' if len(files) > 1 else ''}.", "files": files}
    if t == "open_file":
        p = Path(a["path"])
        if p.suffix.lower() not in DOCUMENTS:
            return {"say": "I only open documents, pictures, music and videos, never programs or scripts."}
        if not p.is_file():
            return {"say": "That file isn't there any more."}
        launch(str(p))
        return {"say": f"Opening {p.name}."}
    if t == "read_file":
        candidates = [a["path"]] if a.get("path") else find_files(a["query"], roots)
        for path in candidates:
            text = read_text(path)
            if text and text.strip():
                return {"say": "", "document": (Path(path).name, _hide_secrets(text[:READ_LIMIT]))}
        return {"say": f"I couldn't find a text file named “{a['query']}”."}
    folder = Path(notes_dir or NOTES_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    base = _safe_name(a["title"])
    path, n = folder / f"{base}.md", 1
    while path.exists():
        n += 1
        path = folder / f"{base} ({n}).md"
    path.write_text(a["text"].rstrip() + "\n", encoding="utf-8")
    return {"say": f"Saved “{path.stem}” in Documents, heyjet notes.", "path": str(path)}
