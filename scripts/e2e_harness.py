"""Full end-to-end run of the real heyjet (real hook, keys, Whisper, Claude, pill, paste) with the
microphone replaced by a feeder that plays prepared speech at real-time pace, so it works with
headphones on and gives repeatable audio.

    python scripts/e2e_harness.py            # every scenario
    python scripts/e2e_harness.py stress 30  # 30 dictations in a row, with memory/handle tracking

Types only into a window this script creates (a separate process), and checks that window is in
front before every key press. Uses an isolated HEYJET_HOME.
"""
import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
HOME = Path(tempfile.mkdtemp(prefix="heyjet-harness-"))
os.environ["HEYJET_HOME"] = str(HOME)
REAL = Path(os.environ["APPDATA"]) / "heyjet" / "models"
(HOME / "models").mkdir(parents=True)
for f in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
    try:
        os.link(REAL / f, HOME / "models" / f)
    except OSError:
        shutil.copy(REAL / f, HOME / "models" / f)

import numpy as np  # noqa: E402

from heyjet import audio, store, win32  # noqa: E402
from heyjet.stt import RATE  # noqa: E402

MODE = sys.argv[1] if len(sys.argv) > 1 else "all"
COUNT = int(sys.argv[2]) if len(sys.argv) > 2 else 30
OUT = HOME / "target.txt"
results: list[tuple[str, bool, str]] = []


# --- the microphone, replaced ----------------------------------------------------------------
class Feed:
    clip = np.zeros(0, np.float32)


class FeederRecorder:
    """Stands in for the mic: plays Feed.clip from start() at real-time pace."""

    def __init__(self, on_level=lambda v: None, device=""):
        self.on_level, self.device, self._t0, self._clip, self._run = on_level, device, 0.0, None, False

    def _now(self):
        n = int((time.monotonic() - self._t0) * RATE)
        return self._clip[: min(n, len(self._clip))]

    def start(self):
        self._clip, self._t0, self._run = Feed.clip.copy(), time.monotonic(), True

        def levels():
            while self._run:
                a = self._now()[-800:]
                self.on_level(min(1.0, float(np.sqrt(np.mean(a ** 2))) * 12) if a.size else 0.0)
                time.sleep(0.05)
        threading.Thread(target=levels, daemon=True).start()

    def snapshot(self):
        return self._now()

    def stop(self):
        self._run = False
        a = self._now()
        return np.concatenate([a, np.zeros(int(RATE * 0.2), np.float32)])


audio.Recorder = FeederRecorder  # heyjet.__main__ imports it from here


def speech(*sentences, gap=0.7):
    from kokoro_onnx import Kokoro
    k = Kokoro(str(HOME / "models/kokoro-v1.0.onnx"), str(HOME / "models/voices-v1.0.bin"))
    parts = []
    for s in sentences:
        a, sr = k.create(s, voice="am_michael", speed=1.0, lang="en-us")
        a = np.interp(np.arange(0, len(a) * RATE / sr) * sr / RATE, np.arange(len(a)), a).astype(np.float32)
        parts += [a, np.zeros(int(RATE * gap), np.float32)]
    return np.concatenate(parts)


# --- the target window (its own process) ------------------------------------------------------
TARGET = r'''
import sys, tkinter as tk
out = sys.argv[1]
root = tk.Tk(); root.title("heyjet harness target"); root.geometry("760x360+260+160")
t = tk.Text(root, font=("Segoe UI", 13)); t.pack(fill="both", expand=True)
def dump():
    open(out, "w", encoding="utf-8").write(t.get("1.0", "end-1c")); root.after(300, dump)
def cmd():
    try:
        c = open(out + ".cmd", encoding="utf-8").read()
    except OSError:
        c = ""
    if c:
        open(out + ".cmd", "w").close()
        if c.startswith("set:"):
            t.delete("1.0", "end"); t.insert("1.0", c[4:])
        elif c == "selectall":
            t.tag_add("sel", "1.0", "end-1c"); t.mark_set("insert", "end")
        elif c == "end":
            t.tag_remove("sel", "1.0", "end"); t.mark_set("insert", "end")
        t.focus_force()
    root.after(150, cmd)
root.after(300, dump); root.after(150, cmd); root.mainloop()
'''


def target_cmd(c):
    (Path(str(OUT) + ".cmd")).write_text(c, encoding="utf-8")
    time.sleep(0.5)


def target_text():
    time.sleep(0.4)
    try:
        return OUT.read_text(encoding="utf-8")
    except OSError:
        return ""


