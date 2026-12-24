# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Partes de la interfaz que todavía no están hechas en Qt.

Cumplen con lo que el resto del programa espera de ellas (los mismos
métodos) y avisan que esa parte llega en una fase siguiente, en lugar de
hacer que el programa falle.
'''

import logging

from PySide6.QtWidgets import QWidget

import extension
import Info

log = logging.getLogger('qt6ui.Placeholders')


def _not_yet(what):
    extension.get_default('dialog').information(
        _('%(what)s is not available yet in the Qt version of %(name)s.') %
        {'what': what, 'name': Info.EMESENE_NAME})


class EmptyWidget(QWidget):
    '''espacio vacío (para los complementos que agregan cosas a la
    ventana principal)'''

    def __init__(self, main_window=None):
        QWidget.__init__(self)
        self.setFixedHeight(0)
        self.hide()


class Preferences(object):
    '''en lugar de Preferencias (fase 3)'''
    NAME = 'Preferences (pendiente)'
    DESCRIPTION = 'Placeholder until preferences are ported to Qt'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, session=None):
        self.session = session

    def show(self):
        _not_yet(_('Preferences'))

    def present(self):
        pass

    def hide(self):
        pass


class AvatarChooser(object):
    '''en lugar del selector de foto (fase 3)'''
    NAME = 'Avatar chooser (pendiente)'
    DESCRIPTION = 'Placeholder until the avatar chooser is ported to Qt'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, session=None, *args):
        self.session = session

    def set_modal(self, value):
        pass

    def show(self):
        _not_yet(_('Choosing your picture'))


class DebugWindow(object):
    '''en lugar de la ventana de depuración'''
    NAME = 'Debug window (pendiente)'
    DESCRIPTION = 'Placeholder until the debug window is ported to Qt'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, on_close=None):
        self.on_close = on_close

    def show(self):
        _not_yet(_('The debug window'))
        if self.on_close is not None:
            self.on_close()
