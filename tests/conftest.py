"""Every test runs on default settings and temporary folders, whatever is in your .env."""
import os
import re
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Settings are read on import, so this has to happen first. An empty variable beats .env and means "use the default".
_source = (ROOT / "memelibrary" / "settings.py").read_text(encoding="utf-8")
for _name in re.findall(r'\b(?:text|number|flag|path|crop)\("([A-Z_]+)"', _source):
    if _name != "FFMPEG":
        os.environ["MEMELIBRARY_" + _name] = ""
_scratch = tempfile.TemporaryDirectory(prefix="memelibrary_tests_", ignore_cleanup_errors=True)
os.environ["MEMELIBRARY_DATA"] = str(Path(_scratch.name) / "data")

from memelibrary import server, settings  # noqa: E402


@pytest.fixture
def address():
    """The real server on a free port."""
    s = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s.server_address
    s.shutdown()
    s.server_close()


@pytest.fixture
def request_(address):
    """request_(method, path, body, **headers) -> (status, headers, body)"""
    import http.client

    def send(method, path, body=None, **headers):
        c = http.client.HTTPConnection(*address, timeout=10)
        try:
            c.request(method, path, body, {k.replace("_", "-"): v for k, v in headers.items()})
            r = c.getresponse()
            return r.status, r.headers, r.read()
        finally:
            c.close()
    return send


@pytest.fixture
def memes(tmp_path, monkeypatch):
    """An empty memes folder and library, with tagging on but no AI behind it."""
    from memelibrary import ai, media, store
    folder, data = tmp_path / "memes", tmp_path / "library"
    folder.mkdir()
    monkeypatch.setattr(settings, "MEMES", folder)
    monkeypatch.setattr(settings, "DATA", data)
    monkeypatch.setattr(settings, "AI", "gemini")
    for name, path in (("TAGS", "tags.json"), ("EDITS", "edits.json"), ("THUMBS", "thumbs"), ("PROBLEM", "problem.txt")):
        monkeypatch.setattr(store, name, data / path)
    monkeypatch.setattr(media, "make_thumb", lambda *a: None)
    monkeypatch.setattr(ai, "online", lambda: True)
    monkeypatch.setattr(ai, "ask", lambda p: pytest.fail("the AI shouldn't have been asked"))
    return folder


@pytest.fixture
def asked(memes, monkeypatch):
    """Makes the AI answer, and lists the files it was asked about."""
    from memelibrary import ai
    names = []

    def ask(p):
        names.append(p.name)
        return {"title": f"about {p.stem}", "description": "", "tags": ["awkward", "silence"], "use_when": [], "words": "", "picture_matters": True}
    monkeypatch.setattr(ai, "ask", ask)
    return names
