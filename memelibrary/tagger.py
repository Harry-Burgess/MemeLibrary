"""Finds new memes, makes their thumbnails and has the AI tag them."""
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import ai, media, settings, store

MAX_TRIES = 2
WAKE = threading.Event()                                  # set to look again at once


class OneAtATime:
    """A lock between programs (serve and tag). The system lets go of it if a program is killed."""
    def __enter__(self):
        settings.DATA.mkdir(parents=True, exist_ok=True)
        self.f = open(settings.DATA / "tagger.lock", "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False

    def __exit__(self, *_):
        self.f.close()


def needs_tags(entry):
    return settings.AI != "none" and "hash" in entry and "title" not in entry and entry.get("tries", 0) < MAX_TRIES


def prepare(rel, p, tags):
    """Note a new or changed file. One that was only renamed, moved or copied keeps its tags."""
    st, h, old = p.stat(), store.digest(p), tags.get(rel, {})
    if old.get("hash") != h:
        old = next((t for t in tags.values() if t.get("hash") == h and "title" in t), {})
    media.make_thumb(h, p)
    tags[rel] = {**old, "hash": h, "size": st.st_size, "mtime": st.st_mtime_ns}
    store.set_tags(rel, tags[rel])


def run(skip=(), only=(), redo=False):
    """Bring everything up to date, leaving out the files in skip. True if something should be tried again in a while."""
    with OneAtATime() as mine:
        if not mine:
            print("Already tagging in another window.")
            return True
        tags, files = store.read(store.TAGS), {r: p for r, p in store.files().items() if r not in skip}
        for rel, p in files.items():
            try:
                if store.changed(p, tags.get(rel, {})):
                    prepare(rel, p, tags)
            except (OSError, RuntimeError) as e:
                print(f"skipped {rel}: {e}")
        named = [r for r in files if any(o.lower() in r.lower() for o in only)]
        todo = [r for r in (named if only else files) if r in tags and
                (needs_tags(tags[r]) or settings.AI != "none" and (redo or only and "title" not in tags[r]))]
        if not todo or store.PROBLEM.exists():
            return False
        if not ai.online():
            return True
        print(f"{len(todo)} to tag")
        stop, works, later = threading.Event(), threading.Event(), threading.Event()

        def one(rel):
            if stop.is_set():
                return
            try:
                new = ai.ask(files[rel])
                works.set()
                store.set_tags(rel, {**new, **{k: tags[rel][k] for k in ("hash", "size", "mtime")}})
                print(f"ok    {rel}: {new['title']}")
            except ai.Later as e:
                later.set()
                stop.set()
                print(f"later {rel}: {e}")
            except ai.Stopped as e:
                stop.set()
                store.PROBLEM.write_text(str(e), encoding="utf-8")
                print(f"Stopped: {e}")
            except Exception as e:
                works.set()
                store.set_tags(rel, {**tags[rel], "tries": tags[rel].get("tries", 0) + 1, "error": str(e)[:300]})
                print(f"FAIL  {rel}: {e}")

        while todo and not works.is_set() and not stop.is_set():      # one at a time until the AI has answered once, so
            one(todo.pop(0))                                          # being signed out opens one login window, not many
        with ThreadPoolExecutor(settings.WORKERS) as pool:
            list(pool.map(one, todo))
        return later.is_set()


def retry(rel=None):
    """Try again was pressed: forget the problem, and the failed tries of one file."""
    with store.SAVING:
        store.PROBLEM.unlink(missing_ok=True)
        entry = store.read(store.TAGS).get(rel)
        if entry:
            store.set_tags(rel, {k: v for k, v in entry.items() if k not in ("tries", "error")})
    WAKE.set()


def watch(every=5, pause=60):
    """Look for new files every few seconds. A file counts once its size has stopped changing between two looks."""
    sizes, wait_until = {}, 0.0
    while True:
        try:
            tags = store.read(store.TAGS)
            files = store.files()
            new = {r: p.stat().st_size for r, p in files.items() if store.changed(p, tags.get(r, {}))}
            growing = {r for r, size in new.items() if sizes.get(r) != size}
            sizes = new
            waiting = not store.PROBLEM.exists() and time.time() >= wait_until and any(needs_tags(tags.get(r, {})) for r in files)
            if len(growing) < len(new) or waiting:
                wait_until = time.time() + pause if run(skip=growing) else 0.0
        except Exception as e:                              # a file moved mid-look, say: just look again
            print(f"watcher: {type(e).__name__}: {e}")
        if WAKE.wait(every):
            WAKE.clear()
            wait_until = 0.0
