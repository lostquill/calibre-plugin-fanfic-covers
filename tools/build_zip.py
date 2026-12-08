#!/usr/bin/env python
# Builds FanficCovers.zip (the file to load into Calibre) from the source folder.
#   "C:\Program Files\Calibre2\calibre-debug.exe" -e tools\build_zip.py
import os
import zipfile

here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ['__init__.py', 'ui.py', 'config.py', 'core.py', 'designs.py', 'plugin-import-name-fanfic_covers.txt', 'images/icon.png']
dest = os.path.join(here, 'FanficCovers.zip')
FILES += sorted('backgrounds/' + f for f in os.listdir(os.path.join(here, 'backgrounds')) if f.endswith('.jpg'))
with zipfile.ZipFile(dest, 'w', zipfile.ZIP_DEFLATED) as z:
    for f in FILES:
        z.write(os.path.join(here, f), f)
print('zip written:', dest)
