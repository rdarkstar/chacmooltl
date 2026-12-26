# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''cuadro para elegir un emoticono'''

import os
import logging
import tempfile

from PySide6.QtCore import Qt, QSize, QAbstractListModel, QModelIndex, \
    QTimer
from PySide6.QtGui import QCursor, QImage, QImageReader, QIcon, QPixmap
from PySide6.QtWidgets import (QFrame, QGridLayout, QToolButton,
                               QVBoxLayout, QScrollArea, QWidget,
                               QApplication, QPushButton, QMenu, QDialog,
                               QFormLayout, QLineEdit, QComboBox,
                               QHBoxLayout, QFileDialog, QLabel,
                               QListView, QTabWidget, QStackedWidget)

import extension
import e3
from gui.base import stock

log = logging.getLogger('qt6ui.EmotesWindow')

IMAGE_FILTER = 'Images (*.png *.jpg *.jpeg *.gif *.bmp *.webp)'


def add_custom_emoticon(emcache, path, shortcut, max_size):
    '''guarda la imagen path como emoticono personalizado con ese atajo;
    si es más grande que max_size se reduce (los GIF animados con
    ImageMagick, si está instalado). Lanza ValueError si no es imagen.'''
    reader = QImageReader(path)
    animated = reader.supportsAnimation() and reader.imageCount() > 1
    image = reader.read()
    if image.isNull():
        raise ValueError('not an image')
    width, height = image.width(), image.height()
    if width <= max_size and height <= max_size:
        return emcache.insert((shortcut, path))
    ratio = float(max_size) / max(width, height)
    width = max(1, int(width * ratio))
    height = max(1, int(height * ratio))
    fd, resized = tempfile.mkstemp(suffix='.gif' if animated else '.png')
    os.close(fd)
    try:
        if not animated:
            image.scaled(width, height, Qt.KeepAspectRatio,
                         Qt.SmoothTransformation).save(resized, 'PNG')
            source = resized
        elif emcache.resize_with_imagemagick(path, resized, width, height):
            source = resized
        else:
            source = path
        return emcache.insert((shortcut, source))
    finally:
        try:
            os.remove(resized)
        except OSError:
            pass


