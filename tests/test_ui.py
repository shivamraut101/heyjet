import threading
import time

from heyjet.ui import LevelPump, friendly_app


def test_level_updates_never_block_the_audio_callback():
    sent, gate = [], threading.Event()

    def slow_send(v):  # a stalled GUI thread
        gate.wait(2)
        sent.append(v)

    pump = LevelPump(slow_send)
    t = time.perf_counter()
    for i in range(50):
        pump.set(i / 50)
    assert time.perf_counter() - t < 0.05
    gate.set()
    time.sleep(0.2)
    assert sent and sent[-1] == 49 / 50  # only the latest value matters
    pump.stop()


def test_friendly_app_names():
    assert friendly_app("Inbox - Gmail - Google Chrome") == "Gmail"
    assert friendly_app("main.py - heyjet - Visual Studio Code") == "Visual Studio Code"
    assert friendly_app("") == ""


def test_pill_survives_a_close_request_until_quit():
    # Alt+F4 or a stray WM_CLOSE used to destroy the pill for the rest of the session
    from heyjet.ui import Ui
    ui = Ui()
    assert ui.pill.events.closing.set() is True   # True = a handler cancelled the close
    ui.quitting = True
    assert ui.pill.events.closing.set() is False


def test_editing_a_history_entry_learns_the_fix_and_saves_the_edit(tmp_path, monkeypatch):
    import importlib
    monkeypatch.setenv("HEYJET_HOME", str(tmp_path))
    import heyjet.store as store
    importlib.reload(store)
    from heyjet.ui import Api
    store.append_history({"mode": "dictate", "raw": "open jet brains", "text": "Open jet brains."})
    store.append_history({"mode": "dictate", "raw": "other", "text": "Other."})
    ts = store.read_history()[1]["ts"]

    applied = []

    class FakeUi:
        on_settings = staticmethod(applied.append)

    learned = Api(FakeUi()).learn_edit(ts, "Open JetBrains.")
    assert learned == [{"heard": "jet brains", "meant": "JetBrains"}]
    assert [e["text"] for e in store.read_history()] == ["Other.", "Open JetBrains."]
    assert store.load_settings()["replacements"] == {"jet brains": "JetBrains"}
    assert applied and applied[0]["vocabulary"][-1] == "JetBrains"  # the running app gets it now
    monkeypatch.undo()
    importlib.reload(store)  # back to the real paths for later tests


def test_a_second_launch_asks_the_running_heyjet_to_open_its_window():
    import threading
    from heyjet.__main__ import listen_for_open, request_open
    opened = threading.Event()
    stop = listen_for_open(opened.set, name="Local\\heyjet-test-open")
    try:
        assert request_open(name="Local\\heyjet-test-open") is True
        assert opened.wait(2)
    finally:
        stop()
    assert request_open(name="Local\\heyjet-nobody-listening") is False


def test_start_menu_shortcut_runs_heyjet_from_where_it_is():
    import sys
    from pathlib import Path
    from heyjet.__main__ import shortcut_spec
    target, args, cwd, icon = shortcut_spec()
    assert Path(target).name.lower() in ("pythonw.exe", "heyjet.exe")
    assert "--open" in args and (getattr(sys, "frozen", False) or "-m heyjet" in args)
    assert (Path(cwd) / "heyjet" / "__main__.py").exists() and icon.endswith("heyjet.ico")


def _pill_dom(script, tmp_path):
    """Run pill.html in headless Edge with `script` appended and return the resulting DOM."""
    import pathlib, shutil, subprocess, pytest
    edge = shutil.which("msedge") or r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    if not pathlib.Path(edge).exists():
        pytest.skip("needs Microsoft Edge")
    ui_dir = pathlib.Path(__file__).parent.parent / "heyjet" / "ui"
    page = ui_dir / f"_test_pill_{tmp_path.name}.html"  # beside pill.html so its fonts resolve
    page.write_text((ui_dir / "pill.html").read_text(encoding="utf-8").replace(
        "</body>", f"<script>{script}</script></body>"), encoding="utf-8")
    try:
        out = subprocess.run([edge, "--headless=new", "--disable-gpu", f"--user-data-dir={tmp_path / 'edge'}",
                              "--dump-dom", page.as_uri()], capture_output=True, text=True, timeout=60)
        return out.stdout
    finally:
        page.unlink()


def test_live_words_show_while_the_mic_level_keeps_arriving(tmp_path):
    # the app sends the mic level many times a second; that used to hide every live preview
    dom = _pill_dom("heyjet.state('listening'); heyjet.state('level', {value: .5});"
                    "heyjet.state('partial', {text: \"Let's meet at six\"}); heyjet.state('level', {value: .4});",
                    tmp_path)
    import re
    shown = re.search(r'id="label"[^>]*>([^<]*)<', dom)
    assert shown and shown.group(1) == "Let's meet at six"


def test_the_pill_is_only_ever_found_in_heyjets_own_process():
    # a ghost window explorer.exe kept from a hung heyjet, titled "heyjet-pill", was being moved
    # instead of the real pill: blank pill on screen, real one never shown
    import ctypes
    from heyjet import win32
    assert ctypes.windll.user32.FindWindowW(None, "Program Manager")  # explorer's, always there
    assert win32.own_window("Program Manager") == 0
