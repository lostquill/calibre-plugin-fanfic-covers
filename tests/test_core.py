#!/usr/bin/env python
# Tests of core.py on small EPUBs built on the fly, shaped like the real downloads.
#   "C:\Program Files\Calibre2\calibre-debug.exe" -e tests\test_core.py
import os
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import core  # noqa: E402

PREFS = dict(core.DEFAULT_PREFS)
RATIO = 2 / 3

CONTAINER = '<container><rootfiles><rootfile full-path="OEBPS/content.opf"/></rootfiles></container>'


def png(width, height):
    '''A valid (header-only is enough for core) PNG of the given size.'''
    ihdr = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + struct.pack('>I', 13) + b'IHDR' + ihdr
            + struct.pack('>I', zlib.crc32(b'IHDR' + ihdr)))


def jpeg(width, height):
    '''The start of a JPEG: an APP0 segment, then the frame header that carries the size.'''
    app0 = b'\xff\xe0' + struct.pack('>H', 16) + b'JFIF\x00' + b'\x00' * 9
    sof = b'\xff\xc2' + struct.pack('>HBHHB', 17, 8, height, width, 3) + b'\x00' * 9
    return b'\xff\xd8' + app0 + sof


def gif(width, height):
    return b'GIF89a' + struct.pack('<HH', width, height) + b'\x00' * 3


def webp(width, height):
    body = b'VP8X' + struct.pack('<I', 10) + b'\x00' * 4 + (width - 1).to_bytes(3, 'little') + (height - 1).to_bytes(3, 'little')
    return b'RIFF' + struct.pack('<I', len(body) + 4) + b'WEBP' + body


def make_epub(folder, pages, files, opf_extra='', manifest_extra=''):
    '''pages: {name: html} in reading order; files: {name: bytes}. Names are relative to OEBPS/.'''
    path = os.path.join(folder, 'book.epub')
    items = ''.join(f'<item id="p{i}" href="{p}" media-type="application/xhtml+xml"/>' for i, p in enumerate(pages))
    spine = ''.join(f'<itemref idref="p{i}"/>' for i in range(len(pages)))
    opf = f'<package><metadata>{opf_extra}</metadata><manifest>{items}{manifest_extra}</manifest><spine>{spine}</spine></package>'
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('META-INF/container.xml', CONTAINER)
        z.writestr('OEBPS/content.opf', opf)
        for name, markup in pages.items():
            z.writestr('OEBPS/' + name, markup)
        for name, data in files.items():
            z.writestr('OEBPS/' + name, data)
    return path


class ImageSize(unittest.TestCase):

    def test_formats(self):
        self.assertEqual(core.image_size(png(826, 1186)), (826, 1186))
        self.assertEqual(core.image_size(jpeg(540, 810)), (540, 810))
        self.assertEqual(core.image_size(gif(120, 80)), (120, 80))
        self.assertEqual(core.image_size(webp(1280, 720)), (1280, 720))

    def test_not_an_image(self):
        self.assertIsNone(core.image_size(b'<html><body>blocked</body></html>'))
        self.assertIsNone(core.image_size(b''))
        self.assertIsNone(core.image_size(b'\xff\xd8\xff'))


