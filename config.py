#!/usr/bin/env python
# "Fanfic Covers" plugin: settings (Preferences > Plugins > Fanfic Covers > Customize).

from calibre.gui2 import choose_dir
from calibre.utils.config import JSONConfig
from qt.core import (
    QByteArray, QFormLayout, QHBoxLayout, QIcon, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPixmap, QPushButton,
    QSize, QSpinBox, Qt, QWidget,
)

from calibre_plugins.fanfic_covers import core, designs

prefs = JSONConfig('plugins/fanfic_covers')
prefs.defaults['backgrounds_folder'] = ''  # the user's own images, offered as photo backgrounds
prefs.defaults['hidden_backgrounds'] = []  # file names of the shipped backgrounds the user does not want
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

        self.backgrounds = QLineEdit(prefs['backgrounds_folder'], self)
        self.backgrounds.setPlaceholderText('aucun')
        self.backgrounds.setMinimumWidth(340)
        self.backgrounds.setToolTip('Les images de ce dossier sont proposées comme fonds des couvertures dessinées à fond photo.')
        b = QPushButton('Parcourir…', self)
        b.clicked.connect(self.browse)
        h = QHBoxLayout()
        h.addWidget(self.backgrounds)
        h.addWidget(b)
        f.addRow('Dossier de fonds photo :', h)

        f.addRow(QLabel('Fonds fournis avec le plugin (œuvres du domaine public, The Metropolitan Museum of Art). '
                        'Décochez ceux que vous ne voulez pas voir proposés :', self))
        self.shipped = QListWidget(self)
        self.shipped.setIconSize(QSize(40, 60))
        self.shipped.setMinimumHeight(260)
        hidden = set(prefs['hidden_backgrounds'])
        for name, title, author in designs.BUNDLED:
            item = QListWidgetItem(f'{title} — {author}')
            item.setData(Qt.ItemDataRole.UserRole, name)
            item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            item.setCheckState(Qt.CheckState.Unchecked if name in hidden else Qt.CheckState.Checked)
            pm = QPixmap()
            pm.loadFromData(QByteArray(get_resources('backgrounds/' + name) or b''))  # noqa: F821 (provided by Calibre)
            if not pm.isNull():
                item.setIcon(QIcon(pm.scaled(40, 60, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                             Qt.TransformationMode.SmoothTransformation).copy(0, 0, 40, 60)))
            self.shipped.addItem(item)
        f.addRow(self.shipped)
        buttons = QHBoxLayout()
        for text, state in (('Tout cocher', Qt.CheckState.Checked), ('Tout décocher', Qt.CheckState.Unchecked)):
            b = QPushButton(text, self)
            b.clicked.connect(lambda _=False, state=state: [self.shipped.item(i).setCheckState(state) for i in range(self.shipped.count())])
            buttons.addWidget(b)
        buttons.addStretch(1)
        f.addRow(buttons)

    def browse(self):
        d = choose_dir(self, 'fanfic-covers-backgrounds-folder', 'Dossier des images de fond')
        if d:
            self.backgrounds.setText(d)

    def spin(self, low, high, suffix, value):
        s = QSpinBox(self)
        s.setRange(low, high)
        s.setSuffix(suffix)
        s.setValue(value)
        return s

    def save_settings(self):
        for key in core.DEFAULT_PREFS:
            prefs[key] = getattr(self, key).value()
        prefs['backgrounds_folder'] = self.backgrounds.text().strip()
        prefs['hidden_backgrounds'] = [self.shipped.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.shipped.count())
                                       if self.shipped.item(i).checkState() != Qt.CheckState.Checked]
