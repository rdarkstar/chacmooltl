# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''manejo de imágenes (cambiar tamaño, guardar) con Qt'''

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QImageReader

import sys
import gui.base.PictureHandler
base = sys.modules['gui.base.PictureHandler']


class PictureHandler(base.PictureHandler):
    NAME = 'PictureHandler'
    DESCRIPTION = 'An object to manipulate images using Qt'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, source_filename=None):
        base.PictureHandler.__init__(self, source_filename)
        self._image = QImage()
        self._is_animated = False
        if not source_filename:
            return
        reader = QImageReader(source_filename)
        self._is_animated = reader.supportsAnimation() and \
            reader.imageCount() > 1
        self._image = reader.read()

    def _resize(self, new_size):
        self._image = self._image.scaled(new_size, new_size,
                                         Qt.IgnoreAspectRatio,
                                         Qt.SmoothTransformation)

    def _save(self, dest_filename):
        self._image.save(dest_filename, 'PNG')

    def can_handle(self):
        '''las imágenes animadas se copian tal cual (no se tocan)'''
        return not self._image.isNull() and not self._is_animated

    def get_image(self):
        '''la imagen como etiqueta <img> (así la usa la lista de contactos
        para los emoticonos de los nombres)'''
        from . import utils
        return utils.emote_img(self._source_filename)

    def is_animated(self):
        return self._is_animated

    @staticmethod
    def from_toolkit(image):
        handler = PictureHandler()
        handler._image = image
        return handler