class ReadEpub(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_reading_order_and_unreferenced_last(self):
        path = make_epub(self.tmp.name, {
            'preface.xhtml': '<html><body><p>Preface</p></body></html>',
            'ch1.xhtml': '<html><body><img alt="x" src="images/img2.jpg"/><p>Text</p><img src="images/img1.png"/></body></html>',
            'ch2.xhtml': '<html><body><img src="images/img%203.jpg"/><img src="images/img2.jpg"/></body></html>',
        }, {'images/img1.png': png(800, 1200), 'images/img2.jpg': jpeg(1280, 720), 'images/img 3.jpg': jpeg(600, 600),
            'images/orphan.png': png(500, 700), 'images/broken.jpg': b'not an image'})
        found = core.read_epub(path)
        self.assertEqual([im['name'] for im in found['images']],
                         ['OEBPS/images/img2.jpg', 'OEBPS/images/img1.png', 'OEBPS/images/img 3.jpg', 'OEBPS/images/orphan.png'])
        self.assertEqual((found['images'][0]['width'], found['images'][0]['height']), (1280, 720))
        self.assertEqual(found['remote'], [])

    def test_remote_images_of_an_html_download(self):
        path = make_epub(self.tmp.name, {
            'ch1.xhtml': '''<html><body><img src="https://i.postimg.cc/abc/Enemy.jpg" alt="cover"/>
                <img src="//64.media.tumblr.com/x/s1280x1920/y.pnj"/><img src="https://i.postimg.cc/abc/Enemy.jpg"/>
                <img src="data:image/png;base64,AAAA"/><img src="https://imgur.com/AbCd12.png"/></body></html>''',
        }, {})
        self.assertEqual(core.read_epub(path)['remote'], [
            'https://i.postimg.cc/abc/Enemy.jpg', 'https://64.media.tumblr.com/x/s1280x1920/y.pnj', 'https://i.imgur.com/AbCd12.png'])

    def test_generated_cover_is_flagged(self):
        path = make_epub(self.tmp.name, {'titlepage.xhtml': '<html><body><img src="cover_image.jpg"/></body></html>'},
                         {'cover_image.jpg': jpeg(1200, 1600)}, opf_extra='<meta name="cover" content="cover"/>',
                         manifest_extra='<item id="cover" href="cover_image.jpg" media-type="image/jpeg"/>')
        image = core.read_epub(path)['images'][0]
        self.assertTrue(image['declared_cover'] and image['generated'])
        self.assertFalse(core.usable(image, PREFS))

    def test_real_declared_cover_is_kept(self):
        path = make_epub(self.tmp.name, {'ch1.xhtml': '<html><body><p>Text</p></body></html>'},
                         {'cover.jpg': jpeg(1000, 1500)},
                         manifest_extra='<item id="c" href="cover.jpg" media-type="image/jpeg" properties="cover-image"/>')
        image = core.read_epub(path)['images'][0]
        self.assertTrue(image['declared_cover'])
        self.assertFalse(image['generated'])
        self.assertTrue(core.usable(image, PREFS))


class DirectUrl(unittest.TestCase):

    def test_hosts(self):
        self.assertEqual(core.direct_image_url('https://imgur.com/AbCd12.jpg'), 'https://i.imgur.com/AbCd12.jpg')
        self.assertEqual(core.direct_image_url('https://www.dropbox.com/s/abc/pic.png?dl=0'), 'https://www.dropbox.com/s/abc/pic.png?raw=1')
        self.assertEqual(core.direct_image_url('https://i.ibb.co/x/y.jpg'), 'https://i.ibb.co/x/y.jpg')

    def test_local_references(self):
        self.assertEqual(core.direct_image_url('images/img1.jpg'), '')
        self.assertEqual(core.direct_image_url('../img1.jpg'), '')


class Framing(unittest.TestCase):

    def test_small_images_are_not_artwork(self):
        self.assertFalse(core.usable({'width': 600, 'height': 40}, PREFS))
        self.assertTrue(core.usable({'width': 540, 'height': 810}, PREFS))

    def test_mode_follows_what_the_crop_keeps(self):
        self.assertEqual(core.propose_mode(948, 1186, PREFS), core.MODE_CROP)   # portrait a bit wide
        self.assertEqual(core.propose_mode(667, 1186, PREFS), core.MODE_CROP)   # portrait a bit tall
        self.assertEqual(core.propose_mode(1186, 1186, PREFS), core.MODE_FIT)   # square
        self.assertEqual(core.propose_mode(1280, 720, PREFS), core.MODE_FIT)    # landscape
        self.assertAlmostEqual(core.kept_fraction(800, 1200, RATIO), 1.0)

    def test_best_candidate(self):
        images = [{'width': 1280, 'height': 720}, {'width': 1186, 'height': 1186}, {'width': 889, 'height': 1186}]
        self.assertEqual(core.best_candidate(images, PREFS), 2)
        self.assertEqual(core.best_candidate(images[:2], PREFS), 0)
        self.assertIsNone(core.best_candidate([], PREFS))

    def test_crop_rect_is_the_largest_and_centred(self):
        self.assertEqual(core.crop_rect(1200, 1200, RATIO), (200.0, 0.0, 800.0, 1200.0))
        x, y, w, h = core.crop_rect(600, 1200, RATIO)
        self.assertEqual((x, w), (0.0, 600.0))
        self.assertAlmostEqual(h, 900.0)
        self.assertAlmostEqual(y, 150.0)

    def test_crop_rect_stays_inside(self):
        self.assertEqual(core.crop_rect(1200, 1200, RATIO, cx=0.0)[0], 0.0)
        self.assertEqual(core.crop_rect(1200, 1200, RATIO, cx=1.0)[0], 400.0)
        x, y, w, h = core.crop_rect(1200, 1200, RATIO, cx=1.0, cy=1.0, zoom=2.0)
        self.assertEqual((w, h), (400.0, 600.0))
        self.assertEqual((x + w, y + h), (1200.0, 1200.0))
        self.assertEqual(core.crop_rect(1200, 1200, RATIO, zoom=0.2), core.crop_rect(1200, 1200, RATIO))

    def test_output_is_one_format_never_enlarged(self):
        self.assertEqual(core.output_size(3000, 4500, PREFS), (1400, 2100))
        self.assertEqual(core.output_size(1400, 2100, PREFS), (1400, 2100))
        self.assertEqual(core.output_size(540, 810, PREFS), (540, 810))
        w, h = core.output_size(791, 1186, PREFS)
        self.assertAlmostEqual(w / h, RATIO, places=2)
        self.assertLessEqual(h, 1186)

    def test_fit_canvas(self):
        self.assertEqual(core.fit_canvas(1280, 720, RATIO), (1280, 1920.0))
        self.assertEqual(core.fit_canvas(600, 1200, RATIO), (800.0, 1200))




class ByHand(unittest.TestCase):

    def test_resize_crop_keeps_proportions_and_anchor(self):
        # anchor = top-left corner of the full frame of a 1200 x 1200 image, corner dragged inwards
        cx, cy, zoom = core.resize_crop(1200, 1200, RATIO, (200, 0), (600, 500))
        x, y, w, h = core.crop_rect(1200, 1200, RATIO, cx, cy, zoom)
        self.assertAlmostEqual(w / h, RATIO)
        self.assertAlmostEqual(x, 200)
        self.assertAlmostEqual(y, 0)
        self.assertAlmostEqual(w, 400)   # the wider of the two drags decides

    def test_resize_crop_towards_top_left(self):
        cx, cy, zoom = core.resize_crop(1200, 1200, RATIO, (1000, 1200), (700, 900))
        x, y, w, h = core.crop_rect(1200, 1200, RATIO, cx, cy, zoom)
        self.assertAlmostEqual(x + w, 1000)
        self.assertAlmostEqual(y + h, 1200)
        self.assertAlmostEqual(w, 300)

    def test_resize_crop_limits(self):
        # dragged far outside: stops at the image edge
        cx, cy, zoom = core.resize_crop(1200, 1200, RATIO, (600, 0), (5000, 5000))
        x, y, w, h = core.crop_rect(1200, 1200, RATIO, cx, cy, zoom)
        self.assertAlmostEqual(x + w, 1200)
        self.assertLessEqual(y + h, 1200.0001)
        # dragged onto the anchor: no smaller than the zoom limit
        self.assertAlmostEqual(core.resize_crop(1200, 1200, RATIO, (200, 0), (200, 0))[2], core.MAX_ZOOM)

    def test_selection(self):
        self.assertEqual(core.normalise_selection(0.8, 1.4, 0.2, -0.3), (0.2, 0.0, 0.8, 1.0))
        x0, y0, x1, y1 = core.normalise_selection(0.99, 0.5, 0.995, 0.5)
        self.assertAlmostEqual(x1 - x0, core.MIN_SELECTION)
        self.assertAlmostEqual(y1 - y0, core.MIN_SELECTION)
        self.assertLessEqual(x1, 1.0)

    def test_move_selection_stays_inside(self):
        moved = core.move_selection((0.1, 0.2, 0.5, 0.6), 0.9, -0.9)
        self.assertEqual([round(v, 6) for v in moved], [0.6, 0.0, 1.0, 0.4])




class PickDesign(unittest.TestCase):
    STYLES = ['classic', 'paper', 'modern', 'deco']
    PALETTES = ['prune', 'sapin', 'nuit']

    def test_same_title_same_proposal(self):
        a = core.pick_design('Wicked Games', self.STYLES, self.PALETTES)
        self.assertEqual(a, core.pick_design('Wicked Games', self.STYLES, self.PALETTES))
        self.assertIn(a[0], self.STYLES)
        self.assertIn(a[1], self.PALETTES)
        self.assertIsNone(a[2])

    def test_library_is_varied(self):
        picks = {core.pick_design(f'Title {i}', self.STYLES, self.PALETTES)[:2] for i in range(60)}
        self.assertGreater(len(picks), 8)

    def test_another_attempt_changes_the_draw(self):
        draws = {core.pick_design('Creep', self.STYLES, self.PALETTES, attempt=n)[:2] for n in range(12)}
        self.assertGreater(len(draws), 3)

    def test_photo_index(self):
        for n in range(20):
            self.assertIn(core.pick_design('Creep', self.STYLES, self.PALETTES, photo_count=3, attempt=n)[2], (0, 1, 2))


if __name__ == '__main__':
    # (under calibre-debug the __main__ module is Calibre's, so the test classes are named here)
    loader = unittest.TestLoader()
    suite = unittest.TestSuite(loader.loadTestsFromTestCase(c) for c in (ImageSize, ReadEpub, DirectUrl, Framing, ByHand, PickDesign))
    sys.exit(not unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful())
