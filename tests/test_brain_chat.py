"""The ask key keeps one Claude session for a whole conversation; dictation never does."""
import json
import queue

from heyjet.brain import Brain


class FakeProc:
    def __init__(self, replies, usage):
        self.sent, self.killed, self._out = [], False, queue.Queue()
        self._replies, self._usage = replies, usage
        self.stdin, self.stdout = self, iter(self._out.get, None)

    def write(self, line):
        self.sent.append(json.loads(line))
        self._out.put(json.dumps({"type": "result", "result": self._replies.pop(0) if self._replies else "ok",
                                  "usage": self._usage}) + "\n")

    def flush(self):
        pass

    def poll(self):
        return 0 if self.killed else None

    def kill(self):
        self.killed = True
        self._out.put(None)


def brain(replies=(), usage=None):
    b = Brain()
    b.procs = []
    def spawn():
        p = FakeProc(list(replies), usage or {"input_tokens": 100})
        b.procs.append(p)
        return p
    b._spawn = spawn
    b.start = lambda: None  # no background spare in tests
    return b


def text(msg):
    return msg["message"]["content"][-1]["text"]


def test_a_conversation_stays_in_one_session():
    b = brain(["first", "second"])
    assert b.ask("ask", "what is this", "Chrome") == "first"
    assert b.ask("ask", "and that?", "Chrome", context=[("what is this", "first")]) == "second"
    assert len(b.procs) == 1 and not b.procs[0].killed
    assert len(b.procs[0].sent) == 2
    assert "Earlier in this conversation" not in text(b.procs[0].sent[1])  # Claude already has it


def test_dictation_is_still_one_request_per_process():
    b = brain()
    b.ask("dictate", "hi", "Notepad")
    b.ask("dictate", "hi", "Notepad")
    assert len(b.procs) == 2 and all(p.killed for p in b.procs)


def test_ending_the_chat_starts_a_fresh_session():
    b = brain()
    b.ask("ask", "one", "Chrome")
    b.end_chat()
    assert b.procs[0].killed
    b.ask("ask", "two", "Chrome")
    assert len(b.procs) == 2 and "Earlier in this conversation" not in text(b.procs[1].sent[0])


def test_a_long_conversation_is_compacted_into_a_summary():
    b = brain(["answer", "SUMMARY: they asked about the chart", "next"],
              usage={"input_tokens": 10, "cache_read_input_tokens": Brain.COMPACT_AT})
    b.ask("ask", "what is this chart", "Chrome")
    b.ask("ask", "and the axis?", "Chrome")
    first = b.procs[0]
    assert first.killed and "new session" in text(first.sent[1])
    assert "SUMMARY: they asked about the chart" in text(b.procs[1].sent[0])


def test_every_session_has_a_spending_cap_and_drafts_can_use_another_model():
    b = Brain()
    assert "--max-budget-usd" in b._cmd()
    assert b._cmd("sonnet")[b._cmd("sonnet").index("--model") + 1] == "sonnet"
    b2 = brain()
    models = []
    b2._spawn = lambda model=None: models.append(model) or FakeProc([], {"input_tokens": 1})
    b2.ask("dictate", "hi", "Chrome", model="sonnet")
    assert models == ["sonnet"]
