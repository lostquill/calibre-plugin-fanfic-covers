#!/usr/bin/env python
# Draws images/icon.png: a white book cover with a picture frame and a heart, on a teal
# background (Fanfic Tagger's icon is plum; visible on dark and light themes alike).
#   "C:\Program Files\Calibre2\calibre-debug.exe" -e tools\make_icon.py
import os

from qt.core import QBrush, QColor, QImage, QPainter, QPainterPath, QPen, QPointF, QRectF, Qt

S = 256
TEAL = QColor('#1b7f86')  # teal: Fanfic Tagger's icon is plum, the two must not be confused
WHITE = QColor('#ffffff')
img = QImage(S, S, QImage.Format.Format_ARGB32)
img.fill(Qt.GlobalColor.transparent)
p = QPainter(img)
p.setRenderHint(QPainter.RenderHint.Antialiasing)

# background: rounded square, thin white edge so it stands out on any background
p.setPen(QPen(WHITE, 8))
p.setBrush(QBrush(TEAL))
p.drawRoundedRect(QRectF(10, 10, S - 20, S - 20), 46, 46)

# the book cover, 2:3
p.setPen(Qt.PenStyle.NoPen)
p.setBrush(QBrush(WHITE))
p.drawRoundedRect(QRectF(72, 44, 112, 168), 8, 8)

# the artwork on it: a plum picture with a white heart
p.setBrush(QBrush(TEAL))
p.drawRect(QRectF(86, 58, 84, 96))
p.setBrush(QBrush(WHITE))
heart = QPainterPath()
cx, cy = 128.0, 106.0
heart.moveTo(QPointF(cx, cy + 28))
heart.cubicTo(QPointF(cx - 44, cy + 2), QPointF(cx - 25, cy - 35), QPointF(cx, cy - 13))
heart.cubicTo(QPointF(cx + 25, cy - 35), QPointF(cx + 44, cy + 2), QPointF(cx, cy + 28))
p.drawPath(heart)

# title and author lines
p.setBrush(QBrush(TEAL))
p.drawRoundedRect(QRectF(92, 168, 72, 10), 4, 4)
p.drawRoundedRect(QRectF(106, 186, 44, 8), 4, 4)
p.end()

here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.makedirs(os.path.join(here, 'images'), exist_ok=True)
dest = os.path.join(here, 'images', 'icon.png')
img.scaled(128, 128, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation).save(dest)
print('icon written:', dest)
