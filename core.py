#!/usr/bin/env python
# Core of "Fanfic Covers": finds the artwork inside a fanfiction EPUB and works out how to
# bring it to book proportions.
# Pure Python, imports nothing from Calibre or Qt, so it can be tested alone (tests/test_core.py).

import html
import posixpath
import re
import struct
import zipfile
from urllib.parse import unquote, urlsplit

DEFAULT_PREFS = {
    'cover_width': 1400,    # the one format every cover is brought to (2:3 by default);
    'cover_height': 2100,   # smaller artwork is never enlarged, only the proportions are kept
    'max_kb': 500,          # weight limit of the written JPEG, in kilobytes (0 = none)
    'min_side': 300,        # images with a smaller side are not artwork (dividers, icons, emojis)
    'crop_min_keep': 75,    # crop when at least this % of the image survives, otherwise show it whole
}

MODE_CROP, MODE_FIT = 'crop', 'fit'
IMAGE_EXTENSIONS = ('jpg', 'jpeg', 'png', 'gif', 'webp')
# name Calibre's converter gives to the cover it draws itself when a book has none
GENERATED_COVER = 'cover_image.jpg'


# ------------------------------------------------------------ image headers

def image_size(data):
    '''(width, height) of a JPEG, PNG, GIF or WebP from its first bytes, or None.'''
    try:
        if data[:8] == b'\x89PNG\r\n\x1a\n':
            return struct.unpack('>II', data[16:24])
        if data[:6] in (b'GIF87a', b'GIF89a'):
            return struct.unpack('<HH', data[6:10])
        if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
            kind = data[12:16]
            if kind == b'VP8 ':
                w, h = struct.unpack('<HH', data[26:30])
                return w & 0x3fff, h & 0x3fff
            if kind == b'VP8L':
                b = struct.unpack('<I', data[21:25])[0]
                return (b & 0x3fff) + 1, ((b >> 14) & 0x3fff) + 1
            if kind == b'VP8X':
                return (int.from_bytes(data[24:27], 'little') + 1, int.from_bytes(data[27:30], 'little') + 1)
            return None
        if data[:2] == b'\xff\xd8':
            i = 2
            while i + 9 < len(data):
                if data[i] != 0xff:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker == 0xff:
                    i += 1
                    continue
                if marker in (0xd8, 0x01) or 0xd0 <= marker <= 0xd7:
                    i += 2
                    continue
                # start-of-frame markers carry the size (not DHT c4, JPG c8, DAC cc)
                if 0xc0 <= marker <= 0xcf and marker not in (0xc4, 0xc8, 0xcc):
                    h, w = struct.unpack('>HH', data[i + 5:i + 9])
                    return w, h
                i += 2 + struct.unpack('>H', data[i + 2:i + 4])[0]
    except (struct.error, IndexError):
        pass
    return None


# ------------------------------------------------------------ reading the EPUB

def _read(z, name):
    return z.read(name).decode('utf-8', 'replace')


def _attr(tag, name):
    m = re.search(r'(?<![\w:-])' + name + r'\s*=\s*(["\'])(.*?)\1', tag, re.S)
    return html.unescape(m.group(2)) if m else ''


def _opf(z):
    '''(name, text) of the package file.'''
    names = z.namelist()
    if 'META-INF/container.xml' in names:
        m = re.search(r'full-path\s*=\s*["\']([^"\']+)["\']', _read(z, 'META-INF/container.xml'))
        if m and m.group(1) in names:
            return m.group(1), _read(z, m.group(1))
    for n in names:
        if n.lower().endswith('.opf'):
            return n, _read(z, n)
    return '', ''


def _resolve(base, href):
    href = unquote(href.split('#')[0])
    return posixpath.normpath(posixpath.join(posixpath.dirname(base), href))


def _manifest(opf_name, opf):
    '''{id: (zip name, media type, properties)} in file order.'''
    items = {}
    for tag in re.findall(r'<(?:\w+:)?item\b[^>]*>', opf):
        if _attr(tag, 'id') and _attr(tag, 'href'):
            items[_attr(tag, 'id')] = (_resolve(opf_name, _attr(tag, 'href')), _attr(tag, 'media-type'), _attr(tag, 'properties'))
    return items


