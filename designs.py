#!/usr/bin/env python
# "Fanfic Covers" plugin: the covers drawn from the title and the author alone, for books
# without usable artwork. Every design is a function that paints on a canvas 800 units wide;
# the painter is scaled so the same drawing serves the thumbnail and the full-size cover.
# Only the title and the author are ever written on a cover.

import math
import os
import random
import zlib

from qt.core import (
    QBrush, QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPointF,
    QRadialGradient, QRectF, Qt,
)

W = 800.0
CREAM = '#f1e8d6'
PAPER = '#f3efe8'
PHOTO_EXTENSIONS = ('.jpg', '.jpeg', '.png', '.webp')

# name shown in the window -> (main colour, accent)
PALETTES = {
    'prune': ('#3d1f3a', '#d9b76a'), 'sapin': ('#1f3a34', '#d9c08a'), 'nuit': ('#1c2a4a', '#d6c28e'),
    'bordeaux': ('#5a1f24', '#e6c98f'), 'encre': ('#262626', '#c9a45c'), 'pétrole': ('#12424a', '#e3c9a0'),
    'terracotta': ('#9c4a2f', '#f3dcb5'), 'vieux rose': ('#a8566b', '#f6e3c8'), 'sauge': ('#5d7461', '#f1e6c9'),
    'lavande': ('#5b4b8a', '#e9dcb8'),
}

# font families, most wanted first: the ones of Windows and Office, then what Calibre ships
SERIF = ['Garamond', 'Palatino Linotype', 'Georgia', 'Liberation Serif']
BOOK = ['Baskerville Old Face', 'Georgia', 'Liberation Serif']
DIDONE = ['Bodoni MT', 'Georgia', 'Liberation Serif']
ROMAN = ['Perpetua', 'Garamond', 'Georgia', 'Liberation Serif']
ITALIC = ['Palatino Linotype', 'Georgia', 'Liberation Serif']
SCRIPT = ['Gabriola', 'Palatino Linotype', 'Georgia', 'Liberation Serif']
SANS = ['Bahnschrift', 'Segoe UI', 'Liberation Sans']
GEOMETRIC = ['Century Gothic', 'Segoe UI', 'Liberation Sans']
SLAB = ['Rockwell', 'Georgia', 'Liberation Serif']


