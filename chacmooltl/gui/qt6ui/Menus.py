# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''menús de la ventana principal, de los contactos y de los grupos'''

from PySide6.QtGui import QAction, QActionGroup, QKeySequence, QCursor
from PySide6.QtWidgets import QMenuBar, QMenu, QStyle, QApplication

import e3
import gui
import extension

from . import utils


def _std_icon(standard):
    return QApplication.style().standardIcon(standard)


def _action(menu, text, callback, icon=None, shortcut=None):
    '''agrega una opción al menú y la devuelve'''
    action = QAction(text, menu)
    if icon is not None:
        action.setIcon(icon)
    if shortcut:
        action.setShortcut(QKeySequence(shortcut))
    action.triggered.connect(lambda *args: callback())
    menu.addAction(action)
    return action


def _check(menu, text, checked, callback):
    action = QAction(text, menu)
    action.setCheckable(True)
    action.setChecked(bool(checked))
    action.toggled.connect(callback)
    menu.addAction(action)
    return action


class StatusMenu(QMenu):
    '''los estados; al elegir uno se llama on_status_selected(estado)'''
    NAME = 'Status Menu'
    DESCRIPTION = 'A menu to select the status'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, on_status_selected, parent=None, statuses=None):
        QMenu.__init__(self, parent)
        self.on_status_selected = on_status_selected
        self.status = {}
        for stat in statuses or e3.status.ORDERED:
            text = _('Invisible') if stat == e3.status.OFFLINE else \
                e3.status.STATUS[stat]
            self.status[stat] = _action(
                self, text, lambda stat=stat: self.on_status_selected(stat),
                utils.status_icon(stat))


