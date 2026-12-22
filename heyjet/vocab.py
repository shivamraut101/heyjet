"""Personal vocabulary: words heyjet should get right, and fixes it learned from you."""
import difflib
import re

MAX_WORDS = 4  # a fix swaps at most this many words; any bigger change means a rewrite: learn nothing
MIN_LOOKALIKE = 0.5  # a mishearing looks like the right word ("pick story"/"Pixory"); "see you"/"meet" doesn't
_PUNCT = ".,!?;:\"'()[]“”‘’…"

_REMEMBER = re.compile(r"^\s*remember\b[\s,:]*(?P<rest>.+)$", re.I | re.S)
_SPELLED = re.compile(r"[\s,]+(?:spelled|spelt|spelling)\b[\s,:]*", re.I)


def _words(text: str) -> list[str]:
    return [w for w in (t.strip(_PUNCT) for t in text.split()) if w]


def learn_from_edit(original: str, edited: str) -> list[tuple[str, str]]:
    """The (heard, meant) word swaps between what heyjet typed and the user's correction."""
    a, b = _words(original), _words(edited)
    ops = difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes()
    if any(op != "equal" and (i2 - i1 > MAX_WORDS or j2 - j1 > MAX_WORDS) for op, i1, i2, j1, j2 in ops):
        return []
    pairs = []
    for op, i1, i2, j1, j2 in ops:
        if op != "replace":
            continue
        old, new = " ".join(a[i1:i2]), " ".join(b[j1:j2])
        if len(set(old.lower().split())) < i2 - i1:  # a stutter ("pixory pixory") isn't vocabulary
            continue
        squash = lambda t: t.lower().replace(" ", "")  # noqa: E731
        if old != new and difflib.SequenceMatcher(a=squash(old), b=squash(new)).ratio() >= MIN_LOOKALIKE:
            pairs.append((old.lower(), new))
    return pairs


def apply(text: str, replacements: dict) -> str:
    """Swap every learned phrase (any case, whole words only) for its correct form."""
    for old in sorted(replacements, key=len, reverse=True):
        new = replacements[old]
        core = r"\s+".join(map(re.escape, old.split()))
        guard_before = guard_after = ""
        at = new.lower().find(old.lower())
        if at >= 0:  # "jet" -> "Jet brains": leave "Jet brains" alone, or it becomes "Jet brains brains"
            before, after = new[:at], new[at + len(old):]
            if before:
                guard_before = f"(?<!{re.escape(before)})"
            if after:
                guard_after = f"(?!{re.escape(after)})"
        pattern = guard_before + r"(?<!\w)" + core + r"(?!\w)" + guard_after
        text = re.sub(pattern, lambda _m, new=new: new, text, flags=re.I)
    return text


def parse_remember(text: str) -> tuple[str, str | None] | None:
    """"remember Kubernetes" -> ("Kubernetes", None);
    "remember pick story, spelled P I X O R Y" -> ("Pixory", "pick story")."""
    m = _REMEMBER.match(text)
    if not m:
        return None
    rest = m.group("rest").strip().rstrip(".!?").strip()
    parts = _SPELLED.split(rest, maxsplit=1)
    if len(parts) == 2:
        heard = parts[0].strip(" ,.")
        word = re.sub(r"\W", "", parts[1])
        if word.isupper() and len(word) > 1:
            word = word.capitalize()
        if not word:
            return None
        return word, (heard if heard and heard.lower() != word.lower() else None)
    word = rest.strip(" ,.")
    return (word, None) if word else None


def learn(settings: dict, pairs, words=()) -> None:
    """Record fixes and words in settings (in place). A word already known in another
    case is replaced by the new spelling, keeping its place."""
    reps = settings.setdefault("replacements", {})
    vocab = settings.setdefault("vocabulary", [])
    for old, new in pairs:
        reps[old.lower()] = new
    for word in [new for _, new in pairs] + list(words):
        lower = [v.lower() for v in vocab]
        if word.lower() in lower:
            vocab[lower.index(word.lower())] = word
        else:
            vocab.append(word)
