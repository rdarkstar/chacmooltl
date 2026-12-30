# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''ventana con la información de un contacto y sus historiales'''

import datetime
import logging
import os
import time

from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (QWidget, QTabWidget, QVBoxLayout, QHBoxLayout,
                               QFormLayout, QLabel, QTreeWidget,
                               QTreeWidgetItem, QMenu, QLineEdit, QSpinBox,
                               QPushButton, QDateEdit, QFileDialog)

import e3
import gui
import extension
from gui.base import ConversationStatus

from . import utils
import mainloop

log = logging.getLogger('qt6ui.ContactInformation')

# ventanas abiertas (referencia fuerte)
_open = set()


class InformationWidget(QWidget):
    '''foto, nombre, dirección, estado, mensaje y si está bloqueado'''

    def __init__(self, session, account):
        QWidget.__init__(self)
        self.contact = session.contacts.get(account)
        Avatar = extension.get_default('avatar')
        self.image = Avatar(cell_dimension=96)
        form = QFormLayout()
        self.nick = QLabel()
        self.mail = QLabel()
        self.status = QLabel()
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.blocked = QLabel()
        for label in (self.nick, self.mail, self.message):
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.session = session
        self.account = account
        self.form = form
        self.details = None
        form.addRow(_('Nick'), self.nick)
        if callable(getattr(session, 'contact_details', None)):
            # Telegram: usuario, teléfono y última vez en vez de la
            # dirección (su número de usuario no le dice nada a nadie)
            self.details = {}
            self.details_at = 1
        else:
            form.addRow(_('E-Mail'), self.mail)
        form.addRow(_('Status'), self.status)
        form.addRow(_('Message'), self.message)
        form.addRow(_('Blocked'), self.blocked)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.addWidget(self.image, 0, Qt.AlignTop)
        layout.addLayout(form, 1)
        self.update_information()

    def update_information(self):
        contact = self.contact
        if not contact:
            return
        if contact.display_name == contact.nick:
            nick = contact.display_name
        else:
            nick = '%s (%s)' % (contact.nick, contact.display_name)
        self.nick.setText(utils.markup_to_html(utils.escape(nick)))
        self.mail.setText(utils.escape(contact.account))
        self.status.setText('%s %s' % (
            utils.emote_img(gui.theme.image_theme.status_icons[
                contact.status], 16),
            utils.escape(e3.status.STATUS.get(contact.status, ''))))
        self.message.setText(utils.markup_to_html(
            utils.escape(contact.message)))
        self.image.set_from_file(contact.picture, contact.blocked)
        self.blocked.setText(_('Yes') if contact.blocked else _('No'))
        if self.details is not None:
            self._update_details()

    def _update_details(self):
        rows = self.session.contact_details(self.account) or []
        for index, (label, value) in enumerate(rows):
            field = self.details.get(label)
            if field is None:
                field = QLabel()
                field.setTextInteractionFlags(Qt.TextSelectableByMouse)
                self.form.insertRow(self.details_at + len(self.details),
                                    label, field)
                self.details[label] = field
            field.setText(utils.escape(value))

    def on_contact_changed(self, account, *args):
        if account == self.account:
            self.update_information()


class ListWidget(QTreeWidget):
    '''historial con estado, fecha y texto'''

    def __init__(self):
        QTreeWidget.__init__(self)
        self.setHeaderHidden(True)
        self.setRootIsDecorated(False)
        self.setColumnCount(2)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_menu)

    def add(self, stat, timestamp, text):
        item = QTreeWidgetItem([time.strftime('%c', time.localtime(
            timestamp)), text])
        item.setIcon(0, utils.status_icon(stat))
        self.addTopLevelItem(item)
        self.resizeColumnToContents(0)

    def _on_menu(self, pos):
        item = self.itemAt(pos)
        if item is None:
            return
        menu = QMenu(self)
        menu.addAction(_('Copy contact information')).triggered.connect(
            lambda: utils.set_clipboard(item.text(1)))
        menu.exec(self.viewport().mapToGlobal(pos))


