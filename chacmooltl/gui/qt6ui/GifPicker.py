# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''buscador de GIF (KLIPY, GIPHY...)'''

import logging
import threading

from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLineEdit,
                               QListWidget, QListWidgetItem, QLabel,
                               QPushButton, QListView)

import mainloop
from . import media

log = logging.getLogger('qt6ui.GifPicker')

SEARCH_DELAY = 450       # ms sin escribir antes de buscar
THUMB = QSize(150, 110)  # tamaño máximo de las miniaturas


class GifPicker(QDialog):
    '''busca GIF; al elegir uno se llama on_selected(item)'''

    def __init__(self, provider, on_selected, parent=None):
        QDialog.__init__(self, parent)
        self.setWindowTitle(_('Send a GIF'))
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.resize(500, 520)
        self.provider = provider
        self.on_selected = on_selected
        self._generation = 0
        self._query = ''
        self._page = 1
        self._closed = False

        self.entry = QLineEdit()
        self.entry.setPlaceholderText(provider.SEARCH_PLACEHOLDER)
        self.entry.setClearButtonEnabled(True)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(SEARCH_DELAY)
        self._timer.timeout.connect(self._search_now)
        self.entry.textChanged.connect(lambda *a: self._timer.start())
        self.entry.returnPressed.connect(self._search_now)

        self.view = QListWidget()
        self.view.setViewMode(QListView.IconMode)
        self.view.setIconSize(THUMB)
        self.view.setGridSize(QSize(THUMB.width() + 8, THUMB.height() + 8))
        self.view.setResizeMode(QListView.Adjust)
        self.view.setMovement(QListView.Static)
        self.view.setUniformItemSizes(True)
        self.view.itemActivated.connect(self._choose)
        self.view.itemClicked.connect(self._choose)

        self.status = QLabel('')
        self.more = QPushButton(_('Load more'))
        self.more.clicked.connect(lambda: self._load(self._page + 1))
        self.more.hide()
        attribution = QLabel('<small><b>%s</b></small>' %
                             provider.ATTRIBUTION)

        bottom = QHBoxLayout()
        bottom.addWidget(self.status, 1)
        bottom.addWidget(self.more)
        bottom.addWidget(attribution)
        layout = QVBoxLayout(self)
        layout.addWidget(self.entry)
        layout.addWidget(self.view, 1)
        layout.addLayout(bottom)

        self.entry.setFocus()
        self._load(1)

    def _search_now(self):
        self._timer.stop()
        query = self.entry.text().strip()
        if query != self._query:
            self._query = query
            self._load(1)

    def _load(self, page):
        if page == 1:
            self._generation += 1
            self.view.clear()
        generation = self._generation
        query = self._query
        self._page = page
        self.more.hide()
        self.status.setText(_('Loading...'))

        # el hilo no debe sostener la ventana (ver mainloop.hold)
        provider = self.provider
        done = mainloop.hold(lambda result, error:
                             self._show_results(generation, result, error))

        def work():
            try:
                if query:
                    result = provider.search(query, page)
                else:
                    result = provider.trending(page)
                done(result, None)
            except Exception as ex:
                log.info('GIF search failed: %s', ex)
                done(None, str(ex))

        threading.Thread(target=work, daemon=True).start()

    def _show_results(self, generation, result, error):
        if self._closed or generation != self._generation:
            return
        if error is not None:
            self.status.setText(_('Could not load GIFs: %s') % error)
            return
        items, has_more = result
        if not items and self._page == 1:
            self.status.setText(_('No GIFs found'))
            return
        self.status.setText('')
        for item in items:
            self._add_item(generation, item)
        self.more.setVisible(bool(has_more))

    def _add_item(self, generation, gif):
        item = QListWidgetItem()
        item.setData(Qt.UserRole, gif)
        item.setToolTip(gif.title or '')
        item.setSizeHint(QSize(THUMB.width() + 8, THUMB.height() + 8))
        self.view.addItem(item)

        def loaded(data):
            if self._closed or generation != self._generation:
                return
            image = media.image_from_bytes(data)
            if image is None:
                return
            pixmap = QPixmap.fromImage(image.scaled(
                THUMB, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            try:
                item.setIcon(QIcon(pixmap))
            except RuntimeError:
                pass  # la lista ya se vació

        media.load_async(gif.thumb_url, loaded)

    def _choose(self, item):
        gif = item.data(Qt.UserRole)
        callback = self.on_selected
        self.close()
        if callback is not None and gif is not None:
            callback(gif)

    def closeEvent(self, event):
        self._closed = True
        self.on_selected = None
        QDialog.closeEvent(self, event)
