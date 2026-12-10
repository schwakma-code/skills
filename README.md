# caption-check

A Claude Code plugin that checks a video's captions against the video. It counts what the captions
say about sound (sound tags, music tags, speaker labels), flags likely errors (OCR slips such as
"l know" for "I know", misspellings, doubled words) and fixes the safe ones, and measures how far
each caption is from the moment a mouth starts moving. It writes a report (`report.md`), one row
per caption line (`lines.csv`), and a corrected copy of the captions (`captions.fixed.vtt`),
beside an untouched copy of the original.

## Install

**Claude Code**

```
/plugin marketplace add schwakma-code/caption-check-marketplace
/plugin install caption-check@schwakma-code-plugins
```

**Cowork**: Customize → Plugins → Add marketplace → `schwakma-code/caption-check-marketplace`.

Then ask Claude to check the captions of a video, with a link or a file.

## What you supply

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

## What it cannot do

- Find a wrong word that is a real word ("witches" for "which"). Listen for those.
- Know which face on screen is speaking, or time a line when no mouth is visible.
- Say whether music is playing: zero music tags only means the captions don't mention it.
- Write captions for a video that has none.

Videos and captions are usually copyrighted: keep the output out of public repositories.

## License

MIT, see [LICENSE](LICENSE). The packages it installs keep their own licenses
(yt-dlp: Unlicense; pyspellchecker: MIT; MediaPipe: Apache-2.0; opencv-python-headless: MIT, with OpenCV itself under Apache-2.0).
