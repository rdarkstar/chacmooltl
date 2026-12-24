#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# setuptools: en Debian/Ubuntu, paquete python3-setuptools
from setuptools import setup, find_packages

import os
import sys

import chacmooltl.Info

setup_info = dict(
    name = "chacmooltl",
    version = chacmooltl.Info.EMESENE_VERSION,
    description = "Instant Messaging Client",
    author = chacmooltl.Info.EMESENE_AUTHORS,
    keywords = "messenger im telegram",
    long_description = """Chac Mool TL is a Telegram client in the style of the
    classic messengers, based on Chac Mool Messenger and emesene.""",
    url = chacmooltl.Info.EMESENE_WEBSITE,
    license = "GNU GPL 3",
    classifiers = [
        "Development Status :: 3 - Alpha",
        "License :: OSI Approved :: GNU General Public License (GPL)",
        "Operating System :: OS Independent",
        "Programming Language :: Python",
        "Topic :: Communications :: Chat",
    ],
    ext_package = "chacmooltl",
    include_package_data = True,
    package_data = {
        "chacmooltl": [
            "themes/conversations/*/*/*/*/*",
            "themes/emotes/*/*",
            "themes/images/*/*/*",
            "themes/sounds/*/*"
        ]
    }
)

# Archivos que se instalan en el sistema (Linux). El empaquetado viejo de
# Windows con py2exe (Python 2) se quitó; la versión portable nueva se
# arma aparte.
_data_files = [
    ("share/icons/hicolor/scalable/apps", ["chacmooltl/data/icons/hicolor/scalable/apps/chacmooltl.svg"]),
    ("share/icons/hicolor/16x16/apps", ["chacmooltl/data/icons/hicolor/16x16/apps/chacmooltl.png"]),
    ("share/icons/hicolor/22x22/apps", ["chacmooltl/data/icons/hicolor/22x22/apps/chacmooltl.png"]),
    ("share/icons/hicolor/24x24/apps", ["chacmooltl/data/icons/hicolor/24x24/apps/chacmooltl.png"]),
    ("share/icons/hicolor/32x32/apps", ["chacmooltl/data/icons/hicolor/32x32/apps/chacmooltl.png"]),
    ("share/icons/hicolor/36x36/apps", ["chacmooltl/data/icons/hicolor/36x36/apps/chacmooltl.png"]),
    ("share/icons/hicolor/48x48/apps", ["chacmooltl/data/icons/hicolor/48x48/apps/chacmooltl.png"]),
    ("share/icons/hicolor/64x64/apps", ["chacmooltl/data/icons/hicolor/64x64/apps/chacmooltl.png"]),
    ("share/icons/hicolor/72x72/apps", ["chacmooltl/data/icons/hicolor/72x72/apps/chacmooltl.png"]),
    ("share/icons/hicolor/96x96/apps", ["chacmooltl/data/icons/hicolor/96x96/apps/chacmooltl.png"]),
    ("share/icons/hicolor/128x128/apps", ["chacmooltl/data/icons/hicolor/128x128/apps/chacmooltl.png"]),
    ("share/icons/hicolor/192x192/apps", ["chacmooltl/data/icons/hicolor/192x192/apps/chacmooltl.png"]),
    ("share/icons/hicolor/256x256/apps", ["chacmooltl/data/icons/hicolor/256x256/apps/chacmooltl.png"]),
    ("share/applications", ["chacmooltl/data/share/applications/chacmooltl.desktop"]),
    ("share/pixmaps", ["chacmooltl/data/pixmaps/chacmooltl.png", "chacmooltl/data/pixmaps/chacmooltl.xpm"]),
    ("share/man/man1", ["docs/man/chacmooltl.1"])
]

setup(data_files = _data_files,
    packages = find_packages(), **setup_info)
