# -*- coding: utf-8 -*-

#    This file is part of emesene.
#
#    emesene is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
#
#    emesene is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU General Public License for more details.
#
#    You should have received a copy of the GNU General Public License
#    along with emesene; if not, write to the Free Software
#    Foundation, Inc., 51 Franklin St, Fifth Floor, Boston, MA  02110-1301  USA

import e3
import gtk
import gui
from . import utils
from gui.base import Plus

class ContactMenu(gtk.Menu):
    """
    A class that represents a menu to handle contact related information
    """
    NAME = 'Contact Menu'
    DESCRIPTION = 'The menu that displays contact options'
    AUTHOR = 'Mariano Guerra'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, handler, session):
        """
        constructor

        handler -- a e3common.Handler.ContactHandler
        """
        gtk.Menu.__init__(self)
        self.handler = handler
        self.session = session

        add = gtk.ImageMenuItem(gtk.STOCK_ADD)
        add.connect('activate',
            lambda *args: handler.on_add_contact_selected())

        remove = gtk.ImageMenuItem(gtk.STOCK_REMOVE)
        remove.connect('activate',
            lambda *args: handler.on_remove_contact_selected())

        self.block = gtk.ImageMenuItem(_('Block'))
        self.block.set_image(gtk.image_new_from_stock(gtk.STOCK_CANCEL,
            gtk.ICON_SIZE_MENU))
        self.block.connect('activate',
            lambda *args: handler.on_block_contact_selected())

        self.unblock = gtk.ImageMenuItem(_('Unblock'))
        self.unblock.set_image(gtk.image_new_from_stock(gtk.STOCK_APPLY,
            gtk.ICON_SIZE_MENU))
        self.unblock.connect('activate',
            lambda *args: handler.on_unblock_contact_selected())

        set_alias = gtk.ImageMenuItem(_('Set alias'))
        set_alias.set_image(gtk.image_new_from_stock(gtk.STOCK_EDIT,
            gtk.ICON_SIZE_MENU))
        set_alias.connect('activate',
            lambda *args: handler.on_set_alias_contact_selected())

        self.move_groups_submenu = gtk.Menu()
        self.copy_groups_submenu = gtk.Menu()
        self.remove_group_submenu = gtk.Menu()

        move_to_group = gtk.ImageMenuItem(_('Move to group'))
        move_to_group.set_image(gtk.image_new_from_stock(gtk.STOCK_GO_FORWARD,
            gtk.ICON_SIZE_MENU))
        move_to_group.connect('activate', 
                    lambda *args: self.update_submenus())
        move_to_group.set_submenu(self.move_groups_submenu)

        self.copy_to_group = gtk.ImageMenuItem(_('Copy to group'))
        self.copy_to_group.set_image(gtk.image_new_from_stock(gtk.STOCK_COPY,
            gtk.ICON_SIZE_MENU))
        self.copy_to_group.connect('activate', 
                    lambda *args: self.update_submenus())
        self.copy_to_group.set_submenu(self.copy_groups_submenu)

        self.remove_from_group = gtk.ImageMenuItem(_('Remove from group'))
        self.remove_from_group.set_image(gtk.image_new_from_stock(gtk.STOCK_REMOVE,
            gtk.ICON_SIZE_MENU))
        self.remove_from_group.connect('activate',
            lambda *args: self.update_submenus())
        self.remove_from_group.set_submenu(self.remove_group_submenu)
        self.groups_to_remove = 0

        view_info = gtk.ImageMenuItem(_('View information'))
        view_info.set_image(gtk.image_new_from_stock(gtk.STOCK_EDIT,
            gtk.ICON_SIZE_MENU))
        view_info.connect('activate',
            lambda *args: handler.on_view_information_selected())

        copy = gtk.ImageMenuItem(_('Copy contact information'))
        copy.set_image(gtk.image_new_from_stock(gtk.STOCK_COPY,
            gtk.ICON_SIZE_MENU))
        copy_menu = gtk.Menu()
        copy.set_submenu(copy_menu)
        account_to_clipboard = gtk.ImageMenuItem(_('Email address'))
        account_to_clipboard.set_image(utils.safe_gtk_image_load(gui.theme.image_theme.email))

        account_to_clipboard.connect('activate',
            lambda *args: self.on_copy_account_to_clipboard())

        nick_to_clipboard = gtk.ImageMenuItem(_('Nickname'))
        nick_to_clipboard.set_image(utils.safe_gtk_image_load(gui.theme.image_theme.user))

        nick_to_clipboard.connect('activate',
            lambda *args: self.on_copy_nick_to_clipboard())

        message_to_clipboard = gtk.ImageMenuItem(_('Personal message'))
        message_to_clipboard.set_image(gtk.image_new_from_stock(gtk.STOCK_DIALOG_INFO,
            gtk.ICON_SIZE_MENU))
        message_to_clipboard.connect('activate',
            lambda *args: self.on_copy_message_to_clipboard())

        self.set_unblocked()

        # todo lo que se agregue de aquí hasta el final del constructor es
        # para contactos; en una sala se esconde (ver set_contact)
        self._contact_items = []
        self.append = self._append_contact_item

        if self.session.session_has_service(e3.Session.SERVICE_CONTACT_MANAGING):
            self.append(add)
        if self.session.session_has_service(e3.Session.SERVICE_CONTACT_BLOCK):
            self.append(self.block)
            self.append(self.unblock)
        if self.session.session_has_service(e3.Session.SERVICE_CONTACT_MANAGING):
            self.append(remove)
            self.append(gtk.SeparatorMenuItem())
        if self.session.session_has_service(e3.Session.SERVICE_CONTACT_ALIAS):
            self.append(set_alias)
        self.append(view_info)
        self.append(gtk.SeparatorMenuItem())
        if self.session.session_has_service(e3.Session.SERVICE_GROUP_MANAGING):
            self.append(move_to_group)
            self.append(self.copy_to_group)
            self.append(self.remove_from_group)
            self.append(gtk.SeparatorMenuItem())
        self.append(copy)
        copy_menu.append(nick_to_clipboard)
        copy_menu.append(message_to_clipboard)
        copy_menu.append(account_to_clipboard)

        # borrar lo guardado en este equipo de las conversaciones con él
        if getattr(self.session, 'logger', None) is not None:
            delete_history = gtk.ImageMenuItem(
                _('Delete saved conversations'))
            delete_history.set_image(gtk.image_new_from_stock(
                gtk.STOCK_CLEAR, gtk.ICON_SIZE_MENU))
            delete_history.connect('activate',
                lambda *args: self._on_delete_history())
            self.append(delete_history)
        del self.append

        # opciones de las salas XMPP de la lista de contactos
        self.room_join = gtk.ImageMenuItem(_('Join room'))
        self.room_join.set_image(gtk.image_new_from_stock(gtk.STOCK_CONNECT,
            gtk.ICON_SIZE_MENU))
        self.room_join.connect('activate', lambda *args: self._on_room_join())
        self.room_keep = gtk.ImageMenuItem(_('Keep in contact list'))
        self.room_keep.set_image(gtk.image_new_from_stock(gtk.STOCK_ADD,
            gtk.ICON_SIZE_MENU))
        self.room_keep.connect('activate',
            lambda *args: self._on_room_keep(True))
        self.room_unkeep = gtk.ImageMenuItem(_('Remove from contact list'))
        self.room_unkeep.set_image(gtk.image_new_from_stock(gtk.STOCK_REMOVE,
            gtk.ICON_SIZE_MENU))
        self.room_unkeep.connect('activate',
            lambda *args: self._on_room_keep(False))
        self.room_copy = gtk.ImageMenuItem(_('Copy room address'))
        self.room_copy.set_image(gtk.image_new_from_stock(gtk.STOCK_COPY,
            gtk.ICON_SIZE_MENU))
        self.room_copy.connect('activate',
            lambda *args: self.on_copy_account_to_clipboard())
        self._room_items = [self.room_join, self.room_keep, self.room_unkeep,
                            self.room_copy]
        for item in self._room_items:
            gtk.Menu.append(self, item)
        self._room = None

    def _append_contact_item(self, item):
        self._contact_items.append(item)
        gtk.Menu.append(self, item)

    def set_contact(self, contact):
        '''muestra las opciones de contacto o las de sala, según contact'''
        is_room = bool(contact is not None and
                       hasattr(self.session, 'is_muc_listed_room') and
                       self.session.is_muc_listed_room(contact.account))
        self._room = contact.account if is_room else None
        for item in self._contact_items:
            item.set_visible(not is_room)
        for item in self._room_items:
            item.set_visible(is_room)
        if is_room:
            kept = self.session.is_muc_room_kept(contact.account)
            self.room_keep.set_visible(not kept)
            self.room_unkeep.set_visible(kept)
            self.room_join.set_visible(
                not self.session.is_muc_room_joined(contact.account))

    def _on_delete_history(self):
        '''borra lo guardado en este equipo de las conversaciones con el
        contacto seleccionado'''
        contact = self.handler.contact_list.get_contact_selected()
        if contact is None:
            return
        name = contact.display_name or contact.account
        dialog = gtk.MessageDialog(None, 0, gtk.MESSAGE_WARNING,
            gtk.BUTTONS_YES_NO,
            _('Delete the conversations with %s saved on this computer?')
            % name)
        dialog.format_secondary_text(_('This cannot be undone.'))
        answer = dialog.run()
        dialog.destroy()
        if answer == gtk.RESPONSE_YES:
            self.session.logger.delete_chats(contact.account, None)

    def _on_room_join(self):
        if self._room:
            self.session.join_listed_room(self._room)

    def _on_room_keep(self, keep):
        if self._room:
            self.session.keep_muc_room(self._room, keep)

    def on_copy_account_to_clipboard(self):
        contact = self.handler.contact_list.get_contact_selected()

        if contact:
            clipboard = gtk.clipboard_get(gtk.gdk.SELECTION_CLIPBOARD)
            clipboard.set_text(contact.account)

    def on_copy_nick_to_clipboard(self):
        contact = self.handler.contact_list.get_contact_selected()

        if contact:
            clipboard = gtk.clipboard_get(gtk.gdk.SELECTION_CLIPBOARD)
            clipboard.set_text(Plus.msnplus_strip(contact.nick))

    def on_copy_message_to_clipboard(self):
        contact = self.handler.contact_list.get_contact_selected()

        if contact:
            clipboard = gtk.clipboard_get(gtk.gdk.SELECTION_CLIPBOARD)
            clipboard.set_text(Plus.msnplus_strip(contact.message))

    def update_submenus(self):
        for i in self.move_groups_submenu.get_children():
            self.move_groups_submenu.remove(i)
        for i in self.copy_groups_submenu.get_children():
            self.copy_groups_submenu.remove(i)
        for i in self.remove_group_submenu.get_children():
            self.remove_group_submenu.remove(i)
        self.groups_to_remove = 0

        if not self.handler.is_by_group_view(): return

        all_groups = self.handler.get_all_groups()
        contact_groups = self.handler.get_contact_groups()

        if all_groups:
            all_groups = sorted(list(all_groups.items()),
                             key = lambda x: Plus.msnplus_strip(x[1].name).lower())

        for key, group in all_groups:
            if key not in contact_groups:
                item = gtk.MenuItem(group.name)
                item.connect('activate', 
                    self.on_move_to_group_selected, group)
                self.move_groups_submenu.append(item)
                item_2 = gtk.MenuItem(group.name)
                item_2.connect('activate', 
                    self.on_copy_to_group_selected, group)
                self.copy_groups_submenu.append(item_2)
            else:
                self.groups_to_remove = 1
                item = gtk.MenuItem(group.name)
                item.connect('activate', 
                    self.on_remove_from_group_selected, group)
                self.remove_group_submenu.append(item)

        self.move_groups_submenu.show_all()
        self.copy_groups_submenu.show_all()
        self.remove_group_submenu.show_all()

        self.copy_to_group.set_sensitive(self.groups_to_remove)
        self.remove_from_group.set_sensitive(self.groups_to_remove)

    def on_copy_to_group_selected(self, widget, group):
        self.handler.on_copy_to_group_selected(group)

    def on_move_to_group_selected(self, widget, group):
        self.handler.on_move_to_group_selected(group)

    def on_remove_from_group_selected(self, widget, group):
        self.handler.on_remove_from_group_selected(group)

    def set_blocked(self):
        self.unblock.show()
        self.block.hide()

    def set_unblocked(self):
        self.unblock.hide()
        self.block.show()

