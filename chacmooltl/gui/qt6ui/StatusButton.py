# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''botón con el ícono del estado y un menú para cambiarlo'''

from PySide6.QtWidgets import QToolButton

import e3

from . import utils


class StatusButton(QToolButton):
    '''si se da session, elegir un estado lo cambia en la cuenta; si no
    (ventana de inicio de sesión), solo se recuerda en self.status'''

    def __init__(self, session=None, parent=None):
        QToolButton.__init__(self, parent)
        from .Menus import StatusMenu
        self.session = session
        self.status = e3.status.ONLINE
        self.statuses = list(getattr(session, 'STATUSES', None) or
                             e3.status.ORDERED)
        self.setPopupMode(QToolButton.InstantPopup)
        self.setAutoRaise(True)
        self.menu_ = StatusMenu(self._on_status_selected, self,
                                self.statuses)
        self.setMenu(self.menu_)
        self.set_status(self.status)

    def set_statuses(self, statuses):
        '''los estados que se ofrecen (los del protocolo elegido)'''
        from .Menus import StatusMenu
        statuses = list(statuses or e3.status.ORDERED)
        if statuses == self.statuses:
            return
        self.statuses = statuses
        old = self.menu_
        self.menu_ = StatusMenu(self._on_status_selected, self, statuses)
        self.setMenu(self.menu_)
        old.deleteLater()
        self.set_status(self.status)

    def _on_status_selected(self, stat):
        if self.session is not None:
            self.session.set_status(stat)
        else:
            self.set_status(stat)

    def set_status(self, stat):
        '''muestra el ícono del estado stat'''
        if stat not in e3.status.STATUS:
            stat = e3.status.ONLINE
        automatic = getattr(self.session, 'AUTO_AWAY_STATUSES', None) or ()
        if stat not in self.statuses and stat not in automatic:
            stat = e3.status.ONLINE if stat == e3.status.BUSY or \
                e3.status.OFFLINE not in self.statuses else e3.status.OFFLINE
        self.status = stat
        self.setIcon(utils.status_icon(stat))
        if stat == e3.status.OFFLINE and self.session is not None:
            self.setToolTip(_('Invisible'))
        else:
            self.setToolTip(e3.status.STATUS[stat])

    def set_sensitive(self, value):
        self.setEnabled(bool(value))
