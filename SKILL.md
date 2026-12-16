---
name: clip-shorts
description: "Turns a long-form YouTube video (podcast, interview, vlog, stream) into ready-to-post 30-60 second vertical clips for TikTok, Instagram Reels and YouTube Shorts: downloads the video, transcribes it with word timing, finds the strongest standalone moments (using YouTube's Most Replayed data when there is one), reframes to 9:16 by following the speaker (or split-screen for two people), burns in word-by-word captions, normalises loudness, and writes a posting sheet with captions, titles and hashtags per platform. Built for creator clipping programs. Trigger with /clip-shorts or phrases like 'clip this video', 'make shorts from this', 'find the viral moments in', 'turn this podcast into TikToks'."
---

# /clip-shorts

Long video in, ready-to-post vertical clips out. The user uploads them to TikTok, Instagram and YouTube
Shorts themselves (or through a scheduler); this skill never posts anything.

## Permission comes first

Only clip videos the user is allowed to repost: a creator's clipping program (Whop Content Rewards and the
like), written permission from the creator, Creative Commons, or their own videos. If the user names a
creator, ask which clipping program or permission covers it before downloading, and ask them to paste the
program's rules (length, required tags or mentions, captions, banned content, watermark rules). Save the rules
to `<project>/rules.md` and follow them over every default below. If they have no permission, say plainly that
reposting would be copyright infringement and stop.

## Step 0: Setup (every run, a few seconds after the first)

`SK` is this skill's folder (the one holding this SKILL.md) as a full path with forward slashes, usually
`C:/Users/<name>/.claude/skills/clip-shorts` on Windows or `~/.claude/skills/clip-shorts` elsewhere.

Run the setup script with whichever Python the machine has. Try in order until one prints STATUS lines:
`python "SK/scripts/setup.py"`, then `py -3 "SK/scripts/setup.py"`, then `python3 "SK/scripts/setup.py"`.
(On Windows `python3` is often a Microsoft Store stub that prints "Python was not found".) If none runs, Python
is missing: Windows `winget install --id Python.Python.3.12 -e`, Mac `brew install python@3.12`.

Read the STATUS lines. A MISSING line ends with the exact install command: give it to the user to paste into
PowerShell / Terminal, tell them to close and reopen Claude Code afterwards, and stop until setup prints READY.
`deno` is only needed for YouTube downloads.

Setup prints `PY=...`: the skill's own Python. Run every script below with it, never a bare `python`.

**Commands:** full paths in double quotes with forward slashes, one command per call, no `&&`, no `~` in
arguments. In PowerShell put `&` in front: `& "PY" "SK/scripts/plan.py" "<project>"`.

## Step 1: Pick the video

- **They gave a video link or a file:** use it.
- **They named a channel:** list its recent uploads and show the long ones (over about 15 minutes), with views:
  `"PY" "SK/scripts/fetch.py" list "https://www.youtube.com/@channel" --n 20`
  The first line shows the subscriber count. Suggest the 2-3 with the most views for their age, let the user
  choose.

Project folder: `<Videos folder>/clips/<short-slug>/` (Windows: `C:/Users/<name>/Videos/clips/<slug>`).

## Step 2: Download and transcribe

```
"PY" "SK/scripts/fetch.py" get "<url or file>" "<project>"
"PY" "SK/scripts/transcribe.py" "<project>" --lang en
```
Transcription runs in the background (it takes ~10-30 min for an hour of video on a normal PC, much less with an
NVIDIA GPU); tell the user, and check progress now and then. Use `--model medium` only if the user asks for
higher accuracy. If the download fails with a YouTube error, run setup again (it updates yt-dlp) and retry
once; if it still fails, ask the user for the file (clipping programs often provide a download link).

## Step 3: Find the moments -> `<project>/clips.json`

Read `transcript.txt` in full, plus `heatmap.txt` if it exists (YouTube's Most Replayed peaks: strong evidence,
but a peak still needs a good standalone story around it). Pick 5-10 moments (or what the user asks for), each
30-60 seconds (or the program's limits). Read `references/picking.md` before choosing.

Write `clips.json`:
```json
{
  "settings": {"min": 30, "max": 60, "credit": "@creator (from the rules)", "required_hashtags": [],
               "highlight": "yellow", "captions": true},
  "fixes": {"cloud": "Claude"},
  "clips": [
    {"id": 1, "start": "12:04.5", "end": "12:52.0", "layout": "auto",
     "title": "Why he turned down $10M",
     "hook": "He turned down $10 million",
     "caption": "He said no to $10M and this is why",
     "hashtags": ["#podcast", "#money"]}
  ]
}
```
- `start`/`end`: from the transcript timestamps; the scripts snap them to word boundaries.
- `hook`: optional 3-second text box at the top; under 8 words, it states the payoff or tension. Leave it out
  if the program bans added text.
- `fixes`: words Whisper got wrong (names, brands, slang): wrong -> right, applied to captions.
- `layout`: `auto` (default), `track` (follow one speaker), `split` (two people stacked), `fit` (whole frame
  over a blurred background: screen recordings, wide group shots).
- Caption under ~150 characters, 3-5 hashtags, no clickbait the clip does not deliver.

Then check:
```
"PY" "SK/scripts/plan.py" "<project>"
```
Fix every TOO SHORT / TOO LONG, and every clip whose START or END reads mid-thought (move the edge to the
sentence boundary in the transcript). Run it again until it is clean.

## Step 4: Render and check

```
"PY" "SK/scripts/render.py" "<project>"
```
(`--only 2,5` re-renders some clips; `--fast` for quick previews.) Each clip prints its shots and layouts.

Look at every `out/sheets/NN.jpg` (8 frames from the finished clip). Check: the speaker's face is in frame and
not cut off; captions are readable and never cover the face; the hook box does not cover a face; split-screen
shows two different people. Fix with `layout` on that clip, re-render with `--only`. If a frame looks wrong
that the sheet cannot explain, extract it: `ffmpeg -ss <sec> -i "<clip>" -frames:v 1 "<project>/work/check.jpg"`.

## Step 5: Hand over

Tell the user where the files are (`<project>/out/`) and that `out/posting.md` has, for each clip, the
TikTok/Instagram caption, YouTube Shorts title and description, credits and hashtags ready to paste. Remind
them of anything the program's rules require at upload time (for example submitting each post link).
Ask which clips to change; each fix is a `clips.json` edit and `render.py --only <id>`.

## Rules

1. Never post or upload anything, and never log in to the user's social accounts.
2. Never modify or delete the source video or anything outside the project folder.
3. Captions say what was said: no invented quotes, no misleading hooks or titles.
4. Credit the creator in every caption when the program asks for it (`settings.credit`).
5. Stay inside the platform safe zone: nothing important in the bottom ~450 px or the right ~120 px (the
   layout constants already respect this).
