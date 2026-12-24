# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Interfaz gráfica en uso.

Mientras se termina el paso a Qt 6 conviven las dos: GTK 3 es la
predeterminada y Qt se elige abriendo el programa con

    CHACMOOLTL_QT=1 ./chacmooltl
'''

import os

NAME = 'qt' if os.environ.get('CHACMOOLTL_QT') else 'gtk'


def is_qt():
    '''True si la interfaz es la de Qt 6'''
    return NAME == 'qt'
