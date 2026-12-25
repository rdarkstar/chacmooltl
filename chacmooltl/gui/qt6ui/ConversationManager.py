# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''las pestañas de la ventana de conversaciones'''

import logging

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut, QPalette
from PySide6.QtWidgets import QTabWidget

import e3
import gui
import extension

from . import utils

log = logging.getLogger('qt6ui.ConversationManager')


class TabLabel(object):
    '''la pestaña de una conversación (ícono y texto)'''

    def __init__(self, manager, conversation):
        self.manager = manager
        self.conversation = conversation

    def _index(self):
        return self.manager.indexOf(self.conversation)

    def set_image(self, path):
        index = self._index()
        if index >= 0:
            self.manager.setTabIcon(index, utils.icon(path))

    def set_text(self, text):
        index = self._index()
        if index >= 0:
            self.manager.setTabText(index, text.replace('&', '&&'))
            self.manager.setTabToolTip(index, text)

    def set_waiting(self, waiting):
        index = self._index()
        if index >= 0:
            bar = self.manager.tabBar()
            if waiting:
                bar.setTabTextColor(
                    index, self.manager.palette().color(QPalette.Highlight))
            else:
                bar.setTabTextColor(
                    index, self.manager.palette().color(QPalette.WindowText))

    def remove_subscriptions(self):
        pass


