"""The meme library page, on this computer only.

Only the page, your memes and their thumbnails are served, never other files (so not .env, for example). Requests must be
addressed to localhost, which stops other websites open in the browser from reaching it.

KLIPY searches aren't here on purpose: KLIPY's rules say they must go straight from the browser and that apps mustn't keep
copies of its files. So the page asks KLIPY itself, and links to its page instead of saving.
"""
import json
import mimetypes
import re
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import ai, myinstants, settings, store, tagger

TYPES = {".webp": "image/webp", ".m4a": "audio/mp4", ".mkv": "video/x-matroska", ".flac": "audio/flac", ".ogg": "audio/ogg", ".wav": "audio/wav"}


def library():
    tags, edits, memes = store.read(store.TAGS), store.read(store.EDITS), []
    for rel, p in store.files().items():
        t, ext, st = tags.get(rel, {}), p.suffix.lower(), p.stat()
        if store.changed(p, t):                             # not looked at yet, so any old tags may be wrong
            t = {}
        mine = edits.get(t.get("hash"), {})
        sound = ext in store.SOUND or ext in store.VIDEO and not t.get("picture_matters", True)
        state = "ok" if "title" in t else "waiting" if not t or tagger.needs_tags(t) else "failed" if t.get("tries") else "untagged"
        memes.append({
            "rel": rel, "name": p.name, "ext": ext[1:], "added": st.st_ctime, "state": state,
            "kinds": ["sound"] if sound else ["image"] if ext in store.IMAGE else ["video"],
            "title": t.get("title", ""), "description": t.get("description", ""), "use_when": t.get("use_when", []), "words": t.get("words", ""),
            "tags": [x for x in t.get("tags", []) if x not in mine.get("removed", [])], "mine": mine.get("tags", []),
            "thumb": store.thumb(t["hash"]).name if t and store.thumb(t["hash"]).exists() else ""})
    problem = store.PROBLEM.read_text(encoding="utf-8") if store.PROBLEM.exists() else ""
    return {"memes": memes, "waiting": sum(m["state"] == "waiting" for m in memes), "problem": problem,
            "folder": str(settings.MEMES), "ai": settings.AI != "none"}


def edit(rel, tag, on):
    tag = re.sub(r"\s+", " ", tag).strip().lower()[:60]
    entry = store.read(store.TAGS).get(rel)
    if not tag:
        raise ValueError("that tag is empty")
    if not entry:
        raise ValueError("it's still being read, try again in a few seconds")
    with store.SAVING:
        edits = store.read(store.EDITS)
        e = edits.setdefault(entry["hash"], {"tags": [], "removed": []})
        from_ai = tag in entry.get("tags", [])
        e["file"] = rel                                     # only so the file is readable
        e["removed"] = [t for t in e["removed"] if t != tag] + ([tag] if from_ai and not on else [])
        e["tags"] = [t for t in e["tags"] if t != tag] + ([tag] if on and not from_ai else [])
        store.write(store.EDITS, edits)


def show(path):
    if sys.platform == "win32":
        subprocess.Popen(f'explorer /select,"{path}"')
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path.parent)])


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def local(self):
        if self.headers.get("Host", "").rsplit(":", 1)[0] in ("localhost", "127.0.0.1"):
            return True
        self.close_connection = True
        self.send_error(403)
        return False

    def reply(self, body, kind="application/json", code=200):
        body = (body if isinstance(body, str) else json.dumps(body)).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.local():
            return
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/":
            return self.reply((settings.PACKAGE / "page.html").read_text(encoding="utf-8"), "text/html")
        if url.path == "/api/memes":
            return self.reply(library())
        if url.path == "/api/myinstants":
            try:
                return self.reply({"found": myinstants.search(q.get("q", "")[:100])})
            except Exception as e:
                return self.reply({"error": f"Myinstants search failed: {e}"}, code=502)
        path = None
        if url.path == "/file":
            path = store.files().get(q.get("p", ""))        # only what's really in the folder, so no path tricks
        elif m := re.fullmatch(r"/thumb/([0-9a-f]{16}\.jpg)", url.path):
            path = store.THUMBS / m.group(1)
        return self.file(path) if path and path.is_file() else self.send_error(404)

    def file(self, path):
        size = path.stat().st_size
        asked = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        start = int(asked.group(1)) if asked else 0
        end = min(int(asked.group(2)), size - 1) if asked and asked.group(2) else size - 1
        if asked and start > end:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if asked:
            end = min(end, start + 4 * 1024 * 1024 - 1)     # in pieces, so jumping about doesn't read it all
        self.send_response(206 if asked else 200)
        self.send_header("Content-Type", TYPES.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "no-cache")
        if asked:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        try:
            with open(path, "rb") as f:
                f.seek(start)
                if asked:
                    self.wfile.write(f.read(end - start + 1))
                else:
                    shutil.copyfileobj(f, self.wfile)
        except ConnectionError:
            self.close_connection = True

    def do_POST(self):
        if not self.local():
            return
        length = int(self.headers.get("Content-Length") or 0)
        if not self.headers.get("Content-Type", "").startswith("application/json") or length > 100_000:
            self.close_connection = True                    # other websites can't send this type here without asking first
            return self.send_error(400)
        try:
            data, what, extra = json.loads(self.rfile.read(length)), urlparse(self.path).path, {}
            path = store.files().get(data.get("rel"))
            if data.get("rel") and not path:
                raise ValueError("that file isn't in the folder any more")
            if what == "/api/save":
                extra = {"rel": myinstants.save(str(data["url"]), str(data["title"]))}
            elif what == "/api/retry":
                if not ai.online():
                    raise ValueError("there's no internet right now")
                tagger.retry(data.get("rel"))
            elif what == "/api/show" and path:
                show(path)
            elif what == "/api/edit" and path:
                edit(data["rel"], str(data["tag"]), bool(data["on"]))
            else:
                return self.send_error(404)
            self.reply({"ok": True, **extra})
        except Exception as e:
            self.reply({"error": str(e) or type(e).__name__}, code=400)


class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):      # the browser hanging up isn't an error
            super().handle_error(request, client_address)


def serve():
    settings.MEMES.mkdir(parents=True, exist_ok=True)
    server = Server(("127.0.0.1", settings.PORT), Handler)
    threading.Thread(target=tagger.watch, daemon=True).start()
    print(f"Meme library: http://localhost:{settings.PORT}\nMemes folder: {settings.MEMES}\nCtrl+C stops it.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
