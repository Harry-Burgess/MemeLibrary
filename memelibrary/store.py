"""The meme files (only ever read) and what's known about them.

library/tags.json     what the AI wrote, by file
library/edits.json    the tags you added or removed, by file contents, so they survive renaming and tagging again
library/thumbs/       thumbnails
library/problem.txt   why tagging has stopped, until Try again is pressed
"""
import hashlib
import json
import os
import threading

from . import settings

IMAGE = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VIDEO = {".mp4", ".mov", ".webm", ".mkv", ".gif"}
SOUND = {".mp3", ".wav", ".ogg", ".m4a", ".flac"}
TAGS, EDITS = settings.DATA / "tags.json", settings.DATA / "edits.json"
THUMBS, PROBLEM = settings.DATA / "thumbs", settings.DATA / "problem.txt"
SAVING = threading.RLock()


def files():
    """Every meme, as {path inside the folder with forward slashes: Path}."""
    if not settings.MEMES.is_dir():
        return {}
    return {p.relative_to(settings.MEMES).as_posix(): p for p in sorted(settings.MEMES.rglob("*"))
            if p.suffix.lower() in IMAGE | VIDEO | SOUND and p.is_file()}


def read(path):
    with SAVING:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def write(path, data):
    with SAVING:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)


def set_tags(rel, entry):
    with SAVING:
        tags = read(TAGS)
        tags[rel] = entry
        write(TAGS, tags)


def digest(p):
    h = hashlib.sha1()
    with open(p, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def changed(p, entry):
    """New, or a different file saved under an old name."""
    st = p.stat()
    return "hash" not in entry or (entry["size"], entry["mtime"]) != (st.st_size, st.st_mtime_ns)


def thumb(file_hash):
    return THUMBS / f"{file_hash[:16]}.jpg"
