# clip-shorts: a Claude Code skill

Turns a long YouTube video into ready-to-post 30-60 second vertical clips for TikTok, Instagram Reels and
YouTube Shorts, with captions and a posting sheet. Made for creator clipping programs: only clip videos you
have permission to repost.

## Install

Open Claude Code on your computer and send:

```
Install this skill for me: https://github.com/reese1stemail-beep/clip-shorts-skill
Put it in my skills folder as clip-shorts (so SKILL.md is at ~/.claude/skills/clip-shorts/SKILL.md).
```

This repository is private, so Claude Code needs to be signed in to your GitHub account on that computer
(`gh auth login`, or Git for Windows' sign-in window the first time it clones).

### Tools it needs (Windows)

Paste each line into PowerShell, then close and reopen Claude Code:

```
winget install --id Python.Python.3.12 -e
winget install --id Gyan.FFmpeg -e
winget install --id DenoLand.Deno -e
```

On first use the skill checks for these and gives you the exact command for anything missing, then sets
itself up (a few minutes: it downloads its Python packages and, on the first transcription, the speech model).

### Manual install

Download the repository as a ZIP (green Code button, Download ZIP) and unzip it so that SKILL.md ends up at
`C:\Users\<your name>\.claude\skills\clip-shorts\SKILL.md`.

## Use

`/clip-shorts` then give it a YouTube link, a video file, or a channel name, plus your clipping program's
rules. Finished clips land in `Videos\clips\<project>\out\`, with `posting.md` holding the caption, title and
hashtags for each one.