class MainMenu(QMenuBar):
    '''menú de la ventana principal: Archivo, Acciones, Opciones, Ayuda'''
    NAME = 'Main Menu'
    DESCRIPTION = 'The Main Menu of the main window'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, handlers, session):
        QMenuBar.__init__(self)
        self.session = session
        self._build_file(handlers.file_handler)
        self._build_actions(handlers.actions_handler)
        self._build_options(handlers.options_handler, session.config)
        self._build_help(handlers.help_handler)

    def _build_file(self, handler):
        menu = self.addMenu(_('_File').replace('_', '&'))
        if self.session.session_has_service(e3.Session.SERVICE_STATUS):
            status = StatusMenu(handler.on_status_selected, menu,
                                getattr(self.session, 'STATUSES', None))
            status.setTitle(_('Status'))
            menu.addMenu(status)
        self.disconnect_action = _action(
            menu, _('Disconnect'), handler.on_disconnect_selected,
            _std_icon(QStyle.SP_DialogCancelButton), 'Ctrl+D')
        menu.addSeparator()
        self.quit_action = _action(
            menu, _('Quit'), handler.on_quit_selected,
            _std_icon(QStyle.SP_DialogCloseButton), 'Ctrl+Q')

    def _build_actions(self, handler):
        menu = self.addMenu(_('_Actions').replace('_', '&'))
        if self.session.session_has_service(
                e3.Session.SERVICE_CONTACT_MANAGING):
            _action(menu, _('Add contact...'),
                    handler.contact_handler.on_add_contact_selected,
                    _std_icon(QStyle.SP_FileDialogNewFolder), 'Ctrl+N')
            menu.addSeparator()
        ContactMenu = extension.get_default('menu contact')
        contact = ContactMenu(handler.contact_handler, self.session, menu)
        contact.setTitle(_('_Contact').replace('_', '&'))
        contact.setIcon(utils.icon(gui.theme.image_theme.chat))
        menu.addMenu(contact)
        self.contact_menu = contact

        if self.session.session_has_service(
                e3.Session.SERVICE_GROUP_MANAGING):
            GroupMenu = extension.get_default('menu group')
            group = GroupMenu(handler.group_handler, menu)
            group.setTitle(_('_Group').replace('_', '&'))
            group.setIcon(utils.icon(gui.theme.image_theme.group_chat))
            menu.addMenu(group)

        AccountMenu = extension.get_default('menu account')
        account = AccountMenu(handler.my_account_handler, menu)
        account.setTitle(_('_Profile').replace('_', '&'))
        account.setIcon(utils.icon(gui.theme.image_theme.chat))
        menu.addMenu(account)

        if callable(getattr(self.session, 'create_group', None)):
            menu.addSeparator()
            _action(menu, _('New group...'), self._on_new_group,
                    utils.icon(gui.theme.image_theme.group_chat), 'Ctrl+G')

        if callable(getattr(self.session, 'join_room', None)):
            menu.addSeparator()
            _action(menu, _('Join group chat...'),
                    handler.on_join_room_selected,
                    utils.icon(gui.theme.image_theme.group_chat))

    def _build_options(self, handler, config):
        menu = self.addMenu(_('_Options').replace('_', '&'))
        order = QActionGroup(menu)
        self.by_status = _check(menu, _('Order by _status').replace('_', '&'),
                                not config.b_order_by_group,
                                handler.on_order_by_status_toggled)
        self.by_group = _check(menu, _('Order by _group').replace('_', '&'),
                               config.b_order_by_group,
                               handler.on_order_by_group_toggled)
        order.addAction(self.by_status)
        order.addAction(self.by_group)
        menu.addSeparator()

        show = menu.addMenu(_('Show...'))
        _check(show, _('Show _offline contacts').replace('_', '&'),
               config.b_show_offline, handler.on_show_offline_toggled)
        _check(show, _('Show _blocked contacts').replace('_', '&'),
               config.b_show_blocked, handler.on_show_blocked_toggled)
        _check(show, _('Show _empty groups').replace('_', '&'),
               config.b_show_empty_groups,
               handler.on_show_empty_groups_toggled)
        _check(menu, _('Sort contacts by _name').replace('_', '&'),
               config.b_order_by_name, handler.on_order_by_name_toggled)
        _check(menu, _('G_roup offline contacts').replace('_', '&'),
               config.b_group_offline, handler.on_group_offline_toggled)
        menu.addSeparator()
        _action(menu, _('Preferences'), handler.on_preferences_selected,
                _std_icon(QStyle.SP_FileDialogDetailedView))

    def _build_help(self, handler):
        menu = self.addMenu(_('_Help').replace('_', '&'))
        _action(menu, _('_Website').replace('_', '&'),
                handler.on_website_selected,
                _std_icon(QStyle.SP_DirHomeIcon))
        _action(menu, _('About'), handler.on_about_selected,
                _std_icon(QStyle.SP_MessageBoxInformation))
        _action(menu, _('Debug'), handler.on_debug_selected)
        menu.addSeparator()
        _action(menu, _('Check for updates'),
                handler.on_check_update_selected,
                _std_icon(QStyle.SP_BrowserReload))

    def _on_new_group(self):
        from .NewGroupDialog import NewGroupDialog
        window = self.window()
        main = self.parentWidget()
        while main is not None and \
                not hasattr(main, 'on_new_conversation_requested'):
            main = main.parentWidget()

        def open_room(room):
            if main is not None:
                try:
                    main.on_new_conversation_requested(room)
                except RuntimeError:
                    pass       # ya se cerró la ventana

        dialog = NewGroupDialog(self.session, open_room, window)
        dialog.show()
        dialog.name.setFocus()

    def set_accels(self, *args):
        '''los atajos ya van en las opciones del menú'''
        pass

    def remove_subscriptions(self):
        pass


