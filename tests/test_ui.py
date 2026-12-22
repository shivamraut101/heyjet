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
