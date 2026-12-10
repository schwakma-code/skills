"""Caption check: what a video's captions say about sound, suspected errors, and timing against mouths.

Usage: python caption_check.py <link-or-clip> [--out DIR] [--lang en] [--no-timing]
Makes report.md, lines.csv and captions.fixed.vtt in the output folder (the original captions are
copied beside them, never changed). See ../SKILL.md.
"""
import argparse, csv, html, json, re, shutil, subprocess, sys, urllib.request
from pathlib import Path

CACHE = Path.home() / ".cache/caption-check"
FACE_MODEL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
TS = r"(\d+:)?\d\d:\d\d[.,]\d+"


# ---------- getting the video and its captions ----------
def fetch(link, out, lang):
    """Download a linked video (<=720p) with human captions in `lang` if any, else automatic ones."""
    info = json.loads(subprocess.run(["yt-dlp", "--no-warnings", "-J", link], capture_output=True, text=True, check=True).stdout)
    human = [k for k in info.get("subtitles", {}) if k.split("-")[0] == lang]
    auto = [k for k in info.get("automatic_captions", {}) if k == lang or k.startswith(lang + "-")]
    kind, flag = ("human", "--write-subs") if human else ("automatic", "--write-auto-subs")
    if not human and not auto:
        sys.exit(f"No {lang} captions, human or automatic, at {link}")
    subprocess.run(["yt-dlp", "--no-warnings", "-q", "-f", "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720]",
                    "--merge-output-format", "mp4", flag, "--sub-langs", f"{lang}.*" if human else lang,
                    "--sub-format", "vtt", "-o", str(out / "video.%(ext)s"), link], check=True)
    subs = sorted(out.glob("video*.vtt"))
    if not subs:
        sys.exit("The captions did not download.")
    return out / "video.mp4", subs[0], kind, info.get("title", link)


def find_captions(clip, out):
    """A caption file beside the clip, or one built into it."""
    for pat in (f"{clip.stem}.vtt", f"{clip.stem}.*.vtt", f"{clip.stem}.srt", f"{clip.stem}.*.srt"):
        hits = sorted(clip.parent.glob(pat))
        if hits:
            return hits[0], "sidecar file"
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "s", "-show_entries", "stream=index",
                            "-of", "csv=p=0", str(clip)], capture_output=True, text=True).stdout.split()
    if probe:
        emb = out / "embedded.vtt"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(clip), "-map", "0:s:0", str(emb)], check=True)
        return emb, "built into the video"
    sys.exit(f"No captions found for {clip.name}: put a .vtt or .srt with the same name beside it.")


# ---------- reading captions ----------
def secs(t):
    p = t.replace(",", ".").split(":")
    return sum(float(x) * 60 ** i for i, x in enumerate(reversed(p)))


