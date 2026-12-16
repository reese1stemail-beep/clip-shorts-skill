"""Shared helpers: loading the project, time parsing, snapping clips to word boundaries."""
import json
import os
import re

DEFAULT_SETTINGS = {
    "min": 30,              # seconds
    "max": 60,              # seconds
    "captions": True,
    "font": "Arial Black",  # installed on every Windows PC
    "highlight": "yellow",  # yellow, green, cyan, red, white
    "caption_size": 96,
    "required_hashtags": [],
    "credit": "",           # e.g. "@creatorhandle" - added to every post caption
}


def parse_t(v):
    """Seconds from 75.2, "75.2", "1:15.2" or "1:01:15"."""
    if isinstance(v, (int, float)):
        return float(v)
    parts = [float(p) for p in str(v).strip().split(":")]
    t = 0.0
    for p in parts:
        t = t * 60 + p
    return t


def fmt_t(s):
    s = max(0.0, s)
    m, sec = divmod(s, 60)
    h, m = divmod(int(m), 60)
    return (f"{h}:{m:02d}:{sec:04.1f}" if h else f"{m:02d}:{sec:04.1f}")


def load_project(project):
    project = os.path.expanduser(project)
    meta = json.load(open(os.path.join(project, "meta.json"), encoding="utf-8"))
    tr = json.load(open(os.path.join(project, "transcript.json"), encoding="utf-8"))
    plan = json.load(open(os.path.join(project, "clips.json"), encoding="utf-8"))
    settings = dict(DEFAULT_SETTINGS)
    settings.update(plan.get("settings") or {})
    words = [w for s in tr["segments"] for w in s["words"]]
    return project, meta, words, plan, settings


def apply_fixes(text, fixes):
    for wrong, right in (fixes or {}).items():
        text = re.sub(r"(?i)\b" + re.escape(wrong) + r"\b", right, text)
    return text


def snap(clip, words):
    """Move the clip edges onto word boundaries so no word is cut in half.

    Returns (start, end, clip_words) with a little breathing room, never
    reaching into the neighbouring words."""
    s, e = parse_t(clip["start"]), parse_t(clip["end"])
    inside = [i for i, w in enumerate(words) if w["end"] > s + 0.05 and w["start"] < e - 0.05]
    if not inside:
        return s, e, []
    i0, i1 = inside[0], inside[-1]
    # A word that straddles an edge is included whole when most of it is inside.
    w0, w1 = words[i0], words[i1]
    if w0["start"] < s and (s - w0["start"]) > (w0["end"] - w0["start"]) / 2 and i0 < i1:
        i0 += 1
    if w1["end"] > e and (w1["end"] - e) > (w1["end"] - w1["start"]) / 2 and i1 > i0:
        i1 -= 1
    prev_end = words[i0 - 1]["end"] if i0 > 0 else 0.0
    next_start = words[i1 + 1]["start"] if i1 + 1 < len(words) else words[i1]["end"] + 1.0
    start = max(prev_end + 0.02, words[i0]["start"] - 0.12, 0.0)
    end = min(next_start - 0.02, words[i1]["end"] + 0.35)
    return start, end, words[i0:i1 + 1]
