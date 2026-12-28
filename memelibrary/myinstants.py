"""Sound search on myinstants.com. It has no official API, so this reads its search page and may need updating."""
import html
import re
import urllib.error
import urllib.request
from urllib.parse import quote, urlparse

from . import settings

SITE = "https://www.myinstants.com"
SOUND_URL = re.compile(r"https://www\.myinstants\.com/media/sounds/[^/?#\\]+\.(mp3|wav|ogg|m4a)", re.I)
MAX_SAVE = 25_000_000


def fetch(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        if urlparse(r.geturl()).hostname != "www.myinstants.com":
            raise ValueError("redirected somewhere else")
        data = r.read(limit + 1)
        if len(data) > limit:
            raise ValueError("file is too big")
        return data, r.headers.get("Content-Type", "")


def search(q):
    try:
        page = fetch(f"{SITE}/en/search/?name={quote(q)}", 5_000_000)[0].decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 404:                                   # what it answers when nothing matches
            return []
        raise
    found = re.findall(r"""onclick="play\('(/media/sounds/[^']+)'.*?<a href="(/[^"]+)" class="instant-link[^"]*">(.*?)</a>""", page, re.S)
    if not found and 'class="instant"' in page:
        raise ValueError("Myinstants changed its page, so the search needs updating")
    return [{"title": html.unescape(t).strip(), "url": SITE + html.unescape(u), "page": SITE + link} for u, link, t in found]


def save(url, title):
    """Download a sound into Sounds in your memes folder. Never overwrites."""
    if not SOUND_URL.fullmatch(url):
        raise ValueError("not a Myinstants sound")
    data, kind = fetch(url, MAX_SAVE)
    if not data or not (kind.startswith("audio/") or kind == "application/octet-stream"):
        raise ValueError("that link isn't a sound file")
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f\s]+', " ", title).strip(" .")[:80] or "sound"
    folder = settings.MEMES / "Sounds"
    folder.mkdir(parents=True, exist_ok=True)
    for n in range(1, 100):
        path = folder / f"{name}{'' if n == 1 else f' ({n})'} (Myinstants).{url.rsplit('.', 1)[1].lower()}"
        try:
            with open(path, "xb") as f:                     # x: never overwrite
                f.write(data)
            return path.relative_to(settings.MEMES).as_posix()
        except FileExistsError:
            if path.read_bytes() == data:                   # already saved
                return path.relative_to(settings.MEMES).as_posix()
    raise ValueError("too many files with that name")
