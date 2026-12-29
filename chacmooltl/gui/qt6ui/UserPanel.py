# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''panel de arriba de la lista: foto, apodo, mensaje personal y estado'''

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QLabel,
                               QLineEdit, QStackedWidget, QToolButton,
                               QStyle, QSizePolicy)

import e3
import extension

from . import utils
from .StatusButton import StatusButton


class TextField(QStackedWidget):
    '''un texto que al hacer clic se vuelve un campo editable; Enter guarda
    y Esc cancela. Emite text_changed(viejo, nuevo)'''

    text_changed = Signal(str, str)

    def __init__(self, text, empty_text, allow_empty, parent=None):
        QStackedWidget.__init__(self, parent)
        self.empty_text = empty_text
        self.allow_empty = allow_empty
        self._text = text or ''
        self._enabled = True
        self._small = False

        self.label = QLabel()
        self.label.setTextFormat(Qt.RichText)
        self.label.setCursor(Qt.IBeamCursor)
        self.label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.label.mousePressEvent = self._on_label_clicked
        self.entry = QLineEdit()
        self.entry.returnPressed.connect(self._commit)
        self.entry.editingFinished.connect(self._commit)
        self.entry.installEventFilter(self)
        self.addWidget(self.label)
        self.addWidget(self.entry)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(self.entry.sizeHint().height())
        self._refresh()

    def set_small(self, small):
        self._small = small
        self._refresh()

    def _refresh(self):
        if self._text:
            html = utils.markup_to_html(utils.escape(self._text))
            if not self._small:
                html = '<b>%s</b>' % html
        else:
            html = '<i>%s</i>' % utils.escape(self.empty_text)
        if self._small:
            html = '<small>%s</small>' % html
        self.label.setText(html)
        self.label.setToolTip(self._text or self.empty_text)

    def _get_text(self):
        return self._text

    def _set_text(self, value):
        self._text = value or ''
        self._refresh()

    text = property(_get_text, _set_text)

    def _get_enabled(self):
        return self._enabled

    def _set_enabled(self, value):
        self._enabled = bool(value)
        if not value:
            self.setCurrentWidget(self.label)

    enabled = property(_get_enabled, _set_enabled)

    def _on_label_clicked(self, event):
        if not self._enabled:
            return
        self.entry.setText(self._text)
        self.setCurrentWidget(self.entry)
        self.entry.setFocus()
        self.entry.selectAll()

    def _commit(self):
        if self.currentWidget() is not self.entry:
            return
        new = self.entry.text().strip()
        self.setCurrentWidget(self.label)
        if (new or self.allow_empty) and new != self._text:
            old = self._text
            self.text = new
            self.text_changed.emit(old, new)

    def eventFilter(self, obj, event):
        if obj is self.entry and event.type() == event.Type.KeyPress and \
                event.key() == Qt.Key_Escape:
            self.setCurrentWidget(self.label)
            return True
        return QStackedWidget.eventFilter(self, obj, event)

    def has_focus(self):
        return self.entry.hasFocus()


