# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''elegir la foto de la cuenta (y recortar una nueva)'''

import os
import logging

from PySide6.QtCore import Qt, QSize, QRect, QPoint, QRectF
from PySide6.QtGui import (QIcon, QPixmap, QImage, QImageReader, QPainter,
                           QColor, QPen, QKeySequence, QShortcut)
from PySide6.QtWidgets import (QWidget, QDialog, QVBoxLayout, QHBoxLayout,
                               QTabWidget, QListWidget, QListWidgetItem,
                               QListView, QPushButton, QGroupBox,
                               QFileDialog, QLabel, QSlider)

import gui
import extension
from gui.base import stock


log = logging.getLogger('qt6ui.AvatarChooser')

IMAGE_FILTER = 'Images (*.png *.jpg *.jpeg *.gif *.bmp *.webp)'
# ventanas abiertas (el sistema de extensiones no guarda referencia)
_open = set()


def _same_file(path1, path2):
    path1 = os.path.abspath(os.path.normpath(path1))
    path2 = os.path.abspath(os.path.normpath(path2))
    try:
        return os.path.samefile(path1, path2)
    except OSError:
        return path1.lower() == path2.lower()


class PictureList(QListWidget):
    '''fotos de una o varias carpetas, en cuadrícula'''

    def __init__(self, paths):
        QListWidget.__init__(self)
        self.paths = paths
        self.setViewMode(QListView.IconMode)
        self.setIconSize(QSize(80, 80))
        self.setGridSize(QSize(96, 96))
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setUniformItemSizes(True)
        self.fill()

    def fill(self):
        self.clear()
        for folder in self.paths:
            if not folder or not os.path.isdir(folder):
                continue
            for name in sorted(os.listdir(folder)):
                path = os.path.join(folder, name)
                if os.path.isfile(path) and not name.endswith('.tmp'):
                    self.add_picture(path)

    def add_picture(self, path):
        if not path or not os.path.isfile(path):
            return
        reader = QImageReader(path)
        if not reader.canRead():
            return
        image = reader.read()
        if image.isNull():
            return
        item = QListWidgetItem(QIcon(QPixmap.fromImage(image.scaled(
            80, 80, Qt.KeepAspectRatio, Qt.SmoothTransformation))), '')
        item.setData(Qt.UserRole, path)
        item.setToolTip(os.path.basename(path))
        self.addItem(item)

    def selected_path(self):
        item = self.currentItem()
        return item.data(Qt.UserRole) if item is not None else None


