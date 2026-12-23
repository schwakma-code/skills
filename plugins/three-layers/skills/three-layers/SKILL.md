---
name: three-layers
description: Rebuild the sound of a short video clip (up to 10 seconds) in the three layers of film sound — effects, music and dialogue — by fixed rules and without ever using the clip's own audio. AI sound effects are made from the silent picture by MMAudio (a public Hugging Face demo), music is picked by the genre's moods from the user's music folder or Kevin MacLeod's Incompetech library (CC BY 4.0), and the caption lines are spoken by Kokoro, an open text-to-speech model, at their caption times. Writes each layer as a WAV, the mix, the clip with its new sound, and notes on where each layer came from. Use when someone wants to give a silent clip AI sound, remake or re-imagine a scene's soundtrack, make voices from captions, or test what AI makes of a scene's sound.
---

# Three layers

Rebuilds **a short clip's sound** in the three layers of film sound, by the same fixed rules for
every clip. It works on anyone's video: a film scene, a stock clip, a home video, an animation.

The clip is **muted first**: the AI never hears the original. Nothing is chosen by comparing
with it. That is the point: what comes back is what the AI makes of the picture and the words.

Makes, in one output folder (default `<video name>-three-layers/` beside the video):

- `clip-silent.mp4`: the first 8 s (up to 10 s), with no sound.
- `effects.wav`, `music.wav`, `voices.wav`: each layer alone, all the same length.
- `mix.wav` and `<name>-three-layers.mp4`: the mix, and the clip with its new sound.
- `notes.md`: where each layer came from (model, settings, music credit, which voice said which line).

## The rules

| Layer | How | Level |
|---|---|---|
| Effects | MMAudio watches the silent clip with one fixed instruction: "realistic ambience and sound effects for this scene", avoiding "music, singing, dialogue, intelligible words, drone, hum, ominous rumble, static, noise"; seed 42, 25 steps, guidance 4.5. Hum under 40 Hz removed. | -26 LUFS |
| Music | The genre gives the moods (Action: Action, Driving, Intense; Comedy: Humorous, Bouncy, Bright; Drama: Somber, Calming, Uplifting; Horror: Dark, Eerie, Unnerving, Suspenseful; Thriller & Mystery: Suspenseful, Mysterious, Intense; Sci-Fi: Mysterious, Driving, Intense; Fantasy: Mystical, Mysterious, Uplifting; Romance: Calming, Relaxed, Uplifting). Among the pieces with the best mood match, one is drawn with a fixed seed (the clip's name). No Dark, Eerie or Unnerving music outside Horror and Thriller & Mystery. 8 s from 0:20 of the piece, faded in and out. | -28 LUFS |
| Voices | Each caption line, without sound tags or speaker names, is spoken by Kokoro at the caption's start; a line that runs past its slot is sped up, to 1.6x at most. Each speaker label gets its own voice. | -20 dB |
| Mix | Effects and music duck to 0.45 (about -7 dB) from 0.15 s before each line to 0.25 s after it; peaks limited to 0.89 (about -1 dBFS). | |

These are the rules of the "Three Layers of Sound" study, which rebuilt 80 film scenes this way.

## Before running

1. Ask for the video, and its captions if it has speech: an `.srt` or `.vtt` file, or typed
   lines, one per caption, as `<start seconds> [NAME:] text` (for example `0.5 JOHN: Get out!`).
   No captions means no voices, which is fine for a scene without speech. Never invent lines.
2. Ask for the **genre** (Action, Comedy, Drama, Horror, Thriller & Mystery, Sci-Fi, Fantasy,
   Romance) and the **music**: a folder of their own music files, one file, or `incompetech`
   to draw from Kevin MacLeod's free library (needs the internet; the piece must then be credited
   as `notes.md` gives it). With their own folder, a sub-folder or file name that mentions the
   genre or its moods is preferred. Without `--music`, the music layer is left silent.
3. Tell them the effects go to **MMAudio's free public demo** on Hugging Face: the silent clip is
   uploaded there, and the demo allows each person only a few clips a day. If it refuses, the
   rest still runs and `notes.md` says effects were skipped; they can run again later or use
   `--no-effects`.
4. Clips and captions are usually copyrighted: keep them and the output out of public repositories.

## Setup (once)

**Python 3.10+** and **FFmpeg** ([ffmpeg.org](https://ffmpeg.org/download.html)). For the voices,
in a virtual environment:

```
python3 -m venv .venv-three-layers && . .venv-three-layers/bin/activate
pip install kokoro-onnx soundfile
mkdir -p ~/.cache/three-layers && cd ~/.cache/three-layers
curl -LO https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
curl -LO https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
```

The model is about 330 MB. `kokoro-onnx` is MIT; the Kokoro-82M model is Apache-2.0. If the
project keeps a record of what it installs (a ledger or a dependency list), add these to it first.
Effects and music need no packages, only the internet.

## Run

```
python <this skill's folder>/scripts/three_layers.py VIDEO [--captions FILE] [--genre GENRE]
       [--music DIR|FILE|incompetech] [--out DIR] [--length 8]
       [--no-effects] [--no-music] [--no-voices] [--kokoro-dir DIR] [--voice NAME]
```

Run it with the Python that has `kokoro-onnx` installed. The script is in `scripts/` beside this
SKILL.md: use the skill's base directory, which Claude Code shows when the skill loads. Don't
guess a path. Effects take a minute or two (longer if the demo has a queue); the rest takes
seconds.

## Reading the result honestly

- Say what is AI: effects and voices are AI-made, the music is a human composer's piece picked by
  a rule. Show `notes.md` with the result.
- Voices are cast **by speaker label**, not by who is on screen, and are not lip-synced: they
  start at the caption time. Captions that are late, early or misspelled make the voices so too.
- MMAudio's effects follow what it can see; off-screen sounds, and anything the picture doesn't
  show, are guesses or missing. It sometimes adds murmured, word-like sounds despite the
  instruction.
- MMAudio's model weights are CC BY-NC 4.0 (non-commercial): fine for research and teaching, not
  for selling the result.
