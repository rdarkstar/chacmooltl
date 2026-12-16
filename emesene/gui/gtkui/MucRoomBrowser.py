# -*- coding: utf-8 -*-
#
#    This file is part of Chac Mool (fork of emesene).
#
#    This program is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.

'''Ventana para descubrir las salas de un servidor XMPP (XEP-0030), al
estilo de la "Lista de salas" de Pidgin. Se abre desde la ventana de
unirse a una sala; al elegir una, su dirección pasa a esa ventana.'''

from gi.repository import Gtk, Gdk, GLib

# columnas del modelo
COL_NAME, COL_JID = range(2)


class MucRoomBrowser(Gtk.Window):
    '''busca y lista las salas de un servidor'''

    def __init__(self, session, default_server, on_room_chosen,
                 parent=None):
        Gtk.Window.__init__(self, title=_('Discover rooms'))
        self.session = session
        self.on_room_chosen = on_room_chosen
        self._searching = None

        self.set_border_width(8)
        self.set_default_size(460, 380)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        if parent is not None:
            self.set_transient_for(parent)
            self.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)
        else:
            self.set_position(Gtk.WindowPosition.CENTER)

        # servidor a consultar
        label = Gtk.Label(label=_('XMPP server to query:'))
        label.set_xalign(0)
        self.server_entry = Gtk.Entry()
        self.server_entry.set_text(default_server or '')
        self.server_entry.set_placeholder_text(_('server.org or '
                                                 'conference.server.org'))
        self.server_entry.set_hexpand(True)
        self.server_entry.connect('activate', self._on_search)
        self.search_button = Gtk.Button.new_with_label(_('Search'))
        self.search_button.connect('clicked', self._on_search)
        search_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL,
                             spacing=6)
        search_box.pack_start(self.server_entry, True, True, 0)
        search_box.pack_start(self.search_button, False, False, 0)

        # lista de salas
        self.model = Gtk.ListStore(str, str)
        self.view = Gtk.TreeView(model=self.model)
        self.view.set_search_column(COL_NAME)
        for title, col in ((_('Room'), COL_NAME), (_('Address'), COL_JID)):
            renderer = Gtk.CellRendererText()
            renderer.set_property('ellipsize', 3)  # Pango.EllipsizeMode.END
            column = Gtk.TreeViewColumn(title, renderer, text=col)
            column.set_resizable(True)
            column.set_expand(True)
            column.set_sort_column_id(col)
            self.view.append_column(column)
        self.view.connect('row-activated', self._on_row_activated)
        self.view.get_selection().connect('changed', self._on_selection)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.set_shadow_type(Gtk.ShadowType.IN)
        scroll.add(self.view)

        # estado de la búsqueda
        self.spinner = Gtk.Spinner()
        self.status = Gtk.Label()
        self.status.set_xalign(0)
        self.status.set_line_wrap(True)
        status_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL,
                             spacing=6)
        status_box.pack_start(self.spinner, False, False, 0)
        status_box.pack_start(self.status, True, True, 0)

        # botones
        cancel = Gtk.Button.new_with_label(_('Cancel'))
        cancel.connect('clicked', lambda *a: self.destroy())
        self.choose_button = Gtk.Button.new_with_label(_('Join'))
        self.choose_button.set_sensitive(False)
        self.choose_button.connect('clicked', self._on_choose)
        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        buttons.pack_end(self.choose_button, False, False, 0)
        buttons.pack_end(cancel, False, False, 0)

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        vbox.pack_start(label, False, False, 0)
        vbox.pack_start(search_box, False, False, 0)
        vbox.pack_start(scroll, True, True, 0)
        vbox.pack_start(status_box, False, False, 0)
        vbox.pack_start(buttons, False, False, 0)
        self.add(vbox)

        self.session.signals.muc_rooms_discovered.subscribe(
            self._on_rooms_discovered)
        self.connect('destroy', self._on_destroy)

    def _on_destroy(self, *args):
        self.session.signals.muc_rooms_discovered.unsubscribe(
            self._on_rooms_discovered)

    # ------------------------------------------------------------------
    # búsqueda

    def _on_search(self, *args):
        server = self.server_entry.get_text().strip()
        if not server:
            self.status.set_text(_('Write the server to query'))
            return
        # si escriben una dirección de sala o de usuario, usar su dominio
        if '@' in server:
            server = server.split('@', 1)[1]
        server = server.split('/', 1)[0]
        self.server_entry.set_text(server)
        self._searching = server
        self.model.clear()
        self.search_button.set_sensitive(False)
        self.spinner.start()
        self.status.set_text(_('Searching rooms on %s...') % server)
        self.session.discover_muc_rooms(server)

    def _on_rooms_discovered(self, server, result):
        if server != self._searching:
            return  # respuesta de una búsqueda anterior
        self._searching = None
        self.spinner.stop()
        self.search_button.set_sensitive(True)

        for room in result.get('rooms', []):
            self.model.append([room['name'] or room['jid'].split('@')[0],
                               room['jid']])

        rooms = len(result.get('rooms', []))
        if result.get('error'):
            self.status.set_text(result['error'])
        elif rooms == 0:
            self.status.set_text(_('%s has no public rooms') %
                                 ', '.join(result.get('services', [])))
        else:
            self.status.set_text(_('%d rooms on %s') %
                                 (rooms, ', '.join(result['services'])))

    # ------------------------------------------------------------------
    # elegir una sala

    def _selected_jid(self):
        model, tree_iter = self.view.get_selection().get_selected()
        if tree_iter is None:
            return None
        return model[tree_iter][COL_JID]

    def _on_selection(self, selection):
        self.choose_button.set_sensitive(self._selected_jid() is not None)

    def _on_row_activated(self, view, path, column):
        self._choose(self.model[path][COL_JID])

    def _on_choose(self, *args):
        jid = self._selected_jid()
        if jid:
            self._choose(jid)

    def _choose(self, jid):
        if self.on_room_chosen is not None:
            self.on_room_chosen(jid)
        self.destroy()

    def start(self):
        '''mostrar la ventana con el servidor escrito y listo para editar;
        la búsqueda empieza con Enter o con el botón Buscar'''
        self.show_all()
        self.server_entry.grab_focus()
        self.status.set_text(_('Write a server and press Search'))