class Canvas:
    '''A painter on a W x H canvas, with the few drawing helpers the designs share.'''

    def __init__(self, painter, height, seed):
        self.p = painter
        self.H = height
        self.seed = seed

    def rnd(self, salt=0):
        return random.Random(self.seed + salt)

    def text(self, rect, text, families, max_px, min_px=18, caps=False, italic=False, bold=False, align='center',
             spacing=1.12, letter=0, valign='top', color='#000000'):
        '''Writes `text` in `rect`, wrapped on words and shrunk until it fits. Returns the height used.'''
        p = self.p
        if caps:
            text = text.upper()
        words = text.split() or ['']
        px = max_px
        while True:
            f = QFont()
            f.setFamilies(families)
            f.setPixelSize(max(1, int(px)))
            f.setItalic(italic)
            f.setBold(bold)
            f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
            if letter:
                f.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 100 + letter)
            fm = QFontMetricsF(f)
            lines, cur = [], ''
            for w in words:
                t = (cur + ' ' + w).strip()
                if cur and fm.horizontalAdvance(t) > rect.width():
                    lines.append(cur)
                    cur = w
                else:
                    cur = t
            lines.append(cur)
            lh = fm.height() * spacing
            if px <= min_px or (len(lines) * lh <= rect.height() and all(fm.horizontalAdvance(l) <= rect.width() for l in lines)):
                break
            px *= 0.94
        total = len(lines) * lh
        y = rect.top()
        if valign == 'middle':
            y += (rect.height() - total) / 2
        elif valign == 'bottom':
            y = rect.bottom() - total
        p.setFont(f)
        p.setPen(QColor(color))
        for line in lines:
            x = rect.left() + ((rect.width() - fm.horizontalAdvance(line)) / 2 if align == 'center' else 0)
            p.drawText(QPointF(x, y + fm.ascent() + (lh - fm.height()) / 2), line)
            y += lh
        return total

    def star(self, cx, cy, r, color):
        '''A four-pointed star.'''
        k = r * 0.22
        path = QPainterPath()
        path.moveTo(cx, cy - r)
        path.quadTo(cx + k, cy - k, cx + r, cy)
        path.quadTo(cx + k, cy + k, cx, cy + r)
        path.quadTo(cx - k, cy + k, cx - r, cy)
        path.quadTo(cx - k, cy - k, cx, cy - r)
        self.p.setPen(Qt.PenStyle.NoPen)
        self.p.setBrush(QColor(color))
        self.p.drawPath(path)
        self.p.setBrush(Qt.BrushStyle.NoBrush)

    def ornament(self, cx, cy, half, color):
        '''A rule with a small star in the middle.'''
        self.p.setPen(QPen(QColor(color), 2))
        self.p.drawLine(QPointF(cx - half, cy), QPointF(cx - 22, cy))
        self.p.drawLine(QPointF(cx + 22, cy), QPointF(cx + half, cy))
        self.star(cx, cy, 12, color)

    def grain(self, amount=9000, alpha=16, salt=1):
        '''Paper grain: specks of black and white.'''
        rnd = self.rnd(salt)
        self.p.setPen(Qt.PenStyle.NoPen)
        for _ in range(amount):
            c = rnd.choice((0, 255))
            self.p.fillRect(QRectF(rnd.uniform(0, W), rnd.uniform(0, self.H), 2, 2), QColor(c, c, c, alpha))

    def leaf(self, x, y, angle, size, color):
        p = self.p
        p.save()
        p.translate(x, y)
        p.rotate(angle)
        path = QPainterPath()
        path.moveTo(0, 0)
        path.quadTo(size * 0.5, -size * 0.38, size, 0)
        path.quadTo(size * 0.5, size * 0.38, 0, 0)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawPath(path)
        p.restore()

    def branch(self, points, color, size=58):
        '''A curved stem with leaves on both sides.'''
        p = self.p
        path = QPainterPath()
        path.moveTo(*points[0])
        path.cubicTo(*points[1], *points[2], *points[3])
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(color, 3))
        p.drawPath(path)
        for i in range(1, 12):
            t = i / 12
            pt = path.pointAtPercent(t)
            self.leaf(pt.x(), pt.y(), -path.angleAtPercent(t) + (55 if i % 2 else -55), size * (1.15 - t * 0.5), color)
        end = path.pointAtPercent(1)
        self.leaf(end.x(), end.y(), -path.angleAtPercent(1), size * 0.6, color)


# ------------------------------------------------------------ plain designs

def classic(c, title, author, pal, photo):
    bg, gold = pal
    p, H = c.p, c.H
    p.fillRect(QRectF(0, 0, W, H), QColor(bg))
    c.grain()
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(gold), 3))
    p.drawRect(QRectF(40, 40, W - 80, H - 80))
    p.setPen(QPen(QColor(gold), 1))
    p.drawRect(QRectF(52, 52, W - 104, H - 104))
    h = c.text(QRectF(100, 150, W - 200, H * 0.43), title, SERIF, 96, caps=True, letter=6, color=gold, spacing=1.2)
    c.ornament(W / 2, 150 + h + 60, 120, gold)
    c.text(QRectF(100, H - 230, W - 200, 90), author, SERIF, 54, italic=True, color=gold, valign='bottom')


