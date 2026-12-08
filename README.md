# Fanfic Covers: a cover plugin for Calibre

A Calibre plugin that gives fanfiction a book cover: it reuses the artwork found in the work itself (AO3 works often carry an illustration in their first chapter), brought to book proportions, or draws a cover from the title and the author.

Version 0.2.0. Written for and tested with Calibre 9.19.0 on Windows 11. The interface is in French.

This is a personal tool, shared as is, and the companion of [Fanfic Tagger](https://github.com/lostquill/calibre-plugin-fanfic-tagger). Feel free to use or adapt it, but expect no support.

## What it does

Select books, click **Fanfic Covers**, and a window opens with one book at a time:

- the images found in the book, as thumbnails in reading order, followed by a cover drawn from the title and the author;
- the chosen image with its frame, which can always be adjusted by hand: drag it to move it, drag a corner (or use the wheel) to resize it;
- the resulting cover, with its size and weight, next to the cover the book has today.

Tick **Utiliser comme couverture** for the books to change. Nothing is written until **Appliquer**, and replacing existing covers asks for confirmation with the list of titles. Books without a cover are ticked in advance, with the first image that crops well or, when the book has none, a drawn cover; books that already have a cover never are.

### One format for every cover

Every cover gets the same proportions, 2:3 by default (1400 × 2100 px). Artwork that is smaller keeps its own resolution: it is never enlarged. There are two ways to bring an image to that format, and the plugin proposes one per image:

- **Recadrer**: crop. Proposed when at least 75 % of the image survives, as with portrait artwork.
- **Image entière sur fond flou**: the whole image on a blurred, darkened copy of itself. Proposed when a crop would cut too much, as with landscape banners and square collages.

In the second mode the frame is a free selection: drag its corners to keep only a part of the image, for example the two upper rows of a collage. **Réinitialiser le cadre** goes back to the proposal.

The image selected first is the first one, in reading order, that crops well. Images with a side under 300 px (dividers, icons) are not proposed, nor is the placeholder cover Calibre draws when converting a book that has none.

Covers are written as plain JPEG files (RGB, baseline), which every e-reader displays, and stay under a weight limit (500 KB by default): quality is lowered first, then the size.

### Covers drawn from the title and the author

For books without usable artwork, or when none of it suits, the last thumbnail is a cover drawn by the plugin. Only the title and the author are written on it. There are thirteen styles, from the plainest to the most worked:

| Family | Styles |
|---|---|
| Plain | Classique, Papier, Moderne, Rayures |
| Textured | Toile et étiquette, Aquarelle, Cuir doré, Nuit étoilée |
| Drawn | Art déco, Botanique, Arche et lune |
| Photo | Photo voilée, Photo et bandeau |

Each style comes in ten colours. The plugin proposes a style and a colour drawn at random for each book (always the same for a given title), **Au hasard** draws another pair, and both can be picked by hand.

The two photo styles put the title over a picture. Seventeen backgrounds come with the plugin (see the credits below), and every image of the backgrounds folder set in the settings is offered next to them. The settings also list the shipped backgrounds with a checkbox each, to stop proposing the ones you do not want.

The fonts are those of Windows and Office (Garamond, Baskerville Old Face, Bodoni MT, Perpetua, Gabriola, Bahnschrift…); where one is missing, a close one is used.

### Where the images come from

| Book | Images |
|---|---|
| EPUB | The image files inside the EPUB, in the order the pages show them |
| MOBI only | The images stored in the MOBI file |
| EPUB converted from an AO3 HTML download | The pages only link to images hosted elsewhere (Tumblr, Imgur, Postimg…). A button downloads them for that book. Nothing is fetched without that click |
| Any book | **Ajouter une image…** adds image files of your own (made in Canva, by an AI, downloaded artwork) to the book's thumbnails; they are framed like the others |

No account, API key or online service is involved.

## Not there yet

- Being called by Fanfic Tagger right after an import (`FanficCoversAction.cover_books(ids)` is the entry point).

## Installation

Close Calibre and double-click `install.cmd`. It rebuilds `FanficCovers.zip` from the sources and installs it. If the button does not appear, add it through Preferences → Toolbars & menus → The main toolbar.

Alternatively, load `FanficCovers.zip` through Preferences → Plugins → Load plugin from file.

## Settings

Preferences → Plugins → Fanfic Covers → Customize, or **Configurer…** in the button's menu: cover format, weight limit, smallest image proposed, crop threshold, backgrounds folder, shipped backgrounds to propose.

## Development

- `core.py`: finding the images in an EPUB, crop geometry, output size. Pure Python, no Calibre import.
- `ui.py`: toolbar button, the window, framing and writing the cover.
- `designs.py`: the covers drawn from the title and the author.
- `config.py`: settings.
- `backgrounds/`: the shipped backgrounds, declared in `designs.BUNDLED`.
- `tools/build_zip.py`, `tools/make_icon.py`: build the plugin zip and the icon.

Tests:

```
"C:\Program Files\Calibre2\calibre-debug.exe" -e tests\test_core.py
```

## Credits for the shipped backgrounds

The images in `backgrounds/` are public-domain works from the [Open Access collection of The Metropolitan Museum of Art](https://www.metmuseum.org/about-the-met/policies-and-documents/open-access), which the museum makes available for unrestricted use under Creative Commons Zero (CC0). They were reduced, and the photographed margins were trimmed.

| File | Work | Author, date |
|---|---|---|
| `met-823757.jpg` | [Sheet with marbled pattern](https://www.metmuseum.org/art/collection/search/823757) | Anonymous, 19th century |
| `met-823224.jpg` | [Sheet with overall diamond pattern](https://www.metmuseum.org/art/collection/search/823224) | Anonymous, late 18th–mid-19th century |
| `met-824468.jpg` | [Decorative paper with an overall floral pattern](https://www.metmuseum.org/art/collection/search/824468) | Anonymous, 18th century |
| `met-384022.jpg` | [Willow Bough](https://www.metmuseum.org/art/collection/search/384022) | William Morris, 1887 |
| `met-337071.jpg` | [Pink and Rose](https://www.metmuseum.org/art/collection/search/337071) | William Morris, ca. 1890 |
| `met-375808.jpg` | [Wild Tulip](https://www.metmuseum.org/art/collection/search/375808) | William Morris, 1884 |
| `met-69935.jpg` | [Stencil (katagami)](https://www.metmuseum.org/art/collection/search/69935) | Japan, 19th century |
| `met-441379.jpg` | [The North Cape by Moonlight](https://www.metmuseum.org/art/collection/search/441379) | Peder Balke, 1848 |
| `met-16577.jpg` | [Winter Scene in Moonlight](https://www.metmuseum.org/art/collection/search/16577) | Henry Farrer, 1869 |
| `met-439343.jpg` | [Copenhagen Harbor by Moonlight](https://www.metmuseum.org/art/collection/search/439343) | Johan Christian Dahl, 1846 |
| `met-391028.jpg` | [Ruins of a Castle](https://www.metmuseum.org/art/collection/search/391028) | Karl Blechen, ca. 1827 |
| `met-265904.jpg` | [[Fontainebleau Forest]](https://www.metmuseum.org/art/collection/search/265904) | Eugène Cuvelier, early 1860s |
| `met-430831.jpg` | [Landscape with a Fantastic Castle](https://www.metmuseum.org/art/collection/search/430831) | George Sand, 1865 |
| `met-762055.jpg` | ['Empress Josephine' or Frankfort Rose, from "Les Roses"](https://www.metmuseum.org/art/collection/search/762055) | Pierre Joseph Redouté, 1817–24 |
| `met-437996.jpg` | [Roses and Lilies](https://www.metmuseum.org/art/collection/search/437996) | Henri Fantin-Latour, 1888 |
| `met-55433.jpg` | [Sudden Shower over Shin-Ōhashi Bridge and Atake](https://www.metmuseum.org/art/collection/search/55433) | Utagawa Hiroshige, 1857 |
| `met-36490.jpg` | [South Wind, Clear Sky (Red Fuji)](https://www.metmuseum.org/art/collection/search/36490) | Katsushika Hokusai, ca. 1830–32 |

## License

GPL v3, like Calibre. See `LICENSE`. The shipped backgrounds are CC0 (see above).
