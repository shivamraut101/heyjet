import importlib
import json


def fresh_store(tmp_path, monkeypatch):
    monkeypatch.setenv("HEYJET_HOME", str(tmp_path))
    import heyjet.store as store
    return importlib.reload(store)


def test_settings_roundtrip_keeps_unknown_and_fills_missing(tmp_path, monkeypatch):
    store = fresh_store(tmp_path, monkeypatch)
    (tmp_path / "settings.json").write_text(json.dumps({"whisper_model": "base", "custom": 1}))
    s = store.load_settings()
    assert s["whisper_model"] == "base"
    assert s["custom"] == 1
    assert s["keys"]["dictate"] == "ctrl+win"
    s["language"] = "hi"
    store.save_settings(s)
    assert store.load_settings()["language"] == "hi"


def test_corrupt_settings_fall_back_to_defaults(tmp_path, monkeypatch):
    store = fresh_store(tmp_path, monkeypatch)
    (tmp_path / "settings.json").write_text("{not json")
    assert store.load_settings()["whisper_model"] == store.DEFAULTS["whisper_model"]


def test_defaults_are_not_mutated_by_callers(tmp_path, monkeypatch):
    store = fresh_store(tmp_path, monkeypatch)
    store.load_settings()["keys"]["dictate"] = "x"
    assert store.load_settings()["keys"]["dictate"] == "ctrl+win"


def test_history_newest_first_and_limited(tmp_path, monkeypatch):
    store = fresh_store(tmp_path, monkeypatch)
    for i in range(5):
        store.append_history({"text": str(i)})
    got = store.read_history(limit=3)
    assert [e["text"] for e in got] == ["4", "3", "2"]
    assert "ts" in got[0]


def test_privacy_log_newest_first(tmp_path, monkeypatch):
    store = fresh_store(tmp_path, monkeypatch)
    store.append_privacy({"app": "a"})
    store.append_privacy({"app": "b"})
    assert [e["app"] for e in store.read_privacy()] == ["b", "a"]
