# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''lo que se ve con la sesión iniciada: menú, panel de la cuenta, búsqueda,
lista de contactos y selector de estado'''

import logging

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLineEdit, QComboBox

import e3
import gui
import extension

from . import utils

log = logging.getLogger('qt6ui.MainWindow')


class StatusCombo(QComboBox):
    '''desplegable de estados al pie de la ventana, como en Pidgin'''

    def __init__(self, session, parent=None):
        QComboBox.__init__(self, parent)
        self.session = session
        for stat in getattr(session, 'STATUSES', None) or e3.status.ORDERED:
            text = _('Invisible') if stat == e3.status.OFFLINE else \
                e3.status.STATUS[stat]
            self.addItem(utils.status_icon(stat), text, stat)
        self.setToolTip(_('Click here to change your status'))
        self._select(session.account.status)
        self.currentIndexChanged.connect(self._on_changed)
        session.signals.status_change_succeed.subscribe(
            self._on_status_changed)

    def remove_subscriptions(self):
        self.session.signals.status_change_succeed.unsubscribe(
            self._on_status_changed)

    def _select(self, stat):
        automatic = getattr(self.session, 'AUTO_AWAY_STATUSES', None) or ()
        regular = getattr(self.session, 'STATUSES', None) or \
            e3.status.ORDERED
        self.blockSignals(True)
        try:
            # el estado automático (Telegram: Inactivo) no se elige a mano:
            # se muestra mientras dura y luego se quita
            for row in reversed(range(self.count())):
                if self.itemData(row) not in regular and \
                        self.itemData(row) != stat:
                    self.removeItem(row)
            if self.findData(stat) < 0 and stat in automatic:
                self.addItem(utils.status_icon(stat),
                             e3.status.STATUS[stat], stat)
            index = self.findData(stat)
            if index >= 0:
                self.setCurrentIndex(index)
        finally:
            self.blockSignals(False)

    def _on_changed(self, index):
        stat = self.itemData(index)
        if stat is not None and stat != self.session.account.status:
            self.session.set_status(stat)

    def _on_status_changed(self, stat):
        self._select(stat)


class MainWindow(gui.MainWindowBase, QWidget):
    '''la ventana con la sesión iniciada'''
    NAME = 'Main Window'
    DESCRIPTION = 'The window used when an account is logged in'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, session, on_new_conversation):
        QWidget.__init__(self)
        gui.MainWindowBase.__init__(self, session, on_new_conversation)
        self.quit_cb = None

        UserPanel = extension.get_default('user panel')
        ContactList = extension.get_default('contact list')

        self.contact_list = ContactList(session)
        self.contact_menu = None
        self.group_menu = None
        self._build_menus()

        self.panel = UserPanel(session, self)
        self.panel.search.toggled.connect(self._on_search_toggled)
        self.panel.enabled = False

        self.entry = QLineEdit()
        self.entry.setPlaceholderText(_('Search (Ctrl+F)'))
        self.entry.setClearButtonEnabled(True)
        self.entry.textChanged.connect(self._on_entry_changed)
        self.entry.returnPressed.connect(self._on_entry_return)
        self.entry.installEventFilter(self)
        self.entry.hide()

        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(0, 0, 0, 0)
        self.layout_.setSpacing(2)
        self.layout_.setMenuBar(self.menu)
        for widget in (self.below_menu, self.panel, self.below_panel,
                       self.entry):
            self.layout_.addWidget(widget)
        self.layout_.addWidget(self.contact_list, 1)
        self.layout_.addWidget(self.below_userlist)

        self.status_combo = None
        if self.session.session_has_service(e3.Session.SERVICE_STATUS):
            self.status_combo = StatusCombo(session)
            self.layout_.addWidget(self.status_combo)

        self.contact_list.contact_selected.subscribe(
            self._on_contact_selected)
        self.contact_list.group_selected.subscribe(self._on_group_selected)
        self.contact_list.contact_menu_selected.subscribe(
            self._on_contact_menu_selected)
        if self.session.session_has_service(
                e3.Session.SERVICE_GROUP_MANAGING):
            self.contact_list.group_menu_selected.subscribe(
                self._on_group_menu_selected)

        self._on_show_userpanel_changed(self.session.config.b_show_userpanel)

    def _replace_widget(self, widget, new_extension, pos):
        index = self.layout_.indexOf(widget) if widget is not None else -1
        if widget is not None:
            self.layout_.removeWidget(widget)
            widget.setParent(None)
            widget = None
        if new_extension:
            widget = new_extension(self)
            if index < 0:
                index = min(pos, self.layout_.count())
            self.layout_.insertWidget(index, widget)
        return widget

    def _on_show_userpanel_changed(self, value):
        self.panel.setVisible(bool(value))

    def _build_menus(self):
        handler = gui.base.MenuHandler(self.session, self.contact_list)
        contact_handler = gui.base.ContactHandler(self.session,
                                                  self.contact_list)
        MainMenu = extension.get_default('main menu')
        ContactMenu = extension.get_default('menu contact')
        self.menu = MainMenu(handler, self.session)
        self.contact_menu = ContactMenu(contact_handler, self.session, self)
        if self.session.session_has_service(
                e3.Session.SERVICE_GROUP_MANAGING):
            group_handler = gui.base.GroupHandler(self.session,
                                                  self.contact_list)
            GroupMenu = extension.get_default('menu group')
            self.group_menu = GroupMenu(group_handler, self)

    def set_accels(self, parent, quit_cb):
        '''Ctrl+F busca, Esc limpia la búsqueda o cierra'''
        self.quit_cb = quit_cb
        search = QShortcut(QKeySequence('Ctrl+F'), self)
        search.activated.connect(self.on_key_search)
        escape = QShortcut(QKeySequence(Qt.Key_Escape), self)
        escape.activated.connect(self.on_key_hide)
        conversation = QShortcut(QKeySequence('Ctrl+T'), self)
        conversation.activated.connect(self.contact_list.open_conversation)

    def on_key_hide(self, *args):
        if self.panel.nick.has_focus() or self.panel.message.has_focus():
            self.contact_list.setFocus()
            return
        if self.panel.search.isChecked():
            if self.entry.text():
                self.entry.clear()
            else:
                self.panel.search.setChecked(False)
            return
        if self.quit_cb:
            self.quit_cb()

    def on_key_search(self, *args):
        self.panel.search.setChecked(not self.panel.search.isChecked())

    def keyPressEvent(self, event):
        '''escribir sobre la lista abre la búsqueda'''
        text = event.text()
        if text and text.isprintable() and not event.modifiers() & \
                (Qt.ControlModifier | Qt.AltModifier) and \
                not self.panel.search.isChecked():
            self.panel.search.setChecked(True)
            self.entry.setText(text)
            return
        QWidget.keyPressEvent(self, event)

    def eventFilter(self, obj, event):
        if obj is self.entry and event.type() == event.Type.KeyPress:
            if event.key() == Qt.Key_Escape:
                self.panel.search.setChecked(False)
                return True
            if event.key() == Qt.Key_Down:
                self.contact_list.setFocus()
                return True
        return QWidget.eventFilter(self, obj, event)

    def _on_entry_changed(self, text):
        self.contact_list.filter_text = text.lower()
        self.contact_list.expand_groups()

    def _on_entry_return(self):
        self.contact_list.select_top_contact()
        self.contact_list.open_conversation()
        self.panel.search.setChecked(False)

    def _on_search_toggled(self, active):
        if active:
            self.entry.show()
            self.entry.setFocus()
            self.contact_list.is_searching = True
        else:
            self.entry.clear()
            self.entry.hide()
            self.contact_list.is_searching = False
            self.contact_list.un_expand_groups()
            self.contact_list.setFocus()

    def _on_contact_selected(self, contact):
        # sala de la lista en la que no estamos: entrar
        if hasattr(self.session, 'is_muc_listed_room') and \
                self.session.is_muc_listed_room(contact.account) and \
                not self.session.is_muc_room_joined(contact.account):
            self.session.join_listed_room(contact.account)
            return
        self.on_new_conversation_requested(contact.account)

    def _on_group_selected(self, group):
        pass

    def _on_contact_menu_selected(self, contact):
        self.contact_menu.set_contact(contact)
        self.contact_menu.popup()

    def _on_group_menu_selected(self, group):
        self.group_menu.popup()

    def unsubscribe_signals(self, close=None):
        gui.MainWindowBase.unsubscribe_signals(self)
        self.menu.remove_subscriptions()
        self.contact_list.contact_selected.unsubscribe(
            self._on_contact_selected)
        self.contact_list.group_selected.unsubscribe(self._on_group_selected)
        self.contact_list.contact_menu_selected.unsubscribe(
            self._on_contact_menu_selected)
        if self.session.session_has_service(
                e3.Session.SERVICE_GROUP_MANAGING):
            self.contact_list.group_menu_selected.unsubscribe(
                self._on_group_menu_selected)
        self.contact_list.remove_subscriptions()
        if self.panel is not None:
            self.panel.remove_subscriptions()
        if self.status_combo is not None:
            self.status_combo.remove_subscriptions()
        self.panel = None
