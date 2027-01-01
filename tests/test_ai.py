import io
import json
import urllib.error

import pytest

from memelibrary import ai, media

ANSWER = {"could_open": True, "title": "Awkward look", "description": "d", "tags": ["Awkward", "SILENCE"], "use_when": ["a pause"],
          "words": "", "picture_matters": False}
ABOUT = {"kind": "picture", "verb": "Look at", "name": "a.jpg", "about": "videos"}


@pytest.fixture
def piece(tmp_path, monkeypatch):
    p = tmp_path / "meme.jpg"
    p.write_bytes(b"picture")
    monkeypatch.setattr(media, "small_copy", lambda *a: (p, "picture", "Look at"))
    monkeypatch.setattr(ai.settings, "AI", "gemini")
    return p


def gemini_says(monkeypatch, out):
    sent = []

    def urlopen(req, timeout):
        sent.append(json.loads(req.data))
        if isinstance(out, Exception):
            raise out
        return io.BytesIO(json.dumps(out).encode())
    monkeypatch.setattr(ai.urllib.request, "urlopen", urlopen)
    return sent


def answer(text, **extra):
    return {"candidates": [{"content": {"parts": [{"text": "thinking...", "thought": True}, {"text": text}]}, **extra}]}


def http(code, message="no"):
    return urllib.error.HTTPError("url", code, "", {}, io.BytesIO(json.dumps({"error": {"message": message}}).encode()))


def test_a_good_answer(piece, monkeypatch):
    sent = gemini_says(monkeypatch, answer(json.dumps(ANSWER)))
    got = ai.ask(piece)
    assert got["title"] == "Awkward look" and got["tags"] == ["awkward", "silence"] and got["picture_matters"] is False
    assert sent[0]["generationConfig"]["responseJsonSchema"] == ai.SCHEMA


@pytest.mark.parametrize("code, message, error", [
    (429, "slow down", ai.Later), (503, "busy", ai.Later), (401, "who?", ai.Stopped), (403, "no", ai.Stopped),
    (400, "API key not valid", ai.Stopped), (400, "bad video", ai.Rejected), (500, "oops", RuntimeError)])
def test_each_kind_of_failure(piece, monkeypatch, code, message, error):
    gemini_says(monkeypatch, http(code, message))
    with pytest.raises(error, match=message):
        ai._gemini(piece, ABOUT)


def test_a_lost_connection_is_tried_later(piece, monkeypatch):
    gemini_says(monkeypatch, urllib.error.URLError("gone"))
    with pytest.raises(ai.Later):
        ai._gemini(piece, ABOUT)


def test_a_blocked_answer_says_why(piece, monkeypatch):
    gemini_says(monkeypatch, {"promptFeedback": {"blockReason": "SAFETY"}})
    with pytest.raises(RuntimeError, match="SAFETY"):
        ai._gemini(piece, ABOUT)


def test_a_file_it_could_not_open_is_not_guessed(piece, monkeypatch):
    gemini_says(monkeypatch, answer(json.dumps({**ANSWER, "could_open": False})))
    with pytest.raises(RuntimeError, match="couldn't open"):
        ai.ask(piece)


def test_a_rejected_video_is_tried_as_sound(tmp_path, monkeypatch):
    tries = []

    def once(p, sound_only):
        tries.append(sound_only)
        if not sound_only:
            raise ai.Rejected("no")
        return {"title": "t", "picture_matters": False}
    monkeypatch.setattr(ai, "_ask", once)
    assert ai.ask(tmp_path / "a.mp4")["picture_matters"] is True
    assert tries == [False, True]
    with pytest.raises(RuntimeError):
        ai.ask(tmp_path / "a.jpg")
    assert tries == [False, True, False]