def focus_target() -> bool:
    u = win32.user32
    if win32.window_title(win32.foreground_hwnd()) in ("Search", "Start"):
        print("  (Search/Start was open before this step; closing it)", flush=True)
        key(0x1B, False); key(0x1B, True); time.sleep(0.6)
    u.FindWindowW.restype = ctypes.c_void_p
    for _ in range(10):
        h = u.FindWindowW(None, "heyjet harness target")
        if h:
            # Windows only lets the app in front hand over focus: borrow its input queue for a moment
            fg = u.GetForegroundWindow()
            fg_tid = u.GetWindowThreadProcessId(fg, None)
            me = win32.kernel32.GetCurrentThreadId()
            u.AttachThreadInput(me, fg_tid, True)
            u.ShowWindow(ctypes.c_void_p(h), 9)
            u.BringWindowToTop(ctypes.c_void_p(h))
            u.SetForegroundWindow(ctypes.c_void_p(h))
            u.AttachThreadInput(me, fg_tid, False)
            time.sleep(0.25)
            if win32.window_title(win32.foreground_hwnd()) == "heyjet harness target":
                return True
        time.sleep(0.3)
    return False


def key(vk, up):
    i = win32.INPUT(type=1, u=win32._INPUTUNION(ki=win32.KEYBDINPUT(wVk=vk, dwFlags=2 if up else 0)))
    win32.user32.SendInput(1, ctypes.byref(i), ctypes.sizeof(i))


def hold(vks, clip, extra=None):
    """Press vks in order (last one auto-repeats) while the clip 'plays', then release in reverse.
    extra=(seconds, vk): press another key that many seconds in (e.g. Shift mid-hold)."""
    if not focus_target():
        raise RuntimeError("target window refused focus: not sending keys anywhere else")
    Feed.clip = clip
    for vk in vks:
        key(vk, False)
    t0, pressed = time.monotonic(), []
    while time.monotonic() - t0 < len(clip) / RATE + 0.3:
        if extra and not pressed and time.monotonic() - t0 > extra[0]:
            key(extra[1], False)
            pressed.append(extra[1])
        key(vks[-1], False)  # auto-repeat
        time.sleep(0.033)
    for vk in pressed + list(reversed(vks)):
        key(vk, True)
    time.sleep(0.8)
    front = win32.window_title(win32.foreground_hwnd())
    if front in ("Search", "Start"):
        check(f"Start/Search stayed shut after holding {[hex(v) for v in vks]}", False, front)
        key(0x1B, False); key(0x1B, True)


def history():
    try:
        return [json.loads(x) for x in (HOME / "history.jsonl").read_text(encoding="utf-8").splitlines()]
    except OSError:
        return []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  | {detail}" if detail else ""), flush=True)


def wait_for(pred, timeout=25):
    end = time.time() + timeout
    while time.time() < end:
        v = pred()
        if v:
            return v
        time.sleep(0.3)
    return pred()


F9, F10, F8, F7, LCTRL, LWIN, LSHIFT = 0x78, 0x79, 0x77, 0x76, 0xA2, 0x5B, 0xA0


def scenarios(app_ready):
    app_ready.wait(90)
    time.sleep(4)
    clean = speech("Um, so let's meet tomorrow at five, no wait, six.")
    n0 = len(history())

    # 1. Ctrl + Win dictation, cleaned by Claude
    target_cmd("set:")
    hold([LCTRL, LWIN], clean)
    h = wait_for(lambda: len(history()) > n0 and history()[-1])
    txt = target_text()
    check("Ctrl+Win dictation pastes cleaned text", "six" in txt.lower() or "6" in txt and "five" not in txt.lower(),
          f"pasted {txt!r} in {h.get('release_to_paste_ms') if h else '?'} ms")
    check("Start menu did not open", win32.window_title(win32.foreground_hwnd()) == "heyjet harness target")

    # 2. adding Shift mid-hold switches to screen mode in the same recording
    n0 = len(history())
    target_cmd("set:Release notes: we are shipping the new onboarding on Friday.\n")
    target_cmd("end")
    hold([LCTRL, LWIN], speech("Add that the screenshots are ready."), extra=(0.6, LSHIFT))
    h = wait_for(lambda: len(history()) > n0 and history()[-1])
    check("Shift mid-hold becomes screen dictation", h and h.get("mode") == "dictate_screen" and h.get("screen"),
          f"mode={h and h.get('mode')} screen={h and h.get('screen')}")

    # 3. F10 with a selection rewrites it
    n0 = len(history())
    target_cmd("set:hey can u send me teh report by tmrw its kinda urgent")
    target_cmd("selectall")
    hold([LCTRL, LWIN, LSHIFT], speech("Make this more formal."))
    h = wait_for(lambda: len(history()) > n0 and history()[-1])
    txt = target_text()
    check("F10 edits the selection", h and h.get("edit") and "teh" not in txt and "tmrw" not in txt and len(txt) > 15,
          f"now {txt!r}")

    # 4. F8 ask about the window
    n0 = len(history())
    target_cmd("set:Shipping checklist: update the README, tag v0.3, post the demo video.")
    hold([F8], speech("What is written in this window?"))
    h = wait_for(lambda: len(history()) > n0 and history()[-1], 40)
    ans = (h or {}).get("text", "")
    check("F8 answers about the screen", any(w in ans.lower() for w in ("readme", "checklist", "demo", "v0.3", "tag")),
          f"answer {ans[:90]!r}")

    # 5. an action, approved by tapping F8 again
    notes = Path.home() / "Documents" / "heyjet notes"
    before = set(notes.glob("*.md")) if notes.exists() else set()
    hold([F8], speech("Save a note called heyjet harness check that says all good."))
    time.sleep(9)
    made_early = set(notes.glob("*.md")) - before if notes.exists() else set()
    key(F8, False); time.sleep(0.15); key(F8, True)  # confirm
    made = wait_for(lambda: set(notes.glob("*.md")) - before if notes.exists() else set(), 15)
    check("F8 action waits for approval, then saves the note", not made_early and made,
          ", ".join(p.name for p in made or []))
    for p in made or []:
        p.unlink()  # leave the user's notes folder as it was

    # 6. live preview + type as I speak (plain key)
    s = store.load_settings(); s["keys"]["dictate"] = "f9"; s["live_typing"] = True; store.save_settings(s)
    state["apply"](s)
    target_cmd("set:")
    long_clip = speech("This is the first sentence and it is long enough to be typed.",
                       "Here comes the second one, also typed while I am still talking.",
                       "And a short ending.", gap=0.9)
    seen_mid = []
    t = threading.Thread(target=hold, args=([F9], long_clip), daemon=True)
    t.start()
    while t.is_alive():
        seen_mid.append(target_text())
        time.sleep(0.7)
    final = wait_for(lambda: "ending" in target_text().lower() and target_text(), 15)
    typed_during = [x for x in seen_mid if x.strip()]
    check("Type as I speak types during the hold", len(typed_during) >= 1,
          f"{len(typed_during)} snapshots had text while talking; final {final!r}"[:200])


