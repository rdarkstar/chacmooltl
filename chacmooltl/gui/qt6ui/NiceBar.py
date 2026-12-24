# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''barra para mostrar avisos sin ventanas emergentes (p. ej., un error al
iniciar sesión)'''

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton,
                               QStyle)

ERROR = 'error'
WARNING = 'warning'
INFO = 'info'

_COLORS = {
    ERROR: ('#f8d7da', '#721c24'),
    WARNING: ('#fff3cd', '#856404'),
    INFO: ('#d1ecf1', '#0c5460'),
}


class NiceBar(QFrame):
    '''muestra un mensaje a la vez; los demás esperan en una cola'''

    def __init__(self, parent=None):
        QFrame.__init__(self, parent)
        self.setFrameShape(QFrame.StyledPanel)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        self.icon = QLabel()
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        button = QPushButton(_('Close'))
        button.clicked.connect(self.remove_message)
        layout.addWidget(self.icon)
        layout.addWidget(self.label, 1)
        layout.addWidget(button)
        self.empty_queue()

    def new_message(self, message, kind=ERROR):
        '''agrega el mensaje a la cola y lo muestra'''
        if self.actual_message:
            self.messages_queue.append((self.actual_message, self.actual_kind))
        self.display_message(message, kind)

    def remove_message(self, *args):
        '''quita el mensaje actual y muestra el siguiente, si hay'''
        if self.messages_queue:
            message, kind = self.messages_queue.pop()
            self.display_message(message, kind)
        else:
            self.actual_message = ''
            self.hide()

    def display_message(self, message, kind=ERROR):
        if kind not in _COLORS:
            kind = ERROR
        self.actual_message = message
        self.actual_kind = kind
        background, foreground = _COLORS[kind]
        self.setStyleSheet('NiceBar { background: %s; border-radius: 4px; }'
                           ' QLabel { color: %s; }' % (background, foreground))
        standard = {ERROR: QStyle.SP_MessageBoxCritical,
                    WARNING: QStyle.SP_MessageBoxWarning,
                    INFO: QStyle.SP_MessageBoxInformation}[kind]
        self.icon.setPixmap(self.style().standardIcon(standard).pixmap(22, 22))
        self.label.setText(message)
        self.show()

    def empty_queue(self):
        '''borra todos los mensajes y esconde la barra'''
        self.messages_queue = []
        self.actual_message = ''
        self.actual_kind = ERROR
        self.hide()
