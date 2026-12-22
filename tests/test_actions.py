import os

import pytest

from heyjet import actions


def test_plain_answers_have_no_action():
    assert actions.parse_reply("It is 5 pm.") == ("It is 5 pm.", None)
    assert actions.parse_reply('{"say": "Hi.", "action": null}') == ("Hi.", None)


def test_actions_are_parsed_and_validated():
    say, a = actions.parse_reply('{"say": "Opening YouTube.", "action": {"type": "open_url", "url": "youtube.com"}}')
    assert say == "Opening YouTube." and a == {"type": "open_url", "url": "https://youtube.com"}


@pytest.mark.parametrize("bad", [
    {"type": "run_command", "cmd": "del *"},                 # not on the list
    {"type": "open_url", "url": "file:///C:/Windows"},       # only web links
    {"type": "open_url", "url": "javascript:alert(1)"},
    {"type": "open_app"},                                    # missing field
    {"type": "save_note", "title": "x", "text": 5},
])
def test_anything_off_the_list_is_dropped(bad):
    import json
    say, a = actions.parse_reply(json.dumps({"say": "Sure.", "action": bad}))
    assert a is None and say == "Sure."


def test_descriptions_say_exactly_what_will_happen():
    assert actions.describe({"type": "open_url", "url": "https://youtube.com/watch"}) == "Open youtube.com"
    assert actions.describe({"type": "read_file", "query": "notes", "question": "?"}) == \
        "Find “notes” and send it to Claude"
    assert actions.describe({"type": "save_note", "title": "Groceries", "text": "-"}) == \
        "Save a note called “Groceries”"


def test_open_url_launches_the_browser():
    opened = []
    r = actions.run({"type": "open_url", "url": "https://youtube.com"}, launch=opened.append)
    assert opened == ["https://youtube.com"] and r["say"]


def test_pick_app_prefers_exact_then_prefix_then_close_names():
    apps = [("Spotify", "s"), ("Spotify Helper", "h"), ("Visual Studio Code", "c"), ("Notepad", "n")]
    assert actions.pick_app(apps, "spotify") == ("Spotify", "s")
    assert actions.pick_app(apps, "visual studio") == ("Visual Studio Code", "c")
    assert actions.pick_app(apps, "notpad") == ("Notepad", "n")
    assert actions.pick_app(apps, "photoshop") is None
    assert actions.pick_app(apps, "VS Code") == ("Visual Studio Code", "c")  # common nickname


def _tree(tmp_path):
    (tmp_path / "Documents" / "work").mkdir(parents=True)
    (tmp_path / "Documents" / "node_modules").mkdir()
    (tmp_path / "Documents" / "work" / "Resume 2026.pdf").write_bytes(b"%PDF")
    (tmp_path / "Documents" / "resume-old.docx").write_bytes(b"x")
    (tmp_path / "Documents" / "node_modules" / "resume.js").write_text("x")
    (tmp_path / "Documents" / "meeting notes.md").write_text(
        "We chose Friday.\nwifi password: hunter2\nShip on 3rd.", encoding="utf-8")
    return [tmp_path / "Documents"]


def test_find_files_matches_every_word_and_skips_junk_folders(tmp_path):
    found = actions.find_files("resume", _tree(tmp_path))
    names = sorted(os.path.basename(p) for p in found)
    assert names == ["Resume 2026.pdf", "resume-old.docx"]


def test_open_file_refuses_programs(tmp_path):
    exe = tmp_path / "setup.exe"
    exe.write_bytes(b"MZ")
    opened = []
    r = actions.run({"type": "open_file", "path": str(exe)}, launch=opened.append)
    assert opened == [] and "never programs" in r["say"]


def test_read_file_returns_the_text_with_secrets_hidden(tmp_path):
    r = actions.run({"type": "read_file", "query": "meeting notes", "question": "when do we ship?"},
                    roots=_tree(tmp_path))
    name, text = r["document"]
    assert name == "meeting notes.md"
    assert "Ship on 3rd." in text and "hunter2" not in text


def test_save_note_never_overwrites(tmp_path):
    for _ in range(2):
        r = actions.run({"type": "save_note", "title": "Groceries / list", "text": "- milk"}, notes_dir=tmp_path)
    files = sorted(p.name for p in tmp_path.iterdir())
    assert files == ["Groceries list (2).md", "Groceries list.md"]
    assert (tmp_path / "Groceries list.md").read_text(encoding="utf-8") == "- milk\n"
    assert "Groceries list (2)" in r["say"]
