<p align="center">
  <img src="docs/brand/mark-animated.gif" width="112" alt="heyjet logo: a key being pressed, its light turning on">
</p>

<h1 align="center">heyjet</h1>

<p align="center"><b>Hold a key and talk.</b><br>
heyjet types what you say into any app, rewrites the text you select, looks at your screen when you ask,<br>
answers out loud, does small jobs once you say yes, and writes your meeting notes.</p>

<p align="center">
  <img src="docs/screenshots/demo.gif" width="640" alt="heyjet's pill: dictating, pasting, seeing the screen, answering, and asking before it saves a note">
</p>

heyjet runs on Windows. Speech recognition ([faster-whisper](https://github.com/SYSTRAN/faster-whisper)), the voice ([Kokoro](https://github.com/thewh1teagle/kokoro-onnx)), screen redaction (Windows' own OCR) and everything else run on your PC. Only the thinking goes out, through `claude -p`, so it uses the Claude plan you're already signed in to. There's no API key and no new account.

## Install

You need Windows 10 (2004+) or 11, and [Claude Code](https://docs.claude.com/en/docs/claude-code) signed in (`claude` works in a terminal). Pick whichever way suits you; both give you the same heyjet.

| | **A. One command** | **B. Build your own heyjet.exe** |
|---|---|---|
| How | In PowerShell: `irm https://raw.githubusercontent.com/shivamraut101/heyjet/main/install.ps1 \| iex` | `git clone https://github.com/shivamraut101/heyjet`, then `powershell -File heyjet\packaging\build_exe.ps1` |
| What you get | heyjet in `%LOCALAPPDATA%\heyjet` with its own Python, a Start menu entry | `dist\heyjet\heyjet.exe`: a self-contained app folder (about 310 MB) you can move anywhere, plus a zip of it |
| Needs | nothing; it installs Python 3.12 with winget if you don't have 3.11 to 3.13 | Python 3.11 to 3.13 and git, for building only; the finished app doesn't need Python |
| Updating | run the same command again | `git pull` and build again |
| Best for | most people | people who want a real app with its own name and icon in Task Manager and Start |

There's no prebuilt download on purpose: you build heyjet from code you can read, on your own PC, so there's no unsigned file from a stranger to trust. The build takes about 6 minutes and ends with a self-test of every part (speech recognition, voice, OCR, audio, Claude).

**Let Claude do it.** You already have Claude Code, so you can paste this into it instead:

```text
Clone https://github.com/shivamraut101/heyjet into my Documents folder, read its README,
then build heyjet.exe with packaging/build_exe.ps1. When the self-test passes, put a
"heyjet" shortcut to dist\heyjet\heyjet.exe in my Start menu and start it.
```

Or run it from source: `git clone https://github.com/shivamraut101/heyjet`, `pip install -r requirements.txt`, then double-click `heyjet.cmd` (or `pythonw -m heyjet`).

The first start downloads the speech models: Whisper `base` (about 150 MB) and the Kokoro voice (about 340 MB). heyjet lives in the tray; closing its window keeps it running.

## The four keys

| Action | Default (works on every keyboard) | Function-keys preset | What happens |
|---|---|---|---|
| **Dictate** | hold **Ctrl + Win** | hold **F9** | Speak, release, and clean text is pasted at your cursor. Filler words and "no wait, I meant…" corrections are handled. |
| **Dictate with screen** | hold **Ctrl + Win + Shift** | hold **F10** | Claude sees the window you're in, so names are spelled right and "reply saying Friday works" becomes the actual reply. **Select text first** and say "make this shorter" or "translate to Hindi": the selection is replaced. |
| **Ask** | hold **Alt + Win** | hold **F8** | Ask about your screen or the text you selected; the answer is spoken and shown above the pill. It's a conversation: up to 8 turns, until 10 quiet minutes pass or you say "new chat". It can also **do things** (below). |
| **Read aloud** | tap **Alt + Win + Shift** | tap **F7** | Reads the selected text. Tap again or press Esc to stop. |

Adding **Shift** while you hold Ctrl + Win switches to "with screen" without restarting. If you were really pressing a Windows shortcut (Ctrl + Win + → to switch desktops), heyjet steps aside, and letting go of Win never opens the Start menu. Esc cancels a hold.

**Choosing your own keys.** Settings has three presets (Ctrl + Win, Function keys, Caps Lock), and you can click any key and press whatever you like. heyjet checks every choice:

- **Refused, with the reason:** keys you type with (letters, numbers, Space, Enter, Tab, Backspace), Esc, a single Ctrl, Alt, Shift or Win on its own, everyday shortcuts (Ctrl + C, V, X, Z, A, S…, Alt + Tab, Alt + F4), and Windows' own shortcuts (Win + a letter; Win + H is Windows' voice typing; Ctrl + Alt + Delete).
- **Allowed, with a warning:** F1, F5, F11 and F12 (those keys stop doing their usual job in other apps), Caps Lock (it stops switching capitals), and holds of four keys (tiring for long dictation).
- **Two actions on one key** swap automatically.

Laptops: the Function-keys preset may need **Fn** held, because F9/F10 often change the screen brightness instead. Ctrl + Win never does.

## It can do things, after you say yes

Ask with F8 to "open YouTube", "open VS Code", "find my resume", "what did we decide in my meeting notes?" or "save a note called groceries with milk and eggs". Claude only *proposes* one action from a fixed list; the card shows exactly what will happen, and nothing runs until you **tap F8 again** (or click *Do it*). Esc, any other key, or 20 seconds cancels.

| Action | What heyjet does | Limits |
|---|---|---|
| Open a link | opens it in your browser | http and https only |
| Open an app | anything in your Start menu, Store apps too | |
| Find files | searches file names in Desktop, Documents, Downloads, OneDrive | read-only; say "open the second one" next |
| Open a file | opens a file it found for you | never programs or scripts |
| Read a file | sends one document to Claude to answer your question | text files and .docx, 50 KB, secret-looking lines hidden |
| Save a note | writes Markdown to `Documents\heyjet notes` | never overwrites |

Sending messages, deleting files and running commands are not on the list, and Claude is told so.

## Meeting notes

Click **Start** under Meeting notes on Home, or use the tray menu. heyjet records your mic as **Me** and everything your PC plays (Zoom, Meet, Teams…) as **Others**, and writes it down while the meeting runs. When you stop, Claude writes a summary, decisions and action items; the note and the full transcript open from `Documents\heyjet notes`. The tray icon shows a red dot while recording. Tell people you're recording, and wear headphones so the two sides don't mix.

## It learns your words

Fix a dictation in **History** (Edit, change the word, Save) and heyjet learns the swap, like "jet brains" → "JetBrains", if the two look alike. Or hold F9 and say **"remember Pixory, spelled P I X O R Y"**. Learned fixes are applied before anything is pasted, and every word is listed in Settings with a button to remove it.

## Your screen, on your terms

<img src="docs/screenshots/privacy.png" width="720" alt="The Privacy page">

- **A red border means heyjet is looking.** It surrounds exactly what is captured, from the moment you press F10 or F8 until Claude answers. Red is never used for anything else in heyjet.
- **Private windows are never captured.** Password managers, InPrivate and Incognito windows, sign-in prompts, banking and payment apps, plus any words you add. With "whole desktop" capture, matching windows are blacked out.
- **Secrets are blacked out before anything leaves your PC.** Windows' built-in OCR finds card numbers (Luhn-checked), OTPs, CVVs, PAN, Aadhaar and account numbers, API keys (Anthropic/OpenAI, GitHub, AWS, Slack, Google, JWTs, private keys) and `password:` or `token:` lines, then covers them. Windows OCR silently skips some text (testing found it can't read a card number like 4111 1111 1111 1111), so **any text-shaped area OCR couldn't read is blacked out too**: if heyjet can't check it, it doesn't send it. A selection that looks like a secret isn't sent either.
- **Screenshots are never saved.** They're downscaled, held in memory and sent once. The Privacy page lists when and where heyjet looked, and what it blocked or hid.

OCR redaction reads English script only; Hindi text on screen is not scanned for secrets.

<img src="docs/screenshots/home.png" width="720" alt="Home: the four keys, meeting notes and your history">

## Settings worth knowing

<img src="docs/screenshots/settings.png" width="720" alt="Settings">

- **Microphone.** heyjet follows the Windows default input unless you pick one. If that's a virtual device (Camo, OBS, Voicemeeter) and its app is closed, heyjet tells you it's getting silence.
- **Model.** heyjet writes down each sentence while you're still talking, so on release only the last bit is left. *Fast* (Whisper `base`) leaves under a second; *Accurate* (`small`) is better for Hindi and accents but leaves 3 to 4 seconds on a 12-thread CPU.
- **Your words, live.** While you hold the key, the pill shows what you've said so far, updated about once a second, then clean text is pasted when you let go. Turn on **Type as I speak** to have each finished sentence typed at your cursor while you're still talking instead (without Claude's clean-up for those sentences; works with plain keys like F9 or Caps Lock, not Ctrl + Win, because heyjet pastes with Ctrl+V).
- **Hindi and Hinglish.** Spoken Hindi is written in Roman script (default) or देवनागरी. Spoken answers in Hindi always use Devanagari, because the Hindi voice reads that script.
- **Words to get right.** Passed to Whisper as hints and to Claude as spellings, next to the fixes heyjet has learned.

---

# How heyjet works, in pictures

New here? Start with these. They're taken from the [interactive version](https://htmlpreview.github.io/?https://github.com/shivamraut101/heyjet/blob/main/docs/how-it-works/index.html) ([source](docs/how-it-works/index.html)), where you can click a key and watch its path light up.

**The map.** Each key's path through heyjet, one after another: F9, F10, F8, F7, then meeting notes. Everything except the dark box happens on your PC.

<img src="docs/how-it-works/map.gif" width="900" alt="The system map, lighting up the path of F9, F10, F8, F7 and meeting notes in turn">

**The light on the key.** How heyjet tells you what it's doing, without words.

<img src="docs/how-it-works/light.png" width="900" alt="The six states of the key's light">

**Dictation, step by step.** From pressing F9 to your words appearing, and which steps happen on your PC.

<img src="docs/how-it-works/dictate.png" width="900" alt="Dictation in five steps">

**Looking at your screen, privately.** The checks every screenshot passes before anything leaves your PC.

<img src="docs/how-it-works/screen.png" width="900" alt="The screen privacy pipeline">

**Questions and actions.** F8 is a conversation, and nothing runs until you say yes.

<img src="docs/how-it-works/ask.png" width="900" alt="Ask mode and the approval rule">

**Meeting notes.** Two recordings, written down while the meeting runs.

<img src="docs/how-it-works/meeting.png" width="900" alt="Meeting notes in five steps">

**Learning your words, Claude kept warm, and safe pasting.**

<img src="docs/how-it-works/words.png" width="900" alt="How heyjet learns your words">
<img src="docs/how-it-works/claude.png" width="900" alt="The warm claude -p process">
<img src="docs/how-it-works/paste.png" width="900" alt="Pasting without losing your clipboard">

**What runs at the same time** during one F10 dictation, from key-down to paste.

<img src="docs/how-it-works/threads.png" width="900" alt="Parallel lanes of one dictation">

---

# How heyjet works, in detail

Everything below is for the curious and for contributors. File names point into [`heyjet/`](heyjet).

## 1. The big picture

```mermaid
flowchart LR
  subgraph PC["Your PC"]
    K["Keyboard hook<br/>hotkeys.py"] --> A["App state machine<br/>app.py"]
    M["Microphone<br/>audio.py"] --> W["Whisper, local<br/>stt.py"]
    A --> M
    A --> S["Screen capture<br/>screen.py"]
    S --> P["Deny list + OCR redaction<br/>privacy.py"]
    W --> V["Learned fixes<br/>vocab.py"]
    V --> A
    A --> O["Paste / read selection<br/>output.py"]
    A --> X["Actions<br/>actions.py"]
    A --> T["Kokoro voice<br/>voice.py"]
    A --> U["Pill + main window + tray<br/>ui.py, ui/*.html"]
    MT["Meeting notes<br/>meeting.py"] --> W
    D[("%APPDATA%\heyjet<br/>store.py")]
    A --- D
  end
  subgraph Cloud["Anthropic, through your Claude plan"]
    C["claude -p<br/>Haiku, no tools"]
  end
  A -- "text, and a redacted screenshot<br/>only for F10 / F8" --> C
  P --> A
  MT -- "meeting transcript" --> C
```

The rule the design follows: **sound, screenshots and files stay on your PC unless a step needs Claude, and then only the minimum goes**: a transcript, a screenshot that has already been through the privacy filter, a selection that passed the secret check, or a single file you approved.

## 2. Processes and threads

heyjet is one Windows process (plus one waiting `claude` process). Nothing slow ever runs on a thread that something time-critical depends on.

| Thread | Owner | Job | Why it's separate |
|---|---|---|---|
| GUI (main) | pywebview / WinForms | pill, main window, JS ⇄ Python bridge | Windows UI must live on one thread |
| Keyboard hook | `hotkeys.py` | `WH_KEYBOARD_LL` callback: decide swallow or pass | Windows silently unhooks a hook that takes more than ~300 ms |
| Key dispatch | `hotkeys.py` | runs `on_down` / `on_up` handlers from a queue | keeps the hook callback instant |
| Stuck-key watchdog | `hotkeys.py` | ends a hold whose key-up never arrived | key-ups can be lost to admin windows or the lock screen |
| Audio callback | PortAudio (`sounddevice`) | appends 50 ms blocks, reports the level | must never wait, or audio (words) is dropped |
| Level pump | `ui.py` | forwards the latest mic level to the pill at ≤30 fps | the audio callback can't wait on the GUI |
| Live transcription | `stt.Live` | transcribes finished sentences while you hold the key | turns release-time work into talk-time work |
| Screenshot | `app.py` | captures and redacts at key-down | OCR takes ~100-300 ms; you're still talking |
| Processing | `app.py` | transcribe the tail → Claude → paste / speak | one request at a time (a lock) |
| Spare `claude` | `brain.py` (child process) | an already-started `claude -p` waiting on stdin | a cold start costs ~2.7 s |
| Voice | `voice.py` | Kokoro synthesis and playback, sentence by sentence | speech starts before the whole answer is synthesised |
| Meeting capture ×2 + worker | `meeting.py` | mic and loopback recording, then Whisper | a meeting can run for hours next to normal use |
| Tray | `pystray` | the tray icon and menu | its own message loop |

## 3. A dictation, step by step (F9)

```mermaid
sequenceDiagram
  actor You
  participant Hook as Keyboard hook
  participant App
  participant Mic
  participant Live as Whisper (live)
  participant Claude as claude -p (warm)
  participant Target as Your app
  You->>Hook: press F9
  Hook->>App: down("dictate") (F9 is swallowed)
  App->>Mic: start (16 kHz mono)
  App-->>You: pill: Listening + waveform
  loop every 0.3 s while you talk
    Live->>Mic: audio so far
    Live->>Live: at a 0.5 s pause after 4 s of new speech,<br/>transcribe the finished part
  end
  You->>Hook: release F9
  Hook->>App: up("dictate")
  App->>Live: finish: transcribe only the tail
  App->>App: apply learned fixes, check "remember …"
  alt long, fillers, corrections, or Hinglish in Roman script
    App->>Claude: clean this up (+ app name, your word list)
    Claude-->>App: clean text
  end
  App->>Target: clipboard + Ctrl+V, then restore your clipboard
  App-->>You: pill: ✓ the text
```

What decides whether Claude is used (`brain.needs_claude`): more than **12 words**, any filler or self-correction word ("um", "like", "no wait", "scratch that"…), Hindi that must be written in Roman script, any F10 dictation, or any selection to edit. Otherwise Whisper's text is pasted as is, which is the fastest path.

## 4. The keyboard hook

- A low-level hook (`WH_KEYBOARD_LL`) sees every key before any app. A bound key's down and up are **swallowed**, so the app you're typing in never sees F9/F10, and F10 never opens its menu bar.
- heyjet's own keystrokes (Ctrl+V to paste, Ctrl+Insert to copy a selection) carry a marker (`dwExtraInfo = 0x4A455400`) and pass straight through the hook.
- **Missed key-ups.** If you release the key while an admin window or the lock screen has focus, the hook never sees it. A held key auto-repeats every ~30 ms, but swallowed keys don't show up in `GetAsyncKeyState`, so the watchdog watches the repeats instead: once repeats are known to reach the hook, a gap of 0.35 s means the key is up.
- **Pause keys** lets every key through untouched, so F9/F10 work as debugger keys again.

## 5. Listening and speech recognition

- **Recording** (`audio.py`): WASAPI, 16 kHz mono float32, 50 ms blocks, capped at 5 minutes. A named mic is opened with Windows doing the resampling (`auto_convert`). If a recording is **exact digital zeros** (a virtual mic whose app is closed), you're told to pick another mic.
- **Whisper** (`stt.py`): `faster-whisper` on the CPU, int8, all cores, greedy decoding (`beam_size=1`, `temperature=0` so noisy audio never triggers slow re-decodes), Silero VAD to skip silence. Models are cached by Hugging Face in your user folder.
- **Language**: "Auto" lets Whisper guess but only chooses between **English and Hindi**; spoken Hindustani that Whisper calls Urdu is treated as Hindi.
- **Hallucinations**: Whisper's well-known inventions on near-silence ("Thank you.", "Thanks for watching!") are dropped.
- **Transcribing while you talk** (`stt.Live`): every 0.3 s it looks at the new audio; at the latest pause of ≥0.5 s that comes after ≥4 s of speech, it cuts inside the pause (never mid-word) and transcribes that piece in the background. The language found in the first piece is kept for the rest. On release only the tail is left: a 16.6 s dictation went from 2.0 s to 0.8 s of Whisper time after release, with identical text.
- **Your words** (`vocab.py`): your word list is Whisper's `initial_prompt`; learned fixes are whole-word, case-insensitive replacements applied right after Whisper.

## 6. Claude, kept warm

```mermaid
flowchart LR
  S1["spare claude -p<br/>started, idle on stdin"] -- "request arrives:<br/>take it" --> R["write one JSON message<br/>read until 'result'<br/>kill"]
  S1 -. "at the same moment" .-> S2["start the next spare"]
```

`brain.py` runs `claude -p --input-format stream-json --output-format stream-json --model haiku --tools "" --strict-mcp-config --setting-sources ""` with its own system prompt, in an **empty folder** (`%APPDATA%\heyjet\claude-cwd`). So:

- no tools and no MCP servers: Claude can only reply with text;
- none of your Claude Code settings, hooks or CLAUDE.md files apply;
- each process answers **one** request and is killed, so nothing carries over between requests unless heyjet sends it on purpose (the F8 conversation);
- a spare is recycled after 30 idle minutes, and one throwaway request at launch primes Anthropic's prompt cache (the first request after idle measured 2.4 s, warm ones 0.8 to 1.4 s).

The prompts live in `brain.py`:

| Prompt | Used for | Claude returns |
|---|---|---|
| `DICTATE` (+ `DICTATE_SCREEN`) | F9 / F10 | the text to paste |
| `EDIT` | F10 with a selection | the replacement for the selection (with worked examples so it makes only the asked change) |
| `ASK` | F8 | JSON: `{"say": …, "action": null or one action}` |
| `NOTES` | meeting notes | Markdown: summary, decisions, action items, open questions |

If `claude` can't start or fails, dictation **pastes Whisper's raw text** and tells you; nothing you said is lost.

## 7. Pasting without losing your clipboard

`output.paste`:

1. snapshot **every** clipboard format (text, images, rich text, files);
2. put the text on the clipboard, marked with the formats Windows uses to keep it **out of Win+V history and cloud sync**;
3. send Ctrl+V (tagged, so the hook lets it through);
4. 0.4 s later, put your clipboard back, but only if nothing else changed it meanwhile (checked with the clipboard sequence number).

Apps running as administrator ignore simulated keys from a normal app. heyjet detects that and leaves the text on the clipboard with a "press Ctrl+V" notice.

**Reading a selection** (F7, F10, F8) uses **Ctrl+Insert** rather than Ctrl+C: in a terminal with nothing selected, Ctrl+C would interrupt the running program.

## 8. The screen pipeline

```mermaid
flowchart TD
  K["F10 / F8 pressed"] --> F["foreground window"]
  F --> D{"title or app on the<br/>deny list?"}
  D -- yes --> N["not captured<br/>(logged as blocked)"]
  D -- no --> B["red border around it<br/>(excluded from captures)"]
  B --> C["PrintWindow, full content;<br/>if blank, screen grab with every<br/>window on top blacked out"]
  C --> O["Windows OCR → lines that look like<br/>cards, OTPs, PAN, Aadhaar, keys, passwords<br/>→ black boxes"]
  O --> J["JPEG, max 1280 px, in memory"]
  J --> SEL["selected text (Ctrl+Insert),<br/>dropped if it looks like a secret"]
  SEL --> CL["sent once to Claude with your words"]
  CL --> H["border hidden, image discarded,<br/>one line in the Privacy log"]
```

- The capture happens at **key-down**, while you talk, so it's ready when you release.
- **Whole-desktop** mode captures every monitor and blacks out each window that matches the deny list, including untitled windows of denied apps.
- heyjet's pill and border are excluded from capture (`WDA_EXCLUDEFROMCAPTURE`), so they never appear in what Claude sees.
- If OCR is unavailable, the screenshot is still sent but the Privacy log says nothing could be blacked out.
- A screenshot that finishes after its request has ended is thrown away, never sent with the next one.

## 9. Ask mode, conversations and actions

- The last 8 question/answer pairs are sent with each new F8 question; 10 minutes without a question, or saying "new chat" / "new topic", starts over.
- Claude replies in JSON. Anything that isn't valid, or any action that isn't on the list with the right fields, is ignored and only the answer is spoken. Web links are forced to http(s); programs and scripts are never opened.

```mermaid
stateDiagram-v2
  [*] --> Proposed: Claude suggests an action
  Proposed --> Running: tap F8 again / click Do it (within 20 s)
  Proposed --> Cancelled: Esc / Cancel / any other key
  Proposed --> Cancelled: 20 s pass
  Running --> Answered: result spoken and shown
  Running --> AskedAgain: read_file: document + question go to Claude
  AskedAgain --> Answered
  Answered --> [*]
  Cancelled --> [*]
```

Files found by "find my resume" are added to the conversation with their full paths, which is how "open the second one" works next.

## 10. The voice

Kokoro (`kokoro-onnx`, 82M parameters, CPU) speaks answers and read-aloud text. Text is split into sentences; each sentence is synthesised while the previous one plays, so speech starts quickly. English uses `af_heart`, Hindi `hf_alpha` (changeable in Settings). Esc or the read key stops it. The voice model (about 340 MB) is downloaded once into `%APPDATA%\heyjet\models`.

## 11. Meeting notes

```mermaid
flowchart LR
  MIC["your mic<br/>'Me'"] --> C1["chunker"]
  LB["speaker loopback<br/>'Others'"] --> C2["chunker"]
  C1 --> Q["queue"]
  C2 --> Q
  Q --> W["Whisper worker"]
  W --> L["timed lines"]
  L -- "Stop" --> CL["Claude: notes"]
  CL --> F["Documents\heyjet notes\<br/>Meeting YYYY-MM-DD HHMM.md"]
```

- Two capture threads record 0.5 s blocks through `soundcard` (the speaker side uses WASAPI loopback).
- Each **chunker** cuts its stream at the first 0.6 s pause after 3 s of sound (never longer than 20 s) and drops pieces without real sound, so silence costs nothing.
- One worker transcribes pieces as they arrive, sharing Whisper with dictation (one job at a time), so stopping only waits for the last piece and Claude.
- Lines are ordered by time; a quiet loopback stream (which delivers nothing while the PC is silent) is kept in order by the wall clock.
- Quitting heyjet mid-meeting saves the transcript straight away, without waiting for Claude.

## 12. Learning words

When you edit a dictation in History, `vocab.learn_from_edit` diffs the old and new text word by word:

- any change bigger than **4 words** means you rewrote it: nothing is learned;
- each swapped phrase is learned only if the two look alike (≥50% letter similarity), so "jet brains" → "JetBrains" and "teh" → "the" are learned, but "see you" → "meet" isn't;
- the correct form is added to your word list.

"remember X" adds a word; "remember X, spelled P I X O R Y" also learns that what you said sounded like "X".

## 13. The windows

- **The pill** is a frameless WebView2 window that is never truly hidden (WebView2 stops painting when WinForms hides it), so it's parked off-screen and moved into place with `SWP_NOACTIVATE`: it never takes focus from the app you're typing in. It has no taskbar button, Windows 11 rounded corners, sizes itself to its content, and refuses to close unless heyjet quits.
- **The main window** (Home, Settings, Privacy) hides to the tray on close and gives focus back to where you were.
- **The bridge**: the pages call Python as `window.pywebview.api.*`; Python pushes events back with `heyjetEvent(name, data)`.
- **The tray**: open, start/stop meeting notes, pause keys, quit. The key's light turns red while recording, and the key goes grey while paused.
- **The look** (`brand.py`, full rules in the [brand guide](docs/brand/README.md)): the mark is **the Held Key**. You summon heyjet by holding a key, so the logo is that key, pressed, with its light on. The light carries state wherever the mark appears: it circles clockwise while you speak (following your voice), anticlockwise while heyjet speaks, red while it looks at your screen or records, grey when paused. Volt blue `#3D5AFE`, white and ink `#0E0F13`; Archivo (bundled) for the wordmark, headings and keycaps, Segoe UI for reading; red `#FF3B30` means seeing your screen or recording.

## 14. What's stored, and where

| Where | What | Notes |
|---|---|---|
| `%APPDATA%\heyjet\settings.json` | your settings, word list, learned fixes | written atomically |
| `%APPDATA%\heyjet\history.jsonl` | what you dictated and asked, with timings | only on this PC; can be turned off or cleared |
| `%APPDATA%\heyjet\privacy.jsonl` | when and where heyjet looked, what it blocked or hid | never the image |
| `%APPDATA%\heyjet\models\` | Kokoro voice model | |
| `%APPDATA%\heyjet\heyjet.log` | errors | |
| `%USERPROFILE%\.cache\huggingface\` | Whisper models | shared with other faster-whisper apps |
| `Documents\heyjet notes\` | notes you asked for, meeting notes | plain Markdown |

## 15. Timings

Measured on the author's laptop (12-thread Intel CPU, no GPU):

| Step | Time |
|---|---|
| Release → text pasted, short sentence, no Claude | ~1.8 s |
| Release → text pasted, with Claude | ~3.1 s |
| Whisper `base` after release, 16.6 s dictation (live vs all at once) | 0.8 s vs 2.0 s |
| Whisper `small` after release, same clip | 3.7 s vs 7.0 s |
| Warm Claude request (Haiku) | 0.8-1.4 s |
| Cold `claude -p` start (what the warm spare avoids) | ~2.7 s |
| Stopping meeting notes (transcript already done) | ~3 s, mostly Claude |

## 16. When something goes wrong

| Situation | What heyjet does |
|---|---|
| Mic sends exact silence | "Your microphone sends no sound. Pick another one in Settings." |
| Mic unplugged mid-hold | stops cleanly with an error; the next key press works |
| `claude` missing or failing | pastes Whisper's raw text and says Claude was unavailable |
| Target app runs as admin | leaves the text on the clipboard: "press Ctrl+V" |
| Key-up lost | the auto-repeat watchdog ends the hold |
| Window on the deny list | not captured; answered from your words only |
| OCR unavailable | screenshot sent, flagged in the Privacy log |
| Selection looks like a secret | not sent |
| Action ignored for 20 s | cancelled |
| heyjet quits mid-meeting | transcript saved without the summary |
| Pill gets a close message | refuses; it only closes when heyjet quits |

## 17. Building and testing

```powershell
pip install pytest
python -m pytest                                   # unit tests
$env:HEYJET_DESKTOP_TESTS=1; python -m pytest      # + tests that drive real windows, keys and the clipboard
python scripts/e2e.py                              # full run: speaks through your speakers into the mic
python -m heyjet --demo-pill                       # every pill state
python -m heyjet --selftest                        # load Whisper, Kokoro, OCR, audio, Claude CLI; report
powershell -File packaging\build_exe.ps1           # build dist\heyjet-windows-x64.zip (runs --selftest on it)
```

Desktop tests only ever type into windows they create, and skip themselves if Windows won't give those windows focus.

| File | Job |
|---|---|
| `heyjet/__main__.py` | start-up, wiring, tray, meeting control, `--selftest` |
| `heyjet/app.py` | the state machine: keys → listen/look → transcribe → Claude → paste/speak/act |
| `heyjet/hotkeys.py` | low-level keyboard hook, swallowing, stuck-key watchdog |
| `heyjet/audio.py`, `stt.py` | microphone, Whisper, transcribing while you talk |
| `heyjet/brain.py` | warm `claude -p`, prompts |
| `heyjet/screen.py`, `privacy.py` | capture, red border, deny list, OCR redaction |
| `heyjet/output.py`, `win32.py` | paste, selection, clipboard, Win32 calls |
| `heyjet/actions.py` | what F8 may do, and doing it |
| `heyjet/meeting.py` | meeting recording, chunking, notes |
| `heyjet/vocab.py` | learned words and fixes |
| `heyjet/voice.py` | Kokoro playback |
| `heyjet/ui.py`, `ui/` | pill, main window, tray, the JS bridge |
| `heyjet/brand.py` | colours and the mark (icon, tray) |
| `install.ps1`, `packaging/` | one-command installer, heyjet.exe build |

Design notes and the decisions made along the way: [`docs/superpowers/specs`](docs/superpowers/specs). The latest test plan and report (what was tried, what broke, what was fixed): [`docs/testing`](docs/testing). The story of how heyjet was built: [`docs/journey.md`](docs/journey.md).

## License

MIT. Archivo is under the SIL Open Font License ([`heyjet/ui/fonts/OFL.txt`](heyjet/ui/fonts/OFL.txt)).
