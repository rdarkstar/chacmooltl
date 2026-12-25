# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''ventana con los mensajes del registro (para ver qué está pasando)'''

import logging
import time
import weakref

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor, QFont
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLineEdit,
                               QComboBox, QPushButton, QPlainTextEdit)

import debugger

from . import utils
from .media import in_main_thread

MAX_LINES = 5000


def _add_record(window_ref, record):
    window = window_ref()
    if window is not None:
        window.add_record(record)


class _Handler(logging.Handler):
    '''recibe los mensajes (de cualquier hilo) y los pasa a la ventana;
    guarda solo una referencia débil, para que otro hilo nunca sostenga
    la ventana'''

    def __init__(self, window):
        logging.Handler.__init__(self)
        self.window_ref = weakref.ref(window)

    def emit(self, record):
        in_main_thread(_add_record, self.window_ref, record)


class DebugWindow(QWidget):
    NAME = 'Debug window'
    DESCRIPTION = 'Shows the messages of the program log'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    LEVELS = ((logging.DEBUG, 'Debug'), (logging.INFO, 'Info'),
              (logging.WARNING, 'Warning'), (logging.ERROR, 'Error'),
              (logging.CRITICAL, 'Critical'))

    def __init__(self, on_close_cb):
        QWidget.__init__(self, None, Qt.Window)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle(_('Debug'))
        self.setWindowIcon(utils.app_icon())
        self.resize(800, 600)
        self.on_close_cb = on_close_cb
        self.records = []
        self._closed = False

        self.filter_entry = QLineEdit()
        self.filter_entry.setPlaceholderText(_('Filter'))
        self.filter_entry.textChanged.connect(self.refilter)
        self.level = QComboBox()
        for levelno, name in self.LEVELS:
            self.level.addItem(_(name), levelno)
        self.level.currentIndexChanged.connect(self.refilter)
        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        self.view.setMaximumBlockCount(MAX_LINES)
        font = QFont('monospace')
        font.setStyleHint(QFont.Monospace)
        self.view.setFont(font)
        copy = QPushButton(_('Copy'))
        copy.clicked.connect(lambda: utils.set_clipboard(
            self.view.toPlainText()))
        close = QPushButton(_('Close'))
        close.clicked.connect(self.close)

        top = QHBoxLayout()
        top.addWidget(self.filter_entry, 1)
        top.addWidget(self.level)
        bottom = QHBoxLayout()
        bottom.addWidget(copy)
        bottom.addStretch(1)
        bottom.addWidget(close)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.view, 1)
        layout.addLayout(bottom)

        for record in debugger.QueueHandler.get().get_all():
            self.records.append(record)
        self.refilter()
        self.handler = _Handler(self)
        logging.getLogger().addHandler(self.handler)

    def _format(self, record):
        try:
            text = record.getMessage()
        except Exception:
            text = str(record.msg)
        stamp = time.strftime('%H:%M:%S', time.localtime(record.created))
        return '(%s) %s %s: %s' % (stamp, record.levelname, record.name,
                                   text.strip())

    def _visible(self, record):
        if record.levelno < (self.level.currentData() or 0):
            return False
        pattern = self.filter_entry.text().lower()
        return not pattern or pattern in record.name.lower() or \
            pattern in self._format(record).lower()

    def refilter(self, *args):
        lines = [self._format(record) for record in self.records
                 if self._visible(record)]
        self.view.setPlainText('\n'.join(lines[-MAX_LINES:]))
        self.view.moveCursor(QTextCursor.End)

    def add_record(self, record):
        if self._closed:
            return
        self.records.append(record)
        if len(self.records) > MAX_LINES:
            del self.records[:len(self.records) - MAX_LINES]
        if self._visible(record):
            bar = self.view.verticalScrollBar()
            at_end = bar.value() >= bar.maximum() - 4
            self.view.appendPlainText(self._format(record))
            if at_end:
                bar.setValue(bar.maximum())

    def show(self):
        QWidget.show(self)
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        self._closed = True
        logging.getLogger().removeHandler(self.handler)
        if self.on_close_cb is not None:
            self.on_close_cb()
        QWidget.closeEvent(self, event)
