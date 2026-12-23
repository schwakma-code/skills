#!/usr/bin/env python3
"""sound-compare: measure two versions of a clip the same way and say how they differ.

Measures, with FFmpeg only (no Python packages):
- loudness: integrated loudness in LUFS (EBU R128, ffmpeg ebur128)
- loudness range: LRA in LU, how far the sound swings between quiet and loud (ebur128)
- true peak: dBTP (ebur128 peak=true)
- brightness: mean spectral centroid in Hz (ffmpeg aspectralstats); higher = brighter

These are the measures used in the "Three Layers of Sound" study. A difference is called out in
words only when it passes the study's thresholds: 1 LU of loudness, 150 Hz of brightness,
1 LU of loudness range. Smaller differences are reported as "about the same".

Usage:
  sound_compare.py ORIGINAL REMAKE [--out DIR] [--start S] [--duration S] [--label-a A] [--label-b B]
  sound_compare.py FOLDER_A FOLDER_B ...   (pairs files whose names match, ignoring extension)
Writes DIR/compare.csv (one row per pair) and DIR/report.md.
"""
import argparse, csv, os, re, shutil, statistics, subprocess, sys

MEDIA = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi", ".wav", ".mp3", ".flac", ".m4a", ".aac", ".ogg", ".opus"}
LOUD, BRIGHT, RANGE = 1.0, 150, 1.0  # thresholds from the study


def window(args):
    w = []
    if args.start: w += ["-ss", str(args.start)]
    if args.duration: w += ["-t", str(args.duration)]
    return w


