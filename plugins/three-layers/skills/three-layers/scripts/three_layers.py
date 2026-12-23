#!/usr/bin/env python3
"""three-layers: rebuild a short clip's sound in three layers by fixed rules, never from its own audio.

  effects  MMAudio (public Hugging Face Space hkchengrex/MMAudio) watches the silent picture,
           with one fixed instruction for every clip; low hum under 40 Hz removed; -26 LUFS.
  music    by the clip's genre: a piece whose moods match the genre (the study's mood table), from
           your own folder of music files, or from Kevin MacLeod's Incompetech library (CC BY 4.0)
           with --music incompetech; 8 s from 0:20 of the piece, faded; -28 LUFS. No dark or eerie
           music outside Horror and Thriller & Mystery.
  voices   the caption lines, spoken by Kokoro (an open text-to-speech model) at each caption's
           start time, sped up (to 1.6x at most) if a line runs past its slot; each line at -20 dB.
  mix      effects and music duck to 0.45 while anyone speaks; peaks kept under 0.89 (about -1 dBFS).

The original sound is never read: the clip is muted first. Writes, in --out:
  clip-silent.mp4, effects.wav, music.wav, voices.wav, mix.wav, <name>-three-layers.mp4, notes.md

Usage:
  three_layers.py VIDEO [--captions FILE.srt|.vtt|.txt] [--genre GENRE] [--music DIR|FILE|incompetech]
                  [--out DIR] [--length 8] [--no-effects] [--no-music] [--no-voices]
                  [--kokoro-dir DIR] [--voice NAME]
"""
import argparse, glob, hashlib, json, os, random, re, shutil, subprocess, sys, time, urllib.parse, urllib.request, uuid

SPACE = "https://hkchengrex-mmaudio.hf.space/gradio_api"
FX_PROMPT = "realistic ambience and sound effects for this scene"
FX_NEGATIVE = "music, singing, dialogue, intelligible words, drone, hum, ominous rumble, static, noise"
FX_SEED, FX_STEPS, FX_CFG = 42, 25, 4.5
MOODS = {"Action": ["Action", "Driving", "Intense"], "Comedy": ["Humorous", "Bouncy", "Bright"],
         "Drama": ["Somber", "Calming", "Uplifting"], "Horror": ["Dark", "Eerie", "Unnerving", "Suspenseful"],
         "Thriller & Mystery": ["Suspenseful", "Mysterious", "Intense"], "Sci-Fi": ["Mysterious", "Driving", "Intense"],
         "Fantasy": ["Mystical", "Mysterious", "Uplifting"], "Romance": ["Calming", "Relaxed", "Uplifting"]}
OMINOUS, DARK_OK = {"Dark", "Eerie", "Unnerving"}, {"Horror", "Thriller & Mystery"}
VOICES = ["af_heart", "am_michael", "af_bella", "am_fenrir", "bf_emma", "bm_george", "af_nicole", "am_puck"]
AUDIO = {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".opus"}
UA = {"User-Agent": "three-layers/0.1"}
SR = 48000


def ff(*a, quiet=True):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-y"] + (["-v", "error"] if quiet else []) + list(a), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("ffmpeg failed: " + r.stderr.strip()[-400:])
    return r


def duration(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                                capture_output=True, text=True).stdout.strip() or 0)


def mean_db(p):
    e = subprocess.run(["ffmpeg", "-hide_banner", "-i", p, "-af", "volumedetect", "-vn", "-f", "null", "-"], capture_output=True, text=True).stderr
    m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", e)
    return float(m.group(1)) if m else -30.0


def silence(path, L):
    ff("-f", "lavfi", "-i", f"anullsrc=r={SR}:cl=stereo", "-t", f"{L}", path)


# ---------- captions ----------
def ts(s):
    p = [float(x) for x in s.strip().replace(",", ".").split(":")]
    return p[0] * 3600 + p[1] * 60 + p[2] if len(p) == 3 else p[0] * 60 + p[1] if len(p) == 2 else p[0]


def parse_captions(txt, L):
    out = []
    if "-->" in txt:
        for b in re.split(r"\n\s*\n", txt.replace("\r", "")):
            lines = b.split("\n"); i = next((k for k, l in enumerate(lines) if "-->" in l), None)
            if i is None: continue
            a, e = lines[i].split("-->")
            text = re.sub(r"<[^>]+>", "", " ".join(lines[i + 1:])).strip()
            if text: out.append({"start": ts(a), "end": ts(e.strip().split()[0]), "text": text})
    else:
        for l in txt.splitlines():
            m = re.match(r"^\s*(\d+(?:\.\d+)?)\s+(.+)$", l)
            if m: out.append({"start": float(m.group(1)), "end": None, "text": m.group(2)})
        for i, c in enumerate(out):
            c["end"] = out[i + 1]["start"] if i + 1 < len(out) else max(c["start"] + 3, L)
    for c in out:
        m = re.match(r"^\s*(?:-\s*)?([A-Z][A-Za-z .'-]{0,24}):\s*(.+)$", c["text"])
        c["who"] = m.group(1).strip().upper() if m else "SPEAKER"
        c["say"] = re.sub(r"\[[^\]]*\]|\([^)]*\)|♪", "", m.group(2) if m else c["text"]).strip()
    return [c for c in out if c["say"] and c["start"] < L]


