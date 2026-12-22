"""python -m heyjet  (use pythonw -m heyjet to run without a console window)"""
import argparse
import ctypes
import os
import sys
import threading
import time
from pathlib import Path

from . import screen  # sets per-monitor DPI awareness before any window exists
from . import store

STARTUP_DIR = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup"
STARTUP_FILE = STARTUP_DIR / "heyjet.vbs"


def set_start_with_windows(on: bool) -> None:
    if on:
        if getattr(sys, "frozen", False):  # heyjet.exe
            root, command = Path(sys.executable).parent, f'"""{sys.executable}"""'
        else:
            root = Path(__file__).resolve().parent.parent
            command = f'"""{Path(sys.executable).with_name("pythonw.exe")}"" -m heyjet"'
        STARTUP_FILE.write_text(
            'Set sh = CreateObject("WScript.Shell")\r\n'
            f'sh.CurrentDirectory = "{root}"\r\n'
            f'sh.Run {command}, 0\r\n', encoding="utf-8")
    else:
        STARTUP_FILE.unlink(missing_ok=True)


APP_ID = "heyjet.heyjet"


def set_app_id() -> None:
    """Our own taskbar identity: without it Windows groups the window under pythonw.exe and
    shows Python's icon instead of ours."""
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)


START_MENU_LINK = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/heyjet.lnk"


def shortcut_spec() -> tuple[str, str, str, str]:
    """(target, arguments, working folder, icon) for a shortcut that opens this copy of heyjet."""
    if getattr(sys, "frozen", False):  # heyjet.exe
        exe = Path(sys.executable)
        return str(exe), "--open", str(exe.parent), str(exe)
    root = Path(__file__).resolve().parent.parent
    return (str(Path(sys.executable).with_name("pythonw.exe")), "-m heyjet --open", str(root),
            str(Path(__file__).resolve().parent / "ui" / "heyjet.ico"))


def ensure_start_menu_shortcut() -> None:
    """So heyjet shows up in Windows search, however it was started (installer, exe, source)."""
    if START_MENU_LINK.exists():
        return
    import subprocess
    target, args, cwd, icon = shortcut_spec()
    q = lambda v: "'" + v.replace("'", "''") + "'"  # noqa: E731  PowerShell single-quoted string
    script = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({q(str(START_MENU_LINK))});"
              f"$s.TargetPath={q(target)};$s.Arguments={q(args)};$s.WorkingDirectory={q(cwd)};"
              f"$s.IconLocation={q(icon)};$s.Description='Hold a key and talk';$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=20, check=False)


def selftest() -> int:
    """Load every heavy part once and report; used to check a packaged build (heyjet.exe --selftest)."""
    checks = {}

    def check(name, fn):
        try:
            fn()
            checks[name] = "ok"
        except Exception as e:  # report every failure, not just the first
            checks[name] = f"FAILED: {type(e).__name__}: {e}"

    from PIL import Image
    check("ui files", lambda: (Path(__file__).parent / "ui" / "main.html").read_text(encoding="utf-8"))
    check("whisper", lambda: __import__("heyjet.stt", fromlist=["x"]).Transcriber("base").load())
    check("kokoro", lambda: __import__("heyjet.voice", fromlist=["x"]).Voice()._engine().create(
        "ok", voice="af_heart", speed=1.0, lang="en-us"))
    check("ocr", lambda: __import__("heyjet.privacy", fromlist=["x"]).ocr_lines(Image.new("RGB", (64, 32), "white")))
    check("microphones", lambda: __import__("heyjet.audio", fromlist=["x"]).list_microphones())
    check("meeting audio", lambda: __import__("soundcard").default_speaker())
    check("claude", lambda: __import__("heyjet.brain", fromlist=["x"]).Brain()._cmd())
    check("webview", lambda: __import__("webview"))
    check("tray", lambda: __import__("pystray"))
    for k, v in checks.items():
        print(f"{k:14} {v}", file=sys.stderr, flush=True)
    return 0 if all(v == "ok" for v in checks.values()) else 1


OPEN_EVENT = "Local\\heyjet-open"
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateEventW.restype = ctypes.c_void_p
_k32.OpenEventW.restype = ctypes.c_void_p
_k32.SetEvent.argtypes = _k32.CloseHandle.argtypes = (ctypes.c_void_p,)
_k32.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)


def listen_for_open(on_open, name: str = OPEN_EVENT):
    """The running heyjet waits on a named event; a second launch sets it to open the window."""
    handle = _k32.CreateEventW(None, False, False, name)
    alive = [True]

    def wait():
        while alive[0]:
            if _k32.WaitForSingleObject(handle, 500) == 0 and alive[0]:
                on_open()
    threading.Thread(target=wait, daemon=True, name="heyjet-open-listener").start()

    def stop():
        alive[0] = False
    return stop


def request_open(name: str = OPEN_EVENT) -> bool:
    handle = _k32.OpenEventW(0x0002, False, name)  # EVENT_MODIFY_STATE
    if not handle:
        return False
    _k32.SetEvent(handle)
    _k32.CloseHandle(handle)
    return True


