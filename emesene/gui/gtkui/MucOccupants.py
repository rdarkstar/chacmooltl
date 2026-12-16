# -*- coding: utf-8 -*-
#
#    This file is part of Chac Mool (fork of emesene).
#
#    This program is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.

'''Lista de participantes de una sala XMPP (MUC) para la ventana de la
sala: estado de cada uno, menú con clic derecho (chat privado e
información) y doble clic para abrir un privado.'''

import logging

from gi.repository import Gtk, Gdk, GdkPixbuf, GLib

import e3
import gui
from . import utils

log = logging.getLogger('gtkui.MucOccupants')

# orden en la lista: moderadores primero, luego participantes y visitantes
ROLE_ORDER = {'moderator': 0, 'participant': 1, 'visitor': 2}

ROLE_NAMES = {
    'moderator': _('Moderator'),
    'participant': _('Participant'),
    'visitor': _('Visitor'),
}

AFFILIATION_NAMES = {
    'owner': _('Owner'),
    'admin': _('Administrator'),
    'member': _('Member'),
    'outcast': _('Banned'),
    'none': _('None'),
}

# columnas del modelo
COL_ICON, COL_MARKUP, COL_NICK, COL_SORT, COL_TOOLTIP = range(5)


class MucOccupantList(Gtk.ScrolledWindow):
    '''lista de participantes de una sala'''

    def __init__(self, session, room):
        Gtk.ScrolledWindow.__init__(self)
        self.session = session
        self.room = room
        self._info_windows = []

        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_shadow_type(Gtk.ShadowType.IN)
        self.set_size_request(170, -1)

        self.model = Gtk.ListStore(GdkPixbuf.Pixbuf, str, str, str, str)
        self.model.set_sort_column_id(COL_SORT, Gtk.SortType.ASCENDING)

        self.view = Gtk.TreeView(model=self.model)
        self.view.set_headers_visible(True)
        self.view.set_tooltip_column(COL_TOOLTIP)

        column = Gtk.TreeViewColumn(_('Participants'))
        icon = Gtk.CellRendererPixbuf()
        text = Gtk.CellRendererText()
        column.pack_start(icon, False)
        column.pack_start(text, True)
        column.add_attribute(icon, 'pixbuf', COL_ICON)
        column.add_attribute(text, 'markup', COL_MARKUP)
        self.view.append_column(column)
        self._column = column

        self.view.connect('row-activated', self._on_row_activated)
        self.view.connect('button-press-event', self._on_button_press)
        self.add(self.view)

        self.session.signals.muc_occupants_changed.subscribe(
            self._on_occupants_changed)
        self.session.signals.muc_occupant_info.subscribe(
            self._on_occupant_info)

        # los participantes pudieron llegar antes de abrir la ventana
        get_occupants = getattr(session, 'get_muc_occupants', None)
        if get_occupants is not None:
            self._fill(get_occupants(room))

    def unsubscribe(self):
        '''dejar de escuchar a la sesión (al cerrar la ventana)'''
        self.session.signals.muc_occupants_changed.unsubscribe(
            self._on_occupants_changed)
        self.session.signals.muc_occupant_info.unsubscribe(
            self._on_occupant_info)
        for window in self._info_windows:
            window.destroy()
        self._info_windows = []

    # ------------------------------------------------------------------
    # contenido de la lista

    def _fill(self, occupants):
        self.model.clear()
        for nick, info in occupants.items():
            self.model.append(self._row(nick, info))
        self._column.set_title('%s (%d)' % (_('Participants'),
                                            len(occupants)))

    def _row(self, nick, info):
        status = info.get('status', e3.status.ONLINE)
        role = info.get('role', '')
        icon = utils.safe_gtk_pixbuf_load(
            gui.theme.image_theme.status_icons[status])

        name = GLib.markup_escape_text(nick)
        if role == 'moderator':
            markup = '<b>%s</b>' % name
        elif role == 'visitor':
            markup = '<i>%s</i>' % name
        else:
            markup = name

        tooltip = [GLib.markup_escape_text(nick),
                   GLib.markup_escape_text(e3.status.STATUS.get(status, ''))]
        if role:
            tooltip.append(GLib.markup_escape_text(ROLE_NAMES.get(role, role)))
        if info.get('message'):
            tooltip.append('<i>%s</i>' %
                           GLib.markup_escape_text(info['message']))

        sort_key = '%d%s' % (ROLE_ORDER.get(role, 3), nick.lower())
        return [icon, markup, nick, sort_key, '\n'.join(tooltip)]

    def _on_occupants_changed(self, room, occupants):
        if room == self.room:
            self._fill(occupants)

    # ------------------------------------------------------------------
    # interacción

    def _nick_at(self, path):
        return self.model[path][COL_NICK]

    def _on_row_activated(self, view, path, column):
        self.open_private(self._nick_at(path))

    def _on_button_press(self, view, event):
        if event.button != 3:
            return False
        hit = view.get_path_at_pos(int(event.x), int(event.y))
        if hit is None:
            return False
        path = hit[0]
        view.get_selection().select_path(path)
        nick = self._nick_at(path)

        menu = Gtk.Menu()
        private = Gtk.MenuItem.new_with_label(_('Private chat'))
        private.connect('activate', lambda *a: self.open_private(nick))
        info = Gtk.MenuItem.new_with_label(_('Information'))
        info.connect('activate', lambda *a: self.request_info(nick))
        menu.append(private)
        menu.append(info)
        menu.show_all()
        menu.attach_to_widget(view, None)
        menu.popup_at_pointer(event)
        return True

    def open_private(self, nick):
        open_private = getattr(self.session, 'open_muc_private', None)
        if open_private is not None:
            open_private(self.room, nick)

    def request_info(self, nick):
        request = getattr(self.session, 'request_muc_occupant_info', None)
        if request is not None:
            request(self.room, nick)

    # ------------------------------------------------------------------
    # ventana de información

    def _on_occupant_info(self, room, nick, info):
        if room != self.room:
            return
        window = OccupantInfoWindow(nick, info)
        window.connect('destroy', self._on_info_window_destroy)
        self._info_windows.append(window)
        toplevel = self.get_toplevel()
        if isinstance(toplevel, Gtk.Window):
            window.set_transient_for(toplevel)
        window.show_all()

    def _on_info_window_destroy(self, window):
        if window in self._info_windows:
            self._info_windows.remove(window)


