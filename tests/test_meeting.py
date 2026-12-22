import numpy as np

from heyjet.meeting import Chunker, Meeting, transcript_text

RATE = 16000


def tone(seconds, level=0.2):
    return np.full(int(RATE * seconds), level, dtype=np.float32)


def quiet(seconds):
    return np.zeros(int(RATE * seconds), dtype=np.float32)


def test_chunker_cuts_at_a_pause_after_enough_speech():
    c = Chunker(RATE, min_s=3, max_s=20, pause_s=0.6)
    out = c.feed(tone(4), 0.0) + c.feed(quiet(1), 4.0) + c.feed(tone(2), 5.0)
    assert len(out) == 1
    start, audio = out[0]
    assert start == 0.0 and 4.5 <= len(audio) / RATE <= 5.0


def test_chunker_never_holds_more_than_max_seconds():
    c = Chunker(RATE, min_s=3, max_s=20, pause_s=0.6)
    out = []
    for i in range(50):
        out += c.feed(tone(0.5), i * 0.5)
    assert [round(len(a) / RATE) for _, a in out] == [20]


def test_chunker_flush_returns_the_rest_and_drops_pure_silence():
    c = Chunker(RATE, min_s=3, max_s=20, pause_s=0.6)
    c.feed(tone(1), 0.0)
    assert [len(a) / RATE for _, a in c.flush()] == [1.0]
    c.feed(quiet(5), 10.0)
    assert c.flush() == []


def test_transcript_is_merged_in_time_order_with_speakers():
    lines = [(65.0, "Others", "Can we ship Friday?"), (3.0, "Me", "Let's start."), (70.0, "Me", "Yes.")]
    assert transcript_text(lines) == ("[00:03] Me: Let's start.\n"
                                      "[01:05] Others: Can we ship Friday?\n"
                                      "[01:10] Me: Yes.")


class FakeTranscriber:
    def transcribe(self, audio, language="auto", vocabulary=()):
        return ("hello from " + ("me" if audio[0] > 0.15 else "them")), "en"


class FakeBrain:
    def __init__(self):
        self.calls = []

    def ask(self, mode, text, app, image=None, **kw):
        self.calls.append((mode, text, kw))
        return "## Summary\nWe said hello."


def test_a_meeting_becomes_a_saved_note_with_summary_and_transcript(tmp_path):
    # each source yields audio blocks; "Me" is louder so the fake transcriber can tell them apart
    sources = {"Me": lambda stop: iter([tone(4, 0.3), quiet(1)]),
               "Others": lambda stop: iter([quiet(2), tone(4, 0.1), quiet(1)])}
    brain = FakeBrain()
    m = Meeting(FakeTranscriber(), brain, sources=sources, notes_dir=tmp_path, open_note=lambda p: None)
    m.start()
    path = m.stop()
    text = path.read_text(encoding="utf-8")
    assert path.parent == tmp_path and path.name.startswith("Meeting ")
    assert "We said hello." in text
    assert "] Me: hello from me" in text and "] Others: hello from them" in text
    assert text.index("Me: hello") < text.index("Others: hello")  # Others spoke later
    mode, sent, _ = brain.calls[0]
    assert mode == "notes" and "Others: hello from them" in sent


def test_a_silent_meeting_saves_nothing(tmp_path):
    sources = {"Me": lambda stop: iter([quiet(3)]), "Others": lambda stop: iter([quiet(3)])}
    m = Meeting(FakeTranscriber(), FakeBrain(), sources=sources, notes_dir=tmp_path, open_note=lambda p: None)
    m.start()
    assert m.stop() is None and list(tmp_path.iterdir()) == []


def test_quitting_mid_meeting_saves_the_transcript_without_waiting_for_claude(tmp_path):
    sources = {"Me": lambda stop: iter([tone(4, 0.3), quiet(1)]), "Others": lambda stop: iter([quiet(1)])}
    brain = FakeBrain()
    m = Meeting(FakeTranscriber(), brain, sources=sources, notes_dir=tmp_path, open_note=lambda p: None)
    m.start()
    path = m.stop(summarize=False)
    assert brain.calls == [] and "Me: hello from me" in path.read_text(encoding="utf-8")
