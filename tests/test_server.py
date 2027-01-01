import json
from urllib.parse import quote

import pytest

from memelibrary import server, store, tagger

DATA = bytes(range(256)) * 4


@pytest.fixture
def one(memes, asked):
    (memes / "a.jpg").write_bytes(DATA)
    tagger.run()
    return memes


def post(request_, path, data, **headers):
    status, _, body = request_("POST", path, json.dumps(data), **{"Content_Type": "application/json", **headers})
    return status, body


def shown(rel="a.jpg"):
    return next(m for m in server.library()["memes"] if m["rel"] == rel)


def test_your_tags_and_the_ais(request_, one):
    edit = lambda tag, on: post(request_, "/api/edit", {"rel": "a.jpg", "tag": tag, "on": on})[0]
    assert [edit("  My   Tag ", True), edit("awkward", False)] == [200, 200]
    assert (shown()["mine"], shown()["tags"]) == (["my tag"], ["silence"])
    assert [edit("my tag", False), edit("awkward", True)] == [200, 200]
    assert (shown()["mine"], shown()["tags"]) == ([], ["awkward", "silence"])
    assert edit("   ", True) == 400


def test_your_tags_survive_renaming_and_tagging_again(one):
    server.edit("a.jpg", "mine", True)
    (one / "a.jpg").rename(one / "b.jpg")
    tagger.run()
    tagger.run(redo=True)
    assert shown("b.jpg")["mine"] == ["mine"]


def test_states(one, monkeypatch):
    (one / "new.jpg").write_bytes(b"new")
    assert (shown()["state"], shown("new.jpg")["state"]) == ("ok", "waiting")
    store.set_tags("new.jpg", {"hash": "x", "size": 3, "mtime": (one / "new.jpg").stat().st_mtime_ns, "tries": 2})
    assert shown("new.jpg")["state"] == "failed"
    monkeypatch.setattr(server.settings, "AI", "none")
    store.set_tags("new.jpg", {"hash": "x", "size": 3, "mtime": (one / "new.jpg").stat().st_mtime_ns})
    assert shown("new.jpg")["state"] == "untagged"


def test_only_memes_are_served(request_, one):
    (one.parent / "secret.jpg").write_bytes(b"secret")
    (one / "notes.txt").write_bytes(b"notes")
    assert request_("GET", "/file?p=a.jpg")[2] == DATA
    for bad in ("../secret.jpg", "notes.txt", str(one.parent / "secret.jpg"), ""):
        assert request_("GET", "/file?p=" + quote(bad))[0] == 404
    assert request_("GET", "/.env")[0] == 404


def test_ranges(request_, one):
    status, headers, part = request_("GET", "/file?p=a.jpg", Range="bytes=10-19")
    assert (status, part, headers["Content-Range"]) == (206, DATA[10:20], "bytes 10-19/1024")
    assert request_("GET", "/file?p=a.jpg", Range="bytes=5000-")[0] == 416


def test_other_sites_cannot_reach_it(request_, one):
    assert request_("GET", "/api/memes", Host="evil.example")[0] == 403
    change = {"rel": "a.jpg", "tag": "x", "on": True}
    assert post(request_, "/api/edit", change, Host="evil.example")[0] == 403
    assert post(request_, "/api/edit", change, Content_Type="text/plain")[0] == 400
    assert shown()["mine"] == []


def test_a_file_that_has_gone(request_, one):
    status, body = post(request_, "/api/edit", {"rel": "gone.jpg", "tag": "x", "on": True})
    assert status == 400 and b"isn't in the folder" in body
