# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''«Nuevo grupo» (Telegram): nombre, foto y miembros, como en la app.'''

import os
import tempfile

from PySide6.QtCore import Qt, QSize, QRect
from PySide6.QtGui import QImage, QPixmap, QPainter, QPainterPath, QIcon, \
    QColor
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QToolButton, QFileDialog,
                               QDialogButtonBox)

from . import utils
from . import Dialog as dialog_module

PHOTO_SIZE = 72
UPLOAD_SIZE = 640


def round_pixmap(image, size):
    '''la imagen recortada al centro en un círculo'''
    side = min(image.width(), image.height())
    square = image.copy(QRect((image.width() - side) // 2,
                              (image.height() - side) // 2, side, side))
    square = square.scaled(size, size, Qt.IgnoreAspectRatio,
                           Qt.SmoothTransformation)
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addEllipse(0, 0, size, size)
    painter.setClipPath(path)
    painter.drawImage(0, 0, square)
    painter.end()
    return pixmap


def camera_pixmap(size, palette):
    '''el círculo con una cámara que se ve mientras no hay foto'''
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(palette.highlight())
    painter.drawEllipse(0, 0, size, size)
    painter.setBrush(QColor('white'))
    body = QRect(size * 26 // 100, size * 36 // 100, size * 48 // 100,
                 size * 34 // 100)
    painter.drawRoundedRect(body, size * 0.05, size * 0.05)
    painter.drawRect(size * 42 // 100, size * 31 // 100, size * 16 // 100,
                     size * 8 // 100)
    painter.setBrush(palette.highlight())
    lens = size * 18 // 100
    painter.drawEllipse(size // 2 - lens // 2, size * 53 // 100 - lens // 2,
                        lens, lens)
    painter.end()
    return pixmap


class NewGroupDialog(QDialog):
    '''crea un grupo; al terminar abre su conversación con open_room'''

    def __init__(self, session, open_room, parent=None):
        QDialog.__init__(self, parent)
        self.session = session
        self.open_room = open_room
        self.photo = None            # JPEG listo para subir
        self.waiting = False
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle(_('New group'))
        self.setWindowIcon(utils.app_icon())

        self.photo_button = QToolButton()
        self.photo_button.setAutoRaise(True)
        self.photo_button.setIconSize(QSize(PHOTO_SIZE, PHOTO_SIZE))
        self.photo_button.setIcon(QIcon(camera_pixmap(PHOTO_SIZE,
                                                      self.palette())))
        self.photo_button.setToolTip(_('Choose a photo for the group'))
        self.photo_button.clicked.connect(self._choose_photo)
        self.name = QLineEdit()
        self.name.setPlaceholderText(_('Group name'))
        self.name.setMaxLength(128)
        self.name.textChanged.connect(self._update_buttons)
        top = QHBoxLayout()
        top.addWidget(self.photo_button)
        top.addWidget(self.name, 1)

        self.count = QLabel()
        self.search = QLineEdit()
        self.search.setPlaceholderText(_('Search'))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.listing = QListWidget()
        self.listing.setIconSize(QSize(32, 32))
        self.listing.itemChanged.connect(self._update_buttons)
        self.listing.itemActivated.connect(self._toggle)
        for account, name in session.group_candidates():
            contact = session.contacts.safe_get(account)
            item = QListWidgetItem(name)
            item.setData(Qt.UserRole, account)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
            item.setIcon(QIcon(utils.avatar_pixmap(contact.picture, 32,
                                                   radius_factor=0.5)))
            self.listing.addItem(item)

        self.status = QLabel()
        self.status.setWordWrap(True)
        self.buttons = QDialogButtonBox()
        self.cancel = self.buttons.addButton(_('Cancel'),
                                             QDialogButtonBox.RejectRole)
        self.create = self.buttons.addButton(_('Create'),
                                             QDialogButtonBox.AcceptRole)
        self.create.setDefault(True)
        self.buttons.rejected.connect(self.close)
        self.buttons.accepted.connect(self._create)

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addSpacing(6)
        layout.addWidget(self.count)
        layout.addWidget(self.search)
        layout.addWidget(self.listing, 1)
        layout.addWidget(self.status)
        layout.addWidget(self.buttons)
        self.resize(380, 520)
        self._update_buttons()
        session.signals.group_created.subscribe(self._on_group_created)
        dialog_module.dialogs.append(self)

    # --- miembros ---

    def chosen(self):
        result = []
        for row in range(self.listing.count()):
            item = self.listing.item(row)
            if item.checkState() == Qt.Checked:
                result.append(item.data(Qt.UserRole))
        return result

    def _toggle(self, item):
        item.setCheckState(Qt.Unchecked if item.checkState() == Qt.Checked
                           else Qt.Checked)

    def _filter(self, text):
        text = text.strip().lower()
        for row in range(self.listing.count()):
            item = self.listing.item(row)
            item.setHidden(bool(text) and text not in item.text().lower())

    def _update_buttons(self, *args):
        count = len(self.chosen())
        if count:
            self.count.setText(_('Members: %d chosen') % count)
        else:
            self.count.setText(_('Members: choose who to add'))
        self.create.setEnabled(bool(self.name.text().strip()) and
                               not self.waiting)

    # --- foto ---

    def _choose_photo(self):
        path, _filter = QFileDialog.getOpenFileName(
            self, _('Choose a photo for the group'), os.path.expanduser('~'),
            _('Images') + ' (*.png *.jpg *.jpeg *.gif *.bmp *.webp)')
        if not path:
            return
        image = QImage(path)
        if image.isNull():
            dialog_module.Dialog.error(_('That file is not an image'))
            return
        # cuadrada y de buen tamaño, como la pide Telegram
        side = min(image.width(), image.height())
        square = image.copy(QRect((image.width() - side) // 2,
                                  (image.height() - side) // 2, side, side))
        if side > UPLOAD_SIZE:
            square = square.scaled(UPLOAD_SIZE, UPLOAD_SIZE,
                                   Qt.IgnoreAspectRatio,
                                   Qt.SmoothTransformation)
        handle, target = tempfile.mkstemp(prefix='chacmooltl-grupo-',
                                          suffix='.jpg')
        os.close(handle)
        if not square.convertToFormat(QImage.Format_RGB32).save(
                target, 'JPG', 90):
            return
        self._forget_photo()
        self.photo = target
        self.photo_button.setIcon(QIcon(round_pixmap(square, PHOTO_SIZE)))

    def _forget_photo(self):
        if self.photo:
            try:
                os.remove(self.photo)
            except OSError:
                pass
            self.photo = None

    # --- crear ---

    def _create(self):
        title = self.name.text().strip()
        if not title or self.waiting:
            return
        self.waiting = True
        for widget in (self.name, self.search, self.listing,
                       self.photo_button):
            widget.setEnabled(False)
        self.status.setText(_('Creating the group...'))
        self._update_buttons()
        self.session.create_group(title, self.chosen(), self.photo)

    def _on_group_created(self, room, error, missing):
        if not self.waiting:
            return
        self.waiting = False
        if not room:
            for widget in (self.name, self.search, self.listing,
                           self.photo_button):
                widget.setEnabled(True)
            self.status.setText(_('The group could not be created: %s')
                                % error)
            self._update_buttons()
            return
        if missing:
            dialog_module.Dialog.information(
                _('The group was created, but these people could not be '
                  'added because of their privacy settings: %s')
                % ', '.join(missing))
        self.close()
        if self.open_room is not None:
            self.open_room(room)

    def closeEvent(self, event):
        try:
            self.session.signals.group_created.unsubscribe(
                self._on_group_created)
        except Exception:
            pass
        if not self.waiting:
            self._forget_photo()
        if self in dialog_module.dialogs:
            dialog_module.dialogs.remove(self)
        QDialog.closeEvent(self, event)
