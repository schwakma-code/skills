---
name: sound-compare
description: Compare the sound of two versions of the same clip — an original against a remake, an AI rebuild, a dub, a re-release or a remaster — by measuring both the same way with FFmpeg (loudness in LUFS, loudness range, true peak, brightness as spectral centroid) and writing a CSV and a plain-words report ("the remake is 6.5 LU louder, darker, swings less"). Works on one pair of files or two folders of files matched by name. Use when someone asks how two versions of a scene, song or video differ in sound, whether a remake or AI version is louder or brighter, or wants decibel comparisons between versions.
---

# Sound compare

Measures **two versions of the same clip** the same way and says how the second differs from
the first. It works on anyone's material: a film scene and its remake, an AI-rebuilt soundtrack,
a dubbed or remastered release, two mixes of a song.

Makes, in one output folder:

- `compare.csv`: one row per pair: `lufs_a`, `lufs_b`, `gap`, `lra_a`, `lra_b`, `peak_a`,
  `peak_b`, `centroid_a`, `centroid_b`, and a one-line summary.
- `report.md`: a table, each pair in plain words, a summary across pairs, and the limits.

## Before running

1. Ask for the two versions if they weren't given: two files, or two folders whose files share
   names (`scene1.mp4` in both). The first is the reference ("original"), the second is compared
   to it ("remake"). Ask what to call them if "original" and "remake" don't fit (`--label-a`,
   `--label-b`, for example "theatrical" and "remaster").
2. If the two versions are not aligned (one has an intro, or is longer), ask which seconds to
   compare and use the same window for both: `--start` and `--duration`.
3. Ask where the output should go; otherwise use `sound-compare/` in the current folder and say so.
4. Media files are usually copyrighted: keep them out of git and public pages. The output holds
   only numbers.

## Setup (once)

Only **Python 3** and **FFmpeg** ([ffmpeg.org](https://ffmpeg.org/download.html), with the
`ebur128` and `aspectralstats` filters, which current builds have). No Python packages.

## Run

```
python <this skill's folder>/scripts/sound_compare.py ORIGINAL REMAKE [--out DIR] [--start S] [--duration S] [--label-a A] [--label-b B]
python <this skill's folder>/scripts/sound_compare.py FOLDER_A FOLDER_B [...same options]
```

The script is in `scripts/` beside this SKILL.md: use the skill's base directory, which Claude
Code shows when the skill loads. Don't guess a path. Video files are fine: only their sound is
measured.

## What it measures

| Measure | How (FFmpeg) | Read it as |
|---|---|---|
| Loudness | `ebur128`, integrated, LUFS | higher (closer to 0) = louder overall |
| Loudness range | `ebur128` LRA, LU | how far the sound swings between quiet and loud parts |
| True peak | `ebur128=peak=true`, dBTP | the loudest single moment; near 0 = close to clipping |
| Brightness | `aspectralstats` mean spectral centroid, Hz | higher = brighter, more treble; lower = darker, duller |

A difference is put into words only when it passes these thresholds: **1 LU** of loudness,
**150 Hz** of brightness, **1 LU** of loudness range. Smaller ones read "about the same".
These are the measures and thresholds of the "Three Layers of Sound" study, which compared 80
film scenes with their AI rebuilds.

## Reading the results honestly

- The numbers describe the **whole mix**: they can't say *which* sound — a voice, a footstep,
  the music — made the difference. Listen to both before explaining why.
- Compare the **same seconds**: loudness changes a lot with the window.
- "Louder" or "brighter" is a description, not a judgement of quality.
- Under about 3 seconds, the loudness range is unreliable; say so if the clips are that short.
- 1 LU is about the smallest loudness change most people notice; 6 LU or more is obvious.