class CustomEmoticonDialog(QDialog):
    '''elegir la imagen y el atajo de un emoticono personalizado'''

    def __init__(self, emcache, used_shortcuts, path='', shortcut='',
                 parent=None):
        QDialog.__init__(self, parent)
        self.setWindowTitle(_('Add emoticon'))
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.emcache = emcache
        self.used = set(used_shortcuts)
        self.path = QLineEdit(path)
        browse = QPushButton(_('Choose file'))
        browse.clicked.connect(self._browse)
        self.preview = QLabel()
        self.preview.setFixedSize(54, 54)
        self.preview.setAlignment(Qt.AlignCenter)
        self.shortcut = QLineEdit(shortcut)
        self.shortcut.setMaxLength(7)
        self.size = QComboBox()
        self.size.addItem(_('Small (16x16)'), 16)
        self.size.addItem(_('Big (50x50)'), 50)
        self.warning = QLabel('')
        self.warning.setEnabled(False)
        file_row = QHBoxLayout()
        file_row.addWidget(self.path, 1)
        file_row.addWidget(browse)
        form = QFormLayout()
        form.addRow(_('Image'), file_row)
        form.addRow('', self.preview)
        form.addRow(_('Shortcut'), self.shortcut)
        form.addRow(_('Size'), self.size)
        form.addRow('', self.warning)
        cancel = QPushButton(_('Cancel'))
        self.ok = QPushButton(_('OK'))
        self.ok.setDefault(True)
        cancel.clicked.connect(self.reject)
        self.ok.clicked.connect(self._accept)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(cancel)
        buttons.addWidget(self.ok)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addLayout(buttons)
        self.path.textChanged.connect(self._check)
        self.shortcut.textChanged.connect(self._check)
        self._check()

    def _browse(self):
        path, _filter = QFileDialog.getOpenFileName(
            self, _('Choose file'), os.path.dirname(self.path.text()) or
            os.path.expanduser('~'), IMAGE_FILTER)
        if path:
            self.path.setText(path)

    def _check(self, *args):
        path = self.path.text()
        image = QImage(path) if os.path.isfile(path) else QImage()
        if not image.isNull():
            from PySide6.QtGui import QPixmap
            self.preview.setPixmap(QPixmap.fromImage(image.scaled(
                50, 50, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
        else:
            self.preview.clear()
        shortcut = self.shortcut.text().strip()
        message = ''
        if shortcut in self.used:
            message = _('Shortcut already in use')
        self.warning.setText(message)
        self.ok.setEnabled(bool(shortcut) and not image.isNull() and
                           not message)

    def _accept(self):
        try:
            add_custom_emoticon(self.emcache, self.path.text(),
                                self.shortcut.text().strip(),
                                self.size.currentData())
        except Exception as ex:
            log.warning('could not add custom emoticon: %s', ex)
            extension.get_default('dialog').error(
                _('Could not add the emoticon: the file is not a valid '
                  'image'))
            return
        self.accept()

import gui

from . import utils


def _forget_later(window):
    '''quita la ventana de la lista de diálogos, pero no dentro de su
    propio evento: si era la última referencia de Python, PySide la
    borraría ahí mismo'''
    from . import Dialog

    def forget():
        if window in Dialog.dialogs:
            Dialog.dialogs.remove(window)
    QTimer.singleShot(0, forget)


RECENT_KEY = 'l_recent_emoji'
RECENT_MAX = 32
EMOJI_SIZE = 28
_ICONS = {}     # ruta -> QIcon (se cargan al verse y se reusan)


def group_names():
    '''nombres de las categorías del tema de emojis'''
    return {
        'smileys': _('Smileys and emotions'),
        'people': _('People'),
        'nature': _('Animals and nature'),
        'food': _('Food and drink'),
        'travel': _('Travel and places'),
        'activities': _('Activities'),
        'objects': _('Objects'),
        'symbols': _('Symbols'),
        'flags': _('Flags'),
    }


def emoji_icon(path):
    icon = _ICONS.get(path)
    if icon is None:
        pixmap = QPixmap(path)
        if not pixmap.isNull():
            pixmap = pixmap.scaled(EMOJI_SIZE * 2, EMOJI_SIZE * 2,
                                   Qt.KeepAspectRatio,
                                   Qt.SmoothTransformation)
        icon = QIcon(pixmap)
        _ICONS[path] = icon
    return icon


class _EmojiModel(QAbstractListModel):
    '''lista de emojis; las imágenes se cargan solo cuando se ven'''

    def __init__(self, theme, shortcuts, parent=None):
        QAbstractListModel.__init__(self, parent)
        self.theme = theme
        self.shortcuts = list(shortcuts)

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.shortcuts)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        shortcut = self.shortcuts[index.row()]
        if role == Qt.DecorationRole:
            path = self.theme.emote_to_path(shortcut, True)
            return emoji_icon(path) if path else None
        if role == Qt.ToolTipRole:
            name = self.theme.name_of(shortcut)
            return ':%s:' % name if not name.startswith(':') else name
        if role == Qt.UserRole:
            return shortcut
        return None


class EmojiWindow(QFrame):
    '''emojis por categorías, como en el celular, con los recientes y una
    búsqueda por nombre (en inglés: :heart:, :smile:...)'''

    def __init__(self, session, emote_selected, only=None):
        QFrame.__init__(self, None, Qt.Popup)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setFrameShape(QFrame.StyledPanel)
        self.session = session
        self.emote_selected = emote_selected
        self._answered = False
        self.theme = gui.theme.emote_theme
        names = group_names()

        self.only = only
        if only is not None:
            # solo estos (p. ej. las reacciones que permite Telegram)
            self.search = None
            self.tabs = None
            view = self._make_view(only)
            layout = QVBoxLayout(self)
            layout.setContentsMargins(4, 4, 4, 4)
            layout.addWidget(view)
            rows = (len(only) + 7) // 8
            self.resize(8 * (EMOJI_SIZE + 10) + 30,
                        min(rows, 6) * (EMOJI_SIZE + 10) + 16)
            return

        self.search = QLineEdit()
        self.search.setPlaceholderText(_('Search emoji (in English)'))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._on_search)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setUsesScrollButtons(False)
        recent = [shortcut for shortcut in
                  session.config.get_or_set(RECENT_KEY, [])
                  if self.theme.emote_to_path(shortcut, True)]
        if recent:
            self._add_tab(recent, _('Recently used'), recent[0])
        for group, shortcuts in self.theme.groups.items():
            self._add_tab(shortcuts, names.get(group, group), shortcuts[0])

        self.results = self._make_view([])
        self.stack = QStackedWidget()
        self.stack.addWidget(self.tabs)
        self.stack.addWidget(self.results)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)
        layout.addWidget(self.search)
        layout.addWidget(self.stack, 1)
        self.resize(9 * (EMOJI_SIZE + 10) + 34, 330)
        self.search.setFocus()

    def _make_view(self, shortcuts):
        view = QListView()
        view.setViewMode(QListView.IconMode)
        view.setMovement(QListView.Static)
        view.setResizeMode(QListView.Adjust)
        view.setUniformItemSizes(True)
        view.setIconSize(QSize(EMOJI_SIZE, EMOJI_SIZE))
        view.setGridSize(QSize(EMOJI_SIZE + 10, EMOJI_SIZE + 10))
        view.setSelectionMode(QListView.SingleSelection)
        view.setFrameShape(QFrame.NoFrame)
        view.setMouseTracking(True)
        view.setModel(_EmojiModel(self.theme, shortcuts, view))
        view.clicked.connect(self._on_clicked)
        view.activated.connect(self._on_clicked)
        return view

    def _add_tab(self, shortcuts, title, icon_shortcut):
        view = self._make_view(shortcuts)
        path = self.theme.emote_to_path(icon_shortcut, True)
        index = self.tabs.addTab(view, emoji_icon(path) if path else QIcon(),
                                 '')
        self.tabs.setTabToolTip(index, title)
        self.tabs.setIconSize(QSize(20, 20))

    def _on_search(self, text):
        text = text.strip().lower().strip(':')
        if not text:
            self.stack.setCurrentWidget(self.tabs)
            return
        seen = set()
        found = []
        for shortcuts in self.theme.groups.values():
            for shortcut in shortcuts:
                name = self.theme.name_of(shortcut).lower()
                if text in name and shortcut not in seen:
                    seen.add(shortcut)
                    found.append(shortcut)
        self.results.setModel(_EmojiModel(self.theme, found[:300],
                                          self.results))
        self.stack.setCurrentWidget(self.results)

    def _on_clicked(self, index):
        shortcut = index.data(Qt.UserRole)
        if not shortcut or self._answered:
            return
        self._answered = True
        # no se cierra ni se borra la ventana mientras Qt todavía atiende el
        # clic en la lista (eso tumbaba el programa): se esconde y lo demás
        # se hace en cuanto termina
        self.hide()
        QTimer.singleShot(0, lambda: self._finish(shortcut))

    def _finish(self, shortcut):
        if self.only is not None:
            self.close()
            self.emote_selected(shortcut)
            return
        recent = [item for item in
                  self.session.config.get_or_set(RECENT_KEY, [])
                  if item != shortcut]
        setattr(self.session.config, RECENT_KEY,
                ([shortcut] + recent)[:RECENT_MAX])
        self.close()
        self.emote_selected(shortcut)

    popup_at_cursor = None    # se asigna abajo (igual que EmotesWindow)

    def closeEvent(self, event):
        QFrame.closeEvent(self, event)
        _forget_later(self)