def paper(c, title, author, pal, photo):
    ink = pal[0]
    p, H = c.p, c.H
    p.fillRect(QRectF(0, 0, W, H), QColor('#efe6d4'))
    c.grain(14000, 14, 2)
    p.fillRect(QRectF(0, 0, W, 26), QColor(ink))
    p.fillRect(QRectF(0, H - 26, W, 26), QColor(ink))
    h = c.text(QRectF(90, 200, W - 180, H * 0.47), title, BOOK, 104, color=ink, spacing=1.1)
    p.setPen(QPen(QColor(ink), 2))
    p.drawLine(QPointF(W / 2 - 60, 250 + h), QPointF(W / 2 + 60, 250 + h))
    c.star(W / 2, H - 250, 16, ink)
    c.text(QRectF(90, H - 200, W - 180, 70), author, BOOK, 38, caps=True, letter=18, color=ink, valign='bottom')


def modern(c, title, author, pal, photo):
    bg = pal[0]
    p, H = c.p, c.H
    p.fillRect(QRectF(0, 0, W, H), QColor(PAPER))
    p.fillRect(QRectF(0, 0, W, H * 0.68), QColor(bg))
    c.text(QRectF(70, 90, W - 140, H * 0.68 - 160), title, SANS, 118, bold=True, align='left', color=PAPER, spacing=1.02,
           valign='bottom')
    p.fillRect(QRectF(70, H * 0.68 + 60, 90, 8), QColor(bg))
    c.text(QRectF(70, H * 0.68 + 95, W - 140, 90), author, SANS, 40, align='left', color=bg)


def stripes(c, title, author, pal, photo):
    bg, light = pal
    p, H = c.p, c.H
    p.fillRect(QRectF(0, 0, W, H), QColor(bg))
    p.save()
    p.translate(W / 2, H / 2)
    p.rotate(-32)
    colours = [QColor(bg).lighter(135), QColor(light), QColor(bg).darker(140), QColor(PAPER)]
    for i in range(-16, 17):
        p.fillRect(QRectF(-1600, i * 120, 3200, 60), colours[i % 4])
    p.restore()
    plate = QRectF(0, H * 0.275, W - 90, 430)
    p.fillRect(plate, QColor(PAPER))
    p.fillRect(QRectF(0, plate.top(), 22, plate.height()), QColor(bg))
    c.text(plate.adjusted(60, 40, -50, -120), title, SLAB, 84, bold=True, align='left', color=bg, valign='middle', spacing=1.02)
    c.text(plate.adjusted(60, 330, -50, -30), author, GEOMETRIC, 32, align='left', color=bg, valign='middle')


# ------------------------------------------------------------ textured designs

def linen(c, title, author, pal, photo):
    bg = pal[0]
    p, H = c.p, c.H
    p.fillRect(QRectF(0, 0, W, H), QColor(bg))
    rnd = c.rnd(5)
    y = 0.0
    while y < H:
        p.fillRect(QRectF(0, y, W, 1), QColor(255, 255, 255, rnd.randint(4, 26)))
        y += 3
    x = 0.0
    while x < W:
        p.fillRect(QRectF(x, 0, 1, H), QColor(0, 0, 0, rnd.randint(6, 34)))
        x += 3
    p.fillRect(QRectF(0, 0, 70, H), QColor(0, 0, 0, 60))  # the spine
    label = QRectF(150, 190, W - 230, 430)
    p.fillRect(label.translated(5, 6), QColor(0, 0, 0, 70))
    p.fillRect(label, QColor(CREAM))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(bg), 2))
    p.drawRect(label.adjusted(14, 14, -14, -14))
    c.text(label.adjusted(40, 40, -40, -110), title, BOOK, 70, color=bg, valign='middle')
    c.text(label.adjusted(40, label.height() - 100, -40, -30), author, BOOK, 30, caps=True, letter=14, color=bg, valign='middle')