class ChatWidget(QWidget):
    '''conversaciones guardadas entre dos fechas, con búsqueda'''

    def __init__(self, session, account):
        QWidget.__init__(self)
        self.session = session
        self.account = account
        self.contact = session.contacts.get(account)
        self.conv_status = ConversationStatus.ConversationStatus(
            session.config)
        self.search_mode = False

        NiceBar = extension.get_default('nice bar')
        self.nicebar = NiceBar()
        OutputText = extension.get_default('conversation output')
        self.text = OutputText(session.config, None)
        self.text.anchorClicked.disconnect()
        self.text.anchorClicked.connect(self._on_link)

        self.from_date = QDateEdit(QDate.currentDate().addDays(-30))
        self.to_date = QDateEdit(QDate.currentDate())
        for edit in (self.from_date, self.to_date):
            edit.setCalendarPopup(True)
        self.search_entry = QLineEdit()
        self.search_entry.setPlaceholderText(_('Search:'))
        self.search_entry.returnPressed.connect(
            lambda: self._search_history(self.search_entry.text()))
        self.max_lines = QSpinBox()
        self.max_lines.setRange(100, 10000)
        self.max_lines.setSingleStep(10)
        self.max_lines.setValue(1000)

        top = QHBoxLayout()
        top.addWidget(QLabel(_('Chats from')))
        top.addWidget(self.from_date)
        top.addWidget(QLabel(_('Chats to')))
        top.addWidget(self.to_date)
        top.addStretch(1)
        top.addWidget(QLabel(_('Max lines:')))
        top.addWidget(self.max_lines)
        search_row = QHBoxLayout()
        search_row.addWidget(self.search_entry, 1)
        search = QPushButton(_('Search'))
        search.clicked.connect(
            lambda: self._search_history(self.search_entry.text()))
        search_row.addWidget(search)
        refresh = QPushButton(_('Refresh'))
        refresh.clicked.connect(self.refresh_history)
        save = QPushButton(_('Save'))
        save.clicked.connect(self._on_save_clicked)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(refresh)
        buttons.addWidget(save)

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addLayout(search_row)
        layout.addWidget(self.nicebar)
        layout.addWidget(self.text, 1)
        layout.addLayout(buttons)
        self.refresh_history()

    def _timestamp(self, edit, plus_day=False):
        date = edit.date().toPython()
        if plus_day:
            date = date + datetime.timedelta(1)
        return time.mktime(date.timetuple())

    def _prepare_history(self):
        self.nicebar.empty_queue()
        self.text.clear()

    def request_information(self, text):
        contact = self.session.contacts.me
        message = e3.Message(e3.Message.TYPE_MESSAGE, text, None, None)
        msg = gui.Message.from_information(contact, message)
        self.text.information(msg)
        self.conv_status.post_process_message(msg)
        self.conv_status.update_status()

    def refresh_history(self):
        self._prepare_history()
        self.request_information(
            _('Loading chat history. Hang tight for a moment...'))
        self.request_chats_between(self.max_lines.value(),
                                   self._on_chats_ready)

    def request_chats_between(self, limit, callback):
        '''callback corre en el hilo de la interfaz'''
        callback = mainloop.hold(callback)
        self.session.logger.get_chats_between(
            self.account, self.session.account.account,
            self._timestamp(self.from_date),
            self._timestamp(self.to_date, True), limit, callback)

    def _search_history(self, keywords):
        self._prepare_history()
        self.search_mode = True
        self.session.logger.get_chats_by_keyword(
            self.account, self.session.account.account,
            self._timestamp(self.from_date),
            self._timestamp(self.to_date, True), keywords,
            self.max_lines.value(), mainloop.hold(self._on_chats_ready))

    def _on_link(self, url):
        link = url.toString()
        if link.startswith('search://'):
            day = datetime.date.fromtimestamp(float(link[9:]))
            self.from_date.setDate(QDate(day.year, day.month, day.day))
            self.to_date.setDate(QDate(day.year, day.month, day.day))
            self.refresh_history()
        else:
            import gui.base.Desktop
            gui.base.Desktop.open(link)

    def _on_chats_ready(self, results):
        self._prepare_history()
        account_colors = {}
        default_color = e3.Style().color.to_hex()
        colors = ['#0000FF', '#00FFFF', '#FF0000', '#FF00FF', default_color]
        if not results:
            self.search_mode = False
            self.request_information(_('No chat history found'))
            return
        self.conv_status.clear()
        for stat, timestamp, msg_text, nick, account in results:
            is_me = self.session.contacts.me.account == account
            contact = self.session.contacts.me if is_me else \
                self.session.contacts.get(account)
            if contact is None:
                contact = e3.Contact(account, nick=nick)
            if self.search_mode:
                msg_text = msg_text + ' search://%s' % timestamp
            message = e3.Message(
                e3.Message.TYPE_OLDMSG, msg_text, account,
                timestamp=datetime.datetime.utcfromtimestamp(timestamp))
            if is_me:
                msg = self.conv_status.pre_process_message(
                    contact, message, False, None, None, message.timestamp,
                    message.type, None)
                self.text.send_message(msg)
            else:
                if account not in account_colors:
                    account_colors[account] = colors.pop() if colors else \
                        default_color
                message.style = e3.Style(color=e3.Color.from_hex(
                    account_colors[account]))
                msg = self.conv_status.pre_process_message(
                    contact, message, True, None, None, message.timestamp,
                    message.type, message.style)
                self.text.receive_message(msg)
            self.conv_status.post_process_message(msg)
            self.conv_status.update_status()
        if len(results) >= self.max_lines.value():
            self.nicebar.new_message(_('Too many messages to display'),
                                     'warning')
        self.search_mode = False

    def _on_save_clicked(self):
        labels = {'ExporterTxt': _('Text'), 'ExporterHtml': _('Web page'),
                  'ExporterCsv': _('Spreadsheet (CSV)'),
                  'ExporterJSON': 'JSON', 'ExporterXml': 'XML'}
        order = ['ExporterTxt', 'ExporterHtml', 'ExporterCsv',
                 'ExporterJSON', 'ExporterXml']
        exporters = list((extension.get_extensions('history exporter')
                          or {}).values())
        exporters.sort(key=lambda ext: order.index(ext.__name__)
                       if ext.__name__ in order else len(order))
        filters = []
        for exporter in exporters:
            ext = getattr(exporter, 'EXTENSION', 'txt')
            filters.append('%s (*.%s)' % (labels.get(
                exporter.__name__, getattr(exporter, 'NAME',
                                           exporter.__name__)), ext))
        base = os.path.join(os.path.expanduser('~'), '%s-%s.%s' % (
            _('history'), self.account.split('@')[0],
            getattr(exporters[0], 'EXTENSION', 'txt')))
        path, chosen = QFileDialog.getSaveFileName(
            self, _('Save conversation history'), base, ';;'.join(filters))
        if not path:
            return
        exporter = exporters[filters.index(chosen)] if chosen in filters \
            else exporters[0]
        ext = '.' + getattr(exporter, 'EXTENSION', 'txt')
        if not path.lower().endswith(ext):
            path += ext

        def ready(results):
            if not results:
                return
            with open(path, 'w', encoding='utf-8', newline='') as handle:
                exporter.export(results, handle)

        self.request_chats_between(self.max_lines.value(), ready)