class OccupantInfoWindow(Gtk.Window):
    '''datos de un participante: lo que da la sala más su vCard'''

    def __init__(self, nick, info):
        Gtk.Window.__init__(self, title=_('Information about %s') % nick)
        self.set_border_width(12)
        self.set_resizable(False)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)

        avatar = self._avatar(info.get('avatar'))
        if avatar is not None:
            image = Gtk.Image.new_from_pixbuf(avatar)
            image.set_valign(Gtk.Align.START)
            box.pack_start(image, False, False, 0)

        grid = Gtk.Grid(column_spacing=12, row_spacing=4)
        rows = [
            (_('Nickname in the room'), nick),
            (_('Name'), info.get('fullname', '')),
            (_('Nickname'), info.get('nickname', '')),
            (_('Address'), info.get('jid', '') or
                _('Hidden by the room')),
            (_('Status'), e3.status.STATUS.get(info.get('status'), '')),
            (_('Message'), info.get('message', '')),
            (_('Role'), ROLE_NAMES.get(info.get('role', ''),
                                       info.get('role', ''))),
            (_('Affiliation'), AFFILIATION_NAMES.get(
                info.get('affiliation', ''), info.get('affiliation', ''))),
            (_('Birthday'), info.get('birthday', '')),
            (_('Website'), info.get('url', '')),
            (_('About'), info.get('description', '')),
        ]
        row = 0
        for label, value in rows:
            if not value:
                continue
            name = Gtk.Label(label=label + ':')
            name.set_xalign(0)
            name.set_valign(Gtk.Align.START)
            name.get_style_context().add_class('dim-label')
            text = Gtk.Label(label=str(value))
            text.set_xalign(0)
            text.set_selectable(True)
            text.set_line_wrap(True)
            text.set_max_width_chars(40)
            grid.attach(name, 0, row, 1, 1)
            grid.attach(text, 1, row, 1, 1)
            row += 1

        box.pack_start(grid, True, True, 0)

        close = Gtk.Button.new_with_label(_('Close'))
        close.connect('clicked', lambda *a: self.destroy())
        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        buttons.pack_end(close, False, False, 0)

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        vbox.pack_start(box, True, True, 0)
        vbox.pack_start(buttons, False, False, 0)
        self.add(vbox)

    @staticmethod
    def _avatar(data, size=96):
        if not data:
            return None
        try:
            loader = GdkPixbuf.PixbufLoader()
            loader.write(data)
            loader.close()
            pixbuf = loader.get_pixbuf()
            width, height = pixbuf.get_width(), pixbuf.get_height()
            scale = float(size) / max(width, height)
            if scale < 1:
                pixbuf = pixbuf.scale_simple(int(width * scale),
                                             int(height * scale),
                                             GdkPixbuf.InterpType.BILINEAR)
            return pixbuf
        except Exception as ex:
            log.debug('invalid avatar: %s', ex)
            return None