def single_instance() -> bool:
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = ctypes.c_void_p
    single_instance.handle = k.CreateMutexW(None, False, "Local\\heyjet-single-instance")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def demo_pill(ui) -> None:
    time.sleep(1.5)
    import math
    steps = [("listening", {"mode": "dictate", "screen": False, "app": "Notepad"})]
    for name, data in steps:
        ui.state(name, **data)
    for i in range(70):
        ui.state("level", value=abs(math.sin(i / 3)) * 0.8)
        time.sleep(0.04)
    ui.state("thinking", mode="dictate"); time.sleep(1.8)
    ui.state("done", mode="dictate", text="Let's meet tomorrow at 6 at the cafe.", ms=900); time.sleep(2.2)
    ui.state("listening", mode="ask", screen=True, app="Inbox - Gmail - Google Chrome")
    for i in range(50):
        ui.state("level", value=abs(math.sin(i / 2.3)) * 0.7)
        time.sleep(0.04)
    ui.state("thinking", mode="ask"); time.sleep(1.5)
    ui.state("answer", question="what does this email want from me",
             text="Priya is asking you to confirm Friday's design review by end of day, and to bring the updated onboarding mockups.")
    ui.state("speaking", on=True); time.sleep(4)
    ui.state("speaking", on=False); time.sleep(6)
    ui.state("notice", text="Private window — screen not shared"); time.sleep(3)
    ui.state("error", text="Microphone unavailable: no input device"); time.sleep(4.5)
    ui.quit()


