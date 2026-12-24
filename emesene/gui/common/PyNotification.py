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


import sys
import logging
log = logging.getLogger('gui.common.PyNotification')

from gui.gtkui import check_gtk3

def enable_pynotify():
    import gi
    try:
        gi.require_version('Notify', '0.7')
        from gi.repository import Notify
    except (ValueError, ImportError) as ex:
        # sin libnotify (Windows, o Linux sin gir1.2-notify-0.7)
        raise ImportError('libnotify not available: %s' % ex)
    # Antes se hacía Notify.Notification = Notify.Notification.new, pero eso
    # cambia la clase por una función y GTK ya no reconoce los objetos
    # (TypeError en set_icon_from_pixbuf). Un módulo aparte evita el problema.
    import types
    pynotify = types.ModuleType('pynotify')
    pynotify.init = Notify.init
    pynotify.Notification = Notify.Notification.new
    sys.modules['pynotify'] = pynotify

if check_gtk3():
    enable_pynotify()

import pynotify
if not pynotify.init("emesene"):
    raise ImportError

from gui.base import Plus
import gui.gtkui.utils as utils

NAME = 'PyNotification'
DESCRIPTION = 'Wrapper around pynotify for the notification system'
AUTHOR = 'arielj'
WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

def PyNotification(title, text, picture_path=None, const=None,
                   callback=None, tooltip=None):
    if const == 'message-im':
        #In this case title is contact nick
        if title is None:
            title = ""

        title = Plus.msnplus_strip(title)
    notification = pynotify.Notification(title, text, picture_path)
    pix = utils.safe_gtk_pixbuf_load(picture_path[7:], (96, 96))
    if pix is not None:
        notification.set_icon_from_pixbuf(pix)
    notification.set_hint_string("append", "allowed")

    try:
        notification.show()
    except Exception as err:
        log.warning('An error occurred while showing a notification: %s' % str(err))
