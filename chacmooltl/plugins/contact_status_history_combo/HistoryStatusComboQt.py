# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''HistoryStatusCombo para la interfaz de Qt'''

from time import strftime, localtime

from PySide6.QtWidgets import QComboBox

from gui.qt6ui import utils

MAX_ROWS = 200


class HistoryStatusCombo(QComboBox):
    '''lista con las conexiones y desconexiones de los contactos, con la
    hora'''
    NAME = 'Contact History Status Combo'
    DESCRIPTION = 'Show a list with the history of online/offline events ' \
                  'of every contact with a timestamp.'
    AUTHOR = 'Jose Rostagno'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, main_window):
        QComboBox.__init__(self)
        self.session = main_window.session
        self.session.signals.contact_attr_changed.subscribe(
            self._on_contact_change_something)
        self.destroyed.connect(self._unsubscribe)

    def _unsubscribe(self, *args):
        try:
            self.session.signals.contact_attr_changed.unsubscribe(
                self._on_contact_change_something)
        except Exception:
            pass

    def _on_contact_change_something(self, account, type_change, *args):
        if type_change != 'status':
            return
        contact = self.session.contacts.get(account)
        if not contact:
            return
        try:
            self.insertItem(0, utils.status_icon(contact.status),
                            '%s  %s' % (strftime('[%H:%M:%S]', localtime()),
                                        contact.display_name))
            while self.count() > MAX_ROWS:
                self.removeItem(self.count() - 1)
            self.setCurrentIndex(0)
        except RuntimeError:
            self._unsubscribe()
