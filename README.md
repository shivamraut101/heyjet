# heyjet

Hold a key and talk. heyjet types what you say into whatever app you're in, can look at your screen when you ask it to, and answers out loud.

It runs on Windows. Speech recognition ([faster-whisper](https://github.com/SYSTRAN/faster-whisper)) and the voice ([Kokoro](https://github.com/thewh1teagle/kokoro-onnx)) run on your PC. The thinking is done by `claude -p`, so it uses the Claude plan you're already signed in to. There's no API key and no account.

<p align="center">
  <img src="docs/screenshots/pill-listening.png" width="300" alt="Listening pill with a live waveform">
  <img src="docs/screenshots/pill-seeing.png" width="320" alt="Pill showing a red eye: heyjet is seeing Gmail">
</p>
<p align="center">
  <img src="docs/screenshots/pill-answer.png" width="460" alt="Ask mode: the answer is spoken and shown above the pill">
</p>

## The four keys

| Key | Hold or tap | What happens |
|---|---|---|
| **F9** | hold | **Dictate.** Speak, release, and clean text is pasted at your cursor. Filler words and "no wait, I meant…" corrections are handled. |
| **F10** | hold | **Dictate with screen.** Same, but Claude sees the window you're in, so names are spelled right and "reply saying Friday works" turns into the actual reply. |
| **F8** | hold | **Ask.** Ask about what's on screen; the answer is spoken by Kokoro and shown above the pill. Follow-ups within 3 minutes remember the last two questions. |
| **F7** | tap | **Read aloud.** Reads the selected text. Tap again or press Esc to stop. |

Every key can be changed in Settings. Bound keys are swallowed, so F10 never opens an app's menu bar.

## Your screen, on your terms

<img src="docs/screenshots/privacy.png" width="720" alt="The Privacy page">

- **A red border means heyjet is looking.** It surrounds exactly what is captured, from the moment you press F10 or F8 until Claude answers. The border itself is excluded from the capture.
- **Private windows are never captured.** This covers password managers, InPrivate and Incognito windows, sign-in prompts, and banking and payment apps, plus any words you add. With "whole desktop" capture, matching windows are blacked out.
- **Secrets are blacked out before anything leaves your PC.** Windows' built-in OCR finds card numbers (Luhn-checked), OTPs, CVVs, PAN, Aadhaar and account numbers, API keys (Anthropic/OpenAI, GitHub, AWS, Slack, Google, JWTs, private keys) and `password:` or `token:` lines, then covers them.
- **Screenshots are never saved.** They're downscaled to 1280 px, held in memory and sent once. The Privacy page lists when and where heyjet looked, and what it blocked or hid.

OCR redaction reads English script only; Hindi text on screen is not scanned for secrets.

## Install

You need Windows 10 (2004+) or 11, Python 3.13+, and the [Claude Code CLI](https://docs.claude.com/en/docs/claude-code) signed in (`claude` should work in a terminal).

```powershell
git clone https://github.com/shivamraut101/heyjet
cd heyjet
pip install -r requirements.txt
```

## Run

Double-click **`heyjet.cmd`**, or run:

```powershell
pythonw -m heyjet          # no console window
python -m heyjet --open    # with a console, main window open
```

heyjet lives in the tray. Closing the window keeps it running; quit it from the tray menu. On first launch it downloads the Whisper `base` model (~150 MB) and the Kokoro voice model (~340 MB) into `%APPDATA%\heyjet`.

<img src="docs/screenshots/home.png" width="720" alt="Home: the four keys and your history">

## Settings worth knowing

<img src="docs/screenshots/settings.png" width="720" alt="Settings">

- **Microphone.** By default heyjet follows the Windows default input. If that's a virtual device (Camo, OBS, Voicemeeter) and its app is closed, heyjet will tell you it's getting silence; pick a real mic here. The meter moves when you speak.
- **Model.** *Fast* (Whisper `base`) is about 1 s for a 5-second sentence on a 12-thread CPU. *Accurate* (`small`) is about 3 s and is better for Hindi and accents.
- **Hindi and Hinglish.** Spoken Hindi can be written in Roman script (default) or देवनागरी. Spoken answers in Hindi always use Devanagari, because the Hindi voice reads that script.
- **Words to get right.** Names and jargon are passed to Whisper as hints.

## How it works

```
key down ──► mic recording (+ in F10/F8: deny-list check → red border → capture → OCR redaction)
key up   ──► Whisper (local) ──► short & clean? paste it
                             └─► otherwise claude -p (warm) ──► paste, or speak (Kokoro)
```

- **Claude stays warm.** A cold `claude -p` takes about 2.7 s just to start. heyjet keeps one already-started process waiting (`--input-format stream-json`, Haiku, no tools, no MCP, no settings, in an empty folder, so your own CLAUDE.md and hooks never leak in). Each request uses it once, and the next one starts at the same moment. A small warm-up at launch primes Anthropic's prompt cache.
- **Short phrases skip Claude.** If Whisper's text has 12 words or fewer, no fillers and no corrections, it's pasted directly.
- **Pasting is clipboard-safe.** Your clipboard text is restored afterwards. Apps running as administrator block simulated typing, so heyjet leaves the text on the clipboard and asks you to press Ctrl+V.

Measured on the author's laptop (12-thread CPU, no GPU), from releasing the key to the text appearing: **~1.8 s** without Claude and **~3.1 s** with Claude.

| File | Job |
|---|---|
| `heyjet/app.py` | the pipeline and its states |
| `heyjet/brain.py` | warm `claude -p` pool and prompts |
| `heyjet/stt.py`, `audio.py` | Whisper and the microphone |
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