def measure(path, args):
    base = ["ffmpeg", "-hide_banner", "-nostats"] + window(args) + ["-i", path, "-vn"]
    e = subprocess.run(base + ["-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    if "Summary:" not in e:
        raise RuntimeError(f"FFmpeg found no audio in {path}")
    summ = e[e.rindex("Summary:"):]
    get = lambda pat: (lambda m: float(m.group(1)) if m else None)(re.search(pat, summ))
    lufs, lra, peak = get(r"I:\s+(-?[\d.]+|-inf) LUFS"), get(r"LRA:\s+([\d.]+) LU"), get(r"Peak:\s+(-?[\d.]+) dBFS")
    s = subprocess.run(base + ["-af", "aspectralstats=measure=centroid,ametadata=print:file=-", "-f", "null", "-"],
                       capture_output=True, text=True).stdout
    c = [float(x) for x in re.findall(r"centroid=([\d.]+)", s)]
    return {"lufs": lufs, "lra": lra, "peak": peak, "centroid": round(statistics.mean(c)) if c else None}


def pairs(a, b):
    if os.path.isfile(a) and os.path.isfile(b):
        return [(a, b)]
    if os.path.isdir(a) and os.path.isdir(b):
        stem = lambda f: os.path.splitext(f)[0]
        A = {stem(f): f for f in sorted(os.listdir(a)) if os.path.splitext(f)[1].lower() in MEDIA}
        B = {stem(f): f for f in sorted(os.listdir(b)) if os.path.splitext(f)[1].lower() in MEDIA}
        both = sorted(set(A) & set(B))
        for k in sorted(set(A) ^ set(B)):
            print(f"no partner, skipped: {k}", file=sys.stderr)
        return [(os.path.join(a, A[k]), os.path.join(b, B[k])) for k in both]
    sys.exit("Give two files, or two folders whose files share names.")


def words(m, lb):
    out = []
    g = m["lufs_b"] - m["lufs_a"]
    out.append(f"{abs(g):.1f} LU {'louder' if g > 0 else 'quieter'}" if abs(g) >= LOUD else "about as loud")
    if m["centroid_a"] is not None and m["centroid_b"] is not None:
        h = m["centroid_b"] - m["centroid_a"]
        out.append(f"{'brighter' if h > 0 else 'darker'} ({h:+d} Hz)" if abs(h) >= BRIGHT else "about as bright")
    r = m["lra_b"] - m["lra_a"]
    out.append(f"{'swings more' if r > 0 else 'swings less'} ({r:+.1f} LU of range)" if abs(r) >= RANGE else "swings about the same")
    return f"The {lb} is " + ", ".join(out) + "."


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("a"); p.add_argument("b")
    p.add_argument("--out", default="sound-compare")
    p.add_argument("--start", type=float); p.add_argument("--duration", type=float)
    p.add_argument("--label-a", default="original"); p.add_argument("--label-b", default="remake")
    args = p.parse_args()
    if not shutil.which("ffmpeg"):
        sys.exit("FFmpeg is needed: https://ffmpeg.org/download.html")
    os.makedirs(args.out, exist_ok=True)
    rows = []
    for fa, fb in pairs(args.a, args.b):
        try:
            A, B = measure(fa, args), measure(fb, args)
        except RuntimeError as err:
            print(err, file=sys.stderr); continue
        m = {"file_a": fa, "file_b": fb}
        for k in ("lufs", "lra", "peak", "centroid"):
            m[f"{k}_a"], m[f"{k}_b"] = A[k], B[k]
        m["gap"] = round(m["lufs_b"] - m["lufs_a"], 1) if None not in (m["lufs_a"], m["lufs_b"]) else None
        m["summary"] = words(m, args.label_b) if m["gap"] is not None else "no loudness measured"
        rows.append(m)
        print(f"{os.path.basename(fa)}: {m['summary']}")
    if not rows:
        sys.exit("Nothing measured.")
    cols = ["file_a", "file_b", "lufs_a", "lufs_b", "gap", "lra_a", "lra_b", "peak_a", "peak_b", "centroid_a", "centroid_b", "summary"]
    with open(os.path.join(args.out, "compare.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows)
    la, lb = args.label_a, args.label_b
    win = f" Window: {args.start or 0} s" + (f" for {args.duration} s" if args.duration else " to the end") + "." if (args.start or args.duration) else ""
    md = [f"# Sound compare: {la} against {lb}", "",
          f"{len(rows)} pair(s), measured with FFmpeg the same way.{win} "
          f"Loudness in LUFS (higher = louder), range in LU (how far it swings), true peak in dBTP, "
          f"brightness as mean spectral centroid in Hz. Differences under {LOUD:g} LU, {BRIGHT} Hz or {RANGE:g} LU of range "
          f"are called \"about the same\".", "",
          f"| {la} | {lb} | loudness {la} → {lb} | gap | range {la} → {lb} | peak {la} → {lb} | brightness {la} → {lb} |",
          "|---|---|---|---|---|---|---|"]
    f = lambda v, d=1: "–" if v is None else (f"{v:.{d}f}" if isinstance(v, float) else str(v))
    for m in rows:
        md.append(f"| {os.path.basename(m['file_a'])} | {os.path.basename(m['file_b'])} | {f(m['lufs_a'])} → {f(m['lufs_b'])} | "
                  f"{'+' if (m['gap'] or 0) > 0 else ''}{f(m['gap'])} | {f(m['lra_a'])} → {f(m['lra_b'])} | {f(m['peak_a'])} → {f(m['peak_b'])} | "
                  f"{f(m['centroid_a'])} → {f(m['centroid_b'])} |")
    md += ["", "## In words", ""] + [f"- **{os.path.basename(m['file_a'])}**: {m['summary']}" for m in rows]
    if len(rows) > 1:
        g = [m["gap"] for m in rows if m["gap"] is not None]
        md += ["", f"Across all pairs: the {lb} is louder in {sum(x >= LOUD for x in g)}, quieter in {sum(x <= -LOUD for x in g)}, "
               f"about as loud in {sum(abs(x) < LOUD for x in g)}; median gap {statistics.median(g):+.1f} LU."]
    md += ["", "## Limits", "",
           "- These describe the sound as a whole: they cannot say which sound (a voice, a footstep, the music) made the difference. Listen too.",
           "- Loudness depends on the window: compare the same seconds of both versions (use --start and --duration).",
           "- A measured difference is not a judgement of quality, and very short clips (under 3 s) give an unreliable loudness range."]
    open(os.path.join(args.out, "report.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print(f"wrote {os.path.join(args.out, 'compare.csv')} and report.md")


if __name__ == "__main__":
    main()
