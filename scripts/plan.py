"""Check clips.json before rendering.

  PY plan.py <project>

For every clip: the snapped start/end, the length, the opening and closing
words, and warnings (too short/long, starts or ends mid-sentence).
Exit code 1 when a clip is outside the allowed length.
"""
import sys

from common import apply_fixes, fmt_t, load_project, snap


def main():
    project, meta, words, plan, st = load_project(sys.argv[1])
    bad = 0
    for c in plan["clips"]:
        s, e, cw = snap(c, words)
        d = e - s
        text = apply_fixes(" ".join(w["word"] for w in cw), plan.get("fixes"))
        warn = []
        if d < st["min"] - 0.01:
            warn.append(f"TOO SHORT (min {st['min']}s)")
        if d > st["max"] + 0.01:
            warn.append(f"TOO LONG (max {st['max']}s)")
        if cw and cw[-1]["word"][-1:] not in ".!?\"'":
            warn.append("ends mid-sentence?")
        if cw and cw[0]["word"][:1].islower():
            warn.append("starts mid-sentence?")
        bad += any("TOO" in w for w in warn)
        tw = text.split()
        print(f"#{c['id']} {fmt_t(s)} -> {fmt_t(e)}  {d:.1f}s  {c.get('title', '')}")
        print(f"   START: {' '.join(tw[:14])}")
        print(f"   END:   ...{' '.join(tw[-14:])}")
        if warn:
            print("   WARN:  " + "; ".join(warn))
    print(f"{len(plan['clips'])} clips, {bad} outside {st['min']}-{st['max']}s")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