def _declared_cover(opf, manifest):
    '''Zip name of the image the EPUB declares as its cover, or ''.'''
    for item in manifest.values():
        if 'cover-image' in item[2].split():
            return item[0]
    for tag in re.findall(r'<(?:\w+:)?meta\b[^>]*>', opf):
        if _attr(tag, 'name') == 'cover' and _attr(tag, 'content') in manifest:
            return manifest[_attr(tag, 'content')][0]
    return ''


IMG_TAG = re.compile(r'<(?:img|image)\b[^>]*>', re.I | re.S)


def _image_refs(markup):
    '''The image addresses of a page, in reading order.'''
    refs = []
    for tag in IMG_TAG.findall(markup):
        src = _attr(tag, 'src') or _attr(tag, 'xlink:href') or _attr(tag, 'href')
        if src and not src.startswith('data:'):
            refs.append(src.strip())
    return refs


def direct_image_url(url):
    '''The address to download for an image link, or '' when it is not a web address.
    Some hosts are linked through a page rather than the file itself.'''
    if url.startswith('//'):
        url = 'https:' + url
    parts = urlsplit(url)
    if parts.scheme not in ('http', 'https') or not parts.netloc:
        return ''
    host = parts.netloc.lower()
    if host in ('imgur.com', 'www.imgur.com') and re.fullmatch(r'/\w+\.\w+', parts.path):
        return 'https://i.imgur.com' + parts.path
    if host in ('www.dropbox.com', 'dropbox.com'):
        query = re.sub(r'(^|&)(dl|raw)=\d', '', parts.query).strip('&')
        return f'https://{host}{parts.path}?{query + "&" if query else ""}raw=1'
    return url


def read_epub(path):
    '''What an EPUB offers as cover artwork:
    {'images': [{'name', 'data', 'width', 'height', 'order', 'declared_cover', 'generated'}],
     'remote': [url, ...]}
    Embedded images come in reading order (the ones no page shows come last); `remote` lists
    the images the pages only link to on the web, as AO3's HTML downloads do.'''
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        opf_name, opf = _opf(z)
        manifest = _manifest(opf_name, opf)
        cover = _declared_cover(opf, manifest)
        pages = [manifest[i][0] for i in re.findall(r'<(?:\w+:)?itemref\b[^>]*?idref\s*=\s*["\']([^"\']+)', opf) if i in manifest]
        if not pages:
            pages = sorted(n for n in names if n.lower().endswith(('.xhtml', '.html', '.htm')))
        order, remote = {}, []
        for page in pages:
            if page not in names:
                continue
            for src in _image_refs(_read(z, page)):
                url = direct_image_url(src)
                if url:
                    if url not in remote:
                        remote.append(url)
                    continue
                name = _resolve(page, src)
                if name in names:
                    order.setdefault(name, len(order))
        images = []
        for name in names:
            if name.rsplit('.', 1)[-1].lower() not in IMAGE_EXTENSIONS:
                continue
            data = z.read(name)
            size = image_size(data)
            if not size:
                continue
            images.append({
                'name': name, 'data': data, 'width': size[0], 'height': size[1],
                'order': order.get(name, len(order)), 'declared_cover': name == cover,
                'generated': name == cover and posixpath.basename(name) == GENERATED_COVER,
            })
    images.sort(key=lambda im: (im['order'], im['name']))
    return {'images': images, 'remote': remote}


# ------------------------------------------------------------ choosing and framing

def usable(image, prefs):
    '''True for an image that can be artwork: big enough, and not the cover Calibre drew.'''
    return min(image['width'], image['height']) >= prefs['min_side'] and not image.get('generated')


def kept_fraction(width, height, ratio):
    '''Share of the image that survives the largest crop to `ratio` (width / height).'''
    if not width or not height:
        return 0.0
    r = width / height
    return min(r / ratio, ratio / r)


def propose_mode(width, height, prefs):
    '''MODE_CROP when cropping to the cover format loses little, MODE_FIT (whole image on a
    blurred background) when it would cut too much.'''
    ratio = prefs['cover_width'] / prefs['cover_height']
    return MODE_CROP if kept_fraction(width, height, ratio) * 100 >= prefs['crop_min_keep'] else MODE_FIT


