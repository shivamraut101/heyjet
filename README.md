# heyjet

Hold a key and talk. heyjet types what you say into whatever app you're in, edits text you select, looks at your screen when you ask it to, answers out loud, does small jobs for you once you say yes, and writes your meeting notes.

It runs on Windows. Speech recognition ([faster-whisper](https://github.com/SYSTRAN/faster-whisper)) and the voice ([Kokoro](https://github.com/thewh1teagle/kokoro-onnx)) run on your PC. The thinking is done by `claude -p`, so it uses the Claude plan you're already signed in to. There's no API key and no account.

<p align="center">
  <img src="docs/screenshots/demo.gif" width="640" alt="heyjet's pill: dictating, pasting, seeing the screen, answering, and asking before it saves a note">
</p>

## Install

You need Windows 10 (2004+) or 11 and [Claude Code](https://docs.claude.com/en/docs/claude-code) signed in (`claude` works in a terminal). In PowerShell:

```powershell
irm https://raw.githubusercontent.com/shivamraut101/heyjet/main/install.ps1 | iex
```

It finds Python 3.11 to 3.13 (or installs 3.12 with winget), puts heyjet in `%LOCALAPPDATA%\heyjet` with its own environment, adds it to the Start menu and starts it. No admin rights. Run the same line again to update. The first start downloads the speech models (about 450 MB).

## The four keys

| Key | Hold or tap | What happens |
|---|---|---|
| **F9** | hold | **Dictate.** Speak, release, and clean text is pasted at your cursor. Filler words and "no wait, I meant…" corrections are handled. |
| **F10** | hold | **Dictate with screen.** Same, but Claude sees the window you're in, so names are spelled right and "reply saying Friday works" turns into the actual reply. **Select text first** and say "make this shorter" or "translate to Hindi": the selection is replaced. |
| **F8** | hold | **Ask.** Ask about what's on screen (or the text you selected); the answer is spoken by Kokoro and shown above the pill. It's a conversation: follow-ups remember up to 8 turns until 10 quiet minutes pass or you say "new chat". |
| **F7** | tap | **Read aloud.** Reads the selected text. Tap again or press Esc to stop. |

Every key can be changed in Settings. Bound keys are swallowed, so F10 never opens an app's menu bar.

## It can do things, after you say yes

Ask with F8 to "open YouTube", "open VS Code", "find my resume", "what did we decide in my meeting notes?" or "save a note called groceries with milk and eggs". Claude only *proposes* one action from a fixed list; the card shows exactly what will happen and nothing runs until you **tap F8 again** (or click *Do it*). Esc, any other key, or 20 seconds cancels.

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

- **A red border means heyjet is looking.** It surrounds exactly what is captured, from the moment you press F10 or F8 until Claude answers. The border itself is excluded from the capture.
- **Private windows are never captured.** This covers password managers, InPrivate and Incognito windows, sign-in prompts, and banking and payment apps, plus any words you add. With "whole desktop" capture, matching windows are blacked out.
- **Secrets are blacked out before anything leaves your PC.** Windows' built-in OCR finds card numbers (Luhn-checked), OTPs, CVVs, PAN, Aadhaar and account numbers, API keys (Anthropic/OpenAI, GitHub, AWS, Slack, Google, JWTs, private keys) and `password:` or `token:` lines, then covers them.
- **Screenshots are never saved.** They're downscaled to 1280 px, held in memory and sent once. The Privacy page lists when and where heyjet looked, and what it blocked or hid.

OCR redaction reads English script only; Hindi text on screen is not scanned for secrets.

## Run from source

```powershell
git clone https://github.com/shivamraut101/heyjet
cd heyjet
pip install -r requirements.txt
```

Then double-click **`heyjet.cmd`**, or run:

```powershell
pythonw -m heyjet          # no console window
python -m heyjet --open    # with a console, main window open
```

heyjet lives in the tray. Closing the window keeps it running; quit it from the tray menu. On first launch it downloads the Whisper `base` model (~150 MB) and the Kokoro voice model (~340 MB) into `%APPDATA%\heyjet`.

<img src="docs/screenshots/home.png" width="720" alt="Home: the four keys and your history">

## Settings worth knowing

<img src="docs/screenshots/settings.png" width="720" alt="Settings">

- **Microphone.** By default heyjet follows the Windows default input. If that's a virtual device (Camo, OBS, Voicemeeter) and its app is closed, heyjet will tell you it's getting silence; pick a real mic here. The meter moves when you speak.
- **Model.** heyjet transcribes each sentence while you're still talking, so on release only the last bit is left. *Fast* (Whisper `base`) leaves under a second; *Accurate* (`small`) is better for Hindi and accents but leaves 3 to 4 seconds on a 12-thread CPU.
- **Hindi and Hinglish.** Spoken Hindi can be written in Roman script (default) or देवनागरी. Spoken answers in Hindi always use Devanagari, because the Hindi voice reads that script.
- **Words to get right.** Names and jargon are passed to Whisper as hints and to Claude as spellings, next to the fixes heyjet has learned.

## How it works

```
key down ──► mic recording ──► Whisper on each finished sentence, while you talk
             (+ in F10/F8: deny-list check → red border → capture → OCR redaction → selected text)
key up   ──► Whisper on the rest ──► learned fixes ──► short & clean? paste it
                                                   └─► otherwise claude -p (warm) ──► paste, speak,
                                                                                    or propose an action
```

- **Claude stays warm.** A cold `claude -p` takes about 2.7 s just to start. heyjet keeps one already-started process waiting (`--input-format stream-json`, Haiku, no tools, no MCP, no settings, in an empty folder, so your own CLAUDE.md and hooks never leak in). Each request uses it once, and the next one starts at the same moment. A small warm-up at launch primes Anthropic's prompt cache.
- **Short phrases skip Claude.** If Whisper's text has 12 words or fewer, no fillers and no corrections, it's pasted directly.
- **Pasting is clipboard-safe.** Your clipboard text is restored afterwards. Apps running as administrator block simulated typing, so heyjet leaves the text on the clipboard and asks you to press Ctrl+V.

Measured on the author's laptop (12-thread CPU, no GPU), from releasing the key to the text appearing: **~1.8 s** without Claude and **~3.1 s** with Claude for a short sentence. For a 16-second dictation, transcribing while you talk cut Whisper's share from 2.0 s to 0.8 s.

| File | Job |
|---|---|
| `heyjet/app.py` | the pipeline and its states |
| `heyjet/actions.py` | the actions F8 may propose, and doing them |
| `heyjet/meeting.py` | meeting recording, live transcription, notes |
| `heyjet/vocab.py` | learned words and fixes |
| `heyjet/brain.py` | warm `claude -p` pool and prompts |
| `heyjet/stt.py`, `audio.py` | Whisper (also while you talk) and the microphone |
| `heyjet/voice.py` | Kokoro playback, sentence streaming |
| `heyjet/screen.py`, `privacy.py` | capture, red border, deny-list, OCR redaction |
| `heyjet/hotkeys.py` | low-level keyboard hook |
| `heyjet/output.py`, `win32.py` | paste, selection, the Win32 calls |
| `heyjet/ui.py`, `ui/` | pill, main window, tray |

## Development

```powershell
pip install pytest
python -m pytest                                   # unit tests
$env:HEYJET_DESKTOP_TESTS=1; python -m pytest      # + tests that drive real windows and keys
python scripts/e2e.py                              # full run: speaks through your speakers into the mic
python -m heyjet --demo-pill                       # cycle through every pill state
```

Design notes and every decision made along the way are in [`docs/superpowers/specs`](docs/superpowers/specs).

## License

MIT
