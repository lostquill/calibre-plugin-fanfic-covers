# Fanfic Covers: a cover plugin for Calibre

A Calibre plugin that gives fanfiction a book cover by reusing the artwork found in the work itself (AO3 works often carry an illustration in their first chapter), brought to book proportions.

Version 0.1.0. Written for and tested with Calibre 9.19.0 on Windows 11. The interface is in French.

This is a personal tool, shared as is, and the companion of [Fanfic Tagger](https://github.com/lostquill/calibre-plugin-fanfic-tagger). Feel free to use or adapt it, but expect no support.

## What it does

Select books, click **Fanfic Covers**, and a window opens with one book at a time:

- the images found in the book, as thumbnails in reading order;
- the chosen image with its frame, which can always be adjusted by hand: drag it to move it, drag a corner (or use the wheel) to resize it;
- the resulting cover, with its size and weight, next to the cover the book has today.

Tick **Utiliser comme couverture** for the books to change. Nothing is written until **Appliquer**, and replacing existing covers asks for confirmation with the list of titles. Books without a cover that contain an image are ticked in advance; books that already have a cover never are.

### One format for every cover

Every cover gets the same proportions, 2:3 by default (1400 × 2100 px). Artwork that is smaller keeps its own resolution: it is never enlarged. There are two ways to bring an image to that format, and the plugin proposes one per image:

- **Recadrer**: crop. Proposed when at least 75 % of the image survives, as with portrait artwork.
- **Image entière sur fond flou**: the whole image on a blurred, darkened copy of itself. Proposed when a crop would cut too much, as with landscape banners and square collages.

In the second mode the frame is a free selection: drag its corners to keep only a part of the image, for example the two upper rows of a collage. **Réinitialiser le cadre** goes back to the proposal.

The image selected first is the first one, in reading order, that crops well. Images with a side under 300 px (dividers, icons) are not proposed, nor is the placeholder cover Calibre draws when converting a book that has none.

Covers are written as plain JPEG files (RGB, baseline), which every e-reader displays, and stay under a weight limit (500 KB by default): quality is lowered first, then the size.

### Where the images come from

| Book | Images |
|---|---|
| EPUB | The image files inside the EPUB, in the order the pages show them |
| MOBI only | The images stored in the MOBI file |
| EPUB converted from an AO3 HTML download | The pages only link to images hosted elsewhere (Tumblr, Imgur, Postimg…). A button downloads them for that book. Nothing is fetched without that click |

No account, API key or online service is involved.

## Not there yet

- Books without any usable image: a typographic cover built from the title and the author.
- Being called by Fanfic Tagger right after an import (`FanficCoversAction.cover_books(ids)` is the entry point).

## Installation

Close Calibre and double-click `install.cmd`. It rebuilds `FanficCovers.zip` from the sources and installs it. If the button does not appear, add it through Preferences → Toolbars & menus → The main toolbar.

Alternatively, load `FanficCovers.zip` through Preferences → Plugins → Load plugin from file.

## Settings

Preferences → Plugins → Fanfic Covers → Customize, or **Configurer…** in the button's menu: cover format, weight limit, smallest image proposed, crop threshold.

## Development

- `core.py`: finding the images in an EPUB, crop geometry, output size. Pure Python, no Calibre import.
- `ui.py`: toolbar button, the window, drawing and writing the cover.
- `config.py`: settings.
- `tools/build_zip.py`, `tools/make_icon.py`: build the plugin zip and the icon.

Tests:

```
"C:\Program Files\Calibre2\calibre-debug.exe" -e tests\test_core.py
```

## License

GPL v3, like Calibre. See `LICENSE`.
