# -*- coding: utf-8 -*-

#    This file is part of emesene.
#
#    emesene is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
#
#    emesene is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU General Public License for more details.
#
#    You should have received a copy of the GNU General Public License
#    along with emesene; if not, write to the Free Software
#    Foundation, Inc., 51 Franklin St, Fifth Floor, Boston, MA  02110-1301  USA

import extension


def import_and_register(category_name, cls):
    try:
        imported_cls = __import__('gui.common.'+cls)
        if extension.get_category(category_name) is None:
            extension.category_register(category_name, eval(cls+'.'+cls))
        else:
            extension.register(category_name, eval(cls+'.'+cls))
        return imported_cls
    except (ImportError, ValueError):
        # ValueError: gi.require_version() cuando falta la biblioteca (p. ej.
        # libnotify en Windows); esa implementación simplemente no se usa
        return None

# la primera que se registra es la predeterminada; el ícono de la bandeja
# y las notificaciones de la interfaz Qt se registran en gui/qt6ui
import_and_register('tray icon', 'NoTrayIcon')
import_and_register(('notificationImage'), 'ThemeNotificationImage')
import_and_register('unity launcher', 'UnityLauncher')
