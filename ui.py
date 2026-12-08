#!/usr/bin/env python
# "Fanfic Covers" plugin: toolbar button, menu, and the window where a cover is chosen and framed.
# Identifiers and comments are in English; the text shown to the user is in French.

import threading
import time
import traceback
from urllib.parse import urlsplit

from calibre.gui2 import choose_files, error_dialog, info_dialog, question_dialog
from calibre.gui2.actions import InterfaceAction
from qt.core import (
    QApplication, QBuffer, QButtonGroup, QByteArray, QCheckBox, QColor, QDialog, QDialogButtonBox, QHBoxLayout, QIcon,
    QImage, QIODevice, QLabel, QListView, QListWidget, QListWidgetItem, QMenu, QPainter, QPen, QPixmap, QPointF,
    QProgressDialog, QPushButton, QRadioButton, QRectF, QSize, QSizePolicy, QStackedWidget, Qt, QTimer, QToolButton,
    QVBoxLayout, QWidget, pyqtSignal,
)

from calibre_plugins.fanfic_covers import core, designs
from calibre_plugins.fanfic_covers.config import core_prefs, prefs

NAME = 'Fanfic Covers'
ACCENT = QColor('#e0a030')
EPUB_FORMATS = ('EPUB', 'ORIGINAL_EPUB')
MOBI_FORMATS = ('MOBI', 'ORIGINAL_MOBI', 'AZW3', 'AZW')
MAX_DOWNLOAD = 25 * 1024 * 1024
THUMB = QSize(84, 112)
STYLE_THUMB = QSize(80, 120)
DRAWN = 'drawn'  # value of book['selected'] when the cover is drawn from the title and the author
BUNDLED = 'bundled:'  # prefix of the backgrounds shipped with the plugin, in the list of photos


def bundled_image(name):
    '''One of the backgrounds shipped in the plugin's zip.'''
    data = get_resources('backgrounds/' + name)  # noqa: F821 (provided by Calibre to plugin modules)
    return QImage.fromData(QByteArray(data)) if data else QImage()


# ------------------------------------------------------------ where the images come from

def mobi_images(path):
    '''The images of a MOBI file, in file order (same shape as core.read_epub's).'''
    from calibre.ebooks.mobi.reader.mobi6 import MobiReader
    from calibre.utils.logging import Log
    reader = MobiReader(path, Log(level=Log.ERROR))
    images = []
    for i in range(reader.book_header.first_image_index, reader.num_sections):
        data = reader.sections[i][0]
        size = core.image_size(data)
        if size:
            images.append({'name': f'image {len(images) + 1}', 'data': data, 'width': size[0], 'height': size[1],
                           'order': len(images), 'declared_cover': False, 'generated': False})
    return images


def load_book(db, book_id, cp):
    '''Everything the window needs to know about one book (db: Calibre's new API).'''
    mi = db.get_metadata(book_id)
    book = {'id': book_id, 'title': mi.title or '', 'authors': ' & '.join(mi.authors or ()),
            'current': db.cover(book_id) or None, 'images': [], 'remote': [], 'source': '', 'error': ''}
    try:
        path = next((db.format_abspath(book_id, f) for f in EPUB_FORMATS if db.has_format(book_id, f)), None)
        if path:
            found = core.read_epub(path)
            book.update(images=found['images'], remote=found['remote'], source='EPUB')
        else:
            path = next((db.format_abspath(book_id, f) for f in MOBI_FORMATS if db.has_format(book_id, f)), None)
            if path:
                book.update(images=mobi_images(path), source='MOBI')
    except Exception:
        book['error'] = traceback.format_exc()
    book['images'] = [im for im in book['images'] if core.usable(im, cp)]
    return book


def download_images(urls, cancelled):
    '''Fetches linked images. Returns ([image dict], [(url, reason)]).'''
    from calibre import browser, random_user_agent
    br = browser(user_agent=random_user_agent(allow_ie=False))
    # (an image-first Accept header: some hosts answer a browser with a web page instead)
    br.addheaders += [('Accept', 'image/avif,image/webp,image/png,image/jpeg,image/*;q=0.9,*/*;q=0.5')]
    images, failed = [], []
    for url in urls:
        if cancelled():
            break
        try:
            data = br.open_novisit(url, timeout=20).read(MAX_DOWNLOAD + 1)
            size = core.image_size(data) if len(data) <= MAX_DOWNLOAD else None
            if size:
                images.append({'name': url, 'data': data, 'width': size[0], 'height': size[1], 'order': len(images),
                               'declared_cover': False, 'generated': False, 'downloaded': True})
            else:
                failed.append((url, 'la réponse n\'est pas une image'))
        except Exception as e:
            failed.append((url, str(e) or type(e).__name__))
    return images, failed


# ------------------------------------------------------------ drawing the cover

def decode(data):
    '''QImage of an image file, flattened on white (covers have no transparency).'''
    img = QImage.fromData(QByteArray(data))
    if img.isNull():
        return img
    if img.hasAlphaChannel():
        flat = QImage(img.size(), QImage.Format.Format_RGB32)
        flat.fill(Qt.GlobalColor.white)
        p = QPainter(flat)
        p.drawImage(0, 0, img)
        p.end()
        return flat
    return img.convertToFormat(QImage.Format.Format_RGB32)


