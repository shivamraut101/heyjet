"""End-to-end check on a real desktop: runs heyjet, holds its keys, and *speaks* through the
speakers with Kokoro so the microphone hears it. Types only into a window this script creates.

    python scripts/e2e.py            (uses an isolated data dir; needs the Kokoro model once)

Speaker-to-mic audio is rough, so judge timings and plumbing here, not transcription quality.
"""
import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
HOME = Path(tempfile.mkdtemp(prefix="heyjet-e2e-"))
os.environ["HEYJET_HOME"] = str(HOME)

from heyjet import screen, store, win32  # noqa: E402
from heyjet.audio import list_microphones  # noqa: E402

REAL_MODELS = Path(os.environ["APPDATA"]) / "heyjet" / "models"
(HOME / "models").mkdir(parents=True)
for f in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
    try:
        os.link(REAL_MODELS / f, HOME / "models" / f)
    except OSError:
        shutil.copy(REAL_MODELS / f, HOME / "models" / f)

s = store.load_settings()
mic = os.environ.get("HEYJET_E2E_MIC") or next((m for m in list_microphones() if "Camo" not in m), "")
s["microphone"] = mic
store.save_settings(s)

import sounddevice as sd  # noqa: E402
from kokoro_onnx import Kokoro  # noqa: E402

k = Kokoro(str(HOME / "models/kokoro-v1.0.onnx"), str(HOME / "models/voices-v1.0.bin"))
say = {m: k.create(t, voice="am_michael", lang="en-us") for m, t in {
    "dictate": "Um, so let's meet tomorrow at five, no wait, six.",
    "ask": "What is written in this window?",
}.items()}

app = subprocess.Popen([sys.executable, "-m", "heyjet"], cwd=ROOT, env=os.environ.copy())
root = tk.Tk()
root.title("heyjet e2e target")
root.geometry("700x300+300+200")
text = tk.Text(root, font=("Segoe UI", 14))
text.pack(fill="both", expand=True)
text.insert("1.0", "Shipping checklist: update the README, tag v0.1, post the demo video.\n")


def pump(sec):
    end = time.time() + sec
    while time.time() < end:
        root.update()
        time.sleep(0.02)


def focus_target():
    root.deiconify(); root.lift(); root.attributes("-topmost", True)
    root.focus_force(); text.focus_force(); text.mark_set("insert", "end")
    pump(0.6)
    fg = screen.foreground()
    assert fg.title == "heyjet e2e target", f"refusing to send keys: foreground is {fg.title!r}"


def key(vk, up):
    raw = (win32.INPUT * 1)(win32.INPUT(type=1, u=win32._INPUTUNION(ki=win32.KEYBDINPUT(
        wVk=vk, dwFlags=win32.KEYEVENTF_KEYUP if up else 0))))
    win32.user32.SendInput(1, raw, ctypes.sizeof(win32.INPUT))


def hold(vk, clip):
    """Hold like a real keyboard: one key-down, then auto-repeat (heyjet treats a stop in
    the repeats as a missed key-up), then the key-up."""
    focus_target()
    key(vk, False)
    pump(0.3)
    sd.play(*clip)
    while sd.get_stream().active:
        key(vk, False)  # auto-repeat
        pump(0.033)
    pump(0.3)
    key(vk, True)


try:
    pump(25)  # models load
    hold(0x78, say["dictate"])
    pump(6)
    print("target window text:", repr(text.get("1.0", "end").strip()))
    hold(0x77, say["ask"])
    pump(10)
    for line in (HOME / "history.jsonl").read_text(encoding="utf-8").splitlines():
        print("history:", json.loads(line))
finally:
    app.kill()
    root.destroy()