# ---------- effects: MMAudio ----------
def multipart(field, path):
    b = uuid.uuid4().hex
    head = (f"--{b}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{os.path.basename(path)}\"\r\n"
            f"Content-Type: video/mp4\r\n\r\n").encode()
    return head + open(path, "rb").read() + f"\r\n--{b}--\r\n".encode(), f"multipart/form-data; boundary={b}"


def effects(silent, L, out_wav, work):
    body, ctype = multipart("files", silent)
    up = urllib.request.urlopen(urllib.request.Request(SPACE + "/upload", data=body, headers={**UA, "Content-Type": ctype}), timeout=120)
    path = json.loads(up.read())[0]
    payload = {"data": [{"path": path, "meta": {"_type": "gradio.FileData"}}, FX_PROMPT, FX_NEGATIVE, FX_SEED, FX_STEPS, FX_CFG, L]}
    call = urllib.request.urlopen(urllib.request.Request(SPACE + "/call/video_to_audio", data=json.dumps(payload).encode(),
                                                         headers={**UA, "Content-Type": "application/json"}), timeout=60)
    eid = json.loads(call.read())["event_id"]
    sse = urllib.request.urlopen(urllib.request.Request(f"{SPACE}/call/video_to_audio/{eid}", headers=UA), timeout=900).read().decode()
    m = re.search(r"event: complete\s*\ndata: (.*)", sse)
    if not m:
        raise RuntimeError("MMAudio's free demo turned the job down. Usually its free quota is used up for now "
                           "(each person gets a few tries a day): try again later, or run with --no-effects.")
    url = json.loads(m.group(1))[0]["url"]
    raw = os.path.join(work, "effects-mmaudio" + (os.path.splitext(urllib.parse.urlparse(url).path)[1] or ".mp4"))
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r, open(raw, "wb") as fh:
        fh.write(r.read())
    ff("-i", raw, "-vn", "-af", f"highpass=f=40,loudnorm=I=-26:TP=-2:LRA=11,aresample={SR},apad=whole_dur={L},atrim=0:{L}", "-ac", "2", out_wav)
    return f"MMAudio (Space hkchengrex/MMAudio), prompt \"{FX_PROMPT}\", negative \"{FX_NEGATIVE}\", seed {FX_SEED}, {FX_STEPS} steps, guidance {FX_CFG}"


# ---------- music ----------
def feels_of(s):
    return {x.strip().capitalize() for x in re.split(r"[,;/|]", s or "") if x.strip()}


def music(src, genre, seed_text, L, out_wav, work):
    want = set(MOODS.get(genre, []))
    rnd = random.Random(int(hashlib.sha1(seed_text.encode()).hexdigest(), 16))
    if src == "incompetech":
        lib = json.load(urllib.request.urlopen(urllib.request.Request("https://incompetech.com/music/royalty-free/pieces.json", headers=UA), timeout=60))
        secs = lambda t: sum(int(x) * 60 ** i for i, x in enumerate(reversed((t or "0").split(":"))))
        pool = [p for p in lib if p.get("filename") and secs(p.get("length")) >= 30
                and (genre in DARK_OK or not feels_of(p.get("feel")) & OMINOUS)]
        top = max(len(feels_of(p.get("feel")) & want) for p in pool)
        best = sorted((p for p in pool if len(feels_of(p.get("feel")) & want) == top), key=lambda p: p["filename"])
        p = rnd.choice(best)
        mp3 = os.path.join(work, p["filename"])
        urllib.request.urlretrieve("https://incompetech.com/music/royalty-free/mp3-royaltyfree/" + urllib.parse.quote(p["filename"]), mp3)
        piece, credit = mp3, f"\"{p['title']}\" by Kevin MacLeod (incompetech.com), licensed under Creative Commons: By Attribution 4.0 (CC BY 4.0). Moods: {p.get('feel')}; matched {top} of {len(want)} genre moods."
    else:
        files = [src] if os.path.isfile(src) else [f for f in sorted(glob.glob(os.path.join(src, "**", "*"), recursive=True))
                                                   if os.path.splitext(f)[1].lower() in AUDIO]
        if not files:
            raise RuntimeError(f"no music files found in {src}")
        # your own files: a sub-folder named after the genre, or file names with the genre's moods, are preferred
        name_moods = lambda f: feels_of(re.sub(r"[_\-.]", ",", os.path.relpath(f, src) if os.path.isdir(src) else os.path.basename(f)))
        by_genre = [f for f in files if genre and genre.lower() in os.path.relpath(f, src if os.path.isdir(src) else os.path.dirname(f)).lower()]
        pool = by_genre or files
        if genre not in DARK_OK:
            pool = [f for f in pool if not name_moods(f) & OMINOUS] or pool
        top = max(len(name_moods(f) & want) for f in pool)
        best = [f for f in pool if len(name_moods(f) & want) == top]
        piece = rnd.choice(best)
        credit = f"{os.path.basename(piece)} from your music ({'files whose folder or name mention the genre' if by_genre else 'the whole folder'}; drawn from {len(best)} with the best mood match). Credit it as its licence asks."
    start = 20 if duration(piece) >= 20 + L else max(0.0, duration(piece) - L)
    ff("-ss", f"{start}", "-t", f"{L}", "-i", piece, "-af",
       f"afade=t=in:d=0.5,afade=t=out:st={L - 0.7}:d=0.7,loudnorm=I=-28:TP=-2:LRA=11,aresample={SR},apad=whole_dur={L},atrim=0:{L}", "-ac", "2", out_wav)
    return credit


