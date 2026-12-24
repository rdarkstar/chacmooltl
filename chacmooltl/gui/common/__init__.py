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

import os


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

import toolkit

#FIXME: gi init the debugger and spam the console if a package isn't found
if not toolkit.is_qt():
    from gui.gtkui import check_gtk3
    if check_gtk3():
        import debugger
        debugger.init(debuglevel=0)

def _prefer_indicator():
    '''el ícono moderno (AppIndicator) es el único que se ve en Wayland y en
    GNOME/KDE; en Windows y en Xfce, MATE, LXDE... (X11) el clásico de GTK
    funciona y además abre la ventana con un clic'''
    if os.name == 'nt':
        return False
    desktop = os.environ.get('XDG_CURRENT_DESKTOP', '').lower()
    wayland = os.environ.get('XDG_SESSION_TYPE') == 'wayland' or \
        bool(os.environ.get('WAYLAND_DISPLAY'))
    return wayland or any(name in desktop for name in
                          ('gnome', 'kde', 'unity', 'pantheon', 'budgie'))

# la primera que se registra es la predeterminada
if toolkit.is_qt():
    # la interfaz de Qt registra su propio ícono y sus notificaciones; los
    # de GTK no se pueden usar con ella
    pass
elif _prefer_indicator():
    import_and_register('tray icon', 'Indicator')
    import_and_register('tray icon', 'TrayIcon')
else:
    import_and_register('tray icon', 'TrayIcon')
    import_and_register('tray icon', 'Indicator')
import_and_register('tray icon', 'NoTrayIcon')
if not toolkit.is_qt():
    import_and_register(('notificationGUI'), 'PyNotification')
    import_and_register(('notificationGUI'), 'GtkNotification')
import_and_register(('notificationImage'), 'ThemeNotificationImage')
import_and_register('unity launcher', 'UnityLauncher')
