<p align="center"><img src="mark-animated.gif" width="300" alt="The heyjet key is pressed, its light circles, and heyjet types itself out"></p>

# heyjet brand guide

One page, so the brand stays itself as heyjet changes. Every asset here is drawn by [`heyjet/brand.py`](../../heyjet/brand.py); change it there and run `python -m heyjet.brand`, never by hand.

## The idea

**You hold a key and heyjet comes to life.** The mark is that key, and its light is heyjet's body language: it shows when heyjet is listening, talking or looking. Recognition comes from keeping this one idea everywhere, for a long time.

## The mark: the Held Key

<img src="mark.png" width="96" alt="The heyjet mark">

- A white keycap with a grey base and one round light, on a rounded tile with a soft blue gradient (`#7C96FF` at the top to `#3852F0` at the bottom).
- Proportions, on a 64-unit square: tile radius 19; key top 46 × 36 at (9, 10); key base to y = 54; light 8 across, resting top right at (41.5, 16).
- **Minimum size:** 16 px. Below 24 px the shadow under the key is dropped.
- **Clear space:** keep a quarter of the mark's width empty around it.
- Next to the name, the mark sits on the left, the same height as the name's x-height plus ascenders.

## The light: heyjet's body language

| What you see | What it means | Where |
|---|---|---|
| Light circling **clockwise** | heyjet is listening. In the pill it follows your voice: it moves while you speak, rests when you pause, and glows with your volume. | pill, tray |
| Light circling **anticlockwise** | heyjet is talking | pill, tray |
| Light **breathing** | heyjet is thinking | pill |
| **Red key, white light** | heyjet is looking at your screen right now. Loud on purpose, and only for the seconds it looks. The light still circles with your voice. | pill, tray |
| Light **red** on the white key | a meeting is being recorded. Calm on purpose, because it can last an hour. | tray, sidebar |
| Key **grey** | heyjet's keys are paused | tray, sidebar |

**Motion rules:** the light glides to a corner, then pauses (about 45% gliding, 55% resting). There's no bounce, no overshoot and no spinning. A full lap at a steady pace takes 2.4 s. With "reduce motion" turned on, the light stays still and only glows.

## Colour

| Colour | Hex | Use |
|---|---|---|
| Volt blue | `#3D5AFE` | the light, buttons, links: everything you can click |
| Blue gradient | `#7C96FF` → `#3852F0` | **the mark's tile only**; app surfaces stay flat |
| Ink | `#0E0F13` | text, the pill |
| Signal red | `#FF3B30` (base `#C42A21`) | **only** "seeing your screen" (the whole key) and "recording" (the light); never decoration |
| Greys | `#F5F6F8`, `#E6E7EB`, `#5E6270` | backgrounds, lines, secondary text |

## Type

- **Archivo** (bundled, SIL Open Font License) at weight 700 to 800, slightly wide (104 to 108%), for the wordmark, headings and keycaps.
- **Segoe UI** for everything you read: body text, settings, the pill's words.
- The name is always lowercase: **heyjet**. Never "HeyJet", "Heyjet" or "HEYJET".

## Voice

heyjet talks like a capable friend: plain words, short sentences, sentence case, no exclamation marks. It says what happened and what to do next ("Your microphone sends no sound. Pick another one in Settings."). Errors never apologise and are never vague.

## Don't

- Redraw, rotate or outline the key, or add things to it.
- Use the mark on a busy photo or on a blue similar to its own.
- Use red for anything except seeing and recording.
- Animate the light any other way (bouncing, spinning, blinking fast).
- Put a gradient anywhere except the mark's tile.
- Use waveforms, microphones, speech bubbles, paper planes or sparkles to stand for heyjet.

## Files

| File | What |
|---|---|
| `mark.png`, `mark-512.png` | the mark |
| `mark-animated.gif` | hold the key, the light circles, heyjet types itself out, it lets go |
| `../../heyjet/ui/heyjet.ico` | Windows icon, 16 to 256 px |
| `../../heyjet/ui/mark.png` | the mark inside the app |
| generated blocks in `heyjet/ui/*.html` | the live key's CSS and the light's corner positions |
