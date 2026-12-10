---
name: caption-check
description: Check a video's captions against the video: count what the captions say about sound (sound tags, music tags, speaker labels), flag suspected errors (misspellings, OCR slips like "l" for "I", doubled words), measure how far each caption is from the moment a mouth starts moving, and write a report, a one-row-per-line CSV, and a fixed caption file beside the original. Use when someone gives a video link or a video clip and asks to check, audit or correct its captions or subtitles, or asks what captions leave out for Deaf or hard-of-hearing viewers.
---

# Caption check

Reads **a video link** (YouTube and other sites yt-dlp supports) or **a video clip** on disk.
Makes, in one output folder:

- `report.md`: what the captions carry and miss, every flagged line quoted with its time.
- `lines.csv`: one row per caption line (time, text, tags, suspected errors, fix, timing shift).
- `captions.fixed.vtt`: a corrected copy. The original captions are copied beside it as
  `captions.original.vtt` (or `.srt`) and never changed.

It works on anyone's material: any film, show, lecture or video with captions.

## Before running

1. Ask for the link or the clip if it wasn't given. For a clip, the captions must be a file
   beside it with the same name (`film.mp4` + `film.vtt`, `film.en.vtt` or `film.srt`), or
   built into the video file. If there are none, say so and stop: don't invent captions.
2. Ask where their video is (or its link) and where the output should go. If they have no
   preference, use `caption-check/<video name>/` in the current folder, and tell them the path.
3. Videos and caption text are usually copyrighted. Keep them out of git and off public pages;
   the report quotes only the flagged lines.

## Setup (once)

The script needs Python 3.10+, FFmpeg, and three Python packages. In a fresh virtual environment:

```
python3 -m venv .venv-caption-check && . .venv-caption-check/bin/activate
pip install yt-dlp pyspellchecker==0.9.1 mediapipe opencv-python-headless
```

- `pyspellchecker` (MIT) does the spelling check; without it, that part is skipped.
- `mediapipe` (Apache-2.0) and `opencv-python-headless` find mouths for the timing check;
  without them, timing is skipped and the report says so. On Linux and WSL, MediaPipe also
  needs `sudo apt install -y libgles2 libegl1`. The face model (`face_landmarker.task`,
  about 4 MB) downloads itself to `~/.cache/caption-check/` on first use.

If the project keeps a record of what it installs (a ledger or a dependency list), add these
packages to it before installing them.

## Run

```
python <this skill's folder>/scripts/caption_check.py <link-or-clip> [--out DIR] [--lang en] [--no-timing]
```

The script is in `scripts/` beside this SKILL.md: use the skill's base directory, which Claude
Code shows when the skill loads. Don't guess a path.

- A link downloads the video at up to 720p with its **human** captions in `--lang` if the
  uploader made any, otherwise the site's **automatic** (speech-recognition) captions. The
  report says which kind it used, because automatic captions are themselves AI output.
- The timing check reads every second frame. A 3-minute video takes a few minutes on a laptop
  processor. On a machine short of memory, use `--no-timing` first.

## What it checks

| Check | How | Fixed in `captions.fixed.vtt`? |
|---|---|---|
| Sound tags | text in `[ ]` or `( )`, or `♪` | no, counted |
| Music tags | a tag mentioning music, song, singing, humming, or `♪` | no, counted |
| Speaker labels | `NAME:` at the start of a line, or `-` dialogue dashes | no, counted |
| OCR slips | a lowercase `l` read for a capital I (`l know`, `l'm`, `lt's`, `lf`), and odd capitals inside a word (`nOW`) | yes |
| Misspellings | words a spelling dictionary doesn't know; capitalised words (names) and dropped-g words (`goin'`) are skipped | only when a word of 5+ letters is missing one letter (`eveybody`); a swapped letter can make a different real word (`worying` → "working"), so those are only flagged |
| Doubled words | the same word twice in a row (`his his`), or `doesn't does` | no, flagged: people do stammer ("no no no") |
| Timing | MediaPipe finds when a mouth starts moving; each caption moves to the nearest start within 0.6 s | yes |

## Reading the results honestly

- "Suspected" means suspected: read every flagged line before calling it an error.
- **A wrong real word can't be found automatically** ("witches" for "which"). Say so in any
  write-up, and listen to the video for those.
- Timing only works where a face is visible and facing the camera. The report gives how many
  lines found a mouth; the rest keep their caption times. It doesn't know *which* face speaks.
- Zero music tags doesn't prove there is no music: it means a viewer who can't hear isn't told.

After a run, tell the person the three files' paths, the headline counts, and the flagged lines
worth listening to. Don't overwrite an earlier run: use a new `--out` folder.
