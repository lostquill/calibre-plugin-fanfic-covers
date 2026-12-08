#!/usr/bin/env python
# "Fanfic Covers" plugin: settings (Preferences > Plugins > Fanfic Covers > Customize).

from calibre.utils.config import JSONConfig
from qt.core import QFormLayout, QHBoxLayout, QLabel, QSpinBox, QWidget

from calibre_plugins.fanfic_covers import core

prefs = JSONConfig('plugins/fanfic_covers')
for key, value in core.DEFAULT_PREFS.items():
    prefs.defaults[key] = value


def core_prefs():
    return {key: prefs[key] for key in core.DEFAULT_PREFS}


class ConfigWidget(QWidget):

    def __init__(self):
        QWidget.__init__(self)
        f = QFormLayout(self)

        self.cover_width = self.spin(200, 6000, ' px', prefs['cover_width'])
        self.cover_height = self.spin(300, 9000, ' px', prefs['cover_height'])
        h = QHBoxLayout()
        h.addWidget(self.cover_width)
        h.addWidget(QLabel('×', self))
        h.addWidget(self.cover_height)
        h.addStretch(1)
        f.addRow('Format des couvertures (largeur × hauteur) :', h)
        note = QLabel('Toutes les couvertures prennent ces proportions. Une image plus petite n\'est jamais agrandie.', self)
        note.setWordWrap(True)
        f.addRow('', note)

        self.max_kb = self.spin(0, 20000, ' Ko', prefs['max_kb'])
        self.max_kb.setSpecialValueText('aucune limite')
        self.max_kb.setSingleStep(50)
        f.addRow('Poids maximal d\'une couverture :', self.max_kb)

        self.min_side = self.spin(50, 2000, ' px', prefs['min_side'])
        self.min_side.setToolTip('Les images dont un côté est plus petit ne sont pas proposées (séparateurs, icônes, émojis).')
        f.addRow('Ignorer les images de moins de :', self.min_side)

        self.crop_min_keep = self.spin(1, 100, ' %', prefs['crop_min_keep'])
        self.crop_min_keep.setToolTip('En dessous, l\'image est proposée entière sur un fond flou plutôt que recadrée.')
        f.addRow('Recadrer si l\'on garde au moins :', self.crop_min_keep)

    def spin(self, low, high, suffix, value):
        s = QSpinBox(self)
        s.setRange(low, high)
        s.setSuffix(suffix)
        s.setValue(value)
        return s

    def save_settings(self):
        for key in core.DEFAULT_PREFS:
            prefs[key] = getattr(self, key).value()
