"""Transcribe the project's source video with word-level timing.

  PY transcribe.py <project> [--model small] [--lang en]

Writes <project>/transcript.json (segments with words) and
<project>/transcript.txt (one timestamped line per sentence, for reading).
Uses an NVIDIA GPU when there is one, otherwise the CPU (a 1-hour video takes
roughly 10-30 minutes on CPU with the small model).
"""
import argparse
import json
import os
import sys
import time

from faster_whisper import WhisperModel


def fmt_t(s):
    s = int(s)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--model", default="small", help="tiny, base, small, medium, large-v3")
    ap.add_argument("--lang", default=None, help="language code, e.g. en; default: detect")
    args = ap.parse_args()
    project = os.path.expanduser(args.project)
    meta = json.load(open(os.path.join(project, "meta.json"), encoding="utf-8"))

    device, ctype = "cpu", "int8"
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            device, ctype = "cuda", "float16"
    except Exception:
        pass
    print(f"Loading {args.model} on {device} (first run downloads the model)...", flush=True)
    model = WhisperModel(args.model, device=device, compute_type=ctype)
    segs, info = model.transcribe(meta["source"], word_timestamps=True, vad_filter=True,
                                  language=args.lang, beam_size=5)
    total = info.duration or 1
    out, t0, last = [], time.time(), 0
    for s in segs:
        words = [{"start": round(w.start, 3), "end": round(w.end, 3), "word": w.word.strip()}
                 for w in (s.words or []) if w.word.strip()]
        out.append({"start": round(s.start, 3), "end": round(s.end, 3), "text": s.text.strip(), "words": words})
        if time.time() - last > 15:
            last = time.time()
            print(f"  {fmt_t(s.end)} / {fmt_t(total)}  ({100 * s.end / total:.0f}%)", flush=True)

    with open(os.path.join(project, "transcript.json"), "w", encoding="utf-8") as f:
        json.dump({"language": info.language, "duration": total, "segments": out}, f, ensure_ascii=False)
    with open(os.path.join(project, "transcript.txt"), "w", encoding="utf-8") as f:
        for s in out:
            f.write(f"[{fmt_t(s['start'])}] {s['text']}\n")
    print(f"Done in {time.time() - t0:.0f}s: {len(out)} segments, language {info.language}. "
          f"Read {os.path.join(project, 'transcript.txt')}")


if __name__ == "__main__":
    sys.exit(main())
