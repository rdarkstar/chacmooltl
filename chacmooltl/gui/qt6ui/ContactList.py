# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Lista de contactos en Qt.

En lugar de agregar y quitar filas una por una (como la de GTK), cada
cambio pide redibujar la lista completa a partir de los datos de la sesión
(session.contacts y session.groups). Los cambios que llegan juntos se
agrupan en un solo redibujo, y se conservan los grupos abiertos o
cerrados, la selección y la posición de la barra de desplazamiento.
'''

import os
import logging
from functools import cmp_to_key

from PySide6.QtCore import Qt, QTimer, QSize, QRect
from PySide6.QtGui import (QStandardItemModel, QStandardItem, QTextDocument,
                           QAbstractTextDocumentLayout, QPalette)
from PySide6.QtWidgets import (QTreeView, QStyledItemDelegate, QStyle,
                               QAbstractItemView, QStyleOptionViewItem,
                               QApplication)

import e3
import gui
from e3.py3compat import cmp

from . import utils

log = logging.getLogger('qt6ui.ContactList')

ROLE_OBJECT = Qt.UserRole + 1    # e3.Contact o e3.Group
ROLE_HTML = Qt.UserRole + 2      # nombre con formato (HTML)
ROLE_SPECIAL = Qt.UserRole + 3   # grupo especial (Sin grupo, En línea...)
ROLE_KEY = Qt.UserRole + 4       # identificador estable para la selección

PADDING = 3


class ContactDelegate(QStyledItemDelegate):
    '''dibuja cada fila: foto, nombre con formato y emoticonos, ícono de
    estado'''

    def __init__(self, contact_list):
        QStyledItemDelegate.__init__(self, contact_list)
        self.contact_list = contact_list
        self._pictures = {}

    def clear_cache(self):
        self._pictures = {}

    def _picture(self, contact, size):
        path = utils.strip_file_uri(contact.picture or '')
        try:
            mtime = os.path.getmtime(path) if path else 0
        except OSError:
            mtime = 0
        key = (path, mtime, size, bool(contact.blocked))
        pix = self._pictures.get(key)
        if pix is None:
            pix = utils.avatar_pixmap(path, size, bool(contact.blocked))
            self._pictures[key] = pix
        return pix

    def _document(self, html, width, selected, palette, rtl=False):
        if rtl:
            # de derecha a izquierda: el texto pegado a la derecha, y cada
            # nombre en la dirección de sus letras
            html = '<div dir="%s" align="right">%s</div>' % (
                utils.html_direction(html, 'rtl'), html)
        doc = QTextDocument()
        doc.setDocumentMargin(0)
        color = palette.color(QPalette.HighlightedText if selected
                              else QPalette.Text)
        doc.setDefaultStyleSheet('body { color: %s; }' % color.name())
        doc.setHtml('<body>%s</body>' % html)
        doc.setTextWidth(max(width, 10))
        return doc

    def _layout(self, option, index):
        '''(rectángulo de la foto, del texto y del ícono de estado)'''
        obj = index.data(ROLE_OBJECT)
        rect = option.rect
        is_contact = isinstance(obj, e3.Contact)
        size = self.contact_list.avatar_size if is_contact else 0
        x = rect.x() + PADDING
        picture = QRect(x, rect.y() + (rect.height() - size) // 2, size, size)
        if size:
            x += size + 6
        status_size = 16 if is_contact else 0
        right = rect.right() - PADDING
        status = QRect(right - status_size,
                       rect.y() + (rect.height() - status_size) // 2,
                       status_size, status_size)
        if status_size:
            right -= status_size + 4
        text = QRect(x, rect.y(), max(right - x, 10), rect.height())
        if option.direction == Qt.RightToLeft:
            # al revés: la foto a la derecha y el estado a la izquierda
            picture, text, status = [
                QStyle.visualRect(Qt.RightToLeft, rect, part)
                for part in (picture, text, status)]
        return picture, text, status

    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        html = opt.text
        opt.text = ''
        opt.icon = type(opt.icon)()
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)

        obj = index.data(ROLE_OBJECT)
        html = index.data(ROLE_HTML) or ''
        picture, text, status = self._layout(option, index)
        selected = bool(option.state & QStyle.State_Selected)

        painter.save()
        if isinstance(obj, e3.Contact):
            painter.drawPixmap(picture, self._picture(
                obj, self.contact_list.avatar_size))
            icon = utils.status_icon(obj.status)
            icon.paint(painter, status)
            if obj.status == e3.status.OFFLINE:
                painter.setOpacity(0.6)

        doc = self._document(html, text.width(), selected, option.palette,
                             option.direction == Qt.RightToLeft)
        top = text.y() + max(0, (text.height() - doc.size().height()) / 2)
        painter.translate(text.x(), top)
        painter.setClipRect(0, 0, text.width(), text.height())
        context = QAbstractTextDocumentLayout.PaintContext()
        doc.documentLayout().draw(painter, context)
        painter.restore()

    def sizeHint(self, option, index):
        obj = index.data(ROLE_OBJECT)
        html = index.data(ROLE_HTML) or ''
        width = max(self.contact_list.viewport().width() - 60, 50)
        doc = self._document(html, width, False, option.palette)
        height = int(doc.size().height()) + 2 * PADDING
        if isinstance(obj, e3.Contact):
            height = max(height, self.contact_list.avatar_size + 2 * PADDING)
        return QSize(width, max(height, 20))


class ContactList(gui.ContactList, QTreeView):
    '''la lista de contactos de la ventana principal'''
    NAME = 'Contact List'
    DESCRIPTION = 'The widget that displays the contact list on the ' \
                  'main window'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, session):
        self._ready = False
        QTreeView.__init__(self)
        self._model = QStandardItemModel(self)
        self.setModel(self._model)
        self.setHeaderHidden(True)
        self.setIndentation(14)
        self.setUniformRowHeights(False)
        self.setAnimated(True)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.setMouseTracking(True)
        self.delegate = ContactDelegate(self)
        self.setItemDelegate(self.delegate)

        self._rebuild_timer = QTimer(self)
        self._rebuild_timer.setSingleShot(True)
        self._rebuild_timer.setInterval(30)
        self._rebuild_timer.timeout.connect(self._rebuild)
        self._rebuilding = False
        # contactos quitados de la lista (la sesión los sigue teniendo)
        self._removed = set()

        self.avatar_size = 32
        gui.ContactList.__init__(self, session)

        if self.session.config.d_weights is None:
            self.session.config.d_weights = {}

        self.contact_handler = gui.base.ContactHandler(session, self)
        self.group_handler = gui.base.GroupHandler(session, self)

        self.activated.connect(self._on_activated)
        self.expanded.connect(self._on_expanded)
        self.collapsed.connect(self._on_collapsed)
        self.customContextMenuRequested.connect(self._on_context_menu)

        self._ready = True
        self.schedule_rebuild()

    # --- redibujo ---

    def schedule_rebuild(self):
        '''pide redibujar la lista (los pedidos seguidos se juntan)'''
        if hasattr(self, '_rebuild_timer'):
            self._rebuild_timer.start()

    def _weight(self, key):
        try:
            return int(self.session.config.d_weights.get(key, 0))
        except (ValueError, AttributeError):
            return 0

    def _contact_visible(self, contact):
        if contact.account in self._removed:
            return False
        if self._filter_text:
            text = '\n'.join((contact.account, contact.alias or '',
                              contact.nick or '', contact.message or ''))
            return self._filter_text in text.lower()
        if not self.show_offline and contact.status == e3.status.OFFLINE:
            return False
        if not self.show_blocked and contact.blocked:
            return False
        return True

    def _sort_contacts(self, contacts):
        return sorted(contacts, key=cmp_to_key(
            lambda a, b: self.compare_contacts(
                a, b, self._weight(a.account), self._weight(b.account))))

    def _structure(self):
        '''[(grupo, especial, [contactos])] en el orden en que se muestran'''
        contacts = [contact for contact in self.contacts.contacts.values()
                    if contact.account not in self._removed]
        offline = e3.status.OFFLINE
        result = []
        self.online_group = self.no_group = self.offline_group = None

        def offline_group():
            self.offline_group = e3.Group(_('Offline'), identifier='1',
                                          type_=e3.Group.OFFLINE)
            return self.offline_group

        to_offline = []
        if self.order_by_status:
            # las salas (XMPP) y los grupos y canales (Telegram) van en su
            # propio grupo, para no mezclarse con las personas conectadas
            is_room = getattr(self.session, 'is_muc_listed_room', None)
            rooms_by_group = {}
            online = []
            for contact in contacts:
                if is_room is not None and is_room(contact.account):
                    listed = [name for name in contact.groups
                              if name in self.groups]
                    if listed:
                        rooms_by_group.setdefault(listed[0], []).append(
                            contact)
                    continue
                if self.group_offline and contact.status == offline:
                    to_offline.append(contact)
                else:
                    online.append(contact)
            self.online_group = e3.Group(_('Online'), identifier='0',
                                         type_=e3.Group.ONLINE)
            result.append((self.online_group, True, online))
            for name in sorted(rooms_by_group):
                result.append((self.groups[name], False,
                               rooms_by_group[name]))
        else:
            grouped = set()
            groups = list(self.groups.values())
            groups.sort(key=cmp_to_key(lambda a, b: self.compare_groups(
                a, b, self._weight(a.identifier), self._weight(b.identifier))))
            by_account = self.contacts.contacts
            for group in groups:
                members = []
                for account in group.contacts:
                    contact = by_account.get(account)
                    if contact is None or account in self._removed:
                        continue
                    grouped.add(account)
                    if self.group_offline and contact.status == offline:
                        to_offline.append(contact)
                    else:
                        members.append(contact)
                result.append((group, False, members))
            is_room = getattr(self.session, 'is_muc_listed_room', None)
            no_group = [contact for contact in contacts
                        if contact.account not in grouped and not
                        (is_room is not None and is_room(contact.account))]
            if no_group:
                self.no_group = e3.Group(_('No group'), identifier='0',
                                         type_=e3.Group.NONE)
                remaining = []
                for contact in no_group:
                    if self.group_offline and contact.status == offline:
                        to_offline.append(contact)
                    else:
                        remaining.append(contact)
                result.append((self.no_group, True, remaining))

        if self.group_offline and to_offline:
            # un contacto en varios grupos sale una sola vez
            seen = set()
            unique = []
            for contact in to_offline:
                if contact.account not in seen:
                    seen.add(contact.account)
                    unique.append(contact)
            result.append((offline_group(), True, unique))
        return result

    def _key(self, obj):
        if isinstance(obj, e3.Contact):
            return 'c:' + obj.account
        return 'g:%s:%s' % (obj.type, obj.identifier)

    def _rebuild(self):
        '''vuelve a llenar el modelo con los datos de la sesión'''
        if not self._ready:
            return
        selected = self._selected_key()
        scroll = self.verticalScrollBar().value()
        self._rebuilding = True
        try:
            self._model.clear()
            root = self._model.invisibleRootItem()
            searching = bool(self._filter_text)
            for group, special, members in self._structure():
                visible = [contact for contact in members
                           if self._contact_visible(contact)]
                if not visible and (searching or not
                                    (self.show_empty_groups and not special)):
                    if not (special and group.type == e3.Group.ONLINE and
                            not searching):
                        continue
                group_item = QStandardItem()
                group_item.setData(group, ROLE_OBJECT)
                group_item.setData(special, ROLE_SPECIAL)
                group_item.setData(self._key(group), ROLE_KEY)
                group_item.setData(utils.markup_to_html(
                    self.format_group(group)), ROLE_HTML)
                for contact in self._sort_contacts(visible):
                    item = QStandardItem()
                    item.setData(contact, ROLE_OBJECT)
                    item.setData(False, ROLE_SPECIAL)
                    item.setData(self._key(contact), ROLE_KEY)
                    item.setData(utils.markup_to_html(
                        self.format_nick(contact)), ROLE_HTML)
                    item.setToolTip(self._tooltip(contact))
                    group_item.appendRow(item)
                root.appendRow(group_item)
                index = group_item.index()
                if searching:
                    self.setExpanded(index, True)
                else:
                    self.setExpanded(index,
                                     self.group_state.get(group.name, True))
            self._select_key(selected)
        finally:
            self._rebuilding = False
        self.verticalScrollBar().setValue(scroll)

    def _tooltip(self, contact):
        lines = ['<b>%s</b>' % utils.escape(contact.display_name),
                 utils.escape(contact.account),
                 utils.escape(e3.status.STATUS.get(contact.status, ''))]
        message = contact.media or contact.message
        if message:
            lines.append('<i>%s</i>' % utils.escape(message))
        if contact.blocked:
            lines.append(utils.escape(_('Blocked')))
        return '<br>'.join(lines)

    # --- selección ---

    def _selected_index(self):
        indexes = self.selectionModel().selectedIndexes() \
            if self.selectionModel() else []
        return indexes[0] if indexes else None

    def _selected_key(self):
        index = self._selected_index()
        return index.data(ROLE_KEY) if index is not None else None

    def _select_key(self, key):
        if not key:
            return
        for row in range(self._model.rowCount()):
            group_item = self._model.item(row)
            if group_item.data(ROLE_KEY) == key:
                self.setCurrentIndex(group_item.index())
                return
            for child in range(group_item.rowCount()):
                item = group_item.child(child)
                if item.data(ROLE_KEY) == key:
                    self.setCurrentIndex(item.index())
                    return

    def _selected_object(self):
        index = self._selected_index()
        return (index.data(ROLE_OBJECT), index) if index is not None \
            else (None, None)

    def is_group_selected(self):
        obj, index = self._selected_object()
        return isinstance(obj, e3.Group) and not index.data(ROLE_SPECIAL)

    def is_contact_selected(self):
        obj, index = self._selected_object()
        return isinstance(obj, e3.Contact)

    def get_group_selected(self):
        obj, index = self._selected_object()
        if isinstance(obj, e3.Group) and not index.data(ROLE_SPECIAL):
            return obj
        return None

    def get_contact_selected(self):
        obj, index = self._selected_object()
        return obj if isinstance(obj, e3.Contact) else None

    def get_contact_selected_group(self):
        obj, index = self._selected_object()
        if isinstance(obj, e3.Contact) and index.parent().isValid():
            return index.parent().data(ROLE_OBJECT)
        return None

    def select_top_contact(self):
        for row in range(self._model.rowCount()):
            group_item = self._model.item(row)
            if group_item.rowCount():
                self.setCurrentIndex(group_item.child(0).index())
                return

    def open_conversation(self, *args):
        contact = self.get_contact_selected()
        if contact:
            self.contact_selected.emit(contact)

    # --- eventos de la vista ---

    def _on_activated(self, index):
        obj = index.data(ROLE_OBJECT)
        if isinstance(obj, e3.Contact):
            self.contact_selected.emit(obj)
        elif isinstance(obj, e3.Group):
            if not index.data(ROLE_SPECIAL):
                self.group_selected.emit(obj)
            self.setExpanded(index, not self.isExpanded(index))

    def _on_expanded(self, index):
        if self._rebuilding:
            return
        obj = index.data(ROLE_OBJECT)
        if isinstance(obj, e3.Group):
            self.on_group_expanded(obj)

    def _on_collapsed(self, index):
        if self._rebuilding:
            return
        obj = index.data(ROLE_OBJECT)
        if isinstance(obj, e3.Group):
            self.group_state[obj.name] = False
            self.session.config.d_group_state[obj.name] = '0'

    def _on_context_menu(self, pos):
        index = self.indexAt(pos)
        if not index.isValid():
            return
        self.setCurrentIndex(index)
        obj = index.data(ROLE_OBJECT)
        if isinstance(obj, e3.Contact):
            self.contact_menu_selected.emit(obj)
        elif isinstance(obj, e3.Group) and not index.data(ROLE_SPECIAL):
            self.group_menu_selected.emit(obj)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Delete:
            if self.is_contact_selected():
                self.contact_handler.on_remove_contact_selected()
                return
            if self.is_group_selected() and \
                    self.group_handler.is_by_group_view():
                self.group_handler.on_remove_group_selected()
                return
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            index = self.currentIndex()
            if index.isValid():
                self._on_activated(index)
                return
        QTreeView.keyPressEvent(self, event)

    def resizeEvent(self, event):
        QTreeView.resizeEvent(self, event)
        # el alto de las filas depende del ancho (texto en varias líneas)
        self.scheduleDelayedItemsLayout()

    # --- búsqueda ---

    def expand_groups(self):
        if self.is_searching:
            self.expandAll()

    def un_expand_groups(self):
        self.clearSelection()
        self.schedule_rebuild()

    # --- métodos de gui.ContactList ---

    def escaper(self, text):
        return utils.escape(text)

    def refilter(self):
        self.schedule_rebuild()

    def add_group(self, group, special=False):
        self.schedule_rebuild()

    def remove_group(self, group):
        self.schedule_rebuild()

    def add_contact(self, contact, group=None):
        self._removed.discard(contact.account)
        if group is not None and group.type == e3.Group.STANDARD and \
                contact.account not in group.contacts:
            group.contacts.append(contact.account)
        self.schedule_rebuild()

    def remove_contact(self, contact, group=None):
        if group is None:
            self._removed.add(contact.account)
        elif contact.account in group.contacts:
            group.contacts.remove(contact.account)
        self.schedule_rebuild()

    def clear(self):
        if not getattr(self, '_ready', False):
            return False
        self.schedule_rebuild()
        return True

    def fill(self, clear=True):
        '''la lista se arma sola desde la sesión'''
        self.schedule_rebuild()

    def update_contact(self, contact):
        self.schedule_rebuild()

    def update_group(self, group):
        self.schedule_rebuild()

    def update_format_nick(self):
        self.schedule_rebuild()

    def update_format_group(self):
        self.schedule_rebuild()

    def set_avatar_size(self, size):
        self.avatar_size = size
        if hasattr(self, 'delegate'):
            self.delegate.clear_cache()
        self.schedule_rebuild()

    def compare_contacts(self, contact1, contact2, order1=0, order2=0):
        '''el mismo orden que la lista de GTK'''
        override = cmp(order2, order1)
        if override != 0:
            return override
        by_status = cmp(e3.status.ORDERED.index(contact1.status),
                        e3.status.ORDERED.index(contact2.status))
        if self.order_by_name or by_status == 0:
            return cmp(contact1.display_name.lower(),
                       contact2.display_name.lower())
        return by_status

    def compare_groups(self, group1, group2, order1=0, order2=0):
        override = cmp(order2, order1)
        if override != 0:
            return override
        return cmp(group1.name.lower(), group2.name.lower())

    def remove_subscriptions(self):
        gui.ContactList.remove_subscriptions(self)