def stress(app_ready):
    import psutil
    app_ready.wait(90)
    time.sleep(4)
    proc = psutil.Process()
    clips = [speech("Testing number %d, the quick brown fox jumps over the lazy dog." % i) for i in range(3)]
    base = None
    for i in range(COUNT):
        n0 = len(history())
        target_cmd("set:")
        hold([LCTRL, LWIN], clips[i % 3])
        h = wait_for(lambda: len(history()) > n0 and history()[-1], 30)
        rss = proc.memory_info().rss // 2 ** 20
        threads, handles = proc.num_threads(), proc.num_handles()
        if i == 2:
            base = (rss, threads, handles)
        print(f"#{i + 1:02d} {('ok' if h else 'MISSING'):7} {h.get('release_to_paste_ms') if h else '-':>5} ms  "
              f"rss {rss} MB  threads {threads}  handles {handles}", flush=True)
        check(f"stress dictation {i + 1}", bool(h))
    rss, threads, handles = proc.memory_info().rss // 2 ** 20, proc.num_threads(), proc.num_handles()
    check("memory stays flat", base and rss - base[0] < 150, f"{base[0]} -> {rss} MB")
    check("threads stay flat", base and threads - base[1] < 10, f"{base[1]} -> {threads}")
    check("handles stay flat", base and handles - base[2] < 300, f"{base[2]} -> {handles}")


state = {}


def main():
    s = store.load_settings()
    s["keys"] = {"dictate": "ctrl+win", "dictate_screen": "ctrl+win+shift", "ask": "f8", "read": "f7"}
    s["capture_scope"] = "window"
    store.save_settings(s)
    target = subprocess.Popen([sys.executable, "-c", TARGET, str(OUT)])
    ready = threading.Event()
    import heyjet.__main__ as hm
    orig_load = hm.store.save_settings

    def driver():
        try:
            (stress if MODE == "stress" else scenarios)(ready)
        except Exception as e:
            check("harness", False, repr(e))
        finally:
            passed = sum(ok for _, ok, _ in results)
            print(f"\n{passed}/{len(results)} checks passed", flush=True)
            (HOME / "results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
            target.kill()
            os._exit(0 if passed == len(results) else 1)

    # hook into heyjet's start: know when it's ready, and how to apply settings like the UI does
    orig_start = hm.webview.start if hasattr(hm, "webview") else None
    import webview

    def start(func, *a, **kw):
        def wrapped():
            func()
            ui_apply = None
            import gc
            for o in gc.get_objects():
                if getattr(o, "__class__", None).__name__ == "Ui" and getattr(o, "on_settings", None):
                    ui_apply = o.on_settings
            state["apply"] = lambda s: (store.save_settings(s), ui_apply(s))
            threading.Thread(target=lambda: (time.sleep(20), ready.set()), daemon=True).start()
        threading.Thread(target=driver, daemon=True).start()
        return orig(wrapped, *a, **kw)
    orig = webview.start
    webview.start = start
    sys.argv = ["heyjet"]
    hm.main()


if __name__ == "__main__":
    main()