# ---------- voices: Kokoro ----------
def voices(lines, L, out_wav, work, kdir, fixed_voice):
    try:
        from kokoro_onnx import Kokoro
        import soundfile as sf
    except ImportError:
        raise RuntimeError("Kokoro is not installed in this Python: pip install kokoro-onnx soundfile (see the skill's setup)")
    model, vb = os.path.join(kdir, "kokoro-v1.0.onnx"), os.path.join(kdir, "voices-v1.0.bin")
    if not (os.path.exists(model) and os.path.exists(vb)):
        raise RuntimeError(f"Kokoro's model files are not in {kdir}: download kokoro-v1.0.onnx and voices-v1.0.bin (see the skill's setup)")
    k = Kokoro(model, vb)
    who = list(dict.fromkeys(l["who"] for l in lines))
    cast = {w: fixed_voice or VOICES[i % len(VOICES)] for i, w in enumerate(who)}
    inputs, filters, placed = [], [], []
    for i, l in enumerate(lines):
        v = cast[l["who"]]; lang = "en-gb" if v[0] == "b" else "en-us"
        slot = max(0.6, min(l["end"], L) - l["start"])
        a, rate = k.create(l["say"], voice=v, speed=1.0, lang=lang)
        d = len(a) / rate
        if d > slot * 1.1:
            a, rate = k.create(l["say"], voice=v, speed=min(1.6, d / slot), lang=lang); d = len(a) / rate
        w = os.path.join(work, f"line{i + 1:02d}.wav"); sf.write(w, a, rate)
        g = -20.0 - mean_db(w); ms = int(l["start"] * 1000)
        inputs += ["-i", w]
        filters.append(f"[{i}:a]aresample={SR},pan=stereo|c0=c0|c1=c0,volume={g:.1f}dB,adelay={ms}|{ms},apad=whole_dur={L}[v{i}]")
        placed.append((l["start"], l["start"] + d, l["who"], v))
    mixv = "".join(f"[v{i}]" for i in range(len(lines))) + (f"amix=inputs={len(lines)}:duration=longest:normalize=0," if len(lines) > 1 else "")
    ff(*inputs, "-filter_complex", ";".join(filters) + ";" + mixv + f"atrim=0:{L}[o]", "-map", "[o]", out_wav)
    return placed, cast