def watercolour(c, title, author, pal, photo):
    bg = pal[0]
    p, H = c.p, c.H
    p.fillRect(QRectF(0, 0, W, H), QColor('#f6f1e7'))
    rnd = c.rnd(7)
    base = QColor(bg)
    hue = max(0, base.hslHue())
    p.setPen(Qt.PenStyle.NoPen)
    for _ in range(46):
        col = QColor.fromHsl((hue + rnd.randint(-28, 28)) % 360, min(255, base.hslSaturation() + rnd.randint(20, 90)), rnd.randint(110, 200))
        x, y, r = rnd.gauss(W / 2, 170), rnd.gauss(H * 0.36, 150), rnd.uniform(90, 230)
        alpha = rnd.randint(30, 70)
        g = QRadialGradient(x, y, r)
        for stop, a in ((0, alpha), (0.75, alpha // 2), (1, 0)):
            col.setAlpha(a)
            g.setColorAt(stop, QColor(col))
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(x, y), r, r * rnd.uniform(0.7, 1.2))
    c.grain(12000, 12, 3)
    c.text(QRectF(90, 190, W - 180, H * 0.43), title, SCRIPT, 120, color='#ffffff', valign='middle', spacing=0.86)
    p.setPen(QPen(QColor(bg), 2))
    p.drawLine(QPointF(W / 2 - 50, H - 300), QPointF(W / 2 + 50, H - 300))
    c.text(QRectF(90, H - 260, W - 180, 80), author, SERIF, 44, caps=True, letter=16, color=bg)


def leather(c, title, author, pal, photo):
    bg, gold = pal
    p, H = c.p, c.H
    p.fillRect(QRectF(0, 0, W, H), QColor(bg))
    rnd = c.rnd(9)
    p.setPen(Qt.PenStyle.NoPen)
    for _ in range(5200):
        v = rnd.choice((0, 0, 255))
        p.setBrush(QColor(v, v, v, rnd.randint(6, 20)))
        p.drawEllipse(QPointF(rnd.uniform(0, W), rnd.uniform(0, H)), rnd.uniform(1, 5), rnd.uniform(1, 5))
    g = QRadialGradient(W / 2, H / 2, H * 0.72)
    g.setColorAt(0.45, QColor(0, 0, 0, 0))
    g.setColorAt(1, QColor(0, 0, 0, 170))
    p.fillRect(QRectF(0, 0, W, H), QBrush(g))
    p.setBrush(Qt.BrushStyle.NoBrush)
    r = QRectF(60, 60, W - 120, H - 120)
    p.setPen(QPen(QColor(gold), 3))
    p.drawRoundedRect(r, 6, 6)
    p.setPen(QPen(QColor(gold), 1.5))
    p.drawRoundedRect(r.adjusted(16, 16, -16, -16), 3, 3)
    for cx, cy, sx, sy in ((r.left() + 16, r.top() + 16, 1, 1), (r.right() - 16, r.top() + 16, -1, 1),
                           (r.left() + 16, r.bottom() - 16, 1, -1), (r.right() - 16, r.bottom() - 16, -1, -1)):
        for k in (38, 62, 86):
            path = QPainterPath()
            path.moveTo(cx + sx * k, cy)
            path.quadTo(cx + sx * k, cy + sy * k, cx, cy + sy * k)
            p.setPen(QPen(QColor(gold), 1.5))
            p.drawPath(path)
        c.star(cx + sx * 30, cy + sy * 30, 9, gold)
    h = c.text(QRectF(130, 250, W - 260, H * 0.39), title, ROMAN, 96, caps=True, letter=8, color=gold, spacing=1.18)
    c.ornament(W / 2, 250 + h + 55, 130, gold)
    medal = max(250 + h + 170, H / 2 + 200)
    if medal < H - 330:
        c.star(W / 2, medal, 26, gold)
        p.setPen(QPen(QColor(gold), 1.5))
        p.drawEllipse(QPointF(W / 2, medal), 46, 46)
    c.text(QRectF(130, H - 260, W - 260, 100), author, ROMAN, 54, italic=True, color=gold, valign='bottom')


def night(c, title, author, pal, photo):
    bg = pal[0]
    p, H = c.p, c.H
    g = QLinearGradient(0, 0, 0, H)
    g.setColorAt(0, QColor('#0c1022'))
    g.setColorAt(0.65, QColor(bg))
    g.setColorAt(1, QColor(bg).lighter(150))
    p.fillRect(QRectF(0, 0, W, H), QBrush(g))
    words = QRectF(90, H * 0.3, W - 180, H * 0.45)
    rnd = c.rnd(11)
    for _ in range(110):
        x, y = rnd.uniform(30, W - 30), rnd.uniform(30, H * 0.82)
        big = rnd.choice((2, 3, 3, 4, 7, 11))
        # the bigger stars keep away from the title
        if big > 4 and words.adjusted(-10, 40, 10, -40).contains(QPointF(x, y)):
            big = 2
        c.star(x, y, big, QColor(255, 255, 255, rnd.randint(90, 230)))
    c.text(words, title, ITALIC, 92, italic=True, color='#f4efe2', valign='middle')
    c.text(QRectF(90, H - 190, W - 180, 70), author, ITALIC, 34, caps=True, letter=22, color='#f4efe2', valign='bottom')


# ------------------------------------------------------------ drawn designs

def deco(c, title, author, pal, photo):
    bg, gold = pal
    p, H = c.p, c.H
    p.fillRect(QRectF(0, 0, W, H), QColor(bg))
    cx, cy = W / 2, H - 150
    for i in range(25):
        a = math.pi * i / 24
        p.setPen(QPen(QColor(gold), 3 if i % 4 == 0 else 1.2))
        p.drawLine(QPointF(cx + 150 * math.cos(a), cy - 150 * math.sin(a)), QPointF(cx + 1400 * math.cos(a), cy - 1400 * math.sin(a)))
    p.fillRect(QRectF(0, cy, W, H - cy), QColor(bg))
    for r in (150, 128, 92):
        p.setPen(QPen(QColor(gold), 2.5))
        p.setBrush(QColor(bg))
        p.drawChord(QRectF(cx - r, cy - r, 2 * r, 2 * r), 0, 180 * 16)
    plate = QRectF(110, 170, W - 220, 420)
    p.setPen(QPen(QColor(gold), 3))
    p.drawRect(plate)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(gold), 1))
    p.drawRect(plate.adjusted(12, 12, -12, -12))
    c.text(plate.adjusted(40, 36, -40, -36), title, DIDONE, 84, caps=True, letter=10, color=gold, valign='middle', spacing=1.2)
    p.setPen(QPen(QColor(gold), 2))
    p.drawLine(QPointF(60, cy), QPointF(W - 60, cy))
    c.text(QRectF(100, H - 120, W - 200, 70), author, GEOMETRIC, 34, caps=True, letter=24, color=gold, valign='middle')


