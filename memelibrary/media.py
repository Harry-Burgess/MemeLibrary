"""ffmpeg: thumbnails, and the small copy of a meme that the AI gets."""
import os
import shutil
import subprocess

from . import settings, store

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def ffmpeg_path():
    return shutil.which("ffmpeg", path=str(settings.FFMPEG) if settings.FFMPEG else None)


def ffmpeg(*args):
    exe = ffmpeg_path()
    if not exe:
        raise RuntimeError("ffmpeg isn't installed")
    return subprocess.run([exe, "-v", "error", "-y", *map(str, args)], stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)


def make_thumb(file_hash, p):
    out = store.thumb(file_hash)
    if out.exists() or p.suffix.lower() in store.SOUND or not ffmpeg_path():
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part.jpg")
    vf = "scale=360:360:force_original_aspect_ratio=decrease:force_divisible_by=2,format=yuvj420p"
    if p.suffix.lower() in store.VIDEO:                    # a typical frame from the first seconds, not a black first one
        ffmpeg("-t", "6", "-i", p, "-vf", "thumbnail=60," + vf, "-frames:v", "1", tmp)
    if not tmp.exists():
        ffmpeg("-i", p, "-vf", vf, "-frames:v", "1", tmp)
    if tmp.exists():
        os.replace(tmp, out)


def small_copy(p, folder, sound_only=False):
    """(the copy, what to call it, what to do with it). Only the first 90 seconds, to keep it under the AI's size limit."""
    ext = p.suffix.lower()
    fit = "scale='min({0},iw)':'min({0},ih)':force_original_aspect_ratio=decrease:force_divisible_by=2"
    if ext in store.IMAGE:
        out, kind = folder / "meme.jpg", ("picture", "Look at")
        r = ffmpeg("-i", p, "-vf", fit.format(1280) + ",format=yuvj420p", "-frames:v", "1", out)
    elif ext in store.VIDEO and not sound_only:
        out, kind = folder / "meme.mp4", ("video", "Watch and listen to")
        r = ffmpeg("-i", p, "-t", "90", "-vf", fit.format(640) + ",format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                   "-crf", "27", "-maxrate", "1000k", "-bufsize", "2000k", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", out)
    else:
        out, kind = folder / "meme.mp3", ("sound", "Listen to")
        r = ffmpeg("-i", p, "-t", "90", "-vn", "-c:a", "libmp3lame", "-b:a", "128k", out)
    if not out.exists() or not out.stat().st_size:
        raise RuntimeError(f"ffmpeg couldn't read it: {r.stderr[-200:]}")
    return (out, *kind)
