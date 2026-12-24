# -*- coding: utf-8 -*-
#
#    This file is part of Chac Mool (fork of emesene).
#
#    This program is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.

'''Selector de estado al pie de la lista de contactos, como en Pidgin.
Va sincronizado con el botón de estado del panel de arriba: cambiar uno
cambia el otro.'''

from gi.repository import Gtk, GdkPixbuf

import e3
import gui
from . import utils

# columnas del modelo
COL_ICON, COL_TEXT, COL_STATUS = range(3)


class StatusCombo(Gtk.ComboBox):
    '''desplegable con los estados de la cuenta'''

    def __init__(self, session):
        self.model = Gtk.ListStore(GdkPixbuf.Pixbuf, str, int)
        Gtk.ComboBox.__init__(self, model=self.model)
        self.session = session

        for stat in e3.status.ORDERED:
            # OFFLINE estando conectado = aparecer desconectado
            if stat == e3.status.OFFLINE:
                text = _('Invisible')
            else:
                text = e3.status.STATUS[stat]
            icon = utils.safe_gtk_pixbuf_load(
                gui.theme.image_theme.status_icons[stat])
            self.model.append([icon, text, stat])

        icon_cell = Gtk.CellRendererPixbuf()
        text_cell = Gtk.CellRendererText()
        self.pack_start(icon_cell, False)
        self.pack_start(text_cell, True)
        self.add_attribute(icon_cell, 'pixbuf', COL_ICON)
        self.add_attribute(text_cell, 'text', COL_TEXT)
        self.set_tooltip_text(_('Click here to change your status'))

        self._select(session.account.status)
        self._handler = self.connect('changed', self._on_changed)
        session.signals.status_change_succeed.subscribe(
            self._on_status_changed)

    def remove_subscriptions(self):
        self.session.signals.status_change_succeed.unsubscribe(
            self._on_status_changed)

    def _select(self, stat):
        for row in self.model:
            if row[COL_STATUS] == stat:
                self.set_active_iter(row.iter)
                return

    def _on_changed(self, combo):
        tree_iter = self.get_active_iter()
        if tree_iter is None:
            return
        stat = self.model[tree_iter][COL_STATUS]
        if stat != self.session.account.status:
            self.session.set_status(stat)

    def _on_status_changed(self, stat):
        '''el estado cambió desde otro lado (botón de arriba, menú, al
        conectar): reflejarlo sin volver a mandarlo'''
        self.handler_block(self._handler)
        try:
            self._select(stat)
        finally:
            self.handler_unblock(self._handler)
