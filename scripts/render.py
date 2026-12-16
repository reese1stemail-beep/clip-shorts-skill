"""Render every clip in <project>/clips.json as a finished 1080x1920 short.

  PY render.py <project> [--only 1,3] [--fast]

Per clip: cut the segment, find the speaker(s) shot by shot, reframe to 9:16
(track one speaker, split-screen two, or fit the whole frame over a blurred
background), burn in word-by-word captions and the optional hook text,
normalise loudness to -14 LUFS, and write:
  <project>/out/NN-title.mp4      the clip
  <project>/out/sheets/NN.jpg     8 frames from the finished clip, for checking
  <project>/out/posting.md        captions, titles and hashtags for each platform
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

import cv2
import numpy as np

from common import apply_fixes, fmt_t, load_project, snap

OW, OH, FPS = 1080, 1920, 30
COLORS = {"yellow": "00FFFF", "green": "66FF00", "cyan": "FFFF00", "red": "3030FF", "white": "FFFFFF",
          "orange": "0099FF", "pink": "B469FF"}  # ASS colours are BBGGRR
FIT_Y = 860            # centre of the video band in "fit" layout
CAP_Y = {"track": 1250, "fit": 1300, "full": 1250, "split": 960}
HOOK_TOP_Y = 300


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        sys.exit(f"FAILED: {' '.join(cmd)}\n{r.stderr[-2000:]}")
    return r


# ---------------------------------------------------------------- analysis
def analyze(seg):
    cap = cv2.VideoCapture(seg)
    sw, sh = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    casc = cv2.CascadeClassifier(os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml"))
    step = FPS // 5
    dw = min(640, sw)
    dh = int(round(sh * dw / sw))
    k = sw / dw
    prev, cuts, samples, n = None, [0], {}, 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        tiny = cv2.cvtColor(cv2.resize(f, (64, 36), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        tiny = tiny.astype(np.int16)
        if prev is not None and np.abs(tiny - prev).mean() > 25 and n - cuts[-1] >= int(FPS * 0.4):
            cuts.append(n)
        prev = tiny
        if n % step == 0:
            g = cv2.cvtColor(cv2.resize(f, (dw, dh), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
            ms = (max(24, dw // 25),) * 2
            found = casc.detectMultiScale(g, scaleFactor=1.1, minNeighbors=6, minSize=ms)
            if len(found) == 0:  # dark or flat footage: retry with boosted contrast
                found = casc.detectMultiScale(cv2.equalizeHist(g), scaleFactor=1.1, minNeighbors=6, minSize=ms)
            samples[n] = [((x + w / 2) * k, (y + h / 2) * k, w * k) for (x, y, w, h) in found]
        n += 1
    cap.release()
    return sw, sh, n, cuts, samples


def clusters_for(idx, samples, sw):
    faces = sorted(((f[0], f[1], f[2], i) for i in idx for f in samples[i]), key=lambda t: t[0])
    groups = []
    for f in faces:
        if groups and f[0] - groups[-1][-1][0] < 0.12 * sw:
            groups[-1].append(f)
        else:
            groups.append([f])
    need = max(1, int(np.ceil(0.35 * len(idx))))
    out = []
    for g in groups:
        frames = {f[3] for f in g}
        if len(frames) >= need:
            out.append({"cx": float(np.median([f[0] for f in g])), "cy": float(np.median([f[1] for f in g])),
                        "size": float(np.median([f[2] for f in g])), "n": len(frames), "faces": g})
    return out


def plan_frames(sw, sh, n, cuts, samples, layout):
    """Per frame: (mode, x, xa, ya, xb, yb)."""
    cw = int(round(sh * 9 / 16)) // 2 * 2
    vertical = sw <= cw + 4
    bounds = [c for c in cuts if c < n] + [n]
    frames = [None] * n
    shot_modes = []
    for a, b in zip(bounds, bounds[1:]):
        if b <= a:
            continue
        idx = sorted(i for i in samples if a <= i < b)
        cl = clusters_for(idx, samples, sw) if idx else []
        if vertical:
            mode = "full"
        elif layout == "fit":
            mode = "fit"
        elif layout == "track":
            mode = "track"
        elif layout == "split":
            mode = "split" if len(cl) >= 2 else "track"
        else:  # auto
            if not cl or len(cl) >= 3:
                mode = "fit"
            elif len(cl) == 2:
                big = sorted(cl, key=lambda c: -c["n"])
                mode = "split" if abs(big[0]["cx"] - big[1]["cx"]) > cw * 0.6 else "track"
            else:
                mode = "track"
        shot_modes.append((a, b, mode))
        x = xa = xb = sw / 2
        ya = yb = sh / 2
        if mode == "track":
            if len(cl) == 2 and abs(cl[0]["cx"] - cl[1]["cx"]) <= cw * 0.6:
                xs = np.full(b - a, (cl[0]["cx"] + cl[1]["cx"]) / 2)
            elif cl:
                main = max(cl, key=lambda c: (c["n"], c["size"]))
                pts = {}
                for f in main["faces"]:
                    if f[3] not in pts or abs(f[0] - main["cx"]) < abs(pts[f[3]] - main["cx"]):
                        pts[f[3]] = f[0]
                si = sorted(pts)
                xs = np.interp(np.arange(a, b), si, [pts[i] for i in si])
                win = FPS
                if len(xs) > win:
                    pad = np.pad(xs, (win // 2, win - win // 2 - 1), mode="edge")
                    xs = np.convolve(pad, np.ones(win) / win, mode="valid")
                if np.ptp(xs) < 0.12 * cw:
                    xs = np.full(b - a, float(np.median(xs)))
            else:
                xs = np.full(b - a, sw / 2)
            xs = np.clip(xs, cw / 2, sw - cw / 2)
            for j, i in enumerate(range(a, b)):
                frames[i] = ("track", float(xs[j]), 0, 0, 0, 0)
            continue
        if mode == "split":
            two = sorted(sorted(cl, key=lambda c: -c["n"])[:2], key=lambda c: c["cx"])
            xa, ya, xb, yb = two[0]["cx"], two[0]["cy"], two[1]["cx"], two[1]["cy"]
        for i in range(a, b):
            frames[i] = (mode, x, xa, ya, xb, yb)
    return frames, cw, shot_modes


# ---------------------------------------------------------------- drawing
def fit(f, sw, sh):
    # blurred, darkened full-screen background
    bw, bh = OW // 8, OH // 8
    if sw / sh > bw / bh:
        cwid = int(sh * bw / bh)
        src = f[:, (sw - cwid) // 2:(sw - cwid) // 2 + cwid]
    else:
        chei = int(sw * bh / bw)
        src = f[(sh - chei) // 2:(sh - chei) // 2 + chei]
    bg = cv2.GaussianBlur(cv2.resize(src, (bw, bh), interpolation=cv2.INTER_AREA), (0, 0), 4)
    bg = (cv2.resize(bg, (OW, OH), interpolation=cv2.INTER_LINEAR) * 0.55).astype(np.uint8)
    s = min(OW / sw, OH / sh)
    fw, fh = int(round(sw * s)) // 2 * 2, int(round(sh * s)) // 2 * 2
    fg = cv2.resize(f, (fw, fh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    cy = FIT_Y if fh < OH * 0.7 else OH // 2
    y0 = max(0, min(OH - fh, cy - fh // 2))
    x0 = (OW - fw) // 2
    bg[y0:y0 + fh, x0:x0 + fw] = fg
    return bg


def pane(f, sw, sh, cx, cy, pw, ph):
    w = min(sw, sh * pw / ph)
    h = w * ph / pw
    x0 = int(round(min(max(cx - w / 2, 0), sw - w)))
    y0 = int(round(min(max(cy + 0.12 * h - h / 2, 0), sh - h)))
    return cv2.resize(f[y0:y0 + int(h), x0:x0 + int(w)], (pw, ph), interpolation=cv2.INTER_CUBIC)


def compose(f, plan, sw, sh, cw):
    mode, x, xa, ya, xb, yb = plan
    if mode == "track":
        x0 = int(round(x - cw / 2))
        return cv2.resize(f[:, x0:x0 + cw], (OW, OH), interpolation=cv2.INTER_CUBIC)
    if mode == "split":
        out = np.empty((OH, OW, 3), np.uint8)
        out[:OH // 2] = pane(f, sw, sh, xa, ya, OW, OH // 2)
        out[OH // 2:] = pane(f, sw, sh, xb, yb, OW, OH // 2)
        out[OH // 2 - 3:OH // 2 + 3] = 0
        return out
    return fit(f, sw, sh)


# ---------------------------------------------------------------- captions
def ass_time(t):
    t = max(0.0, t)
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def clean(w):
    return re.sub(r"[{}\\]", "", w)


def caption_groups(words):
    groups, cur = [], []
    for w in words:
        if cur:
            gap = w["start"] - cur[-1]["end"]
            chars = sum(len(x["word"]) + 1 for x in cur) + len(w["word"])
            if len(cur) >= 3 or chars > 16 or gap > 0.6 or cur[-1]["word"][-1:] in ".!?,;:":
                groups.append(cur)
                cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    return groups


def write_ass(path, words, clip, st, fixes, mode_at, dur):
    hi = COLORS.get(st["highlight"], COLORS["yellow"])
    size = int(st["caption_size"])
    font = st["font"]
    hook = (clip.get("hook") or "").strip()
    hook_end = min(float(st.get("hook_seconds", 3.0)), dur) if hook else 0
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {OW}", f"PlayResY: {OH}", "WrapStyle: 0",
        "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
        "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding",
        f"Style: Cap,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,1,0,1,7,3,5,"
        "90,90,0,1",
        f"Style: Hook,{font},{int(size * 0.72)},&H00111111,&H00111111,&H00FFFFFF,&H00FFFFFF,-1,0,0,0,100,100,0,0,"
        "3,16,0,8,110,110,0,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    if hook:
        split = mode_at(0) == "split"
        pos = r"{\an5\pos(540,860)}" if split else r"{\an8\pos(540,%d)}" % HOOK_TOP_Y
        lines.append(f"Dialogue: 1,{ass_time(0)},{ass_time(hook_end)},Hook,,0,0,0,,{pos}"
                     f"{clean(apply_fixes(hook, fixes)).upper()}")
    if st["captions"]:
        groups = caption_groups(words)
        for gi, g in enumerate(groups):
            nxt = groups[gi + 1][0]["start"] if gi + 1 < len(groups) else dur
            texts = [clean(apply_fixes(w["word"], fixes)).upper() for w in g]
            for k, w in enumerate(g):
                t0 = w["start"] if k else g[0]["start"]
                if k + 1 < len(g):
                    t1 = g[k + 1]["start"]
                else:
                    t1 = nxt if nxt - w["end"] < 0.3 else w["end"] + 0.3
                t0, t1 = max(0.0, t0), min(dur, t1)
                if t1 - t0 < 0.02:
                    continue
                y = CAP_Y.get(mode_at(t0), 1250)
                if hook and t0 < hook_end and mode_at(t0) == "split":
                    y = 1080
                pop = r"\fscx88\fscy88\t(0,90,\fscx100\fscy100)" if k == 0 else ""
                parts = [(r"{\c&H%s&}%s{\c&HFFFFFF&}" % (hi, t)) if j == k else t for j, t in enumerate(texts)]
                lines.append(f"Dialogue: 0,{ass_time(t0)},{ass_time(t1)},Cap,,0,0,0,,"
                             f"{{\\an5\\pos(540,{y}){pop}}}{' '.join(parts)}")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


# ---------------------------------------------------------------- per clip
def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "clip").lower()).strip("-")[:40] or "clip"


def contact_sheet(video, path):
    cap = cv2.VideoCapture(video)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    tiles = []
    for p in np.linspace(0.03, 0.97, 8):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(total * p))
        ok, f = cap.read()
        f = f if ok else np.zeros((OH, OW, 3), np.uint8)
        t = cv2.resize(f, (216, 384), interpolation=cv2.INTER_AREA)
        cv2.putText(t, f"{p * total / FPS:.1f}s", (6, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
        tiles.append(t)
    cap.release()
    cv2.imwrite(path, np.vstack([np.hstack(tiles[:4]), np.hstack(tiles[4:])]))


def render_clip(project, meta, words, plan, st, clip, fast):
    s, e, cw_words = snap(clip, words)
    dur = e - s
    cid = int(clip["id"])
    work = os.path.join(project, "work", f"clip{cid:02d}")
    os.makedirs(work, exist_ok=True)
    seg = os.path.join(work, "seg.mp4")
    print(f"#{cid} {fmt_t(s)} -> {fmt_t(e)} ({dur:.1f}s): cutting...", flush=True)
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{s:.3f}", "-i", meta["source"],
         "-t", f"{dur:.3f}", "-map", "0:v:0", "-map", "0:a:0?", "-r", str(FPS), "-vf", "setsar=1",
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "14", "-c:a", "aac", "-b:a", "256k", seg])

    print(f"#{cid} finding faces and shots...", flush=True)
    sw, sh, n, cuts, samples = analyze(seg)
    frames, cw, shots = plan_frames(sw, sh, n, cuts, samples, clip.get("layout", "auto"))
    summary = ", ".join(f"{a / FPS:.1f}s {m}" for a, b, m in shots)
    print(f"#{cid} {len(shots)} shot(s): {summary}", flush=True)

    def mode_at(t):
        return frames[min(n - 1, max(0, int(t * FPS)))][0] if n else "fit"

    rel = [{"start": w["start"] - s, "end": w["end"] - s, "word": w["word"]} for w in cw_words]
    write_ass(os.path.join(work, "captions.ass"), rel, clip, st, plan.get("fixes"), mode_at, dur)

    out_dir = os.path.join(project, "out")
    os.makedirs(os.path.join(out_dir, "sheets"), exist_ok=True)
    for old in os.listdir(out_dir):
        if old.startswith(f"{cid:02d}-") and old.endswith(".mp4"):
            os.remove(os.path.join(out_dir, old))
    out = os.path.join(out_dir, f"{cid:02d}-{slugify(clip.get('title'))}.mp4")
    log = open(os.path.join(work, "ffmpeg.log"), "w")
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{OW}x{OH}", "-r", str(FPS), "-i", "-",
           "-i", "seg.mp4", "-map", "0:v", "-map", "1:a:0?", "-vf", "ass=captions.ass",
           "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
           "-c:v", "libx264", "-preset", "veryfast" if fast else "medium", "-crf", "19", "-pix_fmt", "yuv420p",
           "-profile:v", "high", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
           "-shortest", os.path.abspath(out)]
    print(f"#{cid} rendering...", flush=True)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=log, cwd=work)
    cap = cv2.VideoCapture(seg)
    i = 0
    try:
        while i < n:
            ok, f = cap.read()
            if not ok:
                break
            proc.stdin.write(compose(f, frames[i], sw, sh, cw).tobytes())
            i += 1
    except BrokenPipeError:
        pass
    cap.release()
    proc.stdin.close()
    proc.wait()
    log.close()
    if proc.returncode != 0:
        sys.exit(f"#{cid} FAILED, see {os.path.join(work, 'ffmpeg.log')}:\n"
                 + open(os.path.join(work, "ffmpeg.log")).read()[-2000:])
    sheet = os.path.join(out_dir, "sheets", f"{cid:02d}.jpg")
    contact_sheet(out, sheet)
    real = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out])
                 .stdout.strip() or 0)
    print(f"#{cid} DONE {out}  ({real:.1f}s)  sheet: {sheet}", flush=True)
    return {"id": cid, "file": out, "dur": real, "start": s, "end": e, "shots": summary}


def write_posting(project, meta, plan, st, results):
    credit = st.get("credit") or ""
    req = st.get("required_hashtags") or []
    lines = [f"# Posting sheet: {meta.get('title', '')}", "",
             f"Source: {meta.get('url') or meta.get('source')}", ""]
    for c in plan["clips"]:
        r = results.get(int(c["id"]))
        if not r:
            continue
        tags = []
        for t in list(c.get("hashtags") or []) + req:
            t = "#" + t.lstrip("#")
            if t.lower() not in [x.lower() for x in tags]:
                tags.append(t)
        cap = (c.get("caption") or c.get("title") or "").strip()
        title = (c.get("title") or "").strip()
        yt_title = title if len(title) <= 90 else title[:87] + "..."
        yt_tags = tags + ([] if "#shorts" in [t.lower() for t in tags] else ["#shorts"])
        lines += [
            f"## {int(c['id']):02d}. {title}", "",
            f"File: `{os.path.relpath(r['file'], project)}` ({r['dur']:.1f}s, "
            f"from {fmt_t(r['start'])} to {fmt_t(r['end'])} of the source)", "",
            "**TikTok / Instagram caption**", "", "```",
            "\n".join(x for x in [cap, credit, " ".join(tags)] if x), "```", "",
            "**YouTube Shorts title**", "", "```", f"{yt_title} #shorts"[:100], "```", "",
            "**YouTube Shorts description**", "", "```",
            "\n".join(x for x in [cap, credit, " ".join(yt_tags)] if x), "```", "",
        ]
    path = os.path.join(project, "out", "posting.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--only", default="", help="comma-separated clip ids")
    ap.add_argument("--fast", action="store_true", help="faster, slightly larger files (for previews)")
    args = ap.parse_args()
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg is not on PATH: run setup.py")
    project, meta, words, plan, st = load_project(args.project)
    only = {int(x) for x in args.only.split(",") if x.strip()}
    res_path = os.path.join(project, "out", "results.json")
    results = {}
    if os.path.exists(res_path):
        results = {int(k): v for k, v in json.load(open(res_path, encoding="utf-8")).items()}
    for clip in plan["clips"]:
        if only and int(clip["id"]) not in only:
            continue
        results[int(clip["id"])] = render_clip(project, meta, words, plan, st, clip, args.fast)
        with open(res_path, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2)
    print("Posting sheet:", write_posting(project, meta, plan, st, results))


if __name__ == "__main__":
    sys.exit(main())