def botanical(c, title, author, pal, photo):
    ink = pal[0]
    p, H = c.p, c.H
    p.fillRect(QRectF(0, 0, W, H), QColor(CREAM))
    c.grain(12000, 12, 4)
    soft = QColor(ink)
    soft.setAlpha(150)
    c.branch([(60, H - 80), (120, H - 400), (330, H - 330), (380, H - 560)], soft)
    c.branch([(W - 60, H - 80), (W - 140, H - 380), (W - 330, H - 300), (W - 400, H - 520)], soft)
    c.branch([(60, 80), (200, 140), (240, 60), (400, 110)], soft, 44)
    c.branch([(W - 60, 80), (W - 200, 140), (W - 240, 60), (W - 400, 110)], soft, 44)
    rnd = c.rnd(3)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor('#c9a45c'))
    for _ in range(14):
        p.drawEllipse(QPointF(rnd.uniform(120, W - 120), rnd.uniform(H - 520, H - 240)), 6, 6)
    c.text(QRectF(110, 210, W - 220, H * 0.33), title, SERIF, 100, italic=True, color=ink, valign='middle', spacing=1.05)
    c.text(QRectF(110, H - 190, W - 220, 70), author, SERIF, 40, caps=True, letter=18, color=ink, valign='bottom')


def arch(c, title, author, pal, photo):
    bg = pal[0]
    p, H = c.p, c.H
    p.fillRect(QRectF(0, 0, W, H), QColor(CREAM))
    c.grain(9000, 12, 6)
    a = QRectF(150, 330, W - 300, H - 560)
    path = QPainterPath()
    path.moveTo(a.left(), a.bottom())
    path.lineTo(a.left(), a.top() + a.width() / 2)
    path.arcTo(QRectF(a.left(), a.top(), a.width(), a.width()), 180, -180)
    path.lineTo(a.right(), a.bottom())
    path.closeSubpath()
    g = QLinearGradient(0, a.top(), 0, a.bottom())
    g.setColorAt(0, QColor('#141833'))
    g.setColorAt(0.7, QColor(bg))
    g.setColorAt(1, QColor('#e0a868'))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(g))
    p.drawPath(path)
    p.save()
    p.setClipPath(path)
    rnd = c.rnd(13)
    for _ in range(40):
        c.star(rnd.uniform(a.left(), a.right()), rnd.uniform(a.top(), a.bottom() - 220), rnd.choice((2, 3, 4, 8)), '#ffffff')
    moon = QPainterPath()
    moon.addEllipse(QPointF(a.center().x() + 70, a.top() + 170), 62, 62)
    cut = QPainterPath()
    cut.addEllipse(QPointF(a.center().x() + 100, a.top() + 150), 58, 58)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor('#f6e7b8'))
    p.drawPath(moon.subtracted(cut))
    for i, (h, col) in enumerate(((150, QColor(bg).darker(140)), (95, QColor(bg).darker(200)))):
        hill = QPainterPath()
        hill.moveTo(a.left(), a.bottom())
        hill.lineTo(a.left(), a.bottom() - h)
        hill.cubicTo(a.left() + 160, a.bottom() - h - 90 + i * 70, a.right() - 200, a.bottom() - h + 70 - i * 90, a.right(), a.bottom() - h - 20)
        hill.lineTo(a.right(), a.bottom())
        p.setBrush(col)
        p.drawPath(hill)
    p.restore()
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(bg), 4))
    p.drawPath(path)
    c.text(QRectF(80, 70, W - 160, 230), title, DIDONE, 78, caps=True, letter=8, color=bg, valign='middle', spacing=1.15)
    c.text(QRectF(80, H - 180, W - 160, 80), author, GEOMETRIC, 34, caps=True, letter=22, color=bg, valign='middle')


