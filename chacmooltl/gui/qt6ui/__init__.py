# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
#
#    Chac Mool TL is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU General Public License for more details.
#
#    You should have received a copy of the GNU General Public License
#    along with Chac Mool TL; if not, write to the Free Software
#    Foundation, Inc., 51 Franklin St, Fifth Floor, Boston, MA  02110-1301  USA
'''Interfaz de Chac Mool TL en Qt 6 (PySide6).

Registra en el sistema de extensiones las categorías de la interfaz
('window frame', 'login window', 'main window', 'contact list',
'dialog'...); el resto del programa (chacmooltl.py, gui/base, e3) solo
habla con ellas por medio de extension.

El núcleo programa sus llamadas con mainloop.py (idle_add, timeout_add),
que funciona sobre el bucle de eventos de Qt en cualquier sistema.
'''

import logging
import os
import sys

import extension

log = logging.getLogger('qt6ui')

_app = None


def application():
    '''la QApplication del programa (se crea la primera vez)'''
    global _app
    if _app is None:
        from PySide6.QtWidgets import QApplication
        import Info
        if sys.platform.startswith('linux') and 'ntgcalls' in sys.modules:
            # NTgCalls (llamadas) trae su propia GLib; los cuadros «nativos»
            # (elegir letra, color, archivo) los dibuja GTK con la GLib del
            # sistema, y con las dos cargadas el programa se podía trabar
            # al abrirlos. Los de Qt no usan GLib.
            from PySide6.QtCore import QCoreApplication, Qt
            QCoreApplication.setAttribute(Qt.AA_DontUseNativeDialogs, True)
        _app = QApplication.instance() or QApplication(sys.argv)
        _app.setApplicationName('chacmooltl')
        _app.setApplicationDisplayName(Info.EMESENE_NAME)
        _app.setDesktopFileName(os.environ.get('FLATPAK_ID') or 'chacmooltl')
        # con ventanas escondidas en la bandeja, cerrar la última no debe
        # terminar el programa: eso lo decide el Controller
        _app.setQuitOnLastWindowClosed(False)
        # árabe, hebreo y persa: las ventanas de derecha a izquierda
        try:
            from Language import get_language_manager
            get_language_manager().apply_layout_direction()
        except Exception:
            pass
        from . import media
        media.init()
    return _app


def quit_app(*args):
    '''termina el bucle de eventos (y con eso el programa)'''
    application().quit()


def qt_main(Controller):
    '''función principal de la interfaz de Qt'''
    app = application()
    setup()
    controller = Controller()
    controller.start()
    extension.set_default('quit', quit_app)
    # Qt no le devuelve el control a Python mientras espera eventos: sin
    # este reloj, Ctrl+C (SIGINT) o SIGTERM no se atenderían hasta que
    # pasara algo en la ventana
    from PySide6.QtCore import QTimer
    wake = QTimer()
    wake.timeout.connect(lambda: None)
    wake.start(500)
    app.exec()


qt_main.NAME = 'Qt main function'
qt_main.DESCRIPTION = 'This extension uses Qt 6 to build the GUI'
qt_main.AUTHOR = 'Chac Mool TL'
qt_main.WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

extension.category_register('main', qt_main)


def setup():
    '''registra los componentes de la interfaz de Qt'''
    application()

    from . import utils
    from . import Avatar
    from . import Dialog
    from . import Login
    from . import MainWindow
    from . import ContactList
    from . import Menus
    from . import NiceBar
    from . import PictureHandler
    from . import Placeholders
    from . import TrayIcon
    from . import UserPanel
    from . import Window

    extension.register('quit', quit_app)

    extension.category_register('dialog', Dialog.Dialog)
    extension.category_register('avatar', Avatar.Avatar)
    extension.category_register('nice bar', NiceBar.NiceBar)

    extension.category_register('login window', Login.Login)
    extension.category_register('connecting window', Login.ConnectingWindow)
    extension.category_register('window frame', Window.Window)
    extension.category_register('main window', MainWindow.MainWindow)
    extension.category_register('contact list', ContactList.ContactList)
    extension.category_register('user panel', UserPanel.UserPanel)

    extension.category_register('main menu', Menus.MainMenu)
    extension.category_register('menu contact', Menus.ContactMenu)
    extension.category_register('menu group', Menus.GroupMenu)
    extension.category_register('menu account', Menus.AccountMenu)
    extension.category_register('menu status', Menus.StatusMenu)

    extension.category_register('below menu', Placeholders.EmptyWidget)
    extension.category_register('below panel', Placeholders.EmptyWidget)
    extension.category_register('below userlist', Placeholders.EmptyWidget)

    # conversaciones
    from . import Conversation
    from . import ConversationManager
    from . import ConversationParts
    from . import TextBox
    extension.category_register('conversation window',
                                ConversationManager.ConversationManager)
    extension.category_register('conversation', Conversation.Conversation)
    extension.category_register('conversation header',
                                ConversationParts.Header)
    extension.category_register('conversation info',
                                ConversationParts.ContactInfoList)
    extension.category_register('conversation input', TextBox.InputText)
    extension.category_register('conversation output', TextBox.OutputText)
    extension.category_register('conversation toolbar',
                                ConversationParts.ConversationToolbar)
    extension.category_register('filetransfer pool',
                                ConversationParts.TransfersBar)

    # preferencias, foto de la cuenta, depuración
    from . import Preferences
    from . import AvatarChooser
    from . import DebugWindow
    extension.category_register('preferences', Preferences.Preferences,
                                single_instance=True)
    extension.category_register('avatar chooser',
                                AvatarChooser.AvatarChooser)
    extension.category_register('debug window', DebugWindow.DebugWindow)

    extension.category_register('picture handler',
                                PictureHandler.PictureHandler)
    extension.category_register('toolkit tags', utils.QtTags)

    # ícono junto al reloj y notificaciones de escritorio
    extension.register('tray icon', TrayIcon.TrayIcon)
    extension.set_default('tray icon', TrayIcon.TrayIcon)
    extension.category_register('notificationGUI', TrayIcon.notify)
    from . import Popups
    extension.register('notificationGUI', Popups.QtPopup)
