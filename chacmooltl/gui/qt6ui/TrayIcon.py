# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''ícono junto al reloj (bandeja del sistema) y notificaciones de
escritorio'''

import logging

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QSystemTrayIcon, QMenu

import e3
import gui
import Info

from . import utils

log = logging.getLogger('qt6ui.TrayIcon')

# el ícono en uso (las notificaciones salen de él)
_current = None


class TrayIcon(gui.BaseTray, QSystemTrayIcon):
    '''el ícono muestra el estado; un clic muestra u oculta la ventana'''
    NAME = 'Tray Icon'
    DESCRIPTION = _('Shows an icon next to the clock')
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, handler, main_window=None):
        global _current
        QSystemTrayIcon.__init__(self)
        gui.BaseTray.__init__(self, handler)
        self.main_window = main_window
        self.available = QSystemTrayIcon.isSystemTrayAvailable()
        # sin bandeja, cerrar la ventana tiene que cerrar el programa
        self.quit_on_close = not self.available
        self.menu = QMenu()
        self.setContextMenu(self.menu)
        self.activated.connect(self._on_activated)
        self.messageClicked.connect(self._on_message_clicked)
        self._message_callback = None
        self.setIcon(utils.app_icon())
        self.setToolTip(Info.EMESENE_NAME)
        self.set_login()
        if self.available:
            self.show()
        _current = self

    def _build_menu(self, logged_in):
        self.menu.clear()
        toggle = QAction(_('Show/Hide'), self.menu)
        toggle.triggered.connect(self._toggle_window)
        self.menu.addAction(toggle)
        if logged_in and self.handler.session is not None and \
                self.handler.session.session_has_service(
                    e3.Session.SERVICE_STATUS):
            from .Menus import StatusMenu
            status = StatusMenu(self.handler.on_status_selected, self.menu,
                                getattr(self.handler.session, 'STATUSES',
                                        None))
            status.setTitle(_('Status'))
            self.menu.addMenu(status)
        if logged_in:
            disconnect = QAction(_('Disconnect'), self.menu)
            disconnect.triggered.connect(self.handler.on_disconnect_selected)
            self.menu.addAction(disconnect)
            preferences = QAction(_('Preferences'), self.menu)
            preferences.triggered.connect(
                self.handler.on_preferences_selected)
            self.menu.addAction(preferences)
        self.menu.addSeparator()
        quit_action = QAction(_('Quit'), self.menu)
        quit_action.triggered.connect(self.handler.on_quit_selected)
        self.menu.addAction(quit_action)

    def set_login(self):
        self.setIcon(utils.app_icon())
        self.setToolTip(Info.EMESENE_NAME)
        self._build_menu(False)

    def set_main(self, session):
        gui.BaseTray.set_main(self, session)
        self._build_menu(True)
        self._on_status_change_succeed(session.account.status)

    def _on_status_change_succeed(self, stat, *args):
        if stat not in e3.status.STATUS:
            return
        self.setIcon(utils.status_icon(stat))
        self.setToolTip('%s - %s' % (Info.EMESENE_NAME,
                                     e3.status.STATUS[stat]))

    def _on_conv_message(self, cid, account, msgobj, cedict=None):
        window = self.main_window
        if window is not None and not window.isActiveWindow():
            self.setIcon(utils.icon(gui.theme.image_theme.new_message))

    def _on_message_read(self, conv):
        if self.handler.session is not None:
            self._on_status_change_succeed(
                self.handler.session.account.status)

    def _toggle_window(self):
        window = self.main_window
        if window is None:
            return
        if window.isVisible() and not window.isMinimized():
            window.hide()
        else:
            window.present()

    def _on_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._toggle_window()

    def show_message(self, title, text, picture=None, callback=None):
        self._message_callback = callback
        icon = utils.icon(picture) if picture else utils.app_icon()
        self.showMessage(title, text, icon, 6000)

    def _on_message_clicked(self):
        callback, self._message_callback = self._message_callback, None
        if callback is not None:
            callback()

    def hide(self):
        QSystemTrayIcon.hide(self)

    def unsubscribe(self):
        self.disconnect_signals()


def notify(title, text, picture_path=None, const=None, callback=None,
           tooltip=None):
    '''notificación de escritorio (globo del ícono de la bandeja)'''
    import re
    text = re.sub('<[^>]+>', '', text or '')
    if _current is not None and _current.available and _current.isVisible():
        _current.show_message(title or '', text,
                              utils.strip_file_uri(picture_path), callback)
    else:
        log.info('notification (no tray icon): %s: %s', title, text)

notify.NAME = 'Qt notification'
notify.DESCRIPTION = _('Shows notifications as messages of the icon next to '
                       'the clock')
notify.AUTHOR = 'Chac Mool TL'
notify.WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'
