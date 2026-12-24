# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Partes de la interfaz que todavía no están hechas en Qt.

Cumplen con lo que el resto del programa espera de ellas (los mismos
métodos) y avisan que esa parte llega en una fase siguiente, en lugar de
hacer que el programa falle.
'''

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QPushButton

import extension
import Info

log = logging.getLogger('qt6ui.Placeholders')


def _not_yet(what):
    extension.get_default('dialog').information(
        _('%(what)s is not available yet in the Qt version of %(name)s.') %
        {'what': what, 'name': Info.EMESENE_NAME})


class EmptyWidget(QWidget):
    '''espacio vacío (para los complementos que agregan cosas a la
    ventana principal)'''

    def __init__(self, main_window=None):
        QWidget.__init__(self)
        self.setFixedHeight(0)
        self.hide()


class _Conversation(object):
    '''lo mínimo de una conversación'''

    def __init__(self, cid, members):
        self.cid = cid
        self.members = list(members)


class ConversationManager(QWidget):
    '''en lugar de las conversaciones (fase 2): avisa y muestra con quién'''
    NAME = 'Conversation Manager (pendiente)'
    DESCRIPTION = 'Placeholder until conversations are ported to Qt'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, session, on_last_close):
        QWidget.__init__(self)
        self.session = session
        self.on_last_close = on_last_close
        self.conversations = {}
        layout = QVBoxLayout(self)
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.label, 1)
        button = QPushButton(_('Close'))
        button.clicked.connect(self.close_all)
        layout.addWidget(button, 0, Qt.AlignRight)
        self._refresh()

    def _refresh(self):
        names = []
        for conversation in self.conversations.values():
            for account in conversation.members:
                contact = self.session.contacts.safe_get(account) \
                    if self.session else None
                names.append(contact.display_name if contact else account)
        text = _('Conversations are not available yet in the Qt version of '
                 '%s.') % Info.EMESENE_NAME
        if names:
            text += '\n\n' + ', '.join(names)
        self.label.setText(text)

    def new_conversation(self, cid, members):
        conversation = self.has_similar_conversation(cid, members)
        if conversation is None:
            conversation = _Conversation(cid, members)
            self.conversations[cid] = conversation
        self._refresh()
        return conversation

    def has_similar_conversation(self, cid, members):
        if cid in self.conversations:
            return self.conversations[cid]
        for conversation in self.conversations.values():
            if set(conversation.members) == set(members):
                return conversation
        return None

    def present(self, conversation=None, single_window=False):
        window = self.window()
        if window is not None:
            window.show()
            window.raise_()
            window.activateWindow()

    def close_all(self):
        self.conversations = {}
        if self.on_last_close is not None:
            self.on_last_close()

    def close_session(self):
        pass

    def renew_session(self, session):
        self.session = session

    def get_dimensions(self):
        window = self.window()
        return window.get_dimensions(True) if hasattr(
            window, 'get_dimensions') else (600, 400, 100, 100)

    def is_maximized(self):
        window = self.window()
        return bool(window and window.isMaximized())

    def set_accels(self):
        pass


class Preferences(object):
    '''en lugar de Preferencias (fase 3)'''
    NAME = 'Preferences (pendiente)'
    DESCRIPTION = 'Placeholder until preferences are ported to Qt'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, session=None):
        self.session = session

    def show(self):
        _not_yet(_('Preferences'))

    def present(self):
        pass

    def hide(self):
        pass


class AvatarChooser(object):
    '''en lugar del selector de foto (fase 3)'''
    NAME = 'Avatar chooser (pendiente)'
    DESCRIPTION = 'Placeholder until the avatar chooser is ported to Qt'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, session=None, *args):
        self.session = session

    def set_modal(self, value):
        pass

    def show(self):
        _not_yet(_('Choosing your picture'))


class DebugWindow(object):
    '''en lugar de la ventana de depuración'''
    NAME = 'Debug window (pendiente)'
    DESCRIPTION = 'Placeholder until the debug window is ported to Qt'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, on_close=None):
        self.on_close = on_close

    def show(self):
        _not_yet(_('The debug window'))
        if self.on_close is not None:
            self.on_close()
