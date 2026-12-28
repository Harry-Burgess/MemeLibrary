"""Settings: environment variables, or the same names in a .env file next to README.md (real variables win)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = Path(__file__).resolve().parent


def _load_env_file(path):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (x.strip() for x in line.split("=", 1))
        if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key, value)


_load_env_file(ROOT / ".env")


def text(name, default=""):
    return os.environ.get(f"MEMELIBRARY_{name}", "").strip() or default


def number(name, default):
    value = text(name)
    try:
        return type(default)(value) if value else default
    except ValueError:
        raise SystemExit(f"MEMELIBRARY_{name} should be a number, not {value!r}")


def path(name, default=None):
    value = text(name)
    if not value:
        return default
    p = Path(value).expanduser()
    return p if p.is_absolute() else ROOT / p


MEMES = path("FOLDER", ROOT / "memes")
DATA = path("DATA", ROOT / "library")
FFMPEG = path("FFMPEG")                       # a folder; empty: found on the PATH
GEMINI_KEY = text("GEMINI_KEY")
GEMINI_MODEL = text("GEMINI_MODEL", "gemini-flash-latest")
AGY = text("AGY", "agy")
AGY_MODEL = text("AGY_MODEL")
AI = text("AI", "gemini" if GEMINI_KEY else "none").lower()
ABOUT = text("ABOUT", "YouTube videos and stream clips")
WORKERS = max(1, number("WORKERS", 3))
PORT = number("PORT", 8767)

if AI not in ("gemini", "agy", "none"):
    raise SystemExit(f"MEMELIBRARY_AI should be gemini, agy or none, not {AI!r}")