class CropArea(QWidget):
    '''muestra la imagen y un cuadro que se mueve con el ratón; el
    deslizador cambia su tamaño'''

    def __init__(self, image):
        QWidget.__init__(self)
        self.image = image
        self.setMinimumSize(360, 360)
        self.setMouseTracking(True)
        side = min(image.width(), image.height())
        self.selection = QRect((image.width() - side) // 2,
                               (image.height() - side) // 2, side, side)
        self._drag = None

    def _scale(self):
        if self.image.isNull():
            return 1.0, QPoint(0, 0)
        scale = min(self.width() / self.image.width(),
                    self.height() / self.image.height())
        width = self.image.width() * scale
        height = self.image.height() * scale
        offset = QPoint(int((self.width() - width) / 2),
                        int((self.height() - height) / 2))
        return scale, offset

    def set_side(self, side):
        center = self.selection.center()
        side = max(16, min(side, self.image.width(), self.image.height()))
        rect = QRect(0, 0, side, side)
        rect.moveCenter(center)
        self.selection = self._clamp(rect)
        self.update()

    def _clamp(self, rect):
        x = min(max(rect.x(), 0), self.image.width() - rect.width())
        y = min(max(rect.y(), 0), self.image.height() - rect.height())
        return QRect(x, y, rect.width(), rect.height())

    def paintEvent(self, event):
        painter = QPainter(self)
        scale, offset = self._scale()
        target = QRectF(offset.x(), offset.y(), self.image.width() * scale,
                        self.image.height() * scale)
        painter.drawImage(target, self.image)
        sel = QRectF(offset.x() + self.selection.x() * scale,
                     offset.y() + self.selection.y() * scale,
                     self.selection.width() * scale,
                     self.selection.height() * scale)
        shade = QColor(0, 0, 0, 120)
        painter.fillRect(QRectF(target.left(), target.top(), target.width(),
                                sel.top() - target.top()), shade)
        painter.fillRect(QRectF(target.left(), sel.bottom(), target.width(),
                                target.bottom() - sel.bottom()), shade)
        painter.fillRect(QRectF(target.left(), sel.top(),
                                sel.left() - target.left(), sel.height()),
                         shade)
        painter.fillRect(QRectF(sel.right(), sel.top(),
                                target.right() - sel.right(), sel.height()),
                         shade)
        painter.setPen(QPen(Qt.white, 2, Qt.DashLine))
        painter.drawRect(sel)

    def mousePressEvent(self, event):
        self._drag = event.position().toPoint()

    def mouseMoveEvent(self, event):
        if self._drag is None:
            return
        scale, offset = self._scale()
        pos = event.position().toPoint()
        delta = pos - self._drag
        self._drag = pos
        rect = self.selection.translated(int(delta.x() / scale),
                                         int(delta.y() / scale))
        self.selection = self._clamp(rect)
        self.update()

    def mouseReleaseEvent(self, event):
        self._drag = None

    def cropped(self):
        return self.image.copy(self.selection)


class CropDialog(QDialog):
    '''recortar la imagen elegida a un cuadrado'''

    def __init__(self, image, parent=None):
        QDialog.__init__(self, parent)
        self.setWindowTitle(_('Select the area of the picture'))
        self.area = CropArea(image)
        side = QSlider(Qt.Horizontal)
        maximum = min(image.width(), image.height())
        side.setRange(min(16, maximum), maximum)
        side.setValue(maximum)
        side.valueChanged.connect(self.area.set_side)
        cancel = QPushButton(_('Cancel'))
        ok = QPushButton(_('OK'))
        ok.setDefault(True)
        cancel.clicked.connect(self.reject)
        ok.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        buttons.addWidget(QLabel(_('Size')))
        buttons.addWidget(side, 1)
        buttons.addWidget(cancel)
        buttons.addWidget(ok)
        layout = QVBoxLayout(self)
        layout.addWidget(self.area, 1)
        layout.addLayout(buttons)


class AvatarChooser(QWidget):
    '''fotos usadas, del sistema y de contactos'''
    NAME = 'Avatar Chooser'
    DESCRIPTION = 'A window to choose the picture of the account'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, session):
        QWidget.__init__(self, None, Qt.Window)
        self.setWindowModality(Qt.ApplicationModal)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle(_('Avatar chooser'))
        self.resize(640, 420)
        self.session = session
        self.config = session.config
        self.avatar_manager = gui.base.AvatarManager(session)

        manager = self.avatar_manager
        self.views = [
            PictureList([manager.get_avatars_dir()]),
            PictureList(manager.get_system_avatars_dirs()),
            PictureList(manager.get_cached_avatars_dir()),
        ]
        self.tabs = QTabWidget()
        for view, label in zip(self.views, (_('Used'), _('System pictures'),
                                            _('Contact pictures'))):
            self.tabs.addTab(view, label)
            view.itemActivated.connect(lambda item: self.on_accept())
        self.tabs.currentChanged.connect(self._on_tab_changed)

        Avatar = extension.get_default('avatar')
        current = Avatar(cell_dimension=96)
        current.set_from_file(self.config.last_avatar)
        frame = QGroupBox(_('Current'))
        frame_layout = QVBoxLayout(frame)
        frame_layout.addWidget(current, 0, Qt.AlignCenter)

        self.b_add = QPushButton(_('Add'))
        self.b_remove = QPushButton(_('Remove'))
        self.b_remove_all = QPushButton(_('Remove all'))
        self.b_add.clicked.connect(self._on_add)
        self.b_remove.clicked.connect(self.remove_selected)
        self.b_remove_all.clicked.connect(self._on_remove_all)
        side = QVBoxLayout()
        side.addWidget(frame)
        side.addWidget(self.b_add)
        side.addWidget(self.b_remove)
        side.addWidget(self.b_remove_all)
        side.addStretch(1)

        b_clear = QPushButton(_('No picture'))
        b_cancel = QPushButton(_('Cancel'))
        b_accept = QPushButton(_('OK'))
        b_accept.setDefault(True)
        b_clear.clicked.connect(self._on_clear)
        b_cancel.clicked.connect(self.close)
        b_accept.clicked.connect(self.on_accept)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        bottom.addWidget(b_clear)
        bottom.addWidget(b_cancel)
        bottom.addWidget(b_accept)

        middle = QHBoxLayout()
        middle.addWidget(self.tabs, 1)
        middle.addLayout(side)
        layout = QVBoxLayout(self)
        layout.addLayout(middle, 1)
        layout.addLayout(bottom)

        delete = QShortcut(QKeySequence(Qt.Key_Delete), self)
        delete.activated.connect(self.remove_selected)
        escape = QShortcut(QKeySequence(Qt.Key_Escape), self)
        escape.activated.connect(self.close)

    def set_modal(self, value):
        pass

    def show(self):
        _open.add(self)
        QWidget.show(self)
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        _open.discard(self)
        QWidget.closeEvent(self, event)

    def _view(self):
        return self.views[self.tabs.currentIndex()]

    def _on_tab_changed(self, index):
        self.b_add.setEnabled(index == 0)
        self.b_remove.setEnabled(index != 1)
        self.b_remove_all.setEnabled(index != 1)

    def _on_add(self):
        folder = self.config.avatar_chooser_folder or os.path.expanduser('~')
        path, _filter = QFileDialog.getOpenFileName(
            self, _('Choose file'), folder, IMAGE_FILTER)
        if not path:
            return
        self.config.avatar_chooser_folder = os.path.dirname(path)
        reader = QImageReader(path)
        animated = reader.supportsAnimation() and reader.imageCount() > 1
        view = self.views[0]
        if animated:
            view.add_picture(self.avatar_manager.add_new_avatar(path))
            return
        image = QImage(path)
        if image.isNull():
            extension.get_default('dialog').error(
                _('The file is not a valid image'))
            return
        dialog = CropDialog(image, self)
        if dialog.exec():
            avatar = self.avatar_manager.add_new_avatar_from_toolkit_pix(
                dialog.area.cropped())
            view.add_picture(avatar)

    def remove_selected(self):
        view = self._view()
        if self.tabs.currentIndex() == 1:
            return
        item = view.currentItem()
        if item is None:
            return
        path = item.data(Qt.UserRole)
        view.takeItem(view.row(item))
        self.avatar_manager.remove_avatar(path)

    def _on_remove_all(self):
        def answer(response, *args):
            if response == stock.YES:
                view = self._view()
                for row in range(view.count()):
                    self.avatar_manager.remove_avatar(
                        view.item(row).data(Qt.UserRole))
                view.clear()

        extension.get_default('dialog').yes_no(
            _('Are you sure you want to remove all items?'), answer)

    def on_accept(self):
        path = self._view().selected_path()
        if not path:
            extension.get_default('dialog').error(_('No picture selected'))
            return
        self.close()
        self.avatar_manager.set_as_avatar(path)

    def _on_clear(self):
        self.close()
        self.avatar_manager.set_as_avatar('')
