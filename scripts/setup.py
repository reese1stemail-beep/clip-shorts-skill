"""First-run and every-run check for the clip-shorts skill.

Run with any Python 3.9+:  python "<SK>/scripts/setup.py"
Creates the skill's own virtual environment in <SK>/.venv, installs the
Python packages, checks ffmpeg / deno, and writes <SK>/.platform.json.
Prints STATUS lines and finally READY (or NOT READY).
"""
import json
import os
import platform
import shutil
import subprocess
import sys
import venv

SK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENV = os.path.join(SK, ".venv")
OS = {"Darwin": "macos", "Windows": "windows"}.get(platform.system(), "linux")

FIX = {
    "ffmpeg": {
        "windows": "winget install --id Gyan.FFmpeg -e",
        "macos": "brew install ffmpeg",
        "linux": "sudo apt install ffmpeg",
    },
    "deno": {
        "windows": "winget install --id DenoLand.Deno -e",
        "macos": "brew install deno",
        "linux": "curl -fsSL https://deno.land/install.sh | sh",
    },
    "python": {
        "windows": "winget install --id Python.Python.3.12 -e",
        "macos": "brew install python@3.12",
        "linux": "sudo apt install python3 python3-venv",
    },
}


def status(name, ok, detail=""):
    print(f"STATUS {name}: {'OK' if ok else 'MISSING'}{(' - ' + detail) if detail else ''}", flush=True)


def venv_python():
    if OS == "windows":
        return os.path.join(VENV, "Scripts", "python.exe")
    return os.path.join(VENV, "bin", "python")


def main():
    ready = True

    if sys.version_info < (3, 9):
        status("python", False, f"found {platform.python_version()}, need 3.9+. Fix: {FIX['python'][OS]}")
        print("NOT READY")
        return 1
    status("python", True, platform.python_version())

    for tool in ("ffmpeg", "ffprobe"):
        ok = shutil.which(tool) is not None
        status(tool, ok, "" if ok else f"Fix: {FIX['ffmpeg'][OS]}  (then restart Claude Code)")
        ready &= ok

    # yt-dlp needs a JavaScript runtime to download from YouTube reliably.
    ok = shutil.which("deno") is not None
    status("deno", ok, "" if ok else
           f"needed for YouTube downloads (local files work without it). Fix: {FIX['deno'][OS]}  (then restart Claude Code)")

    py = venv_python()
    if not os.path.exists(py):
        print("STATUS venv: creating (one time, about a minute)...", flush=True)
        venv.EnvBuilder(with_pip=True, clear=True).create(VENV)
    req = os.path.join(SK, "scripts", "requirements.txt")
    r = subprocess.run([py, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-U", "-r", req])
    if r.returncode != 0:
        status("packages", False, "pip install failed, see the error above")
        print("NOT READY")
        return 1
    r = subprocess.run([py, "-c", "import cv2, numpy, yt_dlp, faster_whisper; print(yt_dlp.version.__version__)"],
                       capture_output=True, text=True)
    ok = r.returncode == 0
    status("packages", ok, ("yt-dlp " + r.stdout.strip()) if ok else r.stderr.strip()[-400:])
    ready &= ok

    with open(os.path.join(SK, ".platform.json"), "w", encoding="utf-8") as f:
        json.dump({"os": OS, "python": py.replace("\\", "/"), "skill": SK.replace("\\", "/")}, f, indent=2)
    print(f"PY={py.replace(chr(92), '/')}")
    print("READY" if ready else "NOT READY")
    return 0 if ready else 1


if __name__ == "__main__":
    sys.exit(main())
