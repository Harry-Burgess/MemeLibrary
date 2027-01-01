# Meme Library

Find the right meme or sound in your folder by typing a feeling. Type "awkward" and see everything that fits, whatever the
files are called.

- **Search by meaning.** Each meme has a title, tags, the words in it and when to use it. Synonyms work too: "chuckling"
  finds memes tagged "laughing".
- **Tags write themselves**, if you want. Google's Gemini looks at or listens to each meme. New files are picked up while
  the page is running.
- **Your own tags count most.** Add or remove any tag. They stay with a file when you rename or move it.
- **Search online too**, with one switch: GIFs, clips and memes from KLIPY, and sounds from Myinstants.

![The whole library, with one meme open](docs/library.png)

Searching for "awkward" finds everything that fits, whatever the files are called:

![Search results for awkward](docs/search.png)

*The game, footage and artwork in these screenshots were made up for this README.*

Your memes are never renamed, moved or changed. It runs on your own computer, and nothing is uploaded unless you turn on
tagging or online search.

## Install

Made and tested on Windows 11. macOS and Linux haven't been tested yet.

You need [Python](https://www.python.org/downloads/) 3.10 or newer (nothing else to install with pip) and ffmpeg:

- Windows: `winget install Gyan.FFmpeg`
- macOS: `brew install ffmpeg`
- Linux: `sudo apt install ffmpeg`

Copy `.env.example` to `.env` and set `MEMELIBRARY_FOLDER` to your folder of memes. Then, in this folder:

```
python -m memelibrary check
python -m memelibrary serve
```

`check` tells you what's missing. Open http://localhost:8767.

| Command | What it does |
| --- | --- |
| `serve` | Runs the page, and tags new memes as they're added. |
| `tag` | Tags now, without the page. `tag pigeon` does only files with "pigeon" in their name, and tries failed ones again. Add `--redo` to replace the AI's tags. Yours are kept. |
| `check` | Shows what's set up. |

## Automatic tagging

Without it, search uses file names and the tags you add. To turn it on, choose one:

- **Gemini API:** get a key from [Google AI Studio](https://aistudio.google.com/apikey) and put it in
  `MEMELIBRARY_GEMINI_KEY`. Google decides what's free and what costs money, so check its limits before tagging a big folder.
- **Antigravity:** if you use Google's [Antigravity CLI](https://antigravity.google/docs/cli/install), set
  `MEMELIBRARY_AI=agy`. It uses the account you're signed in with. Made with version 1.6.

**A small copy of each meme (the first 90 seconds) and its file name are sent to Google.** Don't turn it on for a folder
with anything private in it.

If the internet drops or the AI is busy, it tries again later. If your key is wrong or you've been signed out, it stops
and the page says so. AI tags can be wrong: click a meme to fix them.

## The page

- Click a meme to play it, change its tags, or open its folder to drag it into your editor. Hover over a video to preview it.
- **/** jumps to the search box.
- If you type several words, a meme has to match all of them. Exact matches come before synonyms.
- Synonyms are English, in the `RELATED` list in `memelibrary/page.html`. Each line is a group of words with similar
  meanings, so you can add your own.

## Online search

- **KLIPY** needs a free key from [partner.klipy.com](https://partner.klipy.com/). Paste it on the page: it's kept in that
  browser only. KLIPY doesn't allow apps to save its files, so results link to its site.
- **Myinstants** sounds can be played and saved into `Sounds` in your memes folder. It has no official API, so this reads
  its search page and may stop working if the page changes.

Check that you're allowed to use a meme or sound before you publish something with it.

## Tests

```
pip install -r requirements-dev.txt
python -m pytest
```

They use temporary folders and ignore your `.env`.

## Good to know

- Pictures: jpg, png, webp, bmp. Videos: mp4, mov, webm, mkv, gif. Sounds: mp3, wav, ogg, m4a, flac.
- Tags and thumbnails are in `library`. Your own tags are in `library/edits.json`, so back that one up.
- The page only answers on your own computer.