def blurred(img, size):
    '''`img` stretched to `size`, blurred and darkened: the backdrop of a whole image.'''
    smooth = Qt.TransformationMode.SmoothTransformation
    ignore = Qt.AspectRatioMode.IgnoreAspectRatio
    small = img.scaled(24, 36, ignore, smooth).scaled(96, 144, ignore, smooth).scaled(48, 72, ignore, smooth)
    out = small.scaled(size, ignore, smooth).convertToFormat(QImage.Format.Format_RGB32)
    p = QPainter(out)
    p.fillRect(out.rect(), QColor(0, 0, 0, 105))
    p.end()
    return out


def render_cover(img, frame, cp):
    '''The cover as it will be written. frame: {'mode', 'cx', 'cy', 'zoom'}.'''
    ratio = cp['cover_width'] / cp['cover_height']
    smooth = Qt.TransformationMode.SmoothTransformation
    ignore = Qt.AspectRatioMode.IgnoreAspectRatio
    W, H = img.width(), img.height()
    if frame['mode'] == core.MODE_CROP:
        x, y, w, h = core.crop_rect(W, H, ratio, frame['cx'], frame['cy'], frame['zoom'])
        ow, oh = core.output_size(w, h, cp)
        return img.copy(round(x), round(y), max(1, round(w)), max(1, round(h))).scaled(ow, oh, ignore, smooth)
    # the whole image, or the part of it selected by hand
    x0, y0, x1, y1 = frame.get('selection', (0.0, 0.0, 1.0, 1.0))
    if (x0, y0, x1, y1) != (0.0, 0.0, 1.0, 1.0):
        img = img.copy(round(x0 * W), round(y0 * H), max(1, round((x1 - x0) * W)), max(1, round((y1 - y0) * H)))
        W, H = img.width(), img.height()
    cw, ch = core.fit_canvas(W, H, ratio)
    ow, oh = core.output_size(cw, ch, cp)
    x, y, w, h = core.crop_rect(W, H, ratio)
    out = blurred(img.copy(round(x), round(y), max(1, round(w)), max(1, round(h))), QSize(ow, oh))
    scale = ow / cw
    fg = img.scaled(max(1, round(W * scale)), max(1, round(H * scale)), ignore, smooth)
    p = QPainter(out)
    p.drawImage((ow - fg.width()) // 2, (oh - fg.height()) // 2, fg)
    p.end()
    return out


def encode_jpeg(img, max_kb):
    '''Bytes of a plain JPEG (RGB, baseline: what every e-reader displays), under `max_kb`
    kilobytes when a limit is set: quality goes down first, then the size.'''
    img = img.convertToFormat(QImage.Format.Format_RGB888)
    limit = max_kb * 1024 if max_kb else 0
    while True:
        for quality in (90, 85, 80, 75, 70, 62):
            ba = QByteArray()
            buf = QBuffer(ba)
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            img.save(buf, 'JPEG', quality)
            buf.close()
            data = bytes(ba)
            if not limit or len(data) <= limit:
                return data
        if img.width() < 300:
            return data
        img = img.scaled(round(img.width() * 0.85), round(img.height() * 0.85), Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)


def sharp_pixmap(img, width, height, ratio):
    '''`img` as a pixmap shown width x height on a screen whose scale factor is `ratio` (1.25 at
    125 %...): drawn with every pixel of the screen, instead of being stretched and blurred.'''
    pm = QPixmap.fromImage(img.scaled(max(1, round(width * ratio)), max(1, round(height * ratio)),
                                      Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation))
    pm.setDevicePixelRatio(ratio)
    return pm


def plain_icon(pixmap):
    '''An icon that keeps its colours when its row is selected (no highlight tint).'''
    icon = QIcon(pixmap)
    icon.addPixmap(pixmap, QIcon.Mode.Selected)
    return icon


def default_frame(image, cp):
    return {'mode': core.propose_mode(image['width'], image['height'], cp), 'cx': 0.5, 'cy': 0.5, 'zoom': 1.0,
            'selection': (0.0, 0.0, 1.0, 1.0)}


# ------------------------------------------------------------ the window

class CropEditor(QWidget):
    '''The source image with the frame on it. Drag the frame to move it, a corner to resize
    it, or use the wheel. When cropping, the frame keeps the cover's proportions; for a whole
    image it is a free selection of the part to keep.'''

    changed = pyqtSignal()
    GRIP = 12  # how close to a corner, in screen pixels, a press grabs it

    def __init__(self, ratio, parent=None):
        QWidget.__init__(self, parent)
        self.ratio = ratio
        self.img = None
        self.frame = None
        self.scaled = None
        self.scaled_for = None
        self.drag = None  # ('move', last position) or ('corner', anchor in image pixels)
        self.setMouseTracking(True)
        self.setMinimumSize(380, 420)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_image(self, img, frame):
        self.img, self.frame, self.scaled = img, frame, None
        self.update()

    def ready(self):
        return self.img is not None and not self.img.isNull()

    def geometry_(self):
        '''(scale, x offset, y offset) of the image inside the widget.'''
        s = min((self.width() - 16) / self.img.width(), (self.height() - 16) / self.img.height())
        return s, (self.width() - self.img.width() * s) / 2, (self.height() - self.img.height() * s) / 2

    def rect_(self):
        '''The frame (x, y, w, h) in image pixels.'''
        W, H = self.img.width(), self.img.height()
        if self.frame['mode'] == core.MODE_CROP:
            return core.crop_rect(W, H, self.ratio, self.frame['cx'], self.frame['cy'], self.frame['zoom'])
        x0, y0, x1, y1 = self.frame['selection']
        return x0 * W, y0 * H, (x1 - x0) * W, (y1 - y0) * H

    def on_screen(self):
        s, ox, oy = self.geometry_()
        x, y, w, h = self.rect_()
        return QRectF(ox + x * s, oy + y * s, w * s, h * s)

    def to_image(self, pos):
        s, ox, oy = self.geometry_()
        return (pos.x() - ox) / s, (pos.y() - oy) / s

    def resizeEvent(self, ev):
        self.scaled = None

    def paintEvent(self, ev):
        p = QPainter(self)
        if not self.ready():
            p.setPen(self.palette().color(self.foregroundRole()))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, 'Aucune image')
            return
        s, ox, oy = self.geometry_()
        w, h = round(self.img.width() * s), round(self.img.height() * s)
        if self.scaled is None or self.scaled_for != w:
            self.scaled = sharp_pixmap(self.img, w, h, self.devicePixelRatioF())
            self.scaled_for = w
        p.drawPixmap(QPointF(round(ox), round(oy)), self.scaled)
        whole = QRectF(ox, oy, w, h)
        r = self.on_screen()
        shade = QColor(0, 0, 0, 150)
        p.fillRect(QRectF(whole.left(), whole.top(), whole.width(), r.top() - whole.top()), shade)
        p.fillRect(QRectF(whole.left(), r.bottom(), whole.width(), whole.bottom() - r.bottom()), shade)
        p.fillRect(QRectF(whole.left(), r.top(), r.left() - whole.left(), r.height()), shade)
        p.fillRect(QRectF(r.right(), r.top(), whole.right() - r.right(), r.height()), shade)
        p.setPen(QPen(ACCENT, 2))
        p.drawRect(r)
        p.setBrush(ACCENT)
        for corner in (r.topLeft(), r.topRight(), r.bottomLeft(), r.bottomRight()):
            p.drawRect(QRectF(corner.x() - 5, corner.y() - 5, 10, 10))

    def corner_at(self, pos):
        '''(corner under the mouse, opposite corner), as screen points, or None.'''
        r = self.on_screen()
        corners = (r.topLeft(), r.topRight(), r.bottomRight(), r.bottomLeft())
        for i, c in enumerate(corners):
            if abs(pos.x() - c.x()) <= self.GRIP and abs(pos.y() - c.y()) <= self.GRIP:
                return i, corners[(i + 2) % 4]
        return None

    def settle(self):
        '''Stores the place the crop frame really has once pushed back inside the image.'''
        if self.frame['mode'] == core.MODE_CROP:
            W, H = self.img.width(), self.img.height()
            x, y, w, h = self.rect_()
            self.frame['cx'], self.frame['cy'] = (x + w / 2) / W, (y + h / 2) / H
        self.update()
        self.changed.emit()

    def mousePressEvent(self, ev):
        if not self.ready() or ev.button() != Qt.MouseButton.LeftButton:
            return
        corner = self.corner_at(ev.position())
        if corner:
            self.drag = ('corner', self.to_image(corner[1]))
        elif self.on_screen().contains(ev.position()):
            self.drag = ('move', QPointF(ev.position()))
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, ev):
        if not self.ready():
            return
        pos = ev.position()
        if self.drag is None:
            corner = self.corner_at(pos)
            if corner:
                self.setCursor(Qt.CursorShape.SizeFDiagCursor if corner[0] % 2 == 0 else Qt.CursorShape.SizeBDiagCursor)
            elif self.on_screen().contains(pos):
                self.setCursor(Qt.CursorShape.OpenHandCursor)
            else:
                self.unsetCursor()
            return
        W, H = self.img.width(), self.img.height()
        crop = self.frame['mode'] == core.MODE_CROP
        if self.drag[0] == 'corner':
            anchor, point = self.drag[1], self.to_image(pos)
            if crop:
                self.frame['cx'], self.frame['cy'], self.frame['zoom'] = core.resize_crop(W, H, self.ratio, anchor, point)
            else:
                self.frame['selection'] = core.normalise_selection(anchor[0] / W, anchor[1] / H, point[0] / W, point[1] / H)
        else:
            s = self.geometry_()[0]
            delta = pos - self.drag[1]
            self.drag = ('move', QPointF(pos))
            dx, dy = delta.x() / s / W, delta.y() / s / H
            if crop:
                self.frame['cx'] += dx
                self.frame['cy'] += dy
            else:
                self.frame['selection'] = core.move_selection(self.frame['selection'], dx, dy)
        self.settle()

    def mouseReleaseEvent(self, ev):
        self.drag = None
        self.unsetCursor()

    def wheelEvent(self, ev):
        if not self.ready() or self.frame['mode'] != core.MODE_CROP:
            return ev.ignore()
        steps = ev.angleDelta().y() / 120
        self.frame['zoom'] = min(core.MAX_ZOOM, max(1.0, self.frame['zoom'] * 1.1 ** steps))
        self.settle()


