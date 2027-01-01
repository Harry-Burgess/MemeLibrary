import pytest

from memelibrary import ai, settings, store, tagger


def failing(monkeypatch, error):
    calls = []

    def ask(p):
        calls.append(p.name)
        raise error
    monkeypatch.setattr(ai, "ask", ask)
    return calls


def test_new_files_are_tagged_once(memes, asked):
    (memes / "a.jpg").write_bytes(b"a")
    (memes / "notes.txt").write_bytes(b"not a meme")
    assert tagger.run() is False
    tagger.run()
    assert asked == ["a.jpg"]
    assert store.read(store.TAGS)["a.jpg"]["title"] == "about a"


def test_a_renamed_or_moved_file_keeps_its_tags(memes, asked):
    (memes / "a.jpg").write_bytes(b"a")
    tagger.run()
    (memes / "sub").mkdir()
    (memes / "a.jpg").rename(memes / "sub" / "b.jpg")
    tagger.run()
    assert asked == ["a.jpg"]
    assert store.read(store.TAGS)["sub/b.jpg"]["title"] == "about a"


def test_a_different_file_under_an_old_name_is_tagged_again(memes, asked):
    (memes / "a.jpg").write_bytes(b"a")
    tagger.run()
    (memes / "a.jpg").write_bytes(b"something else")
    tagger.run()
    assert asked == ["a.jpg", "a.jpg"]


def test_a_bad_file_is_given_up_on(memes, monkeypatch):
    (memes / "a.jpg").write_bytes(b"a")
    calls = failing(monkeypatch, RuntimeError("couldn't open it"))
    for _ in range(4):
        tagger.run()
    assert len(calls) == tagger.MAX_TRIES
    assert store.read(store.TAGS)["a.jpg"]["error"] == "couldn't open it"


def test_a_busy_ai_is_not_the_files_fault(memes, monkeypatch):
    (memes / "a.jpg").write_bytes(b"a")
    calls = failing(monkeypatch, ai.Later("busy"))
    assert [tagger.run() for _ in range(4)] == [True] * 4
    assert len(calls) == 4
    assert "tries" not in store.read(store.TAGS)["a.jpg"]


def test_a_wrong_key_stops_everything_until_try_again(memes, monkeypatch):
    for name in "abc":
        (memes / f"{name}.jpg").write_bytes(name.encode())
    calls = failing(monkeypatch, ai.Stopped("bad key"))
    tagger.run()
    tagger.run()
    assert len(calls) == 1
    assert store.PROBLEM.read_text() == "bad key"
    tagger.retry()
    assert not store.PROBLEM.exists()
    tagger.run()
    assert len(calls) == 2


def test_retry_forgets_one_files_failures(memes, monkeypatch):
    (memes / "a.jpg").write_bytes(b"a")
    calls = failing(monkeypatch, RuntimeError("no"))
    tagger.run(), tagger.run()
    tagger.retry("a.jpg")
    tagger.run()
    assert len(calls) == tagger.MAX_TRIES + 1


def test_offline_nothing_is_asked(memes, monkeypatch):
    (memes / "a.jpg").write_bytes(b"a")
    monkeypatch.setattr(ai, "online", lambda: False)
    assert tagger.run() is True


def test_with_tagging_off_nothing_is_asked(memes, monkeypatch):
    (memes / "a.jpg").write_bytes(b"a")
    monkeypatch.setattr(settings, "AI", "none")
    assert tagger.run() is False
    assert "hash" in store.read(store.TAGS)["a.jpg"]


def test_only_and_skip(memes, asked):
    for name in ("cat", "dog", "pigeon"):
        (memes / f"{name}.jpg").write_bytes(name.encode())
    tagger.run(only=["PIG"])
    assert asked == ["pigeon.jpg"]
    tagger.run(skip={"dog.jpg"})
    assert sorted(asked) == ["cat.jpg", "pigeon.jpg"]


def test_two_taggers_cannot_run_at_once(memes, asked):
    (memes / "a.jpg").write_bytes(b"a")
    with tagger.OneAtATime() as mine:
        assert mine
        assert tagger.run() is True
    assert asked == []
    tagger.run()
    assert asked == ["a.jpg"]


@pytest.mark.parametrize("entry, expected", [({}, False), ({"hash": "x"}, True), ({"hash": "x", "title": "t"}, False),
                                             ({"hash": "x", "tries": 1}, True), ({"hash": "x", "tries": 2}, False)])
def test_needs_tags(memes, entry, expected):
    assert tagger.needs_tags(entry) is expected
