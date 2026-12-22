# Building heyjet: the journal

heyjet was built in about ten hours, on one evening and one night (22 → 23 December 2026), by its owner directing Claude
Code. This is the story in order. The commit history has every step.

## Evening: a voice assistant on `claude -p`

**17:00** The idea: something like Wispr Flow, but running on the `claude -p` you already pay for. After some research the
plan grew: local speech recognition (faster-whisper), Claude only when it helps, screen awareness like ChatGPT's Sky with a
red border around whatever it sees, a filter that keeps secrets out of screenshots, and Kokoro for a voice.

**17:15 to 18:45** Built in small, tested steps: settings and history, a warm `claude -p` process so you never wait 2.7 s for
it to start, the mic and Whisper, clipboard-safe pasting, the privacy filter with Windows' own OCR, the red border, Kokoro,
the keyboard hook, the pill and the main window. Then an independent code review, and fixes for what it found.

## Late evening: eight features in a row

**23:30 to 00:05** Edit selected text by voice; a real conversation on F8; heyjet learns your words; actions that wait for
your OK; meeting notes with both sides of the call; a one-command installer; transcribing while you talk (16 s dictation:
2.0 s → 0.8 s after release); a README with a demo GIF. Each one built, tested on the laptop, committed and pushed before
the next.

## After midnight: a brand

**00:40 to 02:05** Fixed the Python icon on the taskbar, built heyjet.exe, then the brand, and the hard part was saying
no. A speech bubble with a paper plane read as Telegram, an arrow as maps, a waveform in a pill as a copy of Wispr Flow,
and "old money" wasn't the brief. The route that won is **the Held Key**: you summon heyjet by holding a key, so the mark
is that key, pressed, with its light on. The owner's best idea came next: **the light is heyjet's body language**. It
circles clockwise while you talk and anticlockwise while heyjet talks, follows the pace of your voice, and the whole key
turns red while heyjet looks at your screen. One element, taught once on the Home page, written into a brand guide.

## 02:00: easier to start, easier to understand

An illustrated, clickable "how it works" page, also in the README as pictures; heyjet in the Start menu; **Ctrl + Win** as
the default keys (no Fn on laptops), plus a referee that explains why Ctrl + C or Win + H can't be your key; your words
appearing live in the pill as you speak, and an optional "Type as I speak".

## Night: trying to break it

**02:47 to 03:40** An aggressive test plan, run while the owner slept: property tests with thousands of random inputs,
the whole app end to end, 30 dictations in a row, a 20-minute meeting at double speed, and a security pass with real
prompt-injection attacks. **Twelve problems found and fixed.** The most important: Windows OCR silently skips some text,
a card number among it, so heyjet now blacks out any text it couldn't read; holding Ctrl + Win + Shift could pop open
Windows Search; a learned fix could write "Jet brains brains"; and a word list made Whisper drop every capital letter.
Real Claude refused every injected instruction and pointed each one out. Full report:
[`docs/testing/2026-12-23-test-report.md`](testing/2026-12-23-test-report.md).

## Where it stands

260 tests passing. 30 dictations in a row with no leaks, at about 1.5 s from letting go to text. Meeting notes keep up
with real speech with half the CPU to spare. Next: measuring accuracy with the owner's own voice, a guard so Claude can
never add words you didn't say, and a real one-hour call.