class ContactMenu(QMenu):
    '''opciones de un contacto (o de una sala XMPP de la lista)'''
    NAME = 'Contact Menu'
    DESCRIPTION = 'The menu that displays contact options'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, handler, session, parent=None):
        QMenu.__init__(self, parent)
        self.handler = handler
        self.session = session
        self._room = None
        self._contact_actions = []
        has = session.session_has_service
        Session = e3.Session

        def add(text, callback, icon=None):
            action = _action(self, text, callback, icon)
            self._contact_actions.append(action)
            return action

        def separator():
            self._contact_actions.append(self.addSeparator())

        if has(Session.SERVICE_CONTACT_MANAGING) and \
                getattr(session, 'contact_menu_add', True):
            add(_('Add'), handler.on_add_contact_selected,
                _std_icon(QStyle.SP_FileDialogNewFolder))
        self.block = self.unblock = None
        if has(Session.SERVICE_CONTACT_BLOCK):
            self.block = add(_('Block'), handler.on_block_contact_selected,
                             _std_icon(QStyle.SP_DialogCancelButton))
            self.unblock = add(_('Unblock'),
                               handler.on_unblock_contact_selected,
                               _std_icon(QStyle.SP_DialogApplyButton))
        if has(Session.SERVICE_CONTACT_MANAGING):
            add(_('Remove'), handler.on_remove_contact_selected,
                _std_icon(QStyle.SP_TrashIcon))
            separator()
        if has(Session.SERVICE_CONTACT_ALIAS):
            add(_('Set alias'), handler.on_set_alias_contact_selected)
        add(_('View information'), handler.on_view_information_selected,
            _std_icon(QStyle.SP_FileDialogInfoView))
        separator()

        self.move_menu = self.copy_menu = self.remove_menu = None
        if has(Session.SERVICE_GROUP_MANAGING):
            self.move_menu = QMenu(_('Move to group'), self)
            self.copy_menu = QMenu(_('Copy to group'), self)
            self.remove_menu = QMenu(_('Remove from group'), self)
            for submenu in (self.move_menu, self.copy_menu,
                            self.remove_menu):
                self._contact_actions.append(self.addMenu(submenu))
            separator()
            self.aboutToShow.connect(self.update_submenus)

        copy = QMenu(_('Copy contact information'), self)
        _action(copy, _('Nickname'), self.on_copy_nick_to_clipboard,
                utils.icon(gui.theme.image_theme.user))
        # en Telegram la cuenta es el ID y no hay mensaje personal
        account_is_id = getattr(session, 'account_is_id', False)
        if not account_is_id:
            _action(copy, _('Personal message'),
                    self.on_copy_message_to_clipboard)
        _action(copy, _('ID') if account_is_id else _('Email address'),
                self.on_copy_account_to_clipboard,
                utils.icon(gui.theme.image_theme.email))
        self._contact_actions.append(self.addMenu(copy))

        if getattr(session, 'logger', None) is not None:
            add(_('Delete saved conversations'), self._on_delete_history,
                _std_icon(QStyle.SP_TrashIcon))

        # salas XMPP de la lista de contactos
        self.room_join = _action(self, _('Join room'), self._on_room_join)
        self.room_keep = _action(self, _('Keep in contact list'),
                                 lambda: self._on_room_keep(True))
        self.room_unkeep = _action(self, _('Remove from contact list'),
                                   lambda: self._on_room_keep(False))
        self.room_copy = _action(self, _('Copy room address'),
                                 self.on_copy_account_to_clipboard)
        self._room_actions = [self.room_join, self.room_keep,
                              self.room_unkeep, self.room_copy]
        for action in self._room_actions:
            action.setVisible(False)

    def set_contact(self, contact):
        '''muestra las opciones de contacto o las de sala'''
        is_room = bool(contact is not None and
                       hasattr(self.session, 'is_muc_listed_room') and
                       self.session.is_muc_listed_room(contact.account))
        self._room = contact.account if is_room else None
        for action in self._contact_actions:
            action.setVisible(not is_room)
        for action in self._room_actions:
            action.setVisible(is_room)
        if is_room:
            kept = self.session.is_muc_room_kept(contact.account)
            self.room_keep.setVisible(not kept)
            self.room_unkeep.setVisible(kept)
            self.room_join.setVisible(
                not self.session.is_muc_room_joined(contact.account))
        else:
            if contact is not None and contact.blocked:
                self.set_blocked()
            else:
                self.set_unblocked()

    def set_blocked(self):
        if self.block is not None and self._room is None:
            self.block.setVisible(False)
            self.unblock.setVisible(True)

    def set_unblocked(self):
        if self.block is not None and self._room is None:
            self.block.setVisible(True)
            self.unblock.setVisible(False)

    def update_submenus(self):
        '''llena Mover/Copiar/Quitar de grupo con los grupos'''
        if self.move_menu is None:
            return
        for submenu in (self.move_menu, self.copy_menu, self.remove_menu):
            submenu.clear()
        if not self.handler.is_by_group_view():
            for submenu in (self.move_menu, self.copy_menu,
                            self.remove_menu):
                submenu.setEnabled(False)
            return
        all_groups = self.handler.get_all_groups() or {}
        contact_groups = self.handler.get_contact_groups() or []
        in_some_group = False
        for key, group in sorted(all_groups.items(),
                                 key=lambda item: item[1].name.lower()):
            if key not in contact_groups:
                _action(self.move_menu, group.name,
                        lambda group=group:
                        self.handler.on_move_to_group_selected(group))
                _action(self.copy_menu, group.name,
                        lambda group=group:
                        self.handler.on_copy_to_group_selected(group))
            else:
                in_some_group = True
                _action(self.remove_menu, group.name,
                        lambda group=group:
                        self.handler.on_remove_from_group_selected(group))
        self.move_menu.setEnabled(not self.move_menu.isEmpty())
        self.copy_menu.setEnabled(in_some_group and
                                  not self.copy_menu.isEmpty())
        self.remove_menu.setEnabled(in_some_group)

    def popup(self, *args):
        '''muestra el menú donde está el ratón'''
        self.update_submenus()
        QMenu.popup(self, QCursor.pos())

    def _selected(self):
        return self.handler.contact_list.get_contact_selected()

    def _on_delete_history(self):
        contact = self._selected()
        if contact is None:
            return
        name = contact.display_name or contact.account
        from gui.base import stock

        def answer(response, *args):
            if response == stock.YES:
                self.session.logger.delete_chats(contact.account, None)

        extension.get_default('dialog').yes_no(
            _('Delete the conversations with %s saved on this computer?')
            % name + '\n\n' + _('This cannot be undone.'), answer)

    def _on_room_join(self):
        if self._room:
            self.session.join_listed_room(self._room)

    def _on_room_keep(self, keep):
        if self._room:
            self.session.keep_muc_room(self._room, keep)

    def on_copy_account_to_clipboard(self):
        contact = self._selected()
        if contact:
            utils.set_clipboard(contact.account)

    def on_copy_nick_to_clipboard(self):
        contact = self._selected()
        if contact:
            utils.set_clipboard(contact.nick)

    def on_copy_message_to_clipboard(self):
        contact = self._selected()
        if contact:
            utils.set_clipboard(contact.message)

    def show_all(self):
        pass


