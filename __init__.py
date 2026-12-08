#!/usr/bin/env python
# Calibre plugin "Fanfic Covers"
# Gives fanfiction a book cover: reuses the artwork found in the work, cropped to book format.

from calibre.customize import InterfaceActionBase


class FanficCoversPlugin(InterfaceActionBase):
    name = 'Fanfic Covers'
    description = ('Donne une couverture aux fanfictions : reprend une image trouvée dans la fic, recadrée '
                   'au format livre, ou en dessine une à partir du titre et de l\'auteur.')
    supported_platforms = ['windows', 'osx', 'linux']
    author = 'lostquill (with Claude)'
    version = (0, 2, 0)
    # Developed and tested with Calibre 9.19.0.
    minimum_calibre_version = (6, 0, 0)

    actual_plugin = 'calibre_plugins.fanfic_covers.ui:FanficCoversAction'

    def is_customizable(self):
        return True

    def config_widget(self):
        from calibre_plugins.fanfic_covers.config import ConfigWidget
        return ConfigWidget()

    def save_settings(self, config_widget):
        config_widget.save_settings()
