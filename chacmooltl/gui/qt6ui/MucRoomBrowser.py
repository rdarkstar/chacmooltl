# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''buscar las salas públicas de un servidor XMPP'''

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QProgressBar)


class MucRoomBrowser(QDialog):
    '''lista las salas de un servidor; al elegir una se llama
    on_room_chosen(dirección)'''

    def __init__(self, session, default_server, on_room_chosen, parent=None):
        QDialog.__init__(self, parent)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle(_('Discover rooms'))
        self.resize(480, 400)
        self.session = session
        self.on_room_chosen = on_room_chosen
        self._searching = None

        self.server_entry = QLineEdit(default_server or '')
        self.server_entry.setPlaceholderText(
            _('server.org or conference.server.org'))
        self.server_entry.returnPressed.connect(self._on_search)
        self.search_button = QPushButton(_('Search'))
        self.search_button.clicked.connect(self._on_search)
        self.view = QTreeWidget()
        self.view.setHeaderLabels([_('Room'), _('Address')])
        self.view.setRootIsDecorated(False)
        self.view.setSortingEnabled(True)
        self.view.itemActivated.connect(
            lambda item, column: self._choose(item.text(1)))
        self.view.itemSelectionChanged.connect(
            lambda: self.choose_button.setEnabled(
                bool(self.view.selectedItems())))
        self.busy = QProgressBar()
        self.busy.setRange(0, 0)
        self.busy.setMaximumWidth(80)
        self.busy.hide()
        self.status = QLabel(_('Write a server and press Search'))
        self.status.setWordWrap(True)
        cancel = QPushButton(_('Cancel'))
        cancel.clicked.connect(self.close)
        self.choose_button = QPushButton(_('Join'))
        self.choose_button.setEnabled(False)
        self.choose_button.clicked.connect(
            lambda: self._choose(self.view.selectedItems()[0].text(1))
            if self.view.selectedItems() else None)

        search = QHBoxLayout()
        search.addWidget(self.server_entry, 1)
        search.addWidget(self.search_button)
        status = QHBoxLayout()
        status.addWidget(self.busy)
        status.addWidget(self.status, 1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(cancel)
        buttons.addWidget(self.choose_button)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(_('XMPP server to query:')))
        layout.addLayout(search)
        layout.addWidget(self.view, 1)
        layout.addLayout(status)
        layout.addLayout(buttons)

        session.signals.muc_rooms_discovered.subscribe(
            self._on_rooms_discovered)

    def closeEvent(self, event):
        self.session.signals.muc_rooms_discovered.unsubscribe(
            self._on_rooms_discovered)
        QDialog.closeEvent(self, event)

    def start(self):
        self.show()
        self.server_entry.setFocus()

    def _on_search(self):
        server = self.server_entry.text().strip()
        if not server:
            self.status.setText(_('Write the server to query'))
            return
        if '@' in server:
            server = server.split('@', 1)[1]
        server = server.split('/', 1)[0]
        self.server_entry.setText(server)
        self._searching = server
        self.view.clear()
        self.search_button.setEnabled(False)
        self.busy.show()
        self.status.setText(_('Searching rooms on %s...') % server)
        self.session.discover_muc_rooms(server)

    def _on_rooms_discovered(self, server, result):
        if server != self._searching:
            return
        self._searching = None
        self.busy.hide()
        self.search_button.setEnabled(True)
        rooms = result.get('rooms', [])
        for room in rooms:
            QTreeWidgetItem(self.view, [room['name'] or
                                        room['jid'].split('@')[0],
                                        room['jid']])
        self.view.resizeColumnToContents(0)
        if result.get('error'):
            self.status.setText(result['error'])
        elif not rooms:
            self.status.setText(_('%s has no public rooms') %
                                ', '.join(result.get('services', [])))
        else:
            self.status.setText(_('%d rooms on %s') % (
                len(rooms), ', '.join(result['services'])))

    def _choose(self, jid):
        callback = self.on_room_chosen
        self.close()
        if callback is not None and jid:
            callback(jid)