# ---------- mix ----------
def mix(fx, mu, vo, spans, L, out_wav):
    duck = "+".join(f"between(t,{max(0, a - 0.15):.2f},{b + 0.25:.2f})" for a, b, *_ in spans)
    vol = f"volume='if({duck},0.45,1)':eval=frame," if spans else ""
    ff("-i", fx, "-i", mu, "-i", vo, "-filter_complex",
       f"[0:a][1:a]amix=inputs=2:normalize=0,{vol}aformat=channel_layouts=stereo[bed];"
       f"[bed][2:a]amix=inputs=2:duration=first:normalize=0,atrim=0:{L},alimiter=limit=0.89:level=false[m]",
       "-map", "[m]", "-ar", f"{SR}", out_wav)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--captions", help=".srt, .vtt, or a .txt with one line per caption: '<start seconds> [NAME:] text'")
    ap.add_argument("--genre", choices=list(MOODS), help="picks the music moods (the study's table); default Drama")
    ap.add_argument("--music", help="a folder of music files, one file, or 'incompetech'")
    ap.add_argument("--out"); ap.add_argument("--length", type=float, default=8.0)
    ap.add_argument("--no-effects", action="store_true"); ap.add_argument("--no-music", action="store_true"); ap.add_argument("--no-voices", action="store_true")
    ap.add_argument("--kokoro-dir", default=os.path.expanduser("~/.cache/three-layers"))
    ap.add_argument("--voice", help="one Kokoro voice for every speaker, e.g. af_heart (default: a different voice per speaker label)")
    a = ap.parse_args()
    for t in ("ffmpeg", "ffprobe"):
        if not shutil.which(t): sys.exit("FFmpeg is needed: https://ffmpeg.org/download.html")
    if not os.path.isfile(a.video): sys.exit(f"no such video: {a.video}")
    L = min(max(a.length, 1.0), 10.0)
    if a.length > 10: print("warning: MMAudio makes at most about 10 s; using 10 s", file=sys.stderr)
    total = duration(a.video)
    if total > L + 0.05: print(f"note: the video is {total:.1f} s; only the first {L:g} s are rebuilt", file=sys.stderr)
    L = round(min(L, total), 2)
    name = os.path.splitext(os.path.basename(a.video))[0]
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.video)), name + "-three-layers")
    work = os.path.join(out, "work"); os.makedirs(work, exist_ok=True)
    genre = a.genre or "Drama"
    notes = {"effects": "skipped (--no-effects)", "music": "skipped (--no-music or no --music given)", "voices": "skipped (no captions)"}
    silent = os.path.join(out, "clip-silent.mp4")
    ff("-i", a.video, "-t", f"{L}", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", silent)
    print(f"muted clip: {silent} ({L:g} s); the original sound is not used")
    fx, mu, vo = (os.path.join(out, f) for f in ("effects.wav", "music.wav", "voices.wav"))
    if not a.no_effects:
        print("effects: sending the silent clip to MMAudio (a minute or two, sometimes a queue)...", flush=True)
        try: notes["effects"] = effects(silent, L, fx, work)
        except Exception as e: notes["effects"] = f"skipped: {e}"; print("effects skipped:", e, file=sys.stderr)
    if a.music and not a.no_music:
        try: notes["music"] = music(a.music, genre, name, L, mu, work)
        except Exception as e: notes["music"] = f"skipped: {e}"; print("music skipped:", e, file=sys.stderr)
    spans, cast = [], {}
    if a.captions and not a.no_voices:
        lines = parse_captions(open(a.captions, encoding="utf-8-sig").read(), L)
        if lines:
            try:
                spans, cast = voices(lines, L, vo, work, a.kokoro_dir, a.voice)
                notes["voices"] = (f"Kokoro-82M (kokoro-onnx), {len(lines)} line(s) at their caption times; voices: "
                                   + ", ".join(f"{w} = {v}" for w, v in cast.items()))
            except Exception as e: notes["voices"] = f"skipped: {e}"; print("voices skipped:", e, file=sys.stderr)
        else: notes["voices"] = "skipped: no caption lines with words inside the clip"
    elif a.no_voices: notes["voices"] = "skipped (--no-voices)"
    for p in (fx, mu, vo):
        if not os.path.exists(p): silence(p, L)
    mixed = os.path.join(out, "mix.wav"); mix(fx, mu, vo, spans, L, mixed)
    final = os.path.join(out, f"{name}-three-layers.mp4")
    ff("-i", silent, "-i", mixed, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", final)
    md = [f"# Three layers: {name}", "", f"The first {L:g} s of `{os.path.basename(a.video)}`, muted, rebuilt by fixed rules. "
          "The original sound was never read.", "", f"- **Effects**: {notes['effects']}", f"- **Music** (genre {genre}): {notes['music']}",
          f"- **Voices**: {notes['voices']}",
          "- **Mix**: effects -26 LUFS with hum under 40 Hz removed, music -28 LUFS, voices -20 dB; effects and music duck to 0.45 "
          "while anyone speaks; peaks limited to 0.89.", ""]
    if spans:
        md += ["| line | from | to | speaker | voice |", "|---|---|---|---|---|"] + [f"| {i + 1} | {s:.2f} | {e:.2f} | {w} | {v} |" for i, (s, e, w, v) in enumerate(spans)] + [""]
    md += ["Silent layers stay in the folder as silence, so every file has the same length. "
           "Voices are cast by speaker label, not by who is on screen; keep the AI's choices visible when you show the result."]
    open(os.path.join(out, "notes.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(f"{k}: {v}" for k, v in notes.items()))
    print(f"done: {final}")


if __name__ == "__main__":
    main()