def main() -> None:
    parser = argparse.ArgumentParser(prog="heyjet")
    parser.add_argument("--demo-pill", action="store_true", help="cycle through every pill state")
    parser.add_argument("--open", action="store_true", help="open the main window on start")
    parser.add_argument("--selftest", action="store_true", help="load every part once, report, exit")
    args = parser.parse_args()
    if sys.stderr is None:  # pythonw: keep crashes somewhere we can read them
        store.DATA_DIR.mkdir(parents=True, exist_ok=True)
        sys.stderr = open(store.DATA_DIR / "heyjet.log", "a", encoding="utf-8", buffering=1)

    if args.selftest:
        sys.exit(selftest())
    set_app_id()
    if not args.demo_pill and not single_instance():
        if not request_open():  # the running heyjet opens its window
            ctypes.windll.user32.MessageBoxW(None, "heyjet is already running. Look for it in the tray.",
                                             "heyjet", 0x40)
        return

    import webview

    from .ui import Ui
    ui = Ui()

    if args.demo_pill:
        webview.start(lambda: demo_pill(ui), gui="edgechromium")
        return

    from . import output
    from .app import App
    from .audio import Recorder
    from .brain import Brain
    from .hotkeys import Hotkeys
    from .stt import Transcriber
    from .voice import Voice, have_model

    settings = store.load_settings()
    voice = Voice(on_state=lambda on: ui.state("speaking", on=on))
    recorder = Recorder(on_level=lambda v: ui.state("level", value=v), device=settings["microphone"])
    brain = Brain()
    border = screen.Border()
    app = App(ui=ui, settings=settings, recorder=recorder,
              transcriber=Transcriber(settings["whisper_model"]), brain=brain, voice=voice,
              border=border, screen=screen, paste=output.paste, read_selection=output.read_selection)
    hotkeys = Hotkeys(settings["keys"], app.on_down, app.on_up, on_escape=app.on_escape,
                      on_switch=app.on_switch, on_cancel=app.on_cancel)
    tray = None

    def load_models():
        try:
            ui.set_status("starting", "Loading speech recognition…")
            app.transcriber.load()
            if not have_model():
                ui.set_status("starting", "Downloading the voice model (340 MB, once)…")
            voice.load()
            ui.set_status("ready", "")
            from .keyrules import friendly
            key = friendly(app.settings["keys"]["dictate"])
            ui.state("notice", text=f"heyjet is ready. Hold {key} and talk.")
        except Exception as e:
            ui.set_status("error", f"Couldn't load models: {e}")

    def on_settings(s):
        old = app.settings
        app.settings = s
        hotkeys.set_bindings(s["keys"])
        recorder.device = s.get("microphone", "")
        if s.get("whisper_model") != old.get("whisper_model"):
            app.transcriber = Transcriber(s["whisper_model"])
            threading.Thread(target=load_models, daemon=True).start()
        if s.get("start_with_windows") != old.get("start_with_windows"):
            set_start_with_windows(bool(s.get("start_with_windows")))

    from .ui import LevelPump
    mic_test = {"rec": None}
    mic_levels = LevelPump(lambda v: ui.push_main("micLevel", v), fps=20)

    def on_mic_test(on):
        if mic_test["rec"]:
            mic_test["rec"].stop()
            mic_test["rec"] = None
        if on:
            r = Recorder(on_level=mic_levels.set, device=app.settings.get("microphone", ""))
            try:
                r.start()
                mic_test["rec"] = r
            except Exception as e:
                ui.push_main("micError", str(e))

    def on_pause(paused):
        app.paused = paused
        hotkeys.set_enabled(not paused)  # paused keys reach apps again (F9/F10 are debugger keys)
        if tray:
            from .ui import tray_icon_image
            tray.icon = tray_icon_image(paused, recording=bool(meeting["m"]))
        ui.push_main("paused", paused)

    ui.on_settings = on_settings
    ui.on_capture_key = lambda mode: hotkeys.capture_next(
        lambda name: ui.push_main("keyCaptured", {"mode": mode, "key": name}))
    ui.on_test_voice = lambda text: voice.speak(text, app.settings)
    ui.on_mic_test = on_mic_test
    ui.on_pause = on_pause
    ui.on_confirm = app.confirm

    meeting = {"m": None}

    def push_meeting(**st):
        ui.meeting_status = st
        ui.push_main("meeting", st)
        if tray:
            from .ui import tray_icon_image
            tray.icon = tray_icon_image(app.paused, recording=st.get("on", False))
            tray.title = "heyjet: recording a meeting" if st.get("on") else "heyjet"

    def on_meeting(on):
        from .meeting import Meeting
        if on and not meeting["m"]:
            m = Meeting(app.transcriber, brain, language=app.settings.get("language", "auto"),
                        mic_name=app.settings.get("microphone", ""))
            m.start()
            meeting["m"] = m
            push_meeting(on=True, since=m.started_at.timestamp())
            ui.state("notice", text="Recording meeting notes. Stop from the tray or heyjet.")
        elif not on and meeting["m"]:
            m, meeting["m"] = meeting["m"], None
            push_meeting(on=False, writing=True)

            def finish():
                ui.state("thinking", mode="notes")
                try:
                    path = m.stop()
                except Exception as e:
                    ui.state("error", text=f"Couldn't save meeting notes: {e}"[:160])
                    path = None
                else:
                    if path:
                        ui.state("done", mode="notes", text=f"Meeting notes saved: {path.name}", ms=0)
                    else:
                        ui.state("notice", text="Nothing was said, so no notes were saved")
                push_meeting(on=False, last=str(path) if path else "")
            threading.Thread(target=finish, daemon=True).start()

    ui.on_meeting = on_meeting

    # the tray key's light hops while someone is speaking: clockwise for you, anticlockwise for heyjet
    activity = {"who": None, "seeing": False}

    def on_activity(who, seeing):
        activity["who"], activity["seeing"] = who, seeing

    def animate_tray():
        from .brand import ANTICLOCKWISE, CLOCKWISE, tray_frames
        from .ui import tray_icon_image
        cache, i = {}, 0
        while True:
            who = activity["who"]
            if tray and who:
                seeing, rec = activity["seeing"], bool(meeting["m"])
                frames = cache.setdefault((who, seeing, rec), tray_frames(
                    CLOCKWISE if who == "you" else ANTICLOCKWISE, recording=rec, seeing=seeing))
                tray.icon = frames[i % len(frames)]
                i += 1
                time.sleep(0.1)
            else:
                if i and tray:  # back to the resting key
                    tray.icon = tray_icon_image(app.paused, recording=bool(meeting["m"]))
                i = 0
                time.sleep(0.15)

    ui.on_activity = on_activity
    threading.Thread(target=animate_tray, daemon=True, name="heyjet-tray-light").start()

    def quit_all(*_):
        if meeting["m"]:  # never lose a meeting: write its transcript before quitting
            m, meeting["m"] = meeting["m"], None
            try:
                m.stop(summarize=False)
            except Exception:
                pass
        for fn in (hotkeys.stop, voice.close, brain.close, border.close):
            try:
                fn()
            except Exception:
                pass
        if tray:
            tray.stop()
        ui.quit()

    def started():
        nonlocal tray
        import pystray

        from .ui import tray_icon_image
        hotkeys.start()
        listen_for_open(ui.open_main)
        brain.warm()
        tray = pystray.Icon("heyjet", tray_icon_image(), "heyjet", menu=pystray.Menu(
            pystray.MenuItem("Open heyjet", lambda *_: ui.open_main(), default=True),
            pystray.MenuItem(lambda item: "Stop meeting notes" if meeting["m"] else "Start meeting notes",
                             lambda *_: on_meeting(not meeting["m"])),
            pystray.MenuItem("Pause keys", lambda *_: on_pause(not app.paused),
                             checked=lambda item: app.paused),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", quit_all)))
        tray.run_detached()
        threading.Thread(target=load_models, daemon=True).start()
        threading.Thread(target=ensure_start_menu_shortcut, daemon=True).start()
        first_run = not store.SETTINGS.exists()
        if first_run:
            store.save_settings(app.settings)
        if args.open or first_run:
            ui.open_main()

    webview.start(started, gui="edgechromium", private_mode=False,
                  storage_path=str(store.DATA_DIR / "webview"))
    quit_all()


if __name__ == "__main__":
    main()