class ContactInformation(gui.base.ContactInformation, QWidget):
    '''ventana con pestañas: información e historiales'''

    def __init__(self, session, account):
        QWidget.__init__(self, None, Qt.Window)
        gui.base.ContactInformation.__init__(self, session, account)
        self.setAttribute(Qt.WA_DeleteOnClose)
        shown = account
        if callable(getattr(session, 'display_account', None)):
            contact = session.contacts.get(account)
            shown = session.display_account(account) or \
                (contact.display_name if contact else account)
        self.setWindowTitle(_('Contact information (%s)') % shown)
        self.setWindowIcon(utils.app_icon())
        self.resize(680, 420)
        self.tabs = QTabWidget()
        self.info = InformationWidget(session, account)
        # al día: estado, última vez...
        session.signals.contact_attr_changed.subscribe(
            self.info.on_contact_changed)
        self.tabs.addTab(self.info, _('Information'))
        self.nicks = self.messages = None
        if session.session_has_service(e3.Session.SERVICE_CONTACT_NICK):
            self.nicks = ListWidget()
            self.tabs.addTab(self.nicks, _('Nick history'))
        from .AvatarChooser import PictureList
        manager = gui.base.AvatarManager(session)
        self.avatars = PictureList([manager.get_contact_avatars_dir(account)])
        self.tabs.addTab(self.avatars, _('Avatar history'))
        if session.session_has_service(e3.Session.SERVICE_CONTACT_PM) and \
                getattr(session, 'personal_message_history', True):
            self.messages = ListWidget()
            self.tabs.addTab(self.messages, _('Message history'))
        self.status = ListWidget()
        self.tabs.addTab(self.status, _('Status history'))
        self.chats = ChatWidget(session, account)
        self.tabs.addTab(self.chats, _('Chat history'))
        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs)
        if getattr(session, 'logger', None) is not None:
            self.fill_all()

    def add_nick(self, stat, timestamp, nick):
        if self.nicks is not None:
            self.nicks.add(stat, timestamp, nick)

    def add_message(self, stat, timestamp, message):
        if self.messages is not None:
            self.messages.add(stat, timestamp, message)

    def add_status(self, stat, timestamp, status):
        self.status.add(stat, timestamp, status)

    def show(self):
        _open.add(self)
        QWidget.show(self)
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        try:
            self.session.signals.contact_attr_changed.unsubscribe(
                self.info.on_contact_changed)
        except Exception:
            pass
        _open.discard(self)
        QWidget.closeEvent(self, event)
