# schwakma-code plugins

Three Claude Code plugins for studying film and video sound, made for the "Three Layers of Sound"
project (Coding for Media Studies, 2026). Each works on anyone's material, not only films.

| Plugin | What it does |
|---|---|
| [caption-check](#caption-check) | Checks a video's captions against the video: sound and music tags, likely errors, timing against moving mouths. |
| [sound-compare](#sound-compare) | Measures two versions of a clip the same way (loudness, range, true peak, brightness) and says how they differ. |
| [three-layers](#three-layers) | Rebuilds a short clip's sound, effects, music and dialogue, by fixed rules, without its own audio. |

## Install

**Claude Code**

```
/plugin marketplace add schwakma-code/skills
/plugin install caption-check@schwakma-code-plugins
/plugin install sound-compare@schwakma-code-plugins
/plugin install three-layers@schwakma-code-plugins
```

**Cowork**: Customize → Plugins → Add marketplace → `schwakma-code/skills`.

Install only the ones you want. Then ask Claude in plain words: "check the captions of this
video", "compare the sound of these two clips", "give this silent clip AI sound".

## caption-check

A Claude Code plugin that checks a video's captions against the video. It counts what the captions
say about sound (sound tags, music tags, speaker labels), flags likely errors (OCR slips such as
"l know" for "I know", misspellings, doubled words) and fixes the safe ones, and measures how far
each caption is from the moment a mouth starts moving. It writes a report (`report.md`), one row
per caption line (`lines.csv`), and a corrected copy of the captions (`captions.fixed.vtt`),
beside an untouched copy of the original.

Ask: "check the captions of this video", with a link or a file.

### What you supply

- **A video**: a link (YouTube and other sites [yt-dlp](https://github.com/yt-dlp/yt-dlp)
  supports), or a video file with its captions beside it under the same name
  (`film.mp4` + `film.vtt`, `film.en.vtt` or `film.srt`), or built into the file.
- **Python 3.10 or newer** ([python.org](https://www.python.org/downloads/)) and
  **FFmpeg** ([ffmpeg.org](https://ffmpeg.org/download.html)).
- **Python packages**, in a virtual environment:
  `pip install yt-dlp pyspellchecker==0.9.1 mediapipe opencv-python-headless`.
  On Linux and WSL, MediaPipe also needs `sudo apt install -y libgles2 libegl1`.
- No API keys or accounts. The face model (about 4 MB, from Google's MediaPipe) downloads itself
  to `~/.cache/caption-check/` the first time the timing check runs.

The spelling check and the timing check are optional: without their packages, or with
`--no-timing`, the rest still runs and the report says what was skipped.

### What it cannot do

- Find a wrong word that is a real word ("witches" for "which"). Listen for those.
- Know which face on screen is speaking, or time a line when no mouth is visible.
- Say whether music is playing: zero music tags only means the captions don't mention it.
- Write captions for a video that has none.

Videos and captions are usually copyrighted: keep the output out of public repositories.

## sound-compare

Measures two versions of the same clip with FFmpeg, the same way: integrated loudness (LUFS),
loudness range (LU), true peak (dBTP) and brightness (mean spectral centroid, Hz). It writes
`compare.csv`, one row per pair, and `report.md`, which says the difference in words ("the remake
is 6.5 LU louder, darker, swings less") when it passes 1 LU, 150 Hz or 1 LU of range. Give it two
files, or two folders whose files share names; `--start` and `--duration` compare the same seconds.

### What you supply

- Two versions of a clip (video or audio files), and **Python 3** and **FFmpeg**. No packages, no accounts.

### What it cannot do

- Say *which* sound (a voice, a footstep, the music) made a difference: the numbers describe the whole mix.
- Judge quality: louder or brighter is a description.

## three-layers

Rebuilds up to 10 seconds of a clip's sound in three layers, by one set of rules, after muting it:

- **effects**: MMAudio watches the silent picture, with one fixed instruction, through its public
  Hugging Face demo (the clip is uploaded there; a few free clips a day per person);
- **music**: a piece whose moods match the genre, from your own music folder or from Kevin
  MacLeod's Incompetech library (`--music incompetech`), 8 s from 0:20, faded;
- **voices**: the caption lines (`.srt`, `.vtt` or typed), spoken by Kokoro at their caption times;
- **mix**: effects -26 LUFS, music -28 LUFS, voices -20 dB, effects and music ducked under speech.

It writes each layer as a WAV, the mix, the clip with its new sound, and `notes.md` on where each
layer came from. Any layer can be skipped; if MMAudio refuses, the rest still runs.

### What you supply

- A short video, and its captions if it has speech. A genre, and a music folder or `incompetech`.
- **Python 3.10+**, **FFmpeg**, and for voices `pip install kokoro-onnx soundfile` plus Kokoro's
  model files (about 330 MB, download commands in the skill).

### What it cannot do

- Cast voices by who is on screen or sync them to lips: each speaker label gets a voice, starting at the caption time.
- Hear the original: by design it never does. Captions that are wrong make the voices wrong too.
- Promise effects: MMAudio's free demo has a small daily quota.

Videos, captions and music are usually copyrighted: keep inputs and outputs out of public repositories.

## License

MIT, see [LICENSE](LICENSE). What the plugins use keeps its own license:

- caption-check: yt-dlp (Unlicense), pyspellchecker (MIT), MediaPipe (Apache-2.0),
  opencv-python-headless (MIT, with OpenCV itself under Apache-2.0).
- sound-compare and all three: FFmpeg (LGPL-2.1 or GPL, depending on the build you install).
- three-layers: MMAudio (code MIT; its model checkpoints CC BY-NC 4.0, so effects are for
  non-commercial use), kokoro-onnx (MIT), the Kokoro-82M model (Apache-2.0), soundfile
  (BSD-3-Clause). Music from Incompetech is by Kevin MacLeod under CC BY 4.0 and must be credited
  as `notes.md` gives it; your own music keeps its own license.
