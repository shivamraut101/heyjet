# heyjet — design

Date: 2026-12-22 · Status: approved by owner ("start building") before leaving; calls marked **(call)** were made by the builder while the owner was away.

## Intent
A personal, open-source, Windows voice assistant in the spirit of Wispr Flow (dictation that lands as clean text in any app) and ChatGPT's Sky (an assistant that can see your screen). The "brain" is the locally installed `claude -p`, so it runs on the owner's existing Claude plan with no API key. Everything else is local: Whisper for speech-to-text, Kokoro for the voice.

## Goals
1. **Dictate**: hold a key, speak, release → cleaned text is pasted at the cursor in any app.
2. **Dictate with screen**: same, but Claude also sees the active window (spell names right, reply in context).
3. **Ask**: hold a key, ask about what's on screen → Claude answers *out loud* (Kokoro) and in a small card.
4. **Read aloud**: select text, press a key → Kokoro reads it.
5. **Visible, safe screen access**: a red border surrounds exactly what is being captured, for as long as Claude is looking; sensitive windows and secrets are filtered before anything leaves the machine.
6. Polished UI: a floating status pill, a main window (home/history, settings, privacy log).

## Non-goals
macOS/Linux, multi-user, cloud sync, an API-key mode, agentic actions (clicking/typing on the user's behalf beyond pasting), wake word.

## Anti-goals (fails even if it "works")
- A screenshot leaves the machine without the red border showing, or from a window the privacy filter should have blocked.
- Dictation feels slower than typing (target: < 1.5 s release-to-paste for short phrases, < 3 s with Claude).
- The owner's Claude Code plugins/hooks/CLAUDE.md leak into cleanup output.
- Generic "AI slop" UI (purple gradients, glassmorphism everywhere, emoji icons).

## Key findings (spiked 2026-12-22)
- `claude -p --input-format stream-json --output-format stream-json --verbose --model haiku --tools "" --strict-mcp-config --setting-sources "" --system-prompt …` gives a clean, hook-free session.
- Cold process: ~2.7 s startup + ~2 s answer. A **pre-warmed** process answers a text+screenshot message in **1.7 s**.
- Image content blocks (base64 JPEG) work over stream-json input.

## Approaches considered
| Approach | Trade-off | Picked |
|---|---|---|
| **Python + pywebview (HTML/CSS UI)** | One process; Whisper/Kokoro/Claude in-process; good-looking UI via web tech; WebView2 already on Windows 11 | ✅ owner's pick |
| Tauri + Python sidecar | Most native/small, but two programs + IPC + packaging | ✗ |
| Fresh `claude -p` per request | Simple, but +2.7 s every time | ✗ |
| One long-lived `claude -p` session | Fast, but context grows forever and earlier dictations bleed into later ones | ✗ |
| **Warm spare**: always keep one idle, already-started `claude -p`; use it for exactly one request, then start the next spare | Fast and stateless | ✅ **(call)** |

## Architecture
```
heyjet/
  __main__.py   entry: python -m heyjet
  app.py        state machine + wiring (idle → listening → thinking → done/error)
  hotkeys.py    global hold/press keys (WH_KEYBOARD_LL via ctypes, suppressing)
  audio.py      mic capture + live level for the waveform (sounddevice)
  stt.py        faster-whisper, model preloaded
  brain.py      warm-spare claude -p pool, prompts per mode
  screen.py     active-window rect, capture, red border overlay (ctypes win32)
  privacy.py    window deny-list + OCR secret redaction
  voice.py      Kokoro (kokoro-onnx) playback, stoppable
  output.py     clipboard-preserving paste, read selection
  store.py      settings.json, history.jsonl, privacy.jsonl in %APPDATA%\heyjet
  ui/           pill.html, main.html, css, js
tests/          plain asserts (pytest-compatible)
```
Threads: pywebview owns the main thread; hotkeys and the pipeline run on worker threads; UI updates go through `window.evaluate_js`, UI → Python through `js_api`.

### Modes and default keys (all rebindable in Settings) **(call)**
| Mode | Key | Behaviour |
|---|---|---|
| Dictate | hold **F9** | record → Whisper → (Claude if needed) → paste |
| Dictate + screen | hold **F10** | as above + active-window screenshot |
| Ask | hold **F8** | record question + screenshot → Claude answer → speak + card |
| Read aloud | tap **F7** | copy selection → speak; tap again or **Esc** stops |

### Speech-to-text
faster-whisper `small`, CPU int8, VAD on, language auto (English/Hindi/Hinglish). Owner's custom vocabulary is fed as `initial_prompt`. Model choice (`base`/`small`) in Settings. **(call)**

### Claude cleanup
- Skip Claude when the transcript is short (≤ 12 words), has no filler words and no self-correction cue ("no wait", "I mean", "actually", "scratch that") → paste Whisper text directly. **(call)**
- Prompt includes active app name/window title so tone fits (email vs chat vs code).
- Output must be the text only; responses are trimmed of quotes/preambles defensively.
- Hindi output script setting: Roman (Hinglish) or Devanagari. **(call: default Roman)**

### Screen capture + security (owner requirement)
1. **Scope**: active window by default; "whole desktop" option in Settings.
2. **Deny-list** (window title / process name, editable): password managers (1Password, Bitwarden, KeePass, LastPass, Dashlane, Proton Pass), InPrivate/Incognito windows, Windows Security / credential prompts, banking & payments keywords (bank, netbanking, paypal, paytm, phonepe, razorpay, stripe dashboard). Match → no screenshot; pill shows "Private window — screen not shared"; the request continues text-only.
3. **Redaction**: Windows' built-in OCR (WinRT `Windows.Media.Ocr`) finds text; lines matching secret patterns are blacked out before encoding: card numbers (Luhn), Aadhaar (12 digits), PAN, IFSC-adjacent account numbers, OTP/verification codes near those words, API keys (`sk-`, `ghp_`, `github_pat_`, `AKIA`, `xox`, JWT `eyJ…`), private-key headers, lines containing "password"/"passcode". If OCR is unavailable, capture still respects the deny-list and the privacy log notes "redaction unavailable".
4. **Red border**: four topmost, click-through, non-activating red bars around the captured rect, shown from capture until Claude's answer arrives. Excluded from screenshots via `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)` (also applied to the pill).
5. Screenshots live only in memory, downscaled to ≤ 1280 px JPEG; never written to disk. Privacy log stores metadata only (time, app, title, blocked/redacted count).

### Voice
kokoro-onnx (`kokoro-v1.0.onnx` + `voices-v1.0.bin`, downloaded on first use to `%APPDATA%\heyjet\models`). Voice per language: English `af_heart`, Hindi `hf_alpha` (owner has hf_alpha/hf_beta/hm_omega/hm_psi samples). Ask-mode prompts ask Claude for short, speakable answers.

### UI
- **Pill**: small frameless always-on-top bar, bottom-centre, never steals focus. States: listening (live waveform), thinking, screen-on indicator, done (text preview), error, private-window notice. Hidden when idle.
- **Main window** (tray icon → open): Home (recent history, copy, simple stats), Settings (keys, model, voice, language/script, capture scope, deny-list, history on/off), Privacy (log of every screen share).
- Visual direction chosen during build with the frontend-design skill; must not look templated.

## Builder-check resolutions (all **(call)**, owner away)
1. **Dictate + screen output**: clean up the dictation using the screen as context; if the utterance is an instruction to write something ("reply saying yes, Friday works"), write that text in the right register instead. The ≤ 12-word skip rule never applies in screen mode.
2. **Whole-desktop scope**: every visible top-level window is checked against the deny-list; denied windows are blacked out in the capture (not just the active one).
3. **Ask follow-ups**: still one request per process, but the last 2 Q&A pairs from the past 3 minutes are included as text context, so "and what about the second one?" works.
4. **Hindi**: dictation default stays Roman (Hinglish); a Hindi-detected transcript with Roman output always goes through Claude. Ask answers that will be *spoken* in Hindi are requested in Devanagari (Kokoro's Hindi voice needs it).
5. **Delivery**: run from source (`pythonw -m heyjet`, plus `heyjet.cmd`); "start with Windows" toggle writes a shortcut in the Startup folder. No PyInstaller.
6. **Hotkeys**: own `WH_KEYBOARD_LL` hook via ctypes (not the `keyboard` lib); bound keys are **suppressed** so F10 never opens menus and F7 never toggles caret browsing.
7. **Elevated target window**: simulated Ctrl+V is blocked by Windows; if the foreground process can't be opened (elevated), text is left on the clipboard and the pill says "Press Ctrl+V".
8. **Pill**: opaque rounded window (SetWindowRgn) with `WS_EX_NOACTIVATE|WS_EX_TOOLWINDOW` applied to its handle; no reliance on WebView2 transparency.
9. **Window capture**: `PrintWindow(PW_RENDERFULLCONTENT)` so overlapping windows don't leak in; falls back to a screen-rect grab if the result is blank.
10. **Whisper model**: measured on this machine during Task 3; default chosen from that.
11. OCR redaction is English-script only (only en-US/en-GB OCR packs installed); documented in the privacy page.

## Constraints
Windows 11, Python 3.13, CPU only (no NVIDIA GPU), `claude` CLI logged in. Open source (MIT).

## Left to the builder
Exact visuals, file layout inside `ui/`, error copy, tray library choice, first-run model download UX.