class UserPanel(QWidget):
    '''muestra y deja cambiar los datos de la cuenta'''
    NAME = 'User Panel'
    DESCRIPTION = 'A widget to display/modify the account information on ' \
                  'the main window'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, session, main_window):
        QWidget.__init__(self)
        # su fondo lo puede poner la apariencia (Luna M)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.session = session
        self.main_window = main_window
        self._enabled = True

        Avatar = extension.get_default('avatar')
        self.avatar = Avatar(cell_dimension=48)
        self.avatar.set_from_file(session.config_dir.get_path('last_avatar'))
        if session.session_has_service(e3.Session.SERVICE_PROFILE_PICTURE):
            self.avatar.setToolTip(_('Click here to set your avatar'))
            self.avatar.setCursor(Qt.PointingHandCursor)
            self.avatar.mousePressEvent = self.on_avatar_click

        me = session.contacts.me
        self.nick = TextField(me.display_name, me.account, False)
        self.nick.setToolTip(_('Click here to set your nick name'))
        self.nick.text_changed.connect(self._on_nick_changed)

        empty_message = _('Click here to set your message')
        self.message = TextField(me.message, empty_message, True)
        self.message.set_small(True)
        self.message.text_changed.connect(self._on_message_changed)

        self.status = StatusButton(session)
        self.status.set_status(session.account.status)
        self.status.setToolTip(_('Click here to change your status'))
        self.status.setVisible(
            session.session_has_service(e3.Session.SERVICE_STATUS))

        self.search = QToolButton()
        self.search.setCheckable(True)
        self.search.setAutoRaise(True)
        self.search.setToolTip(_('Search (Ctrl+F)'))
        self.search.setIcon(self.style().standardIcon(
            QStyle.SP_FileDialogContentsView))

        top = QHBoxLayout()
        top.setSpacing(2)
        top.addWidget(self.nick, 1)
        top.addWidget(self.search)
        bottom = QHBoxLayout()
        bottom.setSpacing(2)
        bottom.addWidget(self.message, 1)
        bottom.addWidget(self.status)
        texts = QVBoxLayout()
        texts.setSpacing(0)
        texts.addLayout(top)
        texts.addLayout(bottom)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.avatar)
        layout.addLayout(texts, 1)

        self._add_subscriptions()

    def _set_enabled(self, value):
        self.nick.enabled = value
        self.message.enabled = value
        self.status.setEnabled(bool(value))
        self.search.setEnabled(bool(value))
        self._enabled = value

    def _get_enabled(self):
        return self._enabled

    enabled = property(_get_enabled, _set_enabled)

    # --- avisos de la sesión ---

    def on_status_change_succeed(self, stat):
        self.status.set_status(stat)

    def on_message_change_succeed(self, message):
        media = self.session.contacts.me.media
        self.message.text = ('♫ ' + media) if media else message

    def on_nick_change_succeed(self, nick, *args):
        self.nick.text = self.session.contacts.me.display_name

    def on_media_change_succeed(self, message):
        if message:
            self.message.text = '♫ ' + message
        else:
            self.message.text = self.session.contacts.me.message or ''

    def on_contact_list_ready(self):
        self.enabled = True

    def on_picture_change_succeed(self, account, path):
        if account == self.session.account.account:
            self.avatar.set_from_file(path)

    def on_profile_update_succeed(self, nick, message):
        self.nick.text = nick
        if message != '':
            self.message.text = message

    def on_avatar_click(self, event):
        chooser = extension.get_and_instantiate('avatar chooser',
                                                self.session)
        if chooser is not None:
            chooser.show()

    def _on_nick_changed(self, old, new):
        self.session.set_nick(new)

    def _on_message_changed(self, old, new):
        self.session.set_message(new)

    def _add_subscriptions(self):
        signals = self.session.signals
        signals.message_change_succeed.subscribe(
            self.on_message_change_succeed)
        signals.nick_change_succeed.subscribe(self.on_nick_change_succeed)
        signals.media_change_succeed.subscribe(self.on_media_change_succeed)
        if self.session.session_has_service(e3.Session.SERVICE_STATUS):
            signals.status_change_succeed.subscribe(
                self.on_status_change_succeed)
        signals.contact_list_ready.subscribe(self.on_contact_list_ready)
        signals.picture_change_succeed.subscribe(
            self.on_picture_change_succeed)
        signals.profile_get_succeed.subscribe(self.on_profile_update_succeed)
        signals.profile_set_succeed.subscribe(self.on_profile_update_succeed)

    def remove_subscriptions(self):
        signals = self.session.signals
        signals.message_change_succeed.unsubscribe(
            self.on_message_change_succeed)
        signals.nick_change_succeed.unsubscribe(self.on_nick_change_succeed)
        signals.media_change_succeed.unsubscribe(
            self.on_media_change_succeed)
        if self.session.session_has_service(e3.Session.SERVICE_STATUS):
            signals.status_change_succeed.unsubscribe(
                self.on_status_change_succeed)
        signals.contact_list_ready.unsubscribe(self.on_contact_list_ready)
        signals.picture_change_succeed.unsubscribe(
            self.on_picture_change_succeed)
        signals.profile_get_succeed.unsubscribe(
            self.on_profile_update_succeed)
        signals.profile_set_succeed.unsubscribe(
            self.on_profile_update_succeed)