class ConversationManager(gui.ConversationManager, QTabWidget):
    '''contiene las conversaciones, una por pestaña'''
    NAME = 'Conversation Manager'
    DESCRIPTION = 'The widget that contains a group of conversations'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, session, on_last_close):
        QTabWidget.__init__(self)
        # la pestaña activa lleva una línea del color de resaltado
        self.setTabBar(utils.accent_tab_bar())
        gui.ConversationManager.__init__(self, session, on_last_close)
        self.setMovable(True)
        self.setDocumentMode(True)
        self.setUsesScrollButtons(True)
        self.tabBar().setExpanding(False)
        self.tabBar().setElideMode(Qt.ElideRight)
        self.setTabPosition(self._tab_position())
        self.currentChanged.connect(self._on_switch_page)
        self.tabCloseRequested.connect(self._on_tab_close_requested)
        self.tabBar().tabMoved.connect(lambda *a: self.update_tab_indices())
        self.session.config.subscribe(self._on_tab_position_changed,
                                      'i_tab_position')
        self._shortcuts()

    # --- atajos ---

    def _shortcuts(self):
        def add(keys, callback):
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(callback)

        add('Ctrl+Tab', lambda: self.cycle_tabs())
        add('Ctrl+Shift+Tab', lambda: self.cycle_tabs(True))
        add('Ctrl+PgDown', lambda: self.cycle_tabs())
        add('Ctrl+PgUp', lambda: self.cycle_tabs(True))
        add('Ctrl+W', self.close_current)
        add(QKeySequence(Qt.Key_Escape), self._on_escape)
        for number in range(1, 10):
            add('Alt+%d' % number,
                lambda number=number: self._go_to(number - 1))

    def _on_escape(self):
        if self.session.config.get_or_set('b_escape_hotkey', True):
            self.close_current()

    def close_current(self):
        conversation = self.currentWidget()
        if conversation is not None:
            self.close(conversation)

    def _go_to(self, index):
        if index < self.count():
            self.setCurrentIndex(index)

    def cycle_tabs(self, reverse=False):
        if self.count():
            step = -1 if reverse else 1
            self.setCurrentIndex((self.currentIndex() + step) % self.count())

    def set_accels(self):
        pass

    # --- posición de las pestañas ---

    def _tab_position(self):
        positions = [QTabWidget.North, QTabWidget.South, QTabWidget.West,
                     QTabWidget.East]
        index = self.session.config.get_or_set('i_tab_position', 0)
        try:
            return positions[int(index)]
        except (ValueError, IndexError):
            return QTabWidget.North

    def _on_tab_position_changed(self, value):
        self.setTabPosition(self._tab_position())

    # --- métodos de gui.ConversationManager ---

    def add_new_conversation(self, session, cid, members):
        Conversation = extension.get_default('conversation')
        conversation = Conversation(self.session, cid, self.update_window,
                                    None, members)
        label = TabLabel(self, conversation)
        conversation.tab_label = label
        index = self.addTab(conversation, utils.icon(
            gui.theme.image_theme.connect), _('Connecting'))
        conversation.tab_index = index
        self.update_close_buttons()
        return conversation

    def remove_conversation(self, conversation):
        index = self.indexOf(conversation)
        if index >= 0:
            self.removeTab(index)
        self.update_tab_indices()
        self.update_close_buttons()
        self.session.add_event(e3.Event.EVENT_MESSAGE_READ, conversation)

    def update_tab_indices(self):
        for conversation in self.conversations.values():
            conversation.tab_index = self.indexOf(conversation)

    def update_close_buttons(self):
        config = self.session.config
        show = config.get_or_set('b_close_button_on_tabs', True) and \
            (config.get_or_set('b_single_window', False) or self.count() > 1)
        self.setTabsClosable(bool(show))
        # con una sola conversación no hace falta la fila de pestañas
        self.tabBar().setVisible(self.count() > 1 or
                                 config.get_or_set('b_single_window', False))

    def set_message_waiting(self, conversation, is_waiting):
        '''marca la pestaña (y la ventana) si hay mensajes sin leer'''
        if conversation not in list(self.conversations.values()):
            return
        window = self.window()
        active = window is not None and window.isActiveWindow() and \
            window.isVisible() and not window.isMinimized()
        if is_waiting:
            if active and self.currentWidget() is conversation:
                # llegó a la conversación que se está viendo: ya está leído
                self.session.add_event(e3.Event.EVENT_MESSAGE_READ,
                                       conversation)
                return
            conversation.message_waiting = True
            if window is not None and not active and \
                    hasattr(window, 'set_urgency_hint'):
                window.set_urgency_hint(True)
        else:
            conversation.message_waiting = False
        conversation.tab_label.set_waiting(conversation.message_waiting)

    def _on_switch_page(self, index):
        conversation = self.widget(index)
        if conversation is None:
            return
        self.session.add_event(e3.Event.EVENT_MESSAGE_READ, conversation)
        self.set_message_waiting(conversation, False)
        conversation.update_tab()
        QTimer.singleShot(0, conversation.input_grab_focus)

    def _on_focus(self, *args):
        '''la ventana recibió el foco: lo de la pestaña actual queda leído'''
        conversation = self.currentWidget()
        if conversation is not None:
            self.session.add_event(e3.Event.EVENT_MESSAGE_READ, conversation)
            self.set_message_waiting(conversation, False)

    def _on_tab_close_requested(self, index):
        conversation = self.widget(index)
        if conversation is not None:
            self.close(conversation)

    def update_window(self, text, icon, index):
        '''título e ícono de la ventana según la pestaña actual'''
        if index != self.currentIndex():
            return
        window = self.window()
        if window is None or window is self or \
                self.session.config.get_or_set('b_single_window', False):
            return
        if hasattr(window, 'set_title'):
            window.set_title(text)
            window.set_icon(icon)

    def present(self, conversation, b_single_window=False):
        index = self.indexOf(conversation)
        if index >= 0:
            self.setCurrentIndex(index)
        window = self.window()
        if window is not None and hasattr(window, 'present'):
            window.present(b_single_window)
        QTimer.singleShot(0, conversation.input_grab_focus)

    def get_dimensions(self):
        window = self.window()
        if hasattr(window, 'get_dimensions'):
            return window.get_dimensions(True)
        return (self.width(), self.height(), self.x(), self.y())

    def is_active(self):
        window = self.window()
        return bool(window and window.isActiveWindow())

    def is_maximized(self):
        window = self.window()
        return bool(window and window.isMaximized())

    def close_all(self):
        gui.ConversationManager.close_all(self)

    def close(self, conversation=None):
        if conversation is None:
            return QTabWidget.close(self)
        gui.ConversationManager.close(self, conversation)
