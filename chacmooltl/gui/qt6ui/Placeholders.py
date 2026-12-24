# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''partes vacías de la interfaz (lugares donde los complementos pueden
agregar cosas)'''

import logging

from PySide6.QtWidgets import QWidget


log = logging.getLogger('qt6ui.Placeholders')


class EmptyWidget(QWidget):
    '''espacio vacío (para los complementos que agregan cosas a la
    ventana principal)'''

    def __init__(self, main_window=None):
        QWidget.__init__(self)
        self.setFixedHeight(0)
        self.hide()