def best_candidate(images, prefs):
    '''Index of the image to propose first: the first one in reading order that crops well,
    otherwise the first one. None when the list is empty.'''
    for i, im in enumerate(images):
        if propose_mode(im['width'], im['height'], prefs) == MODE_CROP:
            return i
    return 0 if images else None


def crop_rect(width, height, ratio, cx=0.5, cy=0.5, zoom=1.0):
    '''The crop frame (x, y, w, h) in image pixels: proportions `ratio`, the largest that fits
    divided by `zoom`, centred on the relative point (cx, cy) and pushed back inside the image.'''
    zoom = max(1.0, zoom)
    if width / height > ratio:
        h = height / zoom
        w = h * ratio
    else:
        w = width / zoom
        h = w / ratio
    x = min(max(cx * width - w / 2, 0), width - w)
    y = min(max(cy * height - h / 2, 0), height - h)
    return x, y, w, h


def output_size(source_width, source_height, prefs):
    '''Pixel size of the cover written for a source area of the given size: the configured
    format, or smaller with the same proportions when the artwork is smaller (never enlarged).'''
    cw, ch = prefs['cover_width'], prefs['cover_height']
    scale = min(1.0, source_width / cw, source_height / ch)
    return max(1, round(cw * scale)), max(1, round(ch * scale))


def fit_canvas(width, height, ratio):
    '''Size of the smallest canvas of proportions `ratio` that holds the whole image.'''
    if width / height > ratio:
        return width, width / ratio
    return height * ratio, height


# ------------------------------------------------------------ framing by hand

MAX_ZOOM = 8.0
MIN_SELECTION = 0.05


def resize_crop(width, height, ratio, anchor, point):
    '''The crop frame after one of its corners was dragged to `point` while the opposite
    corner stays at `anchor` (both in image pixels). Proportions stay `ratio`; the frame stays
    inside the image and no smaller than MAX_ZOOM allows. Returns (cx, cy, zoom) for crop_rect.'''
    ax, ay = anchor
    px, py = point
    largest = min(width, height * ratio)
    room_x = width - ax if px >= ax else ax
    room_y = height - ay if py >= ay else ay
    w = max(abs(px - ax), abs(py - ay) * ratio)
    w = max(min(w, room_x, room_y * ratio, largest), largest / MAX_ZOOM)
    h = w / ratio
    x = ax if px >= ax else ax - w
    y = ay if py >= ay else ay - h
    return (x + w / 2) / width, (y + h / 2) / height, largest / w


def normalise_selection(x0, y0, x1, y1):
    '''A free selection as relative coordinates (0..1), ordered, inside the image and not
    smaller than MIN_SELECTION on either side.'''
    def axis(a, b):
        a, b = sorted((min(max(a, 0.0), 1.0), min(max(b, 0.0), 1.0)))
        if b - a < MIN_SELECTION:
            a = min(a, 1.0 - MIN_SELECTION)
            b = a + MIN_SELECTION
        return a, b
    x0, x1 = axis(x0, x1)
    y0, y1 = axis(y0, y1)
    return x0, y0, x1, y1


def move_selection(selection, dx, dy):
    '''The selection shifted by (dx, dy), relative, without leaving the image or changing size.'''
    x0, y0, x1, y1 = selection
    dx = min(max(dx, -x0), 1.0 - x1)
    dy = min(max(dy, -y0), 1.0 - y1)
    return x0 + dx, y0 + dy, x1 + dx, y1 + dy


# ------------------------------------------------------------ covers drawn from title and author

def pick_design(title, styles, palettes, photo_count=0, attempt=0):
    '''(style, palette, photo index or None) drawn at random for a book. The draw depends only
    on the title and on `attempt`, so a book gets the same proposal every time and "another
    one" (attempt + 1) is a different, repeatable draw.'''
    import random
    import zlib
    rnd = random.Random(zlib.crc32(title.encode('utf-8')) * 1000 + attempt)
    style = rnd.choice(list(styles))
    palette = rnd.choice(list(palettes))
    photo = rnd.randrange(photo_count) if photo_count else None
    return style, palette, photo
