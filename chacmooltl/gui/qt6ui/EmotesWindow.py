# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''cuadro para elegir un emoticono'''

import os

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (QFrame, QGridLayout, QToolButton,
                               QVBoxLayout, QScrollArea, QWidget,
                               QApplication)

import gui

from . import utils


class EmotesWindow(QFrame):
    '''se cierra al elegir un emoticono o al hacer clic afuera'''

    def __init__(self, session, emote_selected, max_width=12):
        QFrame.__init__(self, None, Qt.Popup)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setFrameShape(QFrame.StyledPanel)
        self.emote_selected = emote_selected
        self._answered = False
        self.session = session
        emcache = session.caches.get_emoticon_cache(session.account.account)

        grid_widget = QWidget()
        grid = QGridLayout(grid_widget)
        grid.setSpacing(0)
        grid.setContentsMargins(2, 2, 2, 2)

        emote_theme = gui.theme.emote_theme
        seen = []
        items = []
        for shortcut, name in emote_theme.emotes.items():
            path = emote_theme.emote_to_path(shortcut, True)
            if path is None or name in seen:
                continue
            seen.append(name)
            items.append((shortcut, path))
        for shortcut, hash_ in emcache.list():
            items.append((shortcut, os.path.join(emcache.path, hash_)))

        for count, (shortcut, path) in enumerate(items):
            button = QToolButton()
            button.setAutoRaise(True)
            button.setIcon(utils.icon(path))
            button.setIconSize(QSize(22, 22))
            button.setToolTip(shortcut)
            button.clicked.connect(
                lambda checked=False, shortcut=shortcut:
                self._on_selected(shortcut))
            grid.addWidget(button, count // max_width, count % max_width)

        scroll = QScrollArea()
        scroll.setWidget(grid_widget)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(scroll)
        hint = grid_widget.sizeHint()
        self.resize(hint.width() + 20, min(hint.height() + 4, 320))

    def _on_selected(self, shortcut):
        self._answered = True
        self.close()
        self.emote_selected(shortcut)

    def popup_at_cursor(self):
        '''lo muestra arriba del cursor, dentro de la pantalla'''
        pos = QCursor.pos()
        screen = QApplication.screenAt(pos) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        x = min(max(pos.x() - self.width() // 2, area.left()),
                area.right() - self.width())
        y = pos.y() - self.height() - 8
        if y < area.top():
            y = pos.y() + 16
        self.move(x, y)
        self.show()

    def closeEvent(self, event):
        from . import Dialog
        if self in Dialog.dialogs:
            Dialog.dialogs.remove(self)
        QFrame.closeEvent(self, event)