def parse(path):
    """List of [start, end, text]. Rolling automatic captions (YouTube) are reduced to their new words."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    rolling = "<c>" in raw or re.search(r"<\d\d:\d\d:\d\d\.\d+>", raw) is not None
    cues, seen = [], set()
    for block in re.split(r"\n\s*\n", raw.replace("\r", "")):
        m = re.search(rf"({TS})\s*-->\s*({TS})", block)
        if not m:
            continue
        a, b = secs(m.group(1)), secs(m.group(3))
        lines = [l for l in block.split("\n")[block.split("\n").index(next(x for x in block.split("\n") if "-->" in x)) + 1:]]
        clean = [html.unescape(re.sub(r"<[^>]+>", "", l)).replace("\xa0", " ").strip() for l in lines]
        clean = [re.sub(r"\s+", " ", c) for c in clean if c]
        if rolling:
            new = [c for c in clean if c not in seen]
            seen.update(clean)
            if new:
                cues.append([a, b, " ".join(new)])
        elif clean:
            text = " / ".join(clean)
            if cues and cues[-1][2] == text and abs(cues[-1][1] - a) < 0.05:
                cues[-1][1] = b  # one caption split over two cues
            else:
                cues.append([a, b, text])
    if rolling:  # rolling cues overlap: each line ends when the next begins
        for i in range(len(cues) - 1):
            cues[i][1] = min(cues[i][1], cues[i + 1][0]) if cues[i + 1][0] > cues[i][0] else cues[i][1]
    return cues, rolling


# ---------- checks ----------
TAG = re.compile(r"\[[^\]]+\]|\([^)]+\)|♪[^♪]*♪?")
MUSIC = re.compile(r"♪|music|song|sing|humm|melod|tune|orchestr", re.I)
SPEAKER = re.compile(r"(^|/ )([A-Z][A-Z .'-]{1,24}):|(^|/ )-\s*\S")


def check(cues, lang):
    try:
        from spellchecker import SpellChecker
        sp = SpellChecker(language=lang)
    except Exception:
        sp = None
    rows = []
    for i, (a, b, text) in enumerate(cues):
        tags = TAG.findall(text)
        errs, fixed = [], text
        # OCR slip: a lowercase l read for a capital I ("l know", "l'm", "lt's", "lf")
        def ocr(m):
            w = m.group(2)
            cand = "I" + w[1:]
            if w == "l" or re.fullmatch(r"l('m|'ll|'d|'ve)", w) or (sp and w.lower() not in sp and cand.lower() in sp):
                errs.append(f'"{w}" for "{cand}" (OCR)')
                return m.group(1) + cand
            return m.group(0)
        fixed = re.sub(r"(^|[\s\"(/-])(l[\w']*)", ocr, fixed)
        # odd capitals inside a word ("nOW"), another OCR sign
        def caps(m):
            errs.append(f'odd capitals "{m.group(0)}" (OCR)')
            return m.group(0).lower()
        fixed = re.sub(r"\b[a-z]+[A-Z]+[A-Za-z]*\b", caps, fixed)
        speech = TAG.sub(" ", fixed)
        # doubled words
        for m in re.finditer(r"\b(\w+)\s+\1\b", speech, re.I):
            errs.append(f'doubled word "{m.group(0)}"')
        if re.search(r"\bdoesn't does\b", speech, re.I):
            errs.append("garbled phrase")
        # misspellings: skip capitalised words (names) and dropped-g words ("goin'")
        if sp:
            for m in re.finditer(r"(?<![\w'])[a-z][a-z']+", speech):
                w = m.group(0)
                if w.endswith("'"):
                    continue
                base = w.strip("'")
                if len(base) < 3 or base in sp:
                    continue
                c = sp.correction(base)
                if c and c != base:
                    if len(base) >= 5 and missing_letter(base, c):
                        errs.append(f'"{base}" fixed to "{c}"')
                        fixed = re.sub(rf"(?<![\w']){re.escape(base)}(?![\w'])", c, fixed)
                    else:
                        errs.append(f'"{base}": maybe "{c}", not changed')
                else:
                    errs.append(f'"{base}": not in the dictionary')
        rows.append({"line": i + 1, "start": round(a, 2), "end": round(b, 2), "text": text,
                     "kind": "tag only" if tags and not TAG.sub(" ", text).strip(" -/") else ("speech + tag" if tags else "speech"),
                     "sound_tags": " | ".join(tags), "music_tag": "yes" if any(MUSIC.search(t) for t in tags) else "",
                     "speaker_label": "yes" if SPEAKER.search(text) else "", "suspected_errors": "; ".join(errs),
                     "fixed_text": fixed if fixed != text else "", "mouth_start": "", "shift_s": ""})
    return rows, sp is not None


def missing_letter(a, b):
    """True if b is a with one letter put back ("eveybody" -> "everybody"). Only these are fixed:
    a swapped letter can make a different real word ("worying" -> "working")."""
    return len(b) == len(a) + 1 and any(b[:k] + b[k + 1:] == a for k in range(len(b)))


# ---------- timing against mouths ----------
def mouth_starts(video):
    import cv2, mediapipe as mp
    from mediapipe.tasks.python import vision, BaseOptions
    CACHE.mkdir(parents=True, exist_ok=True)
    model = CACHE / "face_landmarker.task"
    if not model.exists():
        urllib.request.urlretrieve(FACE_MODEL, model)
    opts = vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=str(model)),
                                        running_mode=vision.RunningMode.VIDEO, num_faces=4)
    cap = cv2.VideoCapture(str(video)); fps = cap.get(cv2.CAP_PROP_FPS) or 25
    vals, k, faces = [], 0, 0
    with vision.FaceLandmarker.create_from_options(opts) as lm:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if k % 2 == 0:  # every second frame
                small = cv2.resize(frame, (640, int(frame.shape[0] * 640 / frame.shape[1])))
                res = lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(small, cv2.COLOR_BGR2RGB)), int(k * 1000 / fps))
                best = 0.0
                for f in res.face_landmarks:
                    best = max(best, abs(f[14].y - f[13].y) / (abs(f[152].y - f[10].y) or 1))
                faces += bool(res.face_landmarks)
                vals.append(best)
            k += 1
    step = 2 / fps
    sm = [sum(vals[max(0, j - 1):j + 2]) / len(vals[max(0, j - 1):j + 2]) for j in range(len(vals))]
    starts, closed = [], True
    for j, v in enumerate(sm):
        if closed and v > 0.045:
            starts.append(round(max(j - 1, 0) * step, 2)); closed = False
        elif v < 0.02:
            closed = True
    return starts, faces, len(vals)


def retime(rows, starts):
    used, last = set(), -1.0
    for r in rows:
        if r["kind"] == "tag only":
            continue
        c = [s for s in starts if s not in used and s > last and abs(s - r["start"]) <= 0.6]
        if c:
            s = min(c, key=lambda x: abs(x - r["start"]))
            used.add(s); last = s
            r["mouth_start"], r["shift_s"] = s, round(s - r["start"], 2)
        else:
            last = max(last, r["start"])


# ---------- writing ----------
def vtt_time(t):
    h, rem = divmod(max(t, 0), 3600); m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:06.3f}"


def write(out, rows, meta):
    with open(out / "lines.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    vt = ["WEBVTT", ""]
    for r in rows:
        a = r["mouth_start"] if r["mouth_start"] != "" else r["start"]
        b = max(r["end"] + (r["shift_s"] or 0), a + 0.3)
        vt += [f"{vtt_time(a)} --> {vtt_time(b)}", (r["fixed_text"] or r["text"]).replace(" / ", "\n"), ""]
    (out / "captions.fixed.vtt").write_text("\n".join(vt), encoding="utf-8")

    n = len(rows); speech = [r for r in rows if r["kind"] != "tag only"]
    tags = [t for r in rows for t in r["sound_tags"].split(" | ") if t]
    music = [r for r in rows if r["music_tag"]]
    flagged = [r for r in rows if r["suspected_errors"]]
    fixed = [r for r in rows if r["fixed_text"]]
    words = sum(len(TAG.sub(" ", r["text"]).split()) for r in speech)
    span = (rows[-1]["end"] - rows[0]["start"]) if rows else 0
    shifts = [r["shift_s"] for r in rows if r["shift_s"] != ""]
    L = [f"# Caption check: {meta['title']}", "",
         f"- Source: {meta['source']}",
         f"- Captions: {meta['kind']} ({meta['caption_file']})" + (". These are automatic (speech-recognition) captions, so they are AI output themselves." if meta["kind"] == "automatic" else ""),
         f"- Checked: {meta['date']}", "",
         "## What the captions carry", "",
         f"| | |", "|---|---|",
         f"| Caption lines | {n} |", f"| Words of dialogue | {words} ({round(words / span * 60) if span else 0} a minute) |",
         f"| Sound tags | {len(tags)} |", f"| Lines that tag music | {len(music)} |",
         f"| Lines with a speaker label | {sum(1 for r in rows if r['speaker_label'])} |", ""]
    if tags:
        L += ["Sound tags, in order: " + ", ".join(f"`{t}`" for t in tags[:40]) + (" …" if len(tags) > 40 else ""), ""]
    if not music:
        L += ["No line tags music. That doesn't prove there is none: it means a viewer who can't hear isn't told.", ""]
    L += ["## Suspected errors", ""]
    if not meta["spelling"]:
        L += ["(The spelling check was skipped: pyspellchecker isn't installed.)", ""]
    if flagged:
        L += ["| Time | Caption as written | Suspected | Fixed to |", "|---|---|---|---|"]
        L += [f"| {vtt_time(r['start'])[:-4]} | {r['text']} | {r['suspected_errors']} | {r['fixed_text'] or 'not changed'} |" for r in flagged]
    else:
        L += ["None found."]
    L += ["", f"{len(fixed)} line(s) changed in `captions.fixed.vtt` (only OCR slips and misspellings missing one letter). "
          "A wrong real word (\"witches\" for \"which\") can't be found automatically: listen for those.", "",
          "## Timing against mouths", ""]
    if meta["timing"] is None:
        L += [f"Skipped: {meta['timing_note']}"]
    else:
        st, faces, frames = meta["timing"]
        L += [f"Faces were visible in {faces} of {frames} frames checked (every second frame). "
              f"{len(shifts)} of {len(speech)} spoken lines found a mouth starting to move within 0.6 s and were moved to it."]
        if shifts:
            late = sum(1 for s in shifts if s > 0); early = sum(1 for s in shifts if s < 0)
            L += ["", f"- Average move: {round(sum(abs(s) for s in shifts) / len(shifts), 2)} s; "
                  f"{late} caption(s) appeared before the mouth moved, {early} after it.",
                  f"- Largest: {max(shifts, key=abs):+} s.",
                  "- The check doesn't know which face is speaking, and lines with no visible mouth keep their caption time."]
    L += ["", "## Files", "", "- `lines.csv`: one row per caption line.", "- `captions.fixed.vtt`: the corrected copy.",
          f"- `{meta['original_copy']}`: the captions as they were."]
    (out / "report.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="a video link, or a video file with its captions beside it")
    ap.add_argument("--out", help="output folder (default: caption-check/<name>/)")
    ap.add_argument("--lang", default="en")
    ap.add_argument("--no-timing", action="store_true")
    a = ap.parse_args()
    is_link = re.match(r"https?://", a.source) is not None
    name = re.sub(r"[^\w-]+", "-", a.source.rstrip("/").split("=")[-1].split("/")[-1] if is_link else Path(a.source).stem).strip("-")[:60]
    out = Path(a.out or f"caption-check/{name}"); out.mkdir(parents=True, exist_ok=True)
    if is_link:
        video, caps, kind, title = fetch(a.source, out, a.lang)
    else:
        video = Path(a.source).expanduser().resolve()
        if not video.exists():
            sys.exit(f"No such file: {video}")
        caps, kind = find_captions(video, out); title = video.name
    orig = f"captions.original{caps.suffix}"
    if caps.resolve() != (out / orig).resolve():
        shutil.copy(caps, out / orig)
    cues, rolling = parse(caps)
    if not cues:
        sys.exit("The caption file has no cues.")
    if rolling and kind != "automatic":
        kind += ", in the rolling style of automatic captions"
    rows, spelling = check(cues, a.lang)
    timing, note = None, ""
    if a.no_timing:
        note = "--no-timing was given."
    else:
        try:
            timing = mouth_starts(video); retime(rows, timing[0])
        except Exception as e:
            note = f"MediaPipe could not run ({type(e).__name__}: {str(e)[:120]}). See SKILL.md, Setup."
    from datetime import date
    write(out, rows, {"title": title, "source": a.source, "kind": kind, "caption_file": caps.name, "date": str(date.today()),
                      "spelling": spelling, "timing": timing, "timing_note": note, "original_copy": orig})
    print(f"Done: {out}/report.md, lines.csv, captions.fixed.vtt ({len(rows)} lines, "
          f"{sum(1 for r in rows if r['suspected_errors'])} flagged, {sum(1 for r in rows if r['fixed_text'])} fixed)")


if __name__ == "__main__":
    main()