# ------------------------------------------------------------ photo designs

def _cover_photo(c, photo, target, focus=0.5):
    '''Draws `photo` so that it fills `target`, cropping what overflows.'''
    if photo is None or photo.isNull():
        c.p.fillRect(target, QColor('#555555'))
        return
    r = target.width() / target.height()
    w = min(photo.width(), photo.height() * r)
    h = w / r
    c.p.drawImage(target, photo, QRectF((photo.width() - w) / 2, (photo.height() - h) * focus, w, h))


def photo_veil(c, title, author, pal, photo):
    p, H = c.p, c.H
    _cover_photo(c, photo, QRectF(0, 0, W, H))
    g = QLinearGradient(0, 0, 0, H)
    for stop, alpha in ((0, 190), (0.45, 60), (0.75, 40), (1, 200)):
        g.setColorAt(stop, QColor(0, 0, 0, alpha))
    p.fillRect(QRectF(0, 0, W, H), QBrush(g))
    h = c.text(QRectF(80, 110, W - 160, H * 0.36), title, SERIF, 100, caps=True, letter=6, color='#ffffff', spacing=1.15)
    c.ornament(W / 2, 110 + h + 50, 110, '#ffffff')
    c.text(QRectF(80, H - 180, W - 160, 80), author, SERIF, 48, italic=True, color='#ffffff', valign='bottom')


def photo_band(c, title, author, pal, photo):
    bg, gold = pal
    p, H = c.p, c.H
    p.fillRect(QRectF(0, 0, W, H), QColor(bg))
    _cover_photo(c, photo, QRectF(0, 0, W, H * 0.58))
    p.fillRect(QRectF(0, H * 0.58, W, 8), QColor(gold))
    c.text(QRectF(70, H * 0.58 + 50, W - 140, H * 0.25), title, DIDONE, 80, color=PAPER, valign='middle', spacing=1.1)
    c.text(QRectF(70, H - 130, W - 140, 70), author, GEOMETRIC, 32, caps=True, letter=20, color=gold, valign='middle')


