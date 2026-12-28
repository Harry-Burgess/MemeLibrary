"""Asks Gemini what a meme shows, says and means. Through the Gemini API (a key) or Google's Antigravity CLI (agy)."""
import base64
import ctypes
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import media, settings, store

API = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
MIME = {".jpg": "image/jpeg", ".mp4": "video/mp4", ".mp3": "audio/mp3"}

SCHEMA = {
    "type": "object",
    "properties": {
        "could_open": {"type": "boolean", "description": "false if you could not actually see/hear the file"},
        "title": {"type": "string", "description": "short plain name, using the meme's well-known name if it has one, max 8 words"},
        "description": {"type": "string", "description": "what is seen and heard, one or two plain sentences"},
        "tags": {"type": "array", "items": {"type": "string"},
                 "description": "15 to 25 lowercase search words: emotions, reactions, situations, subject, source"},
        "use_when": {"type": "array", "items": {"type": "string"}, "description": "3 to 5 short situations where this meme fits"},
        "words": {"type": "string", "description": "words spoken or written in it, exactly; empty if none"},
        "picture_matters": {"type": "boolean",
                            "description": "false if it is only useful as a sound (audio file, or a video whose picture is a still, logo or placeholder)"},
    },
    "required": ["could_open", "title", "description", "tags", "use_when", "words", "picture_matters"],
}

PROMPT = """{open}It is a {kind} from my folder of memes and sound effects, which I use as reactions in: {about}. Its original filename was "{name}" (this may be meaningless).

{verb} it fully, then describe it so I can find it later by typing a feeling or situation, such as "awkward".
- tags: single words or very short phrases, lowercase. Cover the emotion or reaction it expresses, close synonyms people would type for that, the situations it suits, who or what is in it, and where it comes from. Say what it MEANS as a reaction, not just what it looks like. Only use tags that genuinely fit; don't pad with generic ones like "funny", "meme" or "reaction".
- use_when: situations in the kind of thing I make.
- If it is a known meme, use its known name and usual meaning. If you aren't sure of a name, describe it instead of guessing.
- If you cannot actually open the file, set could_open to false instead of guessing from the filename."""


class Later(Exception):
    """No internet, the computer slept, or the AI is busy: not the file's fault, so it isn't counted as a try."""


class Stopped(Exception):
    """Nothing can be tagged until someone fixes this (signed out, bad key)."""


class Rejected(Exception):
    """Gemini won't take this file."""


def online():
    """agy opens a login window if it starts without internet (when the computer has just woken, say), so check first."""
    host = "oauth2.googleapis.com" if settings.AI == "agy" else "generativelanguage.googleapis.com"
    try:
        socket.create_connection((host, 443), timeout=5).close()
        return True
    except OSError:
        return False


def slept():
    """A clock of the time spent asleep: compare two calls."""
    if os.name == "nt":
        awake = ctypes.c_ulonglong()
        ctypes.windll.kernel32.QueryUnbiasedInterruptTime(ctypes.byref(awake))
        return time.monotonic() - awake.value / 1e7
    return time.time() - time.monotonic()                  # elsewhere monotonic stops during sleep


def ask(p):
    try:
        return _ask(p, False)
    except Rejected as e:
        if p.suffix.lower() not in store.VIDEO - {".gif"}:
            raise RuntimeError(e)
        try:
            return {**_ask(p, True), "picture_matters": True}      # it rejects the odd good video but can still listen to it
        except Rejected as e2:
            raise RuntimeError(e2)


def _ask(p, sound_only):
    with tempfile.TemporaryDirectory(prefix="meme_", ignore_cleanup_errors=True) as tmp:
        piece, kind, verb = media.small_copy(p, Path(tmp), sound_only)
        call = _agy if settings.AI == "agy" else _gemini
        ans = call(piece, dict(kind=kind, verb=verb, name=p.name, about=settings.ABOUT))
    if not isinstance(ans, dict) or not ans.get("could_open") or not ans.get("title"):
        raise RuntimeError("Gemini couldn't open it")
    listed = lambda k: [str(x) for x in ans.get(k) or []]
    return {"title": str(ans["title"]), "description": str(ans.get("description") or ""), "tags": [t.lower() for t in listed("tags")],
            "use_when": listed("use_when"), "words": str(ans.get("words") or ""), "picture_matters": bool(ans.get("picture_matters", True))}


def _gemini(piece, about):
    body = {"contents": [{"parts": [
                {"inline_data": {"mime_type": MIME[piece.suffix], "data": base64.b64encode(piece.read_bytes()).decode()}},
                {"text": PROMPT.format(open="", **about)}]}],
            "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": SCHEMA}}
    req = urllib.request.Request(API.format(settings.GEMINI_MODEL), json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "x-goog-api-key": settings.GEMINI_KEY})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            out = json.load(r)
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")
        try:
            why = json.loads(text)["error"]["message"]
        except (ValueError, KeyError, TypeError):
            why = text
        why = f"Gemini said {e.code}: {why[:200]}"
        if e.code in (429, 502, 503, 504):
            raise Later(why)
        if e.code in (401, 403, 404) or "api key" in why.lower():
            raise Stopped(why)
        raise Rejected(why) if e.code == 400 else RuntimeError(why)
    except (OSError, ValueError) as e:                      # connection lost, timed out or cut short
        raise Later(f"no answer from Gemini: {e}")
    try:
        parts = out["candidates"][0]["content"]["parts"]
        return json.loads("".join(x.get("text", "") for x in parts if not x.get("thought")))
    except (KeyError, IndexError, ValueError):
        reason = out.get("promptFeedback", {}).get("blockReason") or (out.get("candidates") or [{}])[0].get("finishReason")
        raise RuntimeError(f"Gemini gave no usable answer ({reason})")


def _agy(piece, about):
    exe, log, before = shutil.which(settings.AGY), piece.with_name("agy.log"), slept()
    if not exe:
        raise Stopped("Antigravity (agy) isn't installed")
    first = f'Do not create, edit or delete any files. Only open the file "{piece.name}" in the current folder.\n\n'
    r = subprocess.run([exe, *(["--model", settings.AGY_MODEL] if settings.AGY_MODEL else []), "--mode", "plan", "--print-timeout", "300s",
                        "--log-file", str(log), "--output-format", "json", "--json-schema", json.dumps(SCHEMA),
                        "-p", PROMPT.format(open=first, **about)],
                       cwd=piece.parent, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=media.NO_WINDOW)
    if r.returncode != 0:
        said = r.stderr + (log.read_text(encoding="utf-8", errors="replace") if log.exists() else "")
        if slept() - before > 5 or re.search(r"no such host|network error|dial tcp", said) or not online():
            raise Later("the computer slept or the internet dropped")
        if re.search(r"authentication (failed|timed out)|waiting for authentication", r.stderr, re.I):
            raise Stopped("Antigravity is signed out")
        raise (Rejected if "INVALID_ARGUMENT" in r.stderr else RuntimeError)(f"agy failed ({r.returncode}): {r.stderr[-300:]}")
    out = json.loads(r.stdout)
    res = out.get("result", out)
    ans = res.get("response", res) if isinstance(res, dict) else res
    return json.loads(ans) if isinstance(ans, str) else ans
