# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''la ventana que contiene el inicio de sesión, la lista de contactos y,
en modo de una sola ventana, las conversaciones'''

import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QWidget, QSplitter, QVBoxLayout, QApplication

import extension
import Info

from . import utils


class Window(QWidget):
    '''ventana principal del programa (también la de cada conversación)'''
    NAME = 'Window'
    DESCRIPTION = 'The window used to contain all the content of the program'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, cb_on_close, height=410, width=250, posx=100,
                 posy=100):
        QWidget.__init__(self)
        self.setWindowTitle(Info.EMESENE_NAME)
        self.setWindowIcon(utils.app_icon())

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.box = QSplitter(Qt.Horizontal)
        self.box.setChildrenCollapsible(False)
        layout.addWidget(self.box)

        self._content_main = None
        self._content_conv = None

        self._width = width
        self._height = height
        self._posx = posx
        self._posy = posy

        self.cb_on_close = cb_on_close
        self.cb_on_close_conv = cb_on_close
        self.cb_on_quit = cb_on_close

    # --- contenido ---

    def _get_content_main(self):
        return self._content_main

    def _set_content_main(self, content_main):
        if self._content_main is not None:
            old = self._content_main
            old.hide()
            old.setParent(None)
            old.deleteLater()
        self._content_main = content_main
        if content_main is not None:
            self.box.insertWidget(0, content_main)

    content_main = property(_get_content_main, _set_content_main)

    def _get_content_conv(self):
        return self._content_conv

    def _set_content_conv(self, content_conv):
        if self._content_conv is not None:
            self._content_conv.hide()
            self._content_conv.setParent(None)
        self._content_conv = content_conv
        if content_conv is not None:
            self.box.addWidget(content_conv)

    content_conv = property(_get_content_conv, _set_content_conv)

    def _request_close(self, *args):
        '''lo mismo que cerrar con la X (Ctrl+Q, Esc)'''
        self.close()
        return True

    # --- estados ---

    def go_login(self, callback, on_preferences_changed,
                 config=None, config_dir=None, config_path=None,
                 proxy=None, use_http=None, use_ipv6=None, session_id=None,
                 cancel_clicked=False, no_autologin=False):
        '''muestra el inicio de sesión'''
        LoginWindow = extension.get_default('login window')
        self.content_main = LoginWindow(callback, on_preferences_changed,
            config, config_dir, config_path, proxy, use_http, use_ipv6,
            session_id, cancel_clicked, no_autologin)
        self.content_main.show()
        self.content_main.set_accels(self, self._request_close)
        self.content_main.cmb_account.setFocus()
        self.content_main.check_autologin()

    def go_connect(self, callback, avatar_path, config):
        '''muestra la pantalla de "conectando..."'''
        ConnectingWindow = extension.get_default('connecting window')
        self.content_main = ConnectingWindow(callback, avatar_path, config)
        self.content_main.show()

    def go_main(self, session, on_new_conversation, quit_on_close=False):
        '''muestra la lista de contactos'''
        MainWindow = extension.get_default('main window')
        self.content_main = MainWindow(session, on_new_conversation)
        self.content_main.show()
        self.content_main.set_accels(self, self._request_close)

        # con ícono en la bandeja, cerrar la ventana solo la esconde
        if quit_on_close:
            self.cb_on_close = self.cb_on_quit
        else:
            self.cb_on_close = self._hide_on_close

    def _hide_on_close(self, *args):
        self.hide()
        return True

    def on_disconnect(self, cb_on_close):
        '''se cerró la sesión'''
        if self.content_main is not None and \
                hasattr(self.content_main, 'unsubscribe_signals'):
            self.content_main.unsubscribe_signals()
        self.cb_on_close = cb_on_close

    def go_conversation(self, session, on_close_cb):
        '''muestra las conversaciones'''
        ConversationManager = extension.get_default('conversation window')
        self.content_conv = ConversationManager(session,
                                                self._on_last_tab_close)
        self.content_conv.show()
        self.cb_on_close_conv = on_close_cb

    def _on_last_tab_close(self):
        self.cb_on_close_conv(self.content_conv)
        self.content_conv = None
        if self.content_main is None:
            self.hide()

    # --- posición y tamaño ---

    def set_location(self, width=0, height=0, posx=None, posy=None,
                     single_window=False):
        '''pone la ventana en esa posición y con ese tamaño'''
        if single_window:
            current = self.width()
            self.resize(self.set_or_get_width(width + current),
                        self.set_or_get_height(height))
            QTimer.singleShot(0, lambda: self.box.setSizes(
                [current, max(width, 1)]))
            return

        width = self.set_or_get_width(width)
        height = self.set_or_get_height(height)
        self.resize(width, height)

        # si quedaría fuera de la pantalla, centrarla
        screen = self.screen() or QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            if posx is not None and posx > area.right():
                posx = area.left() + (area.width() - width) // 2
            if posy is not None and posy > area.bottom():
                posy = area.top() + (area.height() - height) // 2
        self.move(self.set_or_get_posx(posx), self.set_or_get_posy(posy))

    def set_or_get_height(self, height=0):
        self._height = height if height and height > 0 else self._height
        return self._height

    def set_or_get_width(self, width=0):
        self._width = width if width and width > 0 else self._width
        return self._width

    def set_or_get_posx(self, posx=None):
        if posx is not None and posx > -self._width:
            self._posx = posx
        return self._posx

    def set_or_get_posy(self, posy=None):
        if posy is not None and posy > -self._height:
            self._posy = posy
        return self._posy

    def get_dimensions(self, conversation=False):
        '''(ancho, alto, x, y) de la ventana'''
        geometry = self.geometry()
        posx, posy = self.x(), self.y()
        width, height = geometry.width(), geometry.height()
        sizes = self.box.sizes()
        if len(sizes) == 2 and self.content_main is not None and \
                self.content_conv is not None:
            width = sizes[1] if conversation else sizes[0]
        if os.name == 'nt':
            if posx < -width:
                posx = 0
            if posy < -height:
                posy = 0
        return width, height, posx, posy

    def save_dimensions(self):
        width, height, posx, posy = self.get_dimensions()
        self.set_or_get_width(width)
        self.set_or_get_height(height)
        self.set_or_get_posx(posx)
        self.set_or_get_posy(posy)

    def is_maximized(self):
        return self.isMaximized()

    def maximize(self):
        self.showMaximized()

    def iconify(self):
        self.showMinimized()

    # --- nombres que usa el resto del programa (como en GTK) ---

    def set_title(self, title):
        self.setWindowTitle(title)

    def set_icon(self, icon):
        if utils.file_readable(icon):
            self.setWindowIcon(utils.icon(icon))

    def set_urgency_hint(self, urgent):
        if urgent:
            QApplication.alert(self)

    def is_active(self):
        return self.isActiveWindow()

    def get_visible(self):
        return self.isVisible()

    def present(self, b_single_window=False):
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    def hide(self):
        self.save_dimensions()
        QWidget.hide(self)

    def changeEvent(self, event):
        '''al recibir el foco, lo de la conversación actual queda leído'''
        QWidget.changeEvent(self, event)
        if event.type() == event.Type.ActivationChange and \
                self.isActiveWindow() and self.content_conv is not None and \
                hasattr(self.content_conv, '_on_focus'):
            self.content_conv._on_focus()

    # --- cerrar ---

    def closeEvent(self, event):
        '''cerrar con la X: si cb_on_close devuelve True la ventana sigue
        (solo se escondió)'''
        self.save_dimensions()
        if self.content_conv is not None and self.content_main is None:
            self.content_conv.close_all()
            event.accept()
            return
        if self.cb_on_close():
            event.ignore()
        else:
            event.accept()
