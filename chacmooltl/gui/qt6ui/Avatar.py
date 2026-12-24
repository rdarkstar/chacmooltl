# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''la foto de un contacto o de la cuenta'''

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QMovie, QImageReader
from PySide6.QtWidgets import QLabel

from . import utils


class Avatar(QLabel):
    '''muestra una foto cuadrada; si es un GIF animado, lo anima'''
    NAME = 'Avatar'
    DESCRIPTION = 'Shows the picture of a contact or of the account'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, cell_dimension=96, crossfade=True, cell_radius=0.11,
                 parent=None):
        QLabel.__init__(self, parent)
        self._dimension = cell_dimension
        self._radius = cell_radius
        self._movie = None
        self.filename = None
        self.blocked = False
        self.setAlignment(Qt.AlignCenter)
        self.setFixedSize(cell_dimension, cell_dimension)

    def _get_dimension(self):
        return self._dimension

    def _set_dimension(self, value):
        self._dimension = value
        self.setFixedSize(value, value)
        if self.filename is not None:
            self.set_from_file(self.filename, self.blocked)

    dimension = property(_get_dimension, _set_dimension)

    def set_from_file(self, filename, blocked=False):
        '''muestra la imagen de filename (o la genérica si no existe)'''
        self.stop()
        self.filename = filename
        self.blocked = blocked
        path = utils.strip_file_uri(filename)
        if utils.file_readable(path) and not blocked:
            reader = QImageReader(path)
            if reader.supportsAnimation() and reader.imageCount() > 1:
                self._movie = QMovie(path)
                self._movie.setScaledSize(QSize(self._dimension,
                                                self._dimension))
                self.setMovie(self._movie)
                self._movie.start()
                return
        self.setPixmap(utils.avatar_pixmap(path, self._dimension, blocked,
                                           self._radius or 0))

    def stop(self):
        '''detiene la animación, si hay'''
        if self._movie is not None:
            self._movie.stop()
            self._movie = None

    def show_all(self):
        self.show()
