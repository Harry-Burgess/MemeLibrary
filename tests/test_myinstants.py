import pytest

from memelibrary import myinstants

URL = "https://www.myinstants.com/media/sounds/bruh.mp3"
PAGE = """<div class="instant"><button onclick="play('/media/sounds/a&amp;b.mp3', 'x')"></button>
<a href="/en/instant/ab/" class="instant-link link-secondary">Tom &amp; Jerry</a></div>"""


def site_says(monkeypatch, data, kind="audio/mpeg"):
    monkeypatch.setattr(myinstants, "fetch", lambda url, limit: (data, kind))


def test_search(monkeypatch):
    site_says(monkeypatch, PAGE.encode())
    assert myinstants.search("tom") == [{"title": "Tom & Jerry", "url": "https://www.myinstants.com/media/sounds/a&b.mp3",
                                         "page": "https://www.myinstants.com/en/instant/ab/"}]


def test_a_changed_page_is_reported_not_shown_as_no_results(monkeypatch):
    site_says(monkeypatch, b'<div class="instant">new design</div>')
    with pytest.raises(ValueError, match="changed its page"):
        myinstants.search("tom")
    site_says(monkeypatch, b"nothing here")
    assert myinstants.search("tom") == []


@pytest.mark.parametrize("url", ["http://www.myinstants.com/media/sounds/a.mp3", "https://evil.example/media/sounds/a.mp3",
                                 "https://www.myinstants.com/media/sounds/../../a.mp3", "https://www.myinstants.com/media/sounds/a.exe",
                                 URL + "?x=.mp3", "file:///etc/passwd"])
def test_only_its_own_sounds_can_be_saved(memes, monkeypatch, url):
    monkeypatch.setattr(myinstants, "fetch", lambda *a: pytest.fail("it shouldn't be fetched"))
    with pytest.raises(ValueError):
        myinstants.save(url, "a")


def test_saving_never_overwrites_or_makes_copies(memes, monkeypatch):
    site_says(monkeypatch, b"one")
    assert myinstants.save(URL, "Bruh") == "Sounds/Bruh (Myinstants).mp3"
    assert myinstants.save(URL, "Bruh") == "Sounds/Bruh (Myinstants).mp3"
    site_says(monkeypatch, b"two")
    assert myinstants.save(URL, "Bruh") == "Sounds/Bruh (2) (Myinstants).mp3"
    assert (memes / "Sounds" / "Bruh (Myinstants).mp3").read_bytes() == b"one"


def test_a_title_cannot_leave_the_folder(memes, monkeypatch):
    site_says(monkeypatch, b"one")
    rel = myinstants.save(URL, "../../evil")
    assert (memes / rel).resolve().parent == (memes / "Sounds").resolve()


def test_a_web_page_is_not_saved_as_a_sound(memes, monkeypatch):
    site_says(monkeypatch, b"<html>", "text/html")
    with pytest.raises(ValueError, match="isn't a sound"):
        myinstants.save(URL, "a")