class CoverDialog(QDialog):
    '''One book at a time: the images found in it, the frame on the chosen one, the cover that
    results. Nothing is written here; chosen() says what the user decided.'''

    def __init__(self, books, cp, parent=None):
        QDialog.__init__(self, parent)
        self.setWindowTitle(f'{NAME} : choisir les couvertures')
        self.books, self.cp = books, cp
        self.ratio = cp['cover_width'] / cp['cover_height']
        self.current = None      # the book on screen
        self.decoded = {}        # image index -> QImage, for the book on screen
        self.rendered = None     # the cover on screen, at full size
        self.filling = False
        # the backgrounds shipped with the plugin that the user kept, then the user's own folder
        hidden = set(prefs['hidden_backgrounds'])
        self.photo_tips = {BUNDLED + name: f'{title}\n{author}\nThe Metropolitan Museum of Art, domaine public (CC0)'
                           for name, title, author in designs.BUNDLED if name not in hidden}
        self.photo_paths = list(self.photo_tips)
        if prefs['backgrounds_folder']:
            self.photo_paths += designs.list_photos(prefs['backgrounds_folder'])
        self.photo_cache = {}
        self.style_keys = [k for k, (_, _, needs_photo) in designs.STYLES.items() if self.photo_paths or not needs_photo]
        for book in books:
            self.init_state(book)

        outer = QVBoxLayout(self)
        intro = QLabel('Pour chaque livre, choisissez une image trouvée dans la fic et ajustez le cadre, '
                       'ou une couverture dessinée à partir du titre et de l\'auteur. '
                       'Seuls les livres cochés « Utiliser comme couverture » seront modifiés.', self)
        intro.setWordWrap(True)
        outer.addWidget(intro)
        body = QHBoxLayout()
        outer.addLayout(body, 1)

        # left: the books
        self.book_list = QListWidget(self)
        self.book_list.setFixedWidth(250)
        self.book_list.setIconSize(QSize(36, 54))
        self.book_list.setWordWrap(True)
        for book in books:
            self.book_list.addItem(QListWidgetItem())
        body.addWidget(self.book_list)

        # middle: candidates, then the image with its frame
        middle = QVBoxLayout()
        body.addLayout(middle, 1)
        self.found = QLabel(self)
        self.found.setWordWrap(True)
        middle.addWidget(self.found)
        self.candidates = QListWidget(self)
        self.candidates.setViewMode(QListView.ViewMode.IconMode)
        self.candidates.setFlow(QListView.Flow.LeftToRight)
        self.candidates.setWrapping(False)
        self.candidates.setMovement(QListView.Movement.Static)
        self.candidates.setIconSize(THUMB)
        self.candidates.setSpacing(4)
        self.candidates.setFixedHeight(THUMB.height() + 52)
        middle.addWidget(self.candidates)
        buttons = QHBoxLayout()
        self.add = QPushButton('Ajouter une image…', self)
        self.add.setToolTip('Propose une image de votre ordinateur (Canva, IA, illustration téléchargée…) pour ce livre')
        self.add.clicked.connect(self.add_images)
        buttons.addWidget(self.add)
        self.download = QPushButton(self)
        self.download.clicked.connect(self.download_remote)
        buttons.addWidget(self.download)
        buttons.addStretch(1)
        middle.addLayout(buttons)
        self.stack = QStackedWidget(self)
        middle.addWidget(self.stack, 1)
        framing = QWidget(self)
        middle = QVBoxLayout(framing)
        middle.setContentsMargins(0, 0, 0, 0)
        self.stack.addWidget(framing)
        self.editor = CropEditor(self.ratio, self)
        middle.addWidget(self.editor, 1)
        modes = QHBoxLayout()
        self.crop = QRadioButton('Recadrer', self)
        self.fit = QRadioButton('Image entière sur fond flou', self)
        group = QButtonGroup(self)
        group.addButton(self.crop)
        group.addButton(self.fit)
        self.recentre = QPushButton('Réinitialiser le cadre', self)
        self.hint = QLabel(self)
        for w in (self.crop, self.fit, self.recentre, self.hint):
            modes.addWidget(w)
        modes.addStretch(1)
        middle.addLayout(modes)

        # the other page: a cover drawn from the title and the author
        drawing = QWidget(self)
        dl = QVBoxLayout(drawing)
        dl.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout()
        top.addWidget(QLabel('<b>Style</b>, du plus simple au plus travaillé', self))
        top.addStretch(1)
        self.shuffle = QPushButton('Au hasard', self)
        self.shuffle.setToolTip('Tire un autre style et une autre couleur')
        top.addWidget(self.shuffle)
        dl.addLayout(top)
        self.styles = QListWidget(self)
        self.styles.setViewMode(QListView.ViewMode.IconMode)
        self.styles.setResizeMode(QListView.ResizeMode.Adjust)
        self.styles.setMovement(QListView.Movement.Static)
        self.styles.setIconSize(STYLE_THUMB)
        self.styles.setSpacing(2)
        # (a fixed grid, narrow enough for every style to show without scrolling)
        self.styles.setGridSize(QSize(104, 158))
        self.styles.setMinimumHeight(2 * 158 + 6)
        dl.addWidget(self.styles, 1)
        # under the styles, side by side: the colours, and the backgrounds of the photo styles
        under = QHBoxLayout()
        dl.addLayout(under)
        left = QVBoxLayout()
        under.addLayout(left)
        left.addWidget(QLabel('<b>Couleur</b>', self))
        self.colours = QListWidget(self)
        self.colours.setViewMode(QListView.ViewMode.IconMode)
        self.colours.setResizeMode(QListView.ResizeMode.Adjust)
        self.colours.setMovement(QListView.Movement.Static)
        self.colours.setIconSize(QSize(44, 30))
        self.colours.setGridSize(QSize(76, 52))
        self.colours.setFixedSize(5 * 76 + 8, 2 * 52 + 8)
        self.colours.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.colours.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for name, (main, accent) in designs.PALETTES.items():
            pm = QPixmap(44, 30)
            pm.fill(QColor(main))
            painter = QPainter(pm)
            painter.fillRect(0, 22, 44, 8, QColor(accent))
            painter.end()
            self.colours.addItem(QListWidgetItem(plain_icon(pm), name))
        left.addWidget(self.colours)
        left.addStretch(1)
        dl = QVBoxLayout()
        under.addLayout(dl, 1)
        self.photo_label = QLabel(self)
        self.photo_label.setWordWrap(True)
        dl.addWidget(self.photo_label)
        self.photos = QListWidget(self)
        self.photos.setViewMode(QListView.ViewMode.IconMode)
        self.photos.setFlow(QListView.Flow.LeftToRight)
        self.photos.setWrapping(False)
        self.photos.setMovement(QListView.Movement.Static)
        self.photos.setIconSize(QSize(56, 84))
        self.photos.setSpacing(3)
        self.photos.setFixedHeight(112)
        self.photos.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        dl.addWidget(self.photos)
        dl.addStretch(1)
        self.stack.addWidget(drawing)
        middle = None

        # right: the result, next to the cover the book has today
        right = QVBoxLayout()
        body.addLayout(right)
        right.addWidget(QLabel('<b>Nouvelle couverture</b>', self))
        self.preview = QLabel(self)
        self.preview.setFixedSize(240, 360)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setStyleSheet('QLabel { border: 1px solid palette(mid); }')
        right.addWidget(self.preview)
        self.weight = QLabel(self)
        right.addWidget(self.weight)
        self.use = QCheckBox('Utiliser comme couverture', self)
        right.addWidget(self.use)
        right.addSpacing(14)
        right.addWidget(QLabel('Couverture actuelle', self))
        self.existing = QLabel(self)
        self.existing.setFixedSize(120, 180)
        self.existing.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.existing.setStyleSheet('QLabel { border: 1px solid palette(mid); }')
        right.addWidget(self.existing)
        right.addStretch(1)

        bottom = QHBoxLayout()
        self.summary = QLabel(self)
        bottom.addWidget(self.summary, 1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self)
        self.apply = bb.button(QDialogButtonBox.StandardButton.Ok)
        self.apply.setText('Appliquer')
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText('Annuler')
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        bottom.addWidget(bb)
        outer.addLayout(bottom)

        self.weigh_timer = QTimer(self)
        self.weigh_timer.setSingleShot(True)
        self.weigh_timer.setInterval(200)
        self.weigh_timer.timeout.connect(self.weigh)

        self.book_list.currentRowChanged.connect(self.show_book)
        self.candidates.currentRowChanged.connect(self.candidate_chosen)
        self.editor.changed.connect(self.frame_changed)
        self.crop.toggled.connect(self.mode_chosen)
        self.recentre.clicked.connect(self.reset_frame)
        self.use.toggled.connect(self.use_toggled)
        self.styles.currentRowChanged.connect(self.design_chosen)
        self.colours.currentRowChanged.connect(self.design_chosen)
        self.photos.currentRowChanged.connect(self.photo_chosen)
        self.photos.itemClicked.connect(self.photo_chosen)
        self.shuffle.clicked.connect(self.shuffle_design)
        for row in range(len(books)):
            self.refresh_row(row)
        self.refresh_summary()
        # never larger than the screen, and free to be maximised
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowMaximizeButtonHint)
        screen = (parent or self).screen().availableGeometry()
        self.resize(min(1300, screen.width() - 40), min(900, screen.height() - 60))
        self.book_list.setCurrentRow(0)

    # ---------------------------------------------------------- state

    def init_state(self, book):
        best = core.best_candidate(book['images'], self.cp)
        # without artwork, the proposal is a cover drawn from the title and the author
        book['selected'] = DRAWN if best is None else best
        book['frames'] = {}
        # proposed without asking only where there is nothing to lose
        book['use'] = not book['current']
        book.setdefault('downloaded', False)
        if 'design' not in book:
            book['design'] = self.random_design(book, 0)

    def random_design(self, book, attempt):
        style, palette, photo = core.pick_design(book['title'], self.style_keys, list(designs.PALETTES), len(self.photo_paths), attempt)
        return {'style': style, 'palette': palette, 'photo': photo, 'attempt': attempt}

    def photo(self, index):
        '''The background photo number `index`, decoded once and kept at a reasonable size.'''
        if index is None or not 0 <= index < len(self.photo_paths):
            return None
        path = self.photo_paths[index]
        if path not in self.photo_cache:
            img = bundled_image(path[len(BUNDLED):]) if path.startswith(BUNDLED) else QImage(path)
            if not img.isNull() and max(img.width(), img.height()) > 2400:
                img = img.scaled(2400, 2400, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.photo_cache[path] = img
        return self.photo_cache[path]

    def draw(self, book, width, height, style=None):
        d = book['design']
        return designs.render(style or d['style'], d['palette'], book['title'], book['authors'], width, height, self.photo(d['photo']))

    def render_book(self, book):
        '''The cover of `book` as currently chosen, at full size.'''
        if book['selected'] == DRAWN:
            return self.draw(book, self.cp['cover_width'], self.cp['cover_height'])
        return render_cover(decode(book['images'][book['selected']]['data']), self.frame(book), self.cp)

    def frame(self, book):
        i = book['selected']
        if i not in book['frames']:
            book['frames'][i] = default_frame(book['images'][i], self.cp)
        return book['frames'][i]

    def status(self, book):
        if book['use']:
            return 'nouvelle couverture' + (' (remplace l\'actuelle)' if book['current'] else '')
        if not book['images'] and book['remote'] and not book['downloaded']:
            return 'images en ligne à télécharger'
        return 'couverture actuelle gardée' if book['current'] else 'laissé sans couverture'

    def refresh_row(self, row):
        book = self.books[row]
        item = self.book_list.item(row)
        item.setText(f"{book['title']}\n{self.status(book)}")
        item.setToolTip(f"{book['title']}\n{book['authors']}")
        font = item.font()
        font.setBold(book['use'])
        item.setFont(font)
        if 'icon' not in book:
            pm = QPixmap()
            if book['current']:
                pm.loadFromData(book['current'])
            if pm.isNull():
                pm = QPixmap(36, 54)
                pm.fill(QColor(128, 128, 128, 60))
            book['icon'] = plain_icon(pm.scaled(36, 54, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        item.setIcon(book['icon'])

    def refresh_summary(self):
        n = sum(1 for b in self.books if b['use'])
        replaced = sum(1 for b in self.books if b['use'] and b['current'])
        text = f'{n} couverture(s) à écrire sur {len(self.books)} livre(s)'
        if replaced:
            text += f', dont <b>{replaced} remplace(nt) une couverture existante</b>'
        self.summary.setText(text + '.')
        self.apply.setEnabled(n > 0)

    # ---------------------------------------------------------- showing a book

    def image(self, book, i):
        if i not in self.decoded:
            self.decoded[i] = decode(book['images'][i]['data'])
        return self.decoded[i]

    def show_book(self, row):
        if row < 0:
            return
        book = self.current = self.books[row]
        self.decoded = {}
        self.filling = True
        self.candidates.clear()
        for i, im in enumerate(book['images']):
            thumb = self.image(book, i).scaled(THUMB, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            label = f"{im['width']} × {im['height']}"
            if im.get('declared_cover'):
                label += '\ncouverture du fichier'
            elif im.get('downloaded'):
                label += '\ntéléchargée'
            elif im.get('added'):
                label += '\najoutée'
            item = QListWidgetItem(plain_icon(QPixmap.fromImage(thumb)), label)
            item.setToolTip(im['name'])
            self.candidates.addItem(item)
        # only the chosen image stays decoded at full size
        self.decoded = {}
        drawn = QListWidgetItem(self.drawn_icon(book), 'Titre et auteur\ndessinée')
        drawn.setToolTip('Une couverture dessinée à partir du titre et de l\'auteur')
        self.candidates.addItem(drawn)
        self.filling = False

        n = len(book['images'])
        if book['error']:
            text = 'Le fichier du livre n\'a pas pu être lu.'
        elif n:
            text = f"{n} image(s) trouvée(s) dans le {book['source']}, dans l'ordre de lecture."
        elif not book['source']:
            text = 'Ce livre n\'a ni EPUB ni MOBI.'
        else:
            text = f"Aucune image utilisable dans le {book['source']}."
        self.found.setText(f"<b>{book['title']}</b> — {book['authors']}<br>{text}")
        pending = bool(book['remote']) and not book['downloaded']
        self.download.setVisible(pending)
        if pending:
            hosts = sorted({urlsplit(u).netloc for u in book['remote']})
            self.download.setText(f"Télécharger les {len(book['remote'])} image(s) en ligne ({', '.join(hosts)})")
            self.download.setToolTip('La fic ne contient que des liens vers ces images :\n' + '\n'.join(book['remote']))

        pm = QPixmap()
        if book['current']:
            pm.loadFromData(book['current'])
        if pm.isNull():
            self.existing.setPixmap(QPixmap())
            self.existing.setText('aucune')
        else:
            self.existing.setPixmap(pm.scaled(self.existing.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                              Qt.TransformationMode.SmoothTransformation))
        self.filling = True
        self.use.setChecked(book['use'])
        self.candidates.setCurrentRow(n if book['selected'] == DRAWN else book['selected'])
        self.filling = False
        self.candidate_chosen(self.candidates.currentRow())

    def drawn_icon(self, book):
        return plain_icon(QPixmap.fromImage(self.draw(book, round(THUMB.height() * self.ratio), THUMB.height())))

    def candidate_chosen(self, i):
        if self.filling or i < 0:
            return
        if i >= len(self.current['images']):
            self.current['selected'] = DRAWN
            self.decoded = {}
        else:
            self.current['selected'] = i
            self.decoded = {i: self.image(self.current, i)}
        self.show_candidate()

    def show_candidate(self):
        book = self.current
        if book['selected'] == DRAWN:
            self.stack.setCurrentIndex(1)
            self.editor.set_image(None, None)
            self.fill_designs()
            return self.show_rendered(self.render_book(book))
        self.stack.setCurrentIndex(0)
        frame = self.frame(book)
        self.filling = True
        (self.crop if frame['mode'] == core.MODE_CROP else self.fit).setChecked(True)
        self.filling = False
        self.editor.set_image(self.image(book, book['selected']), frame)
        self.frame_changed()

    def frame_changed(self):
        book = self.current
        frame = self.frame(book)
        crop = frame['mode'] == core.MODE_CROP
        self.hint.setText('Glissez le cadre pour le déplacer, un coin pour le redimensionner (ou la molette).' if crop
                          else 'Glissez les coins du cadre pour ne garder qu\'une partie de l\'image.')
        self.show_rendered(render_cover(self.image(book, book['selected']), frame, self.cp))

    def show_rendered(self, img):
        self.rendered = img
        size = img.size().scaled(self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio)
        self.preview.setPixmap(sharp_pixmap(img, size.width(), size.height(), self.devicePixelRatioF()))
        self.weight.setText(f'{img.width()} × {img.height()} px')
        self.weigh_timer.start()

    # ---------------------------------------------------------- drawn covers

    def fill_designs(self):
        '''Shows every style for the book on screen, in its current colour and photo.'''
        book, d = self.current, self.current['design']
        self.filling = True
        self.styles.clear()
        height = round(STYLE_THUMB.width() / self.ratio)
        for key in self.style_keys:
            icon = plain_icon(QPixmap.fromImage(self.draw(book, STYLE_THUMB.width(), height, key)))
            self.styles.addItem(QListWidgetItem(icon, designs.STYLES[key][0]))
        self.styles.setCurrentRow(self.style_keys.index(d['style']))
        self.colours.setCurrentRow(list(designs.PALETTES).index(d['palette']))
        if self.photos.count() != len(self.photo_paths):
            self.photos.clear()
            for i, path in enumerate(self.photo_paths):
                img = self.photo(i)
                pm = QPixmap(56, 84)
                pm.fill(QColor(128, 128, 128))
                if not img.isNull():
                    pm = QPixmap.fromImage(img.scaled(56, 84, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                      Qt.TransformationMode.SmoothTransformation).copy(0, 0, 56, 84))
                item = QListWidgetItem(plain_icon(pm), '')
                item.setToolTip(self.photo_tips.get(path, path))
                self.photos.addItem(item)
        if self.photo_paths:
            self.photos.setCurrentRow(d['photo'] if d['photo'] is not None else 0)
        self.filling = False
        self.refresh_photo_row()

    def refresh_photo_row(self):
        needs_photo = designs.STYLES[self.current['design']['style']][2]
        # (always shown and usable, so that the backgrounds are found: picking one moves to a photo style)
        self.photos.setVisible(bool(self.photo_paths))
        if self.photo_paths:
            self.photo_label.setText('<b>Image de fond</b>' + ('' if needs_photo else ' — cliquez sur une image pour passer à un style photo'))
        else:
            self.photo_label.setText('Pour les styles à fond photo, réactivez des fonds ou indiquez un dossier d\'images dans « Configurer… ».')

    def photo_chosen(self, _item=None):
        '''A background was picked: with a style that shows none, move to the first photo style.'''
        if self.filling or self.current is None or self.current['selected'] != DRAWN:
            return
        if not designs.STYLES[self.current['design']['style']][2]:
            first = next(k for k in self.style_keys if designs.STYLES[k][2])
            self.filling = True
            self.styles.setCurrentRow(self.style_keys.index(first))
            self.filling = False
        self.design_chosen()

    def design_chosen(self, _row=None):
        if self.filling or self.current is None or self.current['selected'] != DRAWN:
            return
        book, d = self.current, self.current['design']
        before = (d['palette'], d['photo'])
        if self.styles.currentRow() >= 0:
            d['style'] = self.style_keys[self.styles.currentRow()]
        if self.colours.currentRow() >= 0:
            d['palette'] = list(designs.PALETTES)[self.colours.currentRow()]
        if self.photo_paths and self.photos.currentRow() >= 0:
            d['photo'] = self.photos.currentRow()
        if before != (d['palette'], d['photo']):
            self.fill_designs()  # the style thumbnails follow the colour and the photo
        self.refresh_photo_row()
        self.candidates.item(self.candidates.count() - 1).setIcon(self.drawn_icon(book))
        self.show_rendered(self.render_book(book))

    def shuffle_design(self):
        book = self.current
        book['design'] = self.random_design(book, book['design']['attempt'] + 1)
        self.fill_designs()
        self.candidates.item(self.candidates.count() - 1).setIcon(self.drawn_icon(book))
        self.show_rendered(self.render_book(book))

    def weigh(self):
        if self.rendered is None or self.current is None:
            return
        data = encode_jpeg(self.rendered, self.cp['max_kb'])
        size = core.image_size(data)
        self.weight.setText(f'{size[0]} × {size[1]} px, {max(1, round(len(data) / 1024))} Ko')

    def mode_chosen(self):
        if self.filling or self.current is None or self.current['selected'] == DRAWN:
            return
        self.frame(self.current)['mode'] = core.MODE_CROP if self.crop.isChecked() else core.MODE_FIT
        self.editor.update()
        self.frame_changed()

    def reset_frame(self):
        self.frame(self.current).update(cx=0.5, cy=0.5, zoom=1.0, selection=(0.0, 0.0, 1.0, 1.0))
        self.editor.update()
        self.frame_changed()

    def use_toggled(self, on):
        if self.filling:
            return
        self.current['use'] = on
        self.refresh_row(self.books.index(self.current))
        self.refresh_summary()

    # ---------------------------------------------------------- the user's own images

    def add_images(self):
        '''Adds image files picked by the user to the candidates of the book on screen.'''
        book = self.current
        paths = choose_files(self, 'fanfic-covers-add-image', 'Image à proposer comme couverture',
                             filters=[('Images', ['jpg', 'jpeg', 'png', 'webp', 'gif'])], all_files=False,
                             select_only_single_file=False)
        self.add_image_files(book, paths or [])

    def add_image_files(self, book, paths):
        refused = []
        first = None
        for path in paths:
            try:
                with open(path, 'rb') as f:
                    data = f.read()
            except OSError:
                data = b''
            size = core.image_size(data)
            if not size or decode(data).isNull():
                refused.append(path)
                continue
            if first is None:
                first = len(book['images'])
            book['images'].append({'name': path, 'data': data, 'width': size[0], 'height': size[1], 'order': len(book['images']),
                                   'declared_cover': False, 'generated': False, 'added': True})
        if first is not None:
            book['selected'] = first  # an image added by hand is the one wanted
            row = self.books.index(book)
            self.refresh_row(row)
            self.show_book(row)
        if refused:
            info_dialog(self, NAME, 'Fichier(s) illisible(s) comme image :<br>' + '<br>'.join(refused), show=True)

    # ---------------------------------------------------------- linked images

    def download_remote(self):
        book = self.current
        progress = QProgressDialog('Téléchargement des images…', 'Annuler', 0, 0, self)
        progress.setWindowTitle(NAME)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        result = {}

        def work():
            try:
                result['images'], result['failed'] = download_images(book['remote'], progress.wasCanceled)
            except Exception:
                result['images'], result['failed'] = [], [('', traceback.format_exc())]

        t = threading.Thread(target=work, daemon=True)
        t.start()
        while t.is_alive():
            QApplication.processEvents()
            if progress.wasCanceled():
                progress.close()
                return
            time.sleep(0.03)
        progress.close()
        images = [im for im in result['images'] if core.usable(im, self.cp)]
        book['downloaded'] = True
        if images:
            had = bool(book['images'])
            book['images'].extend(images)
            if not had:
                use = book['use']
                self.init_state(book)
                book['use'] = use
        row = self.books.index(book)
        self.refresh_row(row)
        self.refresh_summary()
        self.show_book(row)
        if result['failed'] or not images:
            lines = ''.join(f'<br>{url} : {reason}' for url, reason in result['failed'])
            info_dialog(self, NAME, f"{len(images)} image(s) utilisable(s) sur {len(book['remote'])} lien(s).{lines}", show=True)

    # ---------------------------------------------------------- result

    def chosen(self):
        '''[(book, JPEG bytes)] for the books to write.'''
        result = []
        for book in self.books:
            if book['use']:
                img = self.render_book(book)
                if not img.isNull():
                    result.append((book, encode_jpeg(img, self.cp['max_kb'])))
        return result


class FanficCoversAction(InterfaceAction):
    name = NAME
    action_spec = (NAME, None, 'Donner une couverture aux fanfictions sélectionnées, à partir des images qu\'elles contiennent', None)
    popup_type = QToolButton.ToolButtonPopupMode.MenuButtonPopup
    action_type = 'current'
    dont_add_to = frozenset(['context-menu-device'])

    def genesis(self):
        icon = get_icons('images/icon.png', NAME)  # noqa: F821 (provided by Calibre to plugin modules)
        self.qaction.setIcon(icon)
        self.qaction.triggered.connect(self.cover_selection)
        m = QMenu(self.gui)
        self.qaction.setMenu(m)
        self.create_menu_action(m, 'fanfic-covers-choose', 'Couvertures des livres sélectionnés', icon=icon,
                                triggered=self.cover_selection)
        m.addSeparator()
        self.create_menu_action(m, 'fanfic-covers-configure', 'Configurer…', icon='config.png', triggered=self.configure)

    def configure(self):
        self.interface_action_base_plugin.do_user_config(self.gui)

    def cover_selection(self):
        ids = self.gui.library_view.get_selected_ids()
        if not ids:
            return error_dialog(self.gui, NAME, 'Aucun livre sélectionné.', show=True)
        self.cover_books(ids)

    def cover_books(self, ids):
        '''Opens the window for these books and writes the covers the user chose.
        (Also the entry point for other plugins, such as Fanfic Tagger after an import.)'''
        db = self.gui.current_db.new_api
        cp = core_prefs()
        ids = list(ids)
        progress = QProgressDialog('Recherche des images…', 'Annuler', 0, len(ids), self.gui)
        progress.setWindowTitle(NAME)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(600)
        books = []
        for n, book_id in enumerate(ids):
            progress.setValue(n)
            QApplication.processEvents()
            if progress.wasCanceled():
                return
            books.append(load_book(db, book_id, cp))
        progress.setValue(len(ids))

        d = CoverDialog(books, cp, self.gui)
        if d.exec() != QDialog.DialogCode.Accepted:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            chosen = d.chosen()
        finally:
            QApplication.restoreOverrideCursor()
        replaced = [book['title'] for book, _ in chosen if book['current']]
        if replaced and not question_dialog(
                self.gui, NAME, f'{len(replaced)} livre(s) ont déjà une couverture, qui sera remplacée :<br><br>'
                + '<br>'.join(replaced) + '<br><br>Continuer ?'):
            return
        if not chosen:
            return
        db.set_cover({book['id']: data for book, data in chosen})
        changed = [book['id'] for book, _ in chosen]
        view = self.gui.library_view
        view.model().refresh_ids(changed, current_row=view.currentIndex().row())
        self.gui.refresh_cover_browser()
        self.gui.status_bar.show_message(f'{NAME} : {len(changed)} couverture(s) écrite(s)', 5000)