class EmotesWindow(QFrame):
    '''se cierra al elegir un emoticono o al hacer clic afuera'''

    def __init__(self, session, emote_selected, max_width=12):
        QFrame.__init__(self, None, Qt.Popup)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setFrameShape(QFrame.StyledPanel)
        self.emote_selected = emote_selected
        self._answered = False
        self.session = session
        emcache = session.caches.get_emoticon_cache(session.account.account)
        self.emcache = emcache
        self.shortcuts = []
        # en XMPP no hay una forma que usen los demás programas para mandar
        # emoticonos propios: solo se ofrecen los del tema
        custom_ok = session.session_has_service(
            e3.Session.SERVICE_CUSTOM_EMOTICONS)

        grid_widget = QWidget()
        grid = QGridLayout(grid_widget)
        grid.setSpacing(0)
        grid.setContentsMargins(2, 2, 2, 2)

        emote_theme = gui.theme.emote_theme
        seen = []
        items = []
        for shortcut, name in emote_theme.emotes.items():
            path = emote_theme.emote_to_path(shortcut, True)
            if path is None or name in seen:
                continue
            seen.append(name)
            items.append((shortcut, path))
        own = emcache.list() if custom_ok else []
        for shortcut, hash_ in own:
            items.append((shortcut, os.path.join(emcache.path, hash_)))

        custom = set(shortcut for shortcut, _hash in own)
        for count, (shortcut, path) in enumerate(items):
            self.shortcuts.append(shortcut)
            button = QToolButton()
            button.setAutoRaise(True)
            button.setIcon(utils.icon(path))
            button.setIconSize(QSize(22, 22))
            button.setToolTip(shortcut)
            button.clicked.connect(
                lambda checked=False, shortcut=shortcut:
                self._on_selected(shortcut))
            if shortcut in custom:
                button.setContextMenuPolicy(Qt.CustomContextMenu)
                button.customContextMenuRequested.connect(
                    lambda pos, shortcut=shortcut, button=button:
                    self._on_custom_menu(shortcut, button, pos))
            grid.addWidget(button, count // max_width, count % max_width)

        scroll = QScrollArea()
        scroll.setWidget(grid_widget)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 2)
        layout.addWidget(scroll)
        extra = 0
        if custom_ok:
            add = QPushButton(_('Add emoticon'))
            add.clicked.connect(self._on_add)
            layout.addWidget(add)
            extra = add.sizeHint().height()
        hint = grid_widget.sizeHint()
        self.resize(hint.width() + 20, min(hint.height() + 4, 320) + extra)

    def _on_selected(self, shortcut):
        self._answered = True
        self.close()
        self.emote_selected(shortcut)

    def _on_add(self):
        self._answered = True
        self.close()
        CustomEmoticonDialog(self.emcache, self.shortcuts).show()

    def _on_custom_menu(self, shortcut, button, pos):
        menu = QMenu(self)
        title = menu.addAction(shortcut)
        title.setEnabled(False)
        menu.addAction(_('Change shortcut')).triggered.connect(
            lambda: self._change_shortcut(shortcut))
        menu.addAction(_('Delete')).triggered.connect(
            lambda: self._delete(shortcut))
        menu.exec(button.mapToGlobal(pos))

    def _change_shortcut(self, shortcut):
        self._answered = True
        self.close()
        emcache = self.emcache
        cedict = emcache.parse()

        def answer(response, old, text=''):
            if response != stock.ACCEPT:
                return
            text = text.strip()
            if not text:
                extension.get_default('dialog').error(_('Empty shortcut'))
                return
            hash_ = cedict.get(old)
            if hash_ is not None:
                emcache.remove_entry(hash_)
                emcache.add_entry(text, hash_)

        window = extension.get_default('dialog').entry_window(
            _('New shortcut'), shortcut, answer, _('Change shortcut'),
            shortcut)
        window.entry.setMaxLength(7)
        window.show()

    def _delete(self, shortcut):
        self._answered = True
        self.close()
        emcache = self.emcache

        def answer(response, *args):
            if response != stock.YES:
                return
            hash_ = emcache.parse().get(shortcut)
            if hash_ is not None:
                emcache.remove(hash_)

        extension.get_default('dialog').yes_no(
            _('Delete the custom emoticon %s?') % shortcut, answer)

    def popup_at_cursor(self):
        '''lo muestra arriba del cursor, dentro de la pantalla'''
        pos = QCursor.pos()
        screen = QApplication.screenAt(pos) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        x = min(max(pos.x() - self.width() // 2, area.left()),
                area.right() - self.width())
        y = pos.y() - self.height() - 8
        if y < area.top():
            y = pos.y() + 16
        self.move(x, y)
        self.show()

    def closeEvent(self, event):
        QFrame.closeEvent(self, event)
        _forget_later(self)


EmojiWindow.popup_at_cursor = EmotesWindow.popup_at_cursor
