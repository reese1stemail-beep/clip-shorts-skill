"""Find and download source videos.

  PY fetch.py list <channel or playlist url> [--n 15]
      Lists the channel's recent long videos with views and length, and the
      channel's subscriber count.

  PY fetch.py get <video url or local file> <project folder>
      Downloads the video (<=1080p mp4) to <project>/source.mp4, or uses a local
      file as is. Writes <project>/meta.json and, when YouTube has "Most replayed"
      data, <project>/heatmap.txt (the moments viewers rewatch most).
"""
import argparse
import json
import os
import sys

import yt_dlp


def fmt_t(s):
    s = int(s or 0)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def cmd_list(url, n):
    if "youtube.com/" in url and "/@" in url and not url.rstrip("/").endswith(("/videos", "/streams")):
        url = url.rstrip("/") + "/videos"
    opts = {"extract_flat": "in_playlist", "playlistend": n, "quiet": True, "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    subs = info.get("channel_follower_count")
    print(f"CHANNEL: {info.get('channel') or info.get('uploader') or info.get('title')}"
          f"  subscribers: {subs if subs is not None else 'unknown'}")
    for e in info.get("entries") or []:
        dur = e.get("duration")
        views = e.get("view_count")
        print(f"{fmt_t(dur) if dur else '?':>8}  {views if views is not None else '?':>11} views  "
              f"https://www.youtube.com/watch?v={e.get('id')}  {e.get('title')}")


def cmd_get(src, project):
    os.makedirs(project, exist_ok=True)
    meta = {"source_input": src}
    if os.path.isfile(src):
        meta.update({"source": os.path.abspath(src), "title": os.path.splitext(os.path.basename(src))[0]})
    else:
        opts = {
            "format": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]/b",
            "merge_output_format": "mp4",
            "outtmpl": os.path.join(project, "source.%(ext)s"),
            "noplaylist": True,
            "quiet": False,
            "noprogress": False,
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(src, download=True)
            path = ydl.prepare_filename(info)
        if not os.path.exists(path):
            path = os.path.splitext(path)[0] + ".mp4"
        meta.update({
            "source": os.path.abspath(path),
            "title": info.get("title"),
            "channel": info.get("channel") or info.get("uploader"),
            "channel_url": info.get("channel_url"),
            "subscribers": info.get("channel_follower_count"),
            "url": info.get("webpage_url"),
            "duration": info.get("duration"),
            "views": info.get("view_count"),
            "upload_date": info.get("upload_date"),
        })
        heat = info.get("heatmap") or []
        if heat:
            top = sorted(heat, key=lambda h: h.get("value", 0), reverse=True)[:15]
            with open(os.path.join(project, "heatmap.txt"), "w", encoding="utf-8") as f:
                f.write("Most replayed moments (value 1.0 = the most rewatched spot of the video):\n")
                for h in sorted(top, key=lambda h: h["start_time"]):
                    f.write(f"{fmt_t(h['start_time'])}-{fmt_t(h['end_time'])}  {h['value']:.2f}\n")
            meta["heatmap"] = True
    with open(os.path.join(project, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
    print(json.dumps(meta, indent=2, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("list")
    a.add_argument("url")
    a.add_argument("--n", type=int, default=15)
    b = sub.add_parser("get")
    b.add_argument("src")
    b.add_argument("project")
    args = ap.parse_args()
    if args.cmd == "list":
        cmd_list(args.url, args.n)
    else:
        cmd_get(args.src, os.path.expanduser(args.project))


if __name__ == "__main__":
    sys.exit(main())
