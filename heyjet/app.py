"""The pipeline: key down -> listen (and look) -> key up -> transcribe -> Claude -> paste / speak."""
import re
import threading

import numpy as np
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from . import brain as brain_mod
from . import actions, privacy, vocab
from .stt import Live

ASK_MEMORY_SECONDS = 600   # a conversation ends after 10 minutes without a question
ASK_MEMORY_TURNS = 8
DRAFT_MODEL = "sonnet"     # writes the text when you ask "what should I write here?"
CARD_EARLIER_TURNS = 3
NEW_CHAT_RE = re.compile(r"^\s*new\s+(chat|topic|conversation)\b[\s,.!?:;-]*", re.I)
HOLD_MODES = ("dictate", "dictate_screen", "ask")
SCREEN_MODES = ("dictate_screen", "ask")


@dataclass
class Shot:
    jpeg: bytes | None
    app: str
    denied: str | None = None      # deny-list rule that blocked the capture
    redactions: int = 0            # -1: OCR unavailable
    masked: int = 0                # windows blacked out (desktop scope)
    selection: str | None = None   # text selected in the target window at key-down


class App:
    SHOT_WAIT = 5.0  # s to wait for a screenshot still being taken when the key is released
    FOLLOWUP_SECONDS = 60  # answering heyjet's question must come within this
    CONFIRM_SECONDS = 20  # a proposed action waits this long for the ask key to be tapped again
    SELECTION_LIMIT = 20_000  # characters of selected text that may be sent to Claude

    def __init__(self, *, ui, settings, recorder, transcriber, brain, voice, border, screen,
                 redact=privacy.redact, paste, read_selection, log=True, background=True):
        self.ui, self.settings = ui, settings
        self.recorder, self.transcriber, self.brain, self.voice = recorder, transcriber, brain, voice
        self.border, self.screen, self.redact = border, screen, redact
        self.paste, self.read_selection = paste, read_selection
        self.log, self.background = log, background
        self.paused = False
        self._busy = threading.Lock()
        self._mode: str | None = None
        self._t0 = 0.0
        self._shot: Shot | None = None
        self._shot_thread: threading.Thread | None = None
        self._asks: deque = deque(maxlen=ASK_MEMORY_TURNS)
        self._timing: dict = {}
        self._req = 0  # request generation: a late screenshot thread checks it before acting
        self.pending: dict | None = None  # an action or draft Claude proposed, waiting for confirmation
        self._followup: tuple | None = None  # (request, heyjet's question, when) for the next screen dictation
        self._live: Live | None = None    # transcribes finished sentences while the key is held
        self.run_action = actions.run

    # --- key events (called from the hotkey thread) ---------------------------
    def on_down(self, mode: str) -> None:
        if self.paused:
            return
        if mode == "read":
            if self.voice.speaking:
                self.voice.stop()
            else:
                self._run(self._read_aloud)
            return
        if mode not in HOLD_MODES:
            return
        if self.pending:
            p, self.pending = self.pending, None
            confirm_key = "dictate_screen" if "draft" in p else "ask"
            if mode == confirm_key and time.monotonic() - p["at"] < self.CONFIRM_SECONDS:
                self._run(self._do_action, p)  # this tap confirms; its key-up is ignored
                return  # any other key drops the proposal and does its own job
        if not self._busy.acquire(blocking=False):
            self.ui.state("notice", text="Still working on the last one…")
            return
        self._mode, self._t0, self._shot = mode, time.monotonic(), None
        self._req += 1
        if self.voice.speaking:
            self.voice.stop()
        try:
            self.recorder.start()
        except Exception as e:
            self._mode = None
            self._busy.release()
            self.ui.state("error", text=f"Microphone unavailable: {e}")
            return
        self._live, self._typed = None, []
        self._typing_live = mode == "dictate" and self._can_type_live()
        if hasattr(self.recorder, "snapshot"):
            self._live = Live(self.transcriber, self.settings.get("language", "auto"),
                              self.settings.get("vocabulary") or [],
                              on_piece=self._type_piece if self._typing_live else None,
                              on_preview=lambda text: self.ui.state("partial", text=text))
            if self.background:
                self._live.start(self.recorder.snapshot)
        target = self.screen.foreground()
        looking = mode in SCREEN_MODES
        self.ui.state("listening", mode=mode, screen=looking, app=target.title)
        if looking:
            # capture while the user is still talking: the screen they are looking at now
            if self.background:
                self._shot_thread = threading.Thread(target=self._take_shot, args=(target, self._req),
                                                     daemon=True)
                self._shot_thread.start()
            else:
                self._take_shot(target, self._req)

    def _can_type_live(self) -> bool:
        """"Type as I speak" pastes with Ctrl+V while you hold the key: with Ctrl, Win or Alt held
        down physically that would become another shortcut (Win+Ctrl+V), so only plain keys."""
        if not self.settings.get("live_typing"):
            return False
        from .hotkeys import parse
        try:
            mods, _ = parse(self.settings.get("keys", {}).get("dictate", ""))
        except ValueError:
            return False
        return not (mods & {"ctrl", "win", "alt"})

    def _type_piece(self, text: str) -> None:
        if self._mode != "dictate":  # switched to screen mode or cancelled: keep it for the end
            return
        text = vocab.apply(text, self.settings.get("replacements") or {})
        self.paste(text + " ")
        self._typed.append(text)

    def on_switch(self, mode: str) -> None:
        """A modifier was added mid-hold (ctrl+win, then shift): same recording, new mode."""
        if not self._mode or mode not in HOLD_MODES or mode == self._mode:
            return
        old, self._mode = self._mode, mode
        target = self.screen.foreground()
        looking = mode in SCREEN_MODES
        self.ui.state("listening", mode=mode, screen=looking, app=target.title)
        if looking and old not in SCREEN_MODES:
            if self.background:
                self._shot_thread = threading.Thread(target=self._take_shot, args=(target, self._req), daemon=True)
                self._shot_thread.start()
            else:
                self._take_shot(target, self._req)

    def on_cancel(self, mode: str) -> None:
        """The hold turned out to be a Windows shortcut (ctrl+win+right) or Esc: drop it quietly."""
        if mode != self._mode:
            return
        self._mode = None
        self._req += 1  # anything still capturing for this hold is ignored
        try:
            self.recorder.stop()
        except Exception:
            pass
        if self._live:
            self._live.finish(np.zeros(0, dtype=np.float32))
            self._live = None
        self._shot = None
        self.border.hide()
        self._busy.release()
        self.ui.state("idle")

    def on_up(self, mode: str) -> None:
        if mode != self._mode:
            return
        self._mode = None
        self._t_up = time.monotonic()
        try:
            audio = self.recorder.stop()
        except Exception as e:  # e.g. the mic was unplugged mid-hold
            if self._live:
                self._live.finish(np.zeros(0, dtype=np.float32))
                self._live = None
            self._req += 1
            self._shot = None
            self.border.hide()
            self._busy.release()
            self.ui.state("error", text=f"Microphone stopped working: {e}")
            return
        self._stop_ms = int((time.monotonic() - self._t_up) * 1000)
        self._run(self._process, mode, audio)

    def on_escape(self) -> None:
        if self.pending:
            self.confirm(False)
        else:
            self.stop_speaking()

    def confirm(self, yes: bool) -> None:
        """Do (or drop) the action Claude proposed: the ask key, Esc, or the card's buttons."""
        p, self.pending = self.pending, None
        if not p:
            return
        if yes and time.monotonic() - p["at"] < self.CONFIRM_SECONDS:
            self._run(self._do_action, p)
        else:
            self.ui.state("notice", text="Cancelled")

    def stop_speaking(self) -> bool:
        if self.voice.speaking:
            self.voice.stop()
            return True
        return False

    def _run(self, fn, *args):
        if self.background:
            threading.Thread(target=fn, args=args, daemon=True).start()
        else:
            fn(*args)

    # --- screen -----------------------------------------------------------------
    def _take_shot(self, target, req: int) -> None:
        s = self.settings
        current = lambda: req == self._req  # noqa: E731
        try:
            if s.get("capture_scope") == "desktop":
                if not current():
                    return
                self.border.show(self.screen.virtual_screen())
                img, rules = self.screen.capture_desktop(s["deny_list"])
                img, n = self.redact(img)
                sel = None if privacy.deny_rule(target.title, target.process, s["deny_list"]) else self._selection()
                if current():
                    self._shot = Shot(self.screen.to_jpeg(img), target.app, redactions=n, masked=len(rules),
                                      selection=sel)
                return
            rule = privacy.deny_rule(target.title, target.process, s["deny_list"])
            if rule:
                self._shot = Shot(None, target.app, denied=rule)
                self.ui.state("notice", text="Private window — screen not shared")
                return
            if not current():
                return
            self.border.show(target.rect)
            img, n = self.redact(self.screen.capture_window(target.hwnd))
            sel = self._selection()
            if current():
                self._shot = Shot(self.screen.to_jpeg(img), target.app, redactions=n, selection=sel)
        except Exception as e:
            if current():
                self.border.hide()
                self._shot = Shot(None, target.app)
                self.ui.state("notice", text=f"Couldn't see the screen ({type(e).__name__}) — text only")

    def _selection(self) -> str | None:
        """The selected text in the target window, unless it holds a secret."""
        try:
            text = self.read_selection()
        except Exception:
            return None
        if not text:
            return None
        text = text[: self.SELECTION_LIMIT]
        if any(privacy.find_secrets(line) for line in text.splitlines()):
            self.ui.state("notice", text="Your selection looks like a password or card — not shared")
            return None
        return text

    # --- pipeline -----------------------------------------------------------------
    def _process(self, mode: str, audio) -> None:
        s = self.settings
        try:
            if self._shot_thread:
                self._shot_thread.join(self.SHOT_WAIT)
                self._shot_thread = None
            if audio.size >= 8000 and not audio.any():
                # exact digital zeros: a virtual or muted device, not a quiet room
                self.ui.state("error", text="Your microphone sends no sound. Pick another one in Settings.")
                return
            self.ui.state("thinking", mode=mode)
            t = time.monotonic()
            live, self._live = self._live, None
            if live:
                raw, lang = live.finish(audio)  # only the part after the last pause is left
            else:
                raw, lang = self.transcriber.transcribe(audio, s.get("language", "auto"), s.get("vocabulary", []))
            self._timing = {"live": live is not None,"audio_s": round(audio.size / 16000, 2), "stt_ms": int((time.monotonic() - t) * 1000),
                            "stop_ms": getattr(self, "_stop_ms", 0),
                            "queue_ms": int((t - getattr(self, "_t_up", t)) * 1000)}
            if not raw:
                self.ui.state("idle")
                return
            if self._typed:  # "type as I speak": sentences are already at the cursor; add the rest
                self._finish_typed(live, raw)
                return
            raw = vocab.apply(raw, s.get("replacements") or {})
            if mode == "dictate" and self._remember(raw):
                return
            shot = self._shot if mode in SCREEN_MODES else None
            app_name = shot.app if shot else self.screen.foreground().app
            image = shot.jpeg if shot else None
            selection = shot.selection if shot else None
            if shot and self.log:
                from . import store
                store.append_privacy({"mode": mode, "app": shot.app, "sent": image is not None,
                                      "denied": shot.denied, "redactions": shot.redactions,
                                      "masked": shot.masked, "scope": s.get("capture_scope"),
                                      "selection_chars": len(selection or "")})
            if mode == "ask":
                self._ask(raw, app_name, image, selection)
            else:
                self._dictate(mode, raw, lang, app_name, image, selection)
        except Exception as e:  # never leave the pill stuck
            self.ui.state("error", text=str(e)[:160])
        finally:
            self._req += 1  # anything still capturing for this request is now ignored
            self.border.hide()
            self._shot = None
            self._busy.release()

    def _finish_typed(self, live, raw: str) -> None:
        reps = self.settings.get("replacements") or {}
        tail = vocab.apply(" ".join(live.parts[len(self._typed):]), reps)
        if tail:
            self.paste(tail)
        text = vocab.apply(raw, reps)
        ms = int((time.monotonic() - self._t0) * 1000)
        self._timing["release_to_paste_ms"] = int((time.monotonic() - getattr(self, "_t_up", self._t0)) * 1000)
        self.ui.state("done", mode="dictate", text=text, ms=ms)
        if self.log and self.settings.get("history", True):
            from . import store
            store.append_history({"mode": "dictate", "raw": raw, "text": text, "app": self.screen.foreground().app,
                                  "claude": False, "screen": False, "ms": ms, "typed_live": True, **self._timing})

    def _remember(self, raw: str) -> bool:
        """"remember <word>" / "remember <heard>, spelled <letters>": learn it, type nothing."""
        got = vocab.parse_remember(raw)
        if not got:
            return False
        word, heard = got
        vocab.learn(self.settings, [(heard, word)] if heard else [], words=[] if heard else [word])
        if self.log:
            from . import store
            store.save_settings(self.settings)
        self.ui.state("learned", text=f"Learned “{word}”" + (f" (you said “{heard}”)" if heard else ""))
        return True

    def _dictate(self, mode, raw, lang, app_name, image, selection=None) -> None:
        s = self.settings
        text = raw
        use_claude = (mode == "dictate_screen" or brain_mod.needs_claude(raw)
                      or (lang == "hi" and s.get("hindi_script") == "roman"))
        asked = raw
        if mode == "dictate_screen" and self._followup and time.monotonic() - self._followup[2] < self.FOLLOWUP_SECONDS:
            asked = f"{self._followup[0]}\n(heyjet asked: {self._followup[1]})\nTheir answer: {raw}"
        self._followup = None
        if use_claude:
            t = time.monotonic()
            try:
                text = self.brain.ask("dictate", asked, app_name, image, selection=selection,
                                      vocabulary=s.get("vocabulary") or [],
                                      about_me=s.get("about_me", "") if mode == "dictate_screen" else "",
                                      script=s.get("hindi_script", "roman")) or raw
            except brain_mod.BrainError:
                self.ui.state("notice", text="Claude unavailable — pasted raw text")
            self._timing["claude_ms"] = int((time.monotonic() - t) * 1000)
        kind, body = brain_mod.split_draft(text) if mode == "dictate_screen" else ("type", text)
        if kind == "draft":  # quality matters more than speed here: let the stronger model write it
            try:
                better = brain_mod.split_draft(self.brain.ask(
                    "dictate", asked, app_name, image, vocabulary=s.get("vocabulary") or [],
                    about_me=s.get("about_me", ""), script=s.get("hindi_script", "roman"), model=DRAFT_MODEL))
                if better[0] == "draft" and better[1]:
                    body = better[1]
            except brain_mod.BrainError:
                pass  # Haiku's draft is still good to offer
        if kind != "type":
            self._hold_draft(kind, body, asked, raw, app_name, image)
            return
        status = self.paste(text)
        if status == "clipboard":
            self.ui.state("notice", text="This app blocks typing — press Ctrl+V to paste")
        ms = int((time.monotonic() - self._t0) * 1000)
        self._timing["release_to_paste_ms"] = int((time.monotonic() - getattr(self, "_t_up", self._t0)) * 1000)
        self.ui.state("done", mode=mode, text=text, ms=ms)
        if self.log and s.get("history", True):
            from . import store
            store.append_history({"mode": mode, "raw": raw, "text": text, "app": app_name,
                                  "claude": use_claude, "screen": image is not None, "ms": ms,
                                  "edit": selection is not None,
                                  **self._timing})

    def _hold_draft(self, kind, body, asked, raw, app_name, image) -> None:
        """Text Claude wrote for you waits on a card; a question is spoken and your next
        dictate-with-screen answers it."""
        from .keyrules import friendly
        now = time.monotonic()
        if kind == "question":
            self._followup = (asked, body, now)
            self.ui.state("answer", question=raw, text=body, key=friendly(self.settings.get("keys", {}).get("dictate_screen", "")))
            self.voice.speak(body, self.settings)
        else:
            self.pending = {"draft": body, "app": app_name, "at": now}
            self.ui.state("confirm", question=raw, text=body, action="Type this for you?", go="Type it",
                          key=friendly(self.settings.get("keys", {}).get("dictate_screen", "")))
        if self.log and self.settings.get("history", True):
            from . import store
            store.append_history({"mode": "dictate_screen", "raw": raw, "text": body, "app": app_name,
                                  "claude": True, "screen": image is not None, kind: True})

    def _ask(self, question, app_name, image, selection=None) -> None:
        now = time.monotonic()
        m = NEW_CHAT_RE.match(question)
        if m:
            self._asks.clear()
            self.brain.end_chat()
            question = question[m.end():].strip()
            if not question:
                self.ui.state("notice", text="Started a new chat")
                return
        if self._asks and now - self._asks[-1][2] >= ASK_MEMORY_SECONDS:
            self._asks.clear()
            self.brain.end_chat()
        context = [(q, a) for q, a, _ in self._asks]
        try:
            answer = self.brain.ask("ask", question, app_name, image, context=context, selection=selection)
        except brain_mod.BrainError as e:
            self.ui.state("error", text=f"Claude unavailable: {e}")
            return
        say, action = actions.parse_reply(answer)
        say = say or answer
        if action:
            prepared = actions.prepare(action)  # e.g. read_file picks its file now, so you approve that file
            if prepared is None:
                action, say = None, f"I couldn't find a file named “{action.get('query', '')}”."
            else:
                action = prepared
        self._asks.append((question, say, now))
        if action:
            self.pending = {"action": action, "question": question, "app": app_name, "at": now}
            if action["type"] == "open_app" and self.background:  # the app list takes ~3 s to read
                threading.Thread(target=actions.start_apps, daemon=True).start()
            self.ui.state("confirm", question=question, text=say, action=actions.describe(action),
                          key=self._ask_key())
            answer = say
        else:
            answer = say
            self.ui.state("answer", question=question, text=answer,
                          earlier=[{"q": q, "a": a} for q, a in context[-CARD_EARLIER_TURNS:]],
                          key=self._ask_key())
            self.voice.speak(answer, self.settings)
        if self.log and self.settings.get("history", True):
            from . import store
            store.append_history({"mode": "ask", "raw": question, "text": answer, "app": app_name,
                                  "claude": True, "screen": image is not None})

    def _ask_key(self) -> str:
        from .keyrules import friendly
        return friendly(self.settings.get("keys", {}).get("ask", ""))

    def _do_action(self, p: dict) -> None:
        if "draft" in p:
            if self.paste(p["draft"]) == "clipboard":
                self.ui.state("notice", text="This app blocks typing — press Ctrl+V to paste")
            self.ui.state("done", mode="dictate_screen", text=p["draft"], ms=0)
            return
        if not self._busy.acquire(blocking=False):
            self.ui.state("notice", text="Still working on the last one…")
            return
        a = p["action"]
        try:
            self.ui.state("thinking", mode="ask")
            r = self.run_action(a)
            if "document" in r:
                name, text = r["document"]
                context = [(q, ans) for q, ans, _ in self._asks]
                try:
                    reply = self.brain.ask("ask", a["question"], p["app"], None, context=context,
                                           document=(name, text))
                except brain_mod.BrainError as e:
                    self.ui.state("error", text=f"Claude unavailable: {e}")
                    return
                say = actions.parse_reply(reply)[0] or reply
                self._asks.append((a["question"], say, time.monotonic()))
                self.ui.state("answer", question=f"{a['question']} ({name})", text=say, key=self._ask_key())
                self.voice.speak(say, self.settings)
                return
            say, files = r["say"], r.get("files") or []
            shown = say + "".join(f"\n{i}. {Path(f).name}" for i, f in enumerate(files, 1))
            remembered = say + "".join(f"\n{i}. {f}" for i, f in enumerate(files, 1))
            self._asks.append((f"(heyjet did: {actions.describe(a)})", remembered, time.monotonic()))
            self.ui.state("answer", question=actions.describe(a), text=shown, key=self._ask_key())
            self.voice.speak(say, self.settings)
        except Exception as e:
            self.ui.state("error", text=f"Couldn't do that: {e}"[:160])
        finally:
            self._busy.release()

    def _read_aloud(self) -> None:
        text = self.read_selection()
        if not text:
            self.ui.state("notice", text="Select some text first, then press the read key")
            return
        self.ui.state("reading", text=text[:120])
        self.voice.speak(text, self.settings)
