# heyjet v2: eight features

Approved by the owner on 2026-12-22 (answers quoted). Built one at a time, in this order; each one
is tested, committed and pushed before the next starts.

## Why

heyjet works as dictation + screen Q&A. The owner wants it to act more like an assistant (edit,
remember, act, take notes), be easy for others to install, be faster, and be presentable on GitHub.

## Global constraints

- Everything that can run locally stays local; only `claude -p` leaves the PC.
- Claude never executes anything itself (`--tools ""` stays). heyjet runs only a fixed list of
  actions, each shown first and confirmed by the user.
- No new dependency unless a feature cannot work without it (only `soundcard`, for loopback audio).
- E2E tests only touch windows the test creates (see the incident in the v1 build log).

## 1. Voice editing (F10)
Select text, hold F10, speak an instruction ("make this shorter", "translate to Hindi"): the
selection is replaced by the result. With no selection, F10 behaves as in v1. The selection is
read at key-down (Ctrl+C, clipboard restored) alongside the screenshot. F8 also receives the
selection as context.

## 2. Follow-up chat (F8)
Ask-mode memory: up to 8 turns, reset after 10 minutes idle or when the user says "new chat"
(or "new topic"). The answer card shows the earlier turns above the latest answer.

## 3. Learning words — owner chose "Both"
- History edit: a history item can be edited; a word-level diff of the pasted text against the
  edit yields replacements (old phrase -> new phrase, each at most 4 words), stored in settings
  `replacements` and the new phrase added to `vocabulary`.
- Voice: a dictation that starts with "remember" is not pasted. "remember X" adds X to
  vocabulary; "remember X spelled P I X O R Y" adds the spelled word and a replacement X -> word.
- Replacements are applied (case-insensitive, whole word) to Whisper's text before anything
  else; vocabulary primes Whisper and is listed in the Claude prompt. Settings lists both with
  delete buttons.

## 4. Actions with approval — owner chose: open links and apps, search and read files, save notes
Ask mode asks Claude for JSON: `{"say": "...", "action": null | {...}}`. Actions:
`open_url{url}`, `open_app{name}` (Start-menu shortcut lookup), `find_files{query}` (name search in
the user's Desktop/Documents/Downloads/OneDrive), `read_file{query, question}` (best name match,
text up to 50 KB, sent to Claude with the question), `save_note{title, text}` (Markdown in
`Documents\heyjet notes`). The pill shows the action; Enter does it, Esc cancels, 15 s timeout.
While an action is pending the keyboard hook swallows only Enter and Esc. Non-JSON replies are
treated as plain answers.

## 5. Meeting notes — owner chose "Me and the others"
Start/stop from the tray and the main window. Records the mic and the default output device
(WASAPI loopback, `soundcard`) as two 16 kHz streams, transcribed separately in ~30 s chunks during
the meeting and labelled "Me" / "Others", merged by time. On stop, Claude writes a summary,
decisions and action items; the note (summary + full transcript) is saved to
`Documents\heyjet notes\Meeting YYYY-MM-DD HHMM.md` and opened. Known limit: without headphones
the other side can also appear under "Me".

## 6. Installer — owner chose the one-command script over an unsigned .exe
`install.ps1` in the repo root, run with
`irm https://raw.githubusercontent.com/shivamraut101/heyjet/main/install.ps1 | iex`. It installs
Python 3.12+ with winget if missing, downloads heyjet into `%LOCALAPPDATA%\heyjet`, creates a venv,
installs requirements, adds Start-menu and optional startup shortcuts, warns if `claude` is
missing, and starts heyjet. Re-running it updates. No SmartScreen warning, no 250 MB binary.

## 7. Faster speech recognition
Transcribe while the user is still talking: the recorder exposes audio so far; at each pause of at
least 0.5 s after 4 s of new speech, the finished part is transcribed in the background. On key-up
only the tail is left. Language is fixed by the first chunk. Settings shows measured timings for
the available models.

## 8. README
A demo GIF made from heyjet's own pill states (`--demo-pill`) and a section per new feature.

## Left to the builder
Exact prompt wording, UI layout of new controls (follow the v1 design system), chunk sizes.