# Backgrounds shipped with the plugin (backgrounds/<file>): public-domain works from the Open
# Access collection of The Metropolitan Museum of Art, released under CC0. (file, title, author)
MET = 'https://www.metmuseum.org/art/collection/search/'
BUNDLED = [
    ('met-823757.jpg', 'Papier marbré', 'anonyme, XIXe siècle'),
    ('met-823224.jpg', 'Papier à losanges', 'anonyme, XVIIIe–XIXe siècle'),
    ('met-824468.jpg', 'Papier fleuri', 'anonyme, XVIIIe siècle'),
    ('met-384022.jpg', 'Willow Bough', 'William Morris, 1887'),
    ('met-337071.jpg', 'Pink and Rose', 'William Morris, v. 1890'),
    ('met-375808.jpg', 'Wild Tulip', 'William Morris, 1884'),
    ('met-69935.jpg', 'Pochoir japonais (katagami)', 'anonyme, XIXe siècle'),
    ('met-441379.jpg', 'Le cap Nord au clair de lune', 'Peder Balke, 1848'),
    ('met-16577.jpg', "Scène d'hiver au clair de lune", 'Henry Farrer, 1869'),
    ('met-439343.jpg', 'Le port de Copenhague au clair de lune', 'Johan Christian Dahl, 1846'),
    ('met-391028.jpg', "Ruines d'un château", 'Karl Blechen, v. 1827'),
    ('met-265904.jpg', 'Forêt de Fontainebleau', 'Eugène Cuvelier, années 1860'),
    ('met-430831.jpg', 'Paysage au château fantastique', 'George Sand, 1865'),
    ('met-762055.jpg', 'Rose « Empress Josephine »', 'Pierre Joseph Redouté, 1817–1824'),
    ('met-437996.jpg', 'Roses et lys', 'Henri Fantin-Latour, 1888'),
    ('met-55433.jpg', 'Averse soudaine sur le pont Shin-Ōhashi', 'Utagawa Hiroshige, 1857'),
    ('met-36490.jpg', 'Vent du sud, ciel clair (Fuji rouge)', 'Katsushika Hokusai, v. 1830–1832'),
]

# key -> (name shown in the window, function, needs a photo); from the plainest to the most worked
STYLES = {
    'classic': ('Classique', classic, False),
    'paper': ('Papier', paper, False),
    'modern': ('Moderne', modern, False),
    'stripes': ('Rayures', stripes, False),
    'linen': ('Toile et étiquette', linen, False),
    'watercolour': ('Aquarelle', watercolour, False),
    'leather': ('Cuir doré', leather, False),
    'night': ('Nuit étoilée', night, False),
    'deco': ('Art déco', deco, False),
    'botanical': ('Botanique', botanical, False),
    'arch': ('Arche et lune', arch, False),
    'photo_veil': ('Photo voilée', photo_veil, True),
    'photo_band': ('Photo et bandeau', photo_band, True),
}


def list_photos(folder):
    '''The image files of a backgrounds folder, sorted by name.'''
    try:
        return sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(PHOTO_EXTENSIONS))
    except OSError:
        return []


def render(style, palette, title, author, width, height, photo=None):
    '''The cover as a QImage of width x height pixels. photo: a QImage, for the photo styles.'''
    img = QImage(width, height, QImage.Format.Format_RGB32)
    img.fill(QColor('#ffffff'))
    p = QPainter(img)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    scale = width / W
    p.scale(scale, scale)
    canvas = Canvas(p, height / scale, zlib.crc32(title.encode('utf-8')))
    STYLES[style][1](canvas, title, author, PALETTES[palette], photo)
    p.end()
    return img
