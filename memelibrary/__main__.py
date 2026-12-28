"""python -m memelibrary <command>"""
import argparse
import shutil
import sys

from . import settings


def check():
    """What's set up and what isn't."""
    from . import media, store
    ok = True

    def line(good, name, note):
        print(f"[{'ok' if good else '--'}] {name}: {note}")
        return good
    exe = media.ffmpeg_path()
    ok &= line(bool(exe), "ffmpeg", exe or "missing: thumbnails and tagging need it (see README.md)")
    ok &= line(settings.MEMES.is_dir(), "memes folder", f"{settings.MEMES} ({len(store.files())} memes)" if settings.MEMES.is_dir()
               else f"{settings.MEMES} doesn't exist. Set MEMELIBRARY_FOLDER in .env")
    if settings.AI == "gemini":
        ok &= line(bool(settings.GEMINI_KEY), "tagging", f"Gemini API, {settings.GEMINI_MODEL}" if settings.GEMINI_KEY else "MEMELIBRARY_GEMINI_KEY is empty")
    elif settings.AI == "agy":
        found = shutil.which(settings.AGY)
        ok &= line(bool(found), "tagging", f"Antigravity, {found}" if found else "agy isn't installed")
    else:
        line(False, "tagging", "off, so you add the tags yourself (optional: see README.md)")
    if store.PROBLEM.exists():
        ok = line(False, "tagging has stopped", store.PROBLEM.read_text(encoding="utf-8"))
    print("Ready." if ok else "Something is missing: see the lines marked [--] above.")
    return 0 if ok else 1


def main():
    for stream in (sys.stdout, sys.stderr):                 # names can hold any character; an old console can't show them all
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace", line_buffering=True)
    ap = argparse.ArgumentParser(prog="python -m memelibrary", description="Find the right meme by typing a feeling.")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="see whether everything is set up")
    sub.add_parser("serve", help="run the page, and tag new memes as they're added")
    p = sub.add_parser("tag", help="tag now, without the page")
    p.add_argument("names", nargs="*", help="only files with this text in their name (also tries failed ones again)")
    p.add_argument("--redo", action="store_true", help="tag them again even if they have tags (yours are kept)")
    args = ap.parse_args()
    if args.command == "check":
        return check()
    if args.command == "serve":
        from . import server
        return server.serve()
    from . import store, tagger
    if settings.AI == "none":
        raise SystemExit("Tagging is off. Set MEMELIBRARY_GEMINI_KEY in .env (see README.md).")
    store.PROBLEM.unlink(missing_ok=True)
    tagger.run(only=args.names, redo=args.redo)
    if store.PROBLEM.exists():
        return 1


if __name__ == "__main__":
    sys.exit(main())
