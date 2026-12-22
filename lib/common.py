"""Shared helpers: folders, .env, the run log, FFmpeg lookup and small checks."""

import datetime
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

# The autoedit folder (one level above lib/).
ROOT = Path(__file__).resolve().parent.parent
PROJECTS = ROOT / "projects"
CURRENT_FILE = PROJECTS / "current.txt"

ALLOWED_EXT = {".mp4", ".mov", ".m4a", ".wav", ".mp3"}
VIDEO_EXT = {".mp4", ".mov"}

APP_FFMPEG_DIR = Path.home() / "Library" / "Application Support" / "Overnight" / "tools" / "ffmpeg"
APP_WHISPER_HOME = Path.home() / "Library" / "Application Support" / "Overnight" / "models" / "huggingface"


class AutoEditError(Exception):
    """An error with a message written for a person, not a programmer."""


def load_env():
    """Read KEY=VALUE lines from the .env file in the autoedit folder.

    Values already set in the shell win, so a test can override .env.
    """
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def env_get(key, default=""):
    """Read a setting from the environment or .env. Empty counts as missing."""
    load_env()
    value = os.environ.get(key, "").strip()
    return value if value else default


def find_program(name, env_key):
    """Find ffmpeg or ffprobe: shell setting first, then PATH, then this computer's app tools."""
    override = env_get(env_key)
    if override:
        if Path(override).exists():
            return override
        raise AutoEditError(
            f"The {name} path in your .env ({env_key}={override}) does not exist. "
            "Fix the path or remove that line from .env."
        )
    found = shutil.which(name)
    if found:
        return found
    app_copy = APP_FFMPEG_DIR / name
    if app_copy.exists():
        return str(app_copy)
    raise AutoEditError(
        f"FFmpeg is not installed (I cannot find {name}).\n"
        "Open the README and follow the FFmpeg steps, then run the command again."
    )


def check_recording(path_text):
    """Check the recording exists and has a supported type. Returns a full path."""
    path = Path(path_text).expanduser().resolve()
    if not path.exists():
        raise AutoEditError(
            f"I cannot find the recording: {path}\n"
            "Check the folder and the file name, then try again."
        )
    if path.is_dir():
        raise AutoEditError(f"{path} is a folder, not a recording. Give me the recording file.")
    ext = path.suffix.lower()
    if ext not in ALLOWED_EXT:
        allowed = ", ".join(sorted(ALLOWED_EXT))
        raise AutoEditError(
            f"I cannot read {ext or 'this file type'}. Supported recordings are: {allowed}."
        )
    return path


def project_name_for(recording):
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(recording).stem).strip("_")
    return stem or "recording"


def project_dir(recording):
    """Make (if needed) and return the project folder for this recording."""
    name = project_name_for(recording)
    folder = PROJECTS / name
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def set_current(folder):
    PROJECTS.mkdir(parents=True, exist_ok=True)
    CURRENT_FILE.write_text(Path(folder).name + "\n", encoding="utf-8")


def get_current():
    """The project folder that render and preview work on."""
    if not CURRENT_FILE.exists():
        raise AutoEditError(
            "There is no current project yet.\n"
            "First run:  autoedit plan <your recording>  --script script.txt"
        )
    name = CURRENT_FILE.read_text(encoding="utf-8").strip()
    folder = PROJECTS / name
    if not name or not folder.exists():
        raise AutoEditError(
            "The current project folder is missing. Run autoedit plan <your recording> again."
        )
    return folder


def load_json(path):
    path = Path(path)
    if not path.exists():
        raise AutoEditError(f"I cannot find {path.name} in {path.parent}.")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise AutoEditError(
            f"{path.name} is not valid JSON (line {e.lineno}, column {e.colno}).\n"
            "If you edited the file, check for a missing comma, quote or bracket."
        )


def save_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


class RunLog:
    """Writes the run log for one project, to the screen and to run.log."""

    def __init__(self, folder):
        self.path = Path(folder) / "run.log"

    def line(self, text=""):
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.path.open("a", encoding="utf-8") as f:
            f.write(f"[{stamp}] {text}\n")
        print(text, flush=True)

    def step(self, text):
        self.line("== " + text + " ==")


def run_command(cmd, what, cwd=None):
    """Run a program and return (ok, stdout, stderr)."""
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    except OSError as e:
        raise AutoEditError(f"Could not start {what}: {e}")
    return proc.returncode == 0, proc.stdout, proc.stderr


def media_duration(path):
    """Length in seconds, from ffprobe. None when ffprobe is not available."""
    try:
        ffprobe = find_program("ffprobe", "FFPROBE_PATH")
    except AutoEditError:
        return None
    ok, out, _ = run_command(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        "ffprobe",
    )
    if not ok:
        return None
    try:
        return round(float(out.strip().splitlines()[0]), 3)
    except (ValueError, IndexError):
        return None
