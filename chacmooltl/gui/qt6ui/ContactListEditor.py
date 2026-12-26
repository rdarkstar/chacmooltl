# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Editor visual de cómo se ve la lista de contactos (Preferencias →
Ventana principal): qué dato va en cada renglón, con qué estilo y color, y
cómo se ven los grupos, con una vista previa. Por dentro sigue armando el
mismo formato de texto de siempre (nick_template_clist y group_template),
que se puede editar a mano en «Avanzado».'''

import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QComboBox,
                               QToolButton, QCheckBox, QPushButton, QLabel,
                               QFrame, QMenu, QColorDialog, QLineEdit,
                               QSizePolicy)

import e3
import gui

from . import utils

SEPARATOR = u' \u00b7 '
DIM = '#696969'
_OPEN = r'\[\$(b|i|small|COLOR=#[0-9a-fA-F]{6})\]'
_ITEM_RE = re.compile(r'^((?:%s)*)\[\$([A-Z_]+)\]((?:\[\$/(?:b|i|small|COLOR)\])*)$'
                      % _OPEN)
_GROUP_RE = re.compile(r'^((?:%s)*)\[\$NAME\](.*?)((?:\[\$/(?:b|i|small|COLOR)\])*)$'
                       % _OPEN)
COUNTERS = {
    'both': ' ([$ONLINE_COUNT]/[$TOTAL_COUNT])',
    'online': ' ([$ONLINE_COUNT])',
    'none': '',
}


def fields():
    '''(clave, nombre) de los datos que puede mostrar un renglón'''
    return [('DISPLAY_NAME', _('Name')),
            ('NICK', _('Nick')),
            ('ACCOUNT', _('Account (@user or phone)')),
            ('MESSAGE', _('Personal message')),
            ('STATUS', _('Status')),
            ('LAST_SEEN', _('Last seen'))]


def _item(field, bold=False, italic=False, small=False, color=None,
          same_line=False):
    return {'field': field, 'bold': bold, 'italic': italic, 'small': small,
            'color': color, 'same_line': same_line}


def presets():
    '''estilos rápidos: (nombre, renglones)'''
    return [
        (_('Classic'), [_item('DISPLAY_NAME'),
                        _item('MESSAGE', small=True, color=DIM)]),
        (_('Compact'), [_item('DISPLAY_NAME'),
                        _item('MESSAGE', small=True, color=DIM,
                              same_line=True)]),
        (_('Telegram'), [_item('DISPLAY_NAME', bold=True),
                         _item('LAST_SEEN', small=True, color=DIM)]),
        (_('Detailed'), [_item('DISPLAY_NAME', bold=True),
                         _item('ACCOUNT', small=True, color=DIM,
                               same_line=True),
                         _item('MESSAGE', small=True, italic=True,
                               color=DIM)]),
    ]


def _styles(opens):
    style = {'bold': False, 'italic': False, 'small': False, 'color': None}
    for tag in re.findall(_OPEN, opens):
        if tag == 'b':
            style['bold'] = True
        elif tag == 'i':
            style['italic'] = True
        elif tag == 'small':
            style['small'] = True
        else:
            style['color'] = tag.split('=', 1)[1]
    return style


def _wrap(style, text):
    opens, closes = [], []
    for key, tag in (('bold', 'b'), ('italic', 'i'), ('small', 'small')):
        if style.get(key):
            opens.append('[$%s]' % tag)
            closes.insert(0, '[$/%s]' % tag)
    if style.get('color'):
        opens.append('[$COLOR=%s]' % style['color'])
        closes.insert(0, '[$/COLOR]')
    return ''.join(opens) + text + ''.join(closes)


def parse_nick(template):
    '''renglones de un formato de contacto, o None si tiene algo que el
    editor no sabe mostrar (entonces se edita a mano)'''
    known = set(key for key, _name in fields())
    items = []
    for line_index, line in enumerate((template or '').split('[$NL]')):
        for part_index, part in enumerate(line.split(SEPARATOR)):
            match = _ITEM_RE.match(part)
            if not match or match.group(3) not in known:
                return None
            style = _styles(match.group(1))
            expected = _wrap(style, '[$%s]' % match.group(3))
            if expected != part:
                return None
            items.append(_item(match.group(3), style['bold'],
                               style['italic'], style['small'],
                               style['color'], part_index > 0))
    return items or None


def build_nick(items):
    parts = []
    for index, item in enumerate(items):
        if index:
            parts.append(SEPARATOR if item.get('same_line') else '[$NL]')
        parts.append(_wrap(item, '[$%s]' % item['field']))
    return ''.join(parts)


def parse_group(template):
    match = _GROUP_RE.match(template or '')
    if not match:
        return None
    counter = [key for key, text in COUNTERS.items()
               if text == match.group(3)]
    style = _styles(match.group(1))
    if not counter or _wrap(style, '[$NAME]' + match.group(3)) != template:
        return None
    style['counter'] = counter[0]
    return style


def build_group(style):
    return _wrap(style, '[$NAME]' + COUNTERS.get(style.get('counter'), ''))


def _color_icon(color):
    pixmap = QPixmap(16, 16)
    pixmap.fill(QColor(color) if color else Qt.transparent)
    if not color:
        from PySide6.QtGui import QPainter
        painter = QPainter(pixmap)
        painter.drawRect(0, 0, 15, 15)
        painter.drawLine(0, 15, 15, 0)
        painter.end()
    return QIcon(pixmap)


class _ColorButton(QToolButton):
    '''cuadrito de color: «elegir color...» o «color del tema»'''

    def __init__(self, color, changed, parent=None):
        QToolButton.__init__(self, parent)
        self.color = color
        self.changed = changed
        self.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(self)
        menu.addAction(_('Choose color...')).triggered.connect(self._choose)
        menu.addAction(_('Theme color')).triggered.connect(
            lambda: self._set(None))
        self.setMenu(menu)
        self._update()

    def _choose(self):
        color = QColorDialog.getColor(QColor(self.color or '#000000'),
                                      self.window(), _('Choose color'))
        if color.isValid():
            self._set(color.name())

    def _set(self, color):
        self.color = color
        self._update()
        self.changed()

    def _update(self):
        self.setIcon(_color_icon(self.color))
        self.setToolTip(_('Color: %s') % self.color if self.color
                        else _('Theme color'))


class _ItemRow(QWidget):
    '''un renglón: dato, negrita, cursiva, chico, color, en la misma
    línea, y flechas para moverlo'''

    def __init__(self, editor, item):
        QWidget.__init__(self)
        self.editor = editor
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        self.same_line = QCheckBox(_('same line'))
        self.same_line.setToolTip(_('Show it next to the previous one'))
        self.same_line.setChecked(bool(item.get('same_line')))
        self.field = QComboBox()
        for key, name in fields():
            self.field.addItem(name, key)
        self.field.setCurrentIndex(max(0, self.field.findData(item['field'])))
        self.bold = self._toggle('B', _('Bold'), item.get('bold'))
        font = self.bold.font()
        font.setBold(True)
        self.bold.setFont(font)
        self.italic = self._toggle('I', _('Italic'), item.get('italic'))
        font = self.italic.font()
        font.setItalic(True)
        self.italic.setFont(font)
        self.small = self._toggle('a', _('Small'), item.get('small'))
        self.color = _ColorButton(item.get('color'), editor.changed, self)
        up = self._button('go-up', u'\u25b2', _('Move up'),
                          lambda: editor.move(self, -1))
        down = self._button('go-down', u'\u25bc', _('Move down'),
                            lambda: editor.move(self, 1))
        remove = self._button('list-remove', u'\u2715', _('Remove'),
                              lambda: editor.remove(self))
        self.field.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        layout.addWidget(self.field)
        for widget in (self.bold, self.italic, self.small, self.color,
                       self.same_line, up, down, remove):
            layout.addWidget(widget)
        layout.addStretch(1)
        self.field.currentIndexChanged.connect(editor.changed)
        self.same_line.toggled.connect(editor.changed)

    def _toggle(self, text, tip, checked):
        button = QToolButton()
        button.setText(text)
        button.setToolTip(tip)
        button.setCheckable(True)
        button.setChecked(bool(checked))
        button.setAutoRaise(True)
        button.setFixedWidth(26)
        button.toggled.connect(self.editor.changed)
        return button

    def _button(self, icon_name, fallback, tip, callback):
        button = QToolButton()
        icon = QIcon.fromTheme(icon_name)
        if icon.isNull():
            button.setText(fallback)
        else:
            button.setIcon(icon)
        button.setToolTip(tip)
        button.setAutoRaise(True)
        button.clicked.connect(callback)
        return button

    def item(self):
        return _item(self.field.currentData(), self.bold.isChecked(),
                     self.italic.isChecked(), self.small.isChecked(),
                     self.color.color, self.same_line.isChecked())


class _Preview(QFrame):
    '''contactos de ejemplo dibujados con el formato elegido'''

    def __init__(self, session):
        QFrame.__init__(self)
        self.session = session
        self.setFrameShape(QFrame.StyledPanel)
        self.setAutoFillBackground(True)
        self.setBackgroundRole(self.backgroundRole().Base)
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(6, 6, 6, 6)
        self.layout_.setSpacing(4)

    @staticmethod
    def samples():
        return [
            (e3.status.ONLINE, {'DISPLAY_NAME': u'Ana López',
                                'NICK': u'Ana', 'ACCOUNT': '@ana_lopez',
                                'MESSAGE': _('Merry Christmas :)'),
                                'LAST_SEEN': _('online')}),
            (e3.status.BUSY, {'DISPLAY_NAME': 'Beto', 'NICK': 'Beto',
                              'ACCOUNT': '+52 55 1234 5678',
                              'MESSAGE': _('At work'),
                              'LAST_SEEN': _('online')}),
            (e3.status.OFFLINE, {'DISPLAY_NAME': '@carla_mx',
                                 'NICK': 'Carla', 'ACCOUNT': '@carla_mx',
                                 'MESSAGE': '',
                                 'LAST_SEEN': _('last seen %s') %
                                 _('yesterday at %s') % '22:10'})]

    def update_preview(self, nick_template, group_template):
        from gui.base.ContactList import fill_nick_template
        while self.layout_.count():
            child = self.layout_.takeAt(0)
            if child.widget() is not None:
                child.widget().deleteLater()
        escape = utils.escape

        def tags(text):
            return text.replace('[$', '[ $')
        group = (group_template or '').replace('[$NAME]', _('Friends'))
        group = group.replace('[$ONLINE_COUNT]', '2')
        group = group.replace('[$TOTAL_COUNT]', '3')
        header = QLabel(u'\u25be ' + utils.markup_to_html(group))
        header.setTextFormat(Qt.RichText)
        self.layout_.addWidget(header)
        size = int(self.session.config.get_or_set('i_avatar_size', 32))
        for stat, values in self.samples():
            values = dict(values)
            values['STATUS'] = e3.status.STATUS[stat]
            markup = fill_nick_template(nick_template or '', values, escape,
                                        tags)
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(12, 0, 0, 0)
            picture = QLabel()
            picture.setPixmap(utils.avatar_pixmap(
                gui.theme.image_theme.user, size, False))
            picture.setFixedSize(size, size)
            text = QLabel(utils.markup_to_html(markup))
            text.setTextFormat(Qt.RichText)
            text.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            status = QLabel()
            status.setPixmap(utils.status_icon(stat).pixmap(16, 16))
            if stat == e3.status.OFFLINE:
                text.setEnabled(False)
            line.addWidget(picture)
            line.addWidget(text, 1)
            line.addWidget(status)
            self.layout_.addWidget(row)


class ContactListEditor(QWidget):
    '''el editor completo; escribe en session.config.nick_template_clist y
    session.config.group_template'''

    def __init__(self, session, nick_default, group_default):
        QWidget.__init__(self)
        self.session = session
        self.config = session.config
        self.nick_default = nick_default
        self.group_default = group_default
        self._loading = False
        self.rows = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        quick = QHBoxLayout()
        quick.addWidget(QLabel(_('Quick style:')))
        for name, items in presets():
            button = QPushButton(name)
            button.clicked.connect(
                lambda checked=False, items=items: self.apply_preset(items))
            quick.addWidget(button)
        quick.addStretch(1)
        layout.addLayout(quick)

        left = QVBoxLayout()
        left.addWidget(QLabel('<b>%s</b>' % _('Contacts: what each line '
                                               'shows')))
        self.rows_box = QVBoxLayout()
        self.rows_box.setSpacing(2)
        left.addLayout(self.rows_box)
        add = QPushButton(_('Add line'))
        add.clicked.connect(self.add_row)
        add_row = QHBoxLayout()
        add_row.addWidget(add)
        add_row.addStretch(1)
        left.addLayout(add_row)

        left.addWidget(QLabel('<b>%s</b>' % _('Groups')))
        group_row = QHBoxLayout()
        self.counter = QComboBox()
        self.counter.addItem(_('Name (online/total)'), 'both')
        self.counter.addItem(_('Name (online)'), 'online')
        self.counter.addItem(_('Name only'), 'none')
        self.group_bold = QToolButton()
        self.group_bold.setText('B')
        self.group_bold.setCheckable(True)
        self.group_bold.setAutoRaise(True)
        font = self.group_bold.font()
        font.setBold(True)
        self.group_bold.setFont(font)
        self.group_bold.setToolTip(_('Bold'))
        self.group_color = _ColorButton(None, self.changed, self)
        group_row.addWidget(self.counter)
        group_row.addWidget(self.group_bold)
        group_row.addWidget(self.group_color)
        group_row.addStretch(1)
        left.addLayout(group_row)
        self.counter.currentIndexChanged.connect(self.changed)
        self.group_bold.toggled.connect(self.changed)
        left.addWidget(QLabel('<b>%s</b>' % _('Preview')))
        self.preview = _Preview(session)
        self.preview.setMaximumWidth(360)
        left.addWidget(self.preview)
        layout.addLayout(left)

        self.advanced_button = QToolButton()
        self.advanced_button.setText(_('Advanced: edit the format by hand'))
        self.advanced_button.setCheckable(True)
        self.advanced_button.setAutoRaise(True)
        self.advanced_button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.advanced_button.setArrowType(Qt.RightArrow)
        self.advanced_button.toggled.connect(self._show_advanced)
        layout.addWidget(self.advanced_button)
        self.advanced = QWidget()
        advanced = QVBoxLayout(self.advanced)
        advanced.setContentsMargins(16, 0, 0, 0)
        self.nick_entry = QLineEdit()
        self.group_entry = QLineEdit()
        for label, entry in ((_('Nick format'), self.nick_entry),
                             (_('Group format'), self.group_entry)):
            row = QHBoxLayout()
            row.addWidget(QLabel(label))
            row.addWidget(entry, 1)
            advanced.addLayout(row)
        buttons = QHBoxLayout()
        apply_button = QPushButton(_('Apply'))
        apply_button.clicked.connect(self._apply_advanced)
        reset = QPushButton(_('Reset'))
        reset.clicked.connect(self._reset)
        buttons.addStretch(1)
        buttons.addWidget(reset)
        buttons.addWidget(apply_button)
        advanced.addLayout(buttons)
        note = QLabel(_('Available fields: [$DISPLAY_NAME] [$NICK] '
                        '[$ACCOUNT] [$MESSAGE] [$STATUS] [$LAST_SEEN] '
                        '[$BLOCKED] [$NL] for names, [$NAME] [$ONLINE_COUNT] '
                        '[$TOTAL_COUNT] for groups; format with [$b] '
                        '[$i] [$small] [$COLOR=#rrggbb] and their '
                        'closing tags ([$/b]...).'))
        note.setWordWrap(True)
        note.setEnabled(False)
        advanced.addWidget(note)
        self.nick_entry.returnPressed.connect(self._apply_advanced)
        self.group_entry.returnPressed.connect(self._apply_advanced)
        layout.addWidget(self.advanced)
        self.advanced.hide()

        self.config.subscribe(self._on_avatar_size, 'i_avatar_size')
        self.load()

    # --- cargar y guardar ---

    def load(self):
        nick = self.config.get_or_set('nick_template_clist',
                                      self.nick_default)
        group = self.config.get_or_set('group_template', self.group_default)
        self.nick_entry.setText(nick)
        self.group_entry.setText(group)
        items = parse_nick(nick)
        group_style = parse_group(group)
        self._loading = True
        try:
            for row in list(self.rows):
                self._drop(row)
            for item in items or presets()[0][1]:
                self._append(item)
            style = group_style or parse_group(self.group_default)
            self.counter.setCurrentIndex(
                max(0, self.counter.findData(style.get('counter'))))
            self.group_bold.setChecked(bool(style.get('bold')))
            self.group_color.color = style.get('color')
            self.group_color._update()
        finally:
            self._loading = False
        if items is None or group_style is None:
            # un formato escrito a mano que el editor no puede mostrar
            self.advanced_button.setChecked(True)
        self._refresh_rows()
        self.preview.update_preview(nick, group)

    def changed(self, *args):
        if self._loading:
            return
        self._refresh_rows()
        nick = build_nick([row.item() for row in self.rows])
        group = build_group({'counter': self.counter.currentData(),
                             'bold': self.group_bold.isChecked(),
                             'color': self.group_color.color})
        self.nick_entry.setText(nick)
        self.group_entry.setText(group)
        self._save(nick, group)

    def _save(self, nick, group):
        if self.config.nick_template_clist != nick:
            self.config.nick_template_clist = nick
        if self.config.group_template != group:
            self.config.group_template = group
        self.preview.update_preview(nick, group)

    def _apply_advanced(self):
        self._save(self.nick_entry.text(), self.group_entry.text())
        self.load()

    def _reset(self):
        self._save(self.nick_default, self.group_default)
        self.load()

    def _show_advanced(self, shown):
        self.advanced.setVisible(shown)
        self.advanced_button.setArrowType(Qt.DownArrow if shown
                                          else Qt.RightArrow)

    def _on_avatar_size(self, *args):
        self.preview.update_preview(self.nick_entry.text(),
                                    self.group_entry.text())

    def remove_subscriptions(self):
        self.config.unsubscribe(self._on_avatar_size, 'i_avatar_size')

    # --- renglones ---

    def _append(self, item):
        row = _ItemRow(self, item)
        self.rows.append(row)
        self.rows_box.addWidget(row)
        return row

    def _drop(self, row):
        self.rows.remove(row)
        self.rows_box.removeWidget(row)
        row.deleteLater()

    def _refresh_rows(self):
        for index, row in enumerate(self.rows):
            row.same_line.setVisible(index > 0)

    def add_row(self):
        used = set(row.field.currentData() for row in self.rows)
        free = [key for key, _name in fields() if key not in used]
        self._append(_item(free[0] if free else 'MESSAGE', small=True,
                           color=DIM))
        self.changed()

    def remove(self, row):
        if len(self.rows) <= 1:
            return
        self._drop(row)
        self.changed()

    def move(self, row, step):
        index = self.rows.index(row)
        target = index + step
        if target < 0 or target >= len(self.rows):
            return
        items = [r.item() for r in self.rows]
        items[index], items[target] = items[target], items[index]
        self._loading = True
        try:
            for old in list(self.rows):
                self._drop(old)
            for item in items:
                self._append(item)
        finally:
            self._loading = False
        self.changed()

    def apply_preset(self, items):
        self._loading = True
        try:
            for old in list(self.rows):
                self._drop(old)
            for item in items:
                self._append(dict(item))
        finally:
            self._loading = False
        self.changed()