class GroupMenu(QMenu):
    '''opciones de un grupo'''
    NAME = 'Group Menu'
    DESCRIPTION = 'The menu that displays all the group options'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, handler, parent=None):
        QMenu.__init__(self, parent)
        self.handler = handler
        _action(self, _('Add'), handler.on_add_group_selected,
                _std_icon(QStyle.SP_FileDialogNewFolder))
        _action(self, _('Remove'), handler.on_remove_group_selected,
                _std_icon(QStyle.SP_TrashIcon))
        _action(self, _('Rename'), handler.on_rename_group_selected)
        self.set_favorite = _action(
            self, _('Set as favorite'), self.on_favorite_group_selected,
            utils.icon(gui.theme.image_theme.favorite))
        self.unset_favorite = _action(
            self, _('Unset as favorite'),
            self.on_unset_favorite_group_selected)
        self.aboutToShow.connect(self.update_items)
        self.update_items()

    def update_items(self):
        favorite = self.handler.contact_list.is_favorite_group_selected()
        self.set_favorite.setVisible(not favorite)
        self.unset_favorite.setVisible(favorite)

    def on_favorite_group_selected(self):
        if self.handler.is_by_group_view():
            self.handler.on_favorite_group_selected()

    def on_unset_favorite_group_selected(self):
        if self.handler.is_by_group_view():
            self.handler.on_unset_favorite_group_selected()

    def popup(self, *args):
        self.update_items()
        QMenu.popup(self, QCursor.pos())

    def show_all(self):
        pass


class AccountMenu(QMenu):
    '''opciones de la cuenta propia'''
    NAME = 'Account Menu'
    DESCRIPTION = 'The menu that displays the account options'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, handler, parent=None):
        QMenu.__init__(self, parent)
        _action(self, _('Change profile'), handler.change_profile)
