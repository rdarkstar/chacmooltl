# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''partes de la ventana de conversación: encabezado, barra de botones,
panel de fotos y lista de participantes de una sala'''

import logging

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QWidget, QLabel, QHBoxLayout, QVBoxLayout,
                               QToolBar, QToolButton, QMenu, QStyle,
                               QTreeWidget, QTreeWidgetItem, QSizePolicy,
                               QDialog, QFormLayout, QPushButton)

import e3
import gui
import extension

from . import utils

log = logging.getLogger('qt6ui.ConversationParts')


class Header(QLabel):
    '''nombre y mensaje del contacto, arriba de la conversación'''
    INFO_TPL = '%s[$nl][$small]%s[$/small]'
    NAME = 'Header'
    DESCRIPTION = 'The widget that displays information about the ' \
                  'conversation'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, session, members):
        QLabel.__init__(self)
        self.session = session
        self.members = members
        self._lines = ('', '')
        self.setTextFormat(Qt.RichText)
        self.setWordWrap(True)
        self.setContentsMargins(4, 2, 4, 2)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_menu)

    def _set_information(self, lines):
        self._lines = lines
        if len(lines) == 3:
            self.setText(self._contact_html(*lines))
        else:
            self.setText(utils.markup_to_html(Header.INFO_TPL % lines))

    def _contact_html(self, message, name, status):
        '''conversación con una persona: su nombre un par de puntos más
        grande y en negrita, junto el estado (en letra normal) y debajo su
        mensaje personal, en chico'''
        size = self.font().pointSizeF()
        size = '%gpt' % (size + 2) if size > 0 else 'large'
        html = '<span style="font-size: %s; font-weight: bold">%s</span>' % (
            size, utils.markup_to_html(name))
        if status:
            html += '&nbsp;&nbsp;<span style="font-weight: normal">' \
                '%s</span>' % utils.markup_to_html(status, False)
        if message:
            html += '<br><small>%s</small>' % utils.markup_to_html(message)
        return html

    def _get_information(self):
        return self._lines

    information = property(fget=_get_information, fset=_set_information)

    def _contacts(self):
        return [self.session.contacts.safe_get(member)
                for member in self.members]

    def _on_menu(self, pos):
        menu = QMenu(self)
        menu.addAction(_('Copy nick')).triggered.connect(
            lambda: utils.set_clipboard(
                ', '.join(c.nick for c in self._contacts())))
        menu.addAction(_('Copy personal message')).triggered.connect(
            lambda: utils.set_clipboard(
                ', '.join(c.message for c in self._contacts())))
        menu.addAction(_('Copy mail')).triggered.connect(
            lambda: utils.set_clipboard(', '.join(self.members)))
        menu.exec(self.mapToGlobal(pos))

    def set_sensitive(self, value):
        self.setEnabled(bool(value))


class ConversationToolbar(QToolBar):
    '''fuente, color, emoticonos, GIF, zumbido, invitar, enviar archivo,
    limpiar, bloquear y mostrar u ocultar las fotos'''
    NAME = 'Conversation Toolbar'
    DESCRIPTION = 'The toolbar for a conversation'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, handler, session):
        QToolBar.__init__(self)
        self.handler = handler
        self.session = session
        self.on_encryption = None      # lo pone la conversación
        self.on_fingerprints = None    # idem: ventana de huellas
        self.on_call = None            # idem: llamar (con video: bool)
        self.on_group_call = None      # idem: videochat del grupo
        self._calls_visible = False
        self._group_call_visible = False
        self.encryption_is_room = False  # idem: textos de sala
        self._encryption_state = None
        self.setFocusPolicy(Qt.NoFocus)
        self.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.session.config.subscribe(self._on_color_changed, 'font_color')
        self.draw()

    def _on_color_changed(self, value):
        '''el botón de color muestra el color elegido'''
        try:
            if not gui.theme.image_theme.tool_font_color:
                self.color.setIcon(self._letter_icon(value))
        except RuntimeError:
            self.session.config.unsubscribe(self._on_color_changed,
                                            'font_color')

    def _icon(self, path, standard=None, theme_names=(), fallback=None):
        '''ícono del tema de imágenes; si no trae, el del sistema (por
        nombre), uno estándar de Qt o fallback'''
        from PySide6.QtGui import QIcon
        icon = utils.icon(path) if path else QIcon()
        for name in theme_names:
            if not icon.isNull():
                break
            icon = QIcon.fromTheme(name)
        if icon.isNull() and fallback is not None:
            icon = fallback
        if icon.isNull() and standard is not None:
            icon = self.style().standardIcon(standard)
        return icon

    def _emoji_first(self, emoji, theme_names, standard=None, path=None):
        '''el del tema de imágenes (path), si trae; si no, el emoji del
        tema de emoticonos; si tampoco, el ícono del sistema (por nombre)
        o uno estándar de Qt'''
        if path:
            icon = utils.icon(path)
            if not icon.isNull():
                return icon
        icon = self._emote_icon(emoji)
        if icon is not None and not icon.isNull():
            return icon
        return self._icon(None, standard=standard, theme_names=theme_names)

    def _letter_icon(self, color=None):
        '''una "A" (fuente) o una "A" subrayada con el color elegido'''
        from PySide6.QtGui import QIcon, QPixmap, QPainter, QFont, QColor
        pixmap = QPixmap(22, 22)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        font = QFont(QToolBar.font(self))
        font.setBold(True)
        font.setPixelSize(15 if color else 17)
        painter.setFont(font)
        painter.setPen(self.palette().windowText().color())
        painter.drawText(pixmap.rect().adjusted(0, -3 if color else 0, 0, 0),
                         Qt.AlignCenter, 'A')
        if color:
            painter.fillRect(3, 16, 16, 4, QColor(color))
        painter.end()
        return QIcon(pixmap)

    def _emote_icon(self, shortcut):
        theme = gui.theme.emote_theme
        path = theme.emote_to_path(shortcut, True)
        if path is None:
            # tema de emojis: la carita de texto se busca como emoji
            from gui.base import Emoji
            emoji = Emoji.ascii_to_emoji(shortcut)
            path = theme.emote_to_path(emoji, True) if emoji else None
        return utils.icon(path) if path else None

    def _build_format_button(self):
        '''«B»: negrita, cursiva, subrayado... para lo elegido en el cuadro
        de escribir (Telegram)'''
        from PySide6.QtGui import QKeySequence
        from PySide6.QtWidgets import QMenu
        from .TextBox import FORMATS, CLEAR_FORMAT_KEY, format_labels
        labels = format_labels()
        menu = QMenu(self)
        for name, key in FORMATS:
            action = menu.addAction(labels[name])
            action.setShortcut(QKeySequence(key))
            action.setShortcutContext(Qt.WidgetShortcut)
            action.triggered.connect(
                lambda checked=False, n=name: self._on_format(n))
            font = action.font()
            if name == 'bold':
                font.setBold(True)
            elif name == 'italic':
                font.setItalic(True)
            elif name == 'underline':
                font.setUnderline(True)
            elif name == 'strike':
                font.setStrikeOut(True)
            elif name == 'code':
                font.setFamilies(['monospace'])
            action.setFont(font)
        menu.addSeparator()
        clear = menu.addAction(_('Remove formatting'))
        clear.setShortcut(QKeySequence(CLEAR_FORMAT_KEY))
        clear.setShortcutContext(Qt.WidgetShortcut)
        clear.triggered.connect(lambda checked=False: self._on_format(None))
        action = QAction('B', self)
        action.setToolTip(_('Format the selected text (bold, italic, '
                            'spoiler...)'))
        action.setMenu(menu)
        action.triggered.connect(lambda *args: self._show_format_menu())
        self.addAction(action)
        button = self.widgetForAction(action)
        if isinstance(button, QToolButton):
            button.setToolButtonStyle(Qt.ToolButtonTextOnly)
            button.setPopupMode(QToolButton.InstantPopup)
            font = button.font()
            font.setBold(True)
            font.setFamilies(['serif'])
            font.setPointSizeF(font.pointSizeF() * 1.15)
            button.setFont(font)
        self._format_menu = menu
        return action

    def _show_format_menu(self):
        button = self.widgetForAction(self.format)
        if button is not None:
            button.showMenu()

    def _on_format(self, name):
        conversation = getattr(self.handler, 'conversation', None)
        box = getattr(conversation, 'input', None)
        if box is not None and hasattr(box, 'toggle_format'):
            box.toggle_format(name)
            box.setFocus()

    def _add(self, text, callback, icon=None):
        action = QAction(text, self)
        if icon is not None:
            action.setIcon(icon)
        action.setToolTip(text)
        action.triggered.connect(lambda *args: callback())
        self.addAction(action)
        return action

    def draw(self):
        self.clear()
        small = self.session.config.get_or_set('b_toolbar_small', False)
        size = 16 if small else 22
        self.setIconSize(utils.icon_size(size))
        theme = gui.theme.image_theme
        handler = self.handler
        has = handler.session_service_supported
        Session = e3.Session

        # la letra y el color solo se ven aquí: no viajan con el mensaje
        self.font = self._add(_('Select font (only for me)'),
                              handler.on_font_selected,
                              self._icon(theme.tool_font,
                                         theme_names=('preferences-desktop-font',),
                                         fallback=self._letter_icon()))
        color = '#000000'
        try:
            color = self.session.config.get_or_set('font_color', '#000000')
        except Exception:
            pass
        self.color = self._add(_('Select font color (only for me)'),
                               handler.on_color_selected,
                               self._icon(theme.tool_font_color,
                                          fallback=self._letter_icon(color)))
        self.format = None
        if getattr(self.session, 'supports_formatting', False):
            self.format = self._build_format_button()
        self.addSeparator()
        self.emotes = self._add(_('Send an emoticon'),
                                handler.on_emotes_selected,
                                self._icon(theme.tool_emotes,
                                           theme_names=('face-smile',),
                                           fallback=self._emote_icon(':D')))
        self.gif = self._add(_('Send a GIF'), handler.on_gif_selected)
        self.gif.setText('GIF')
        gif_button = self.widgetForAction(self.gif)
        if isinstance(gif_button, QToolButton):
            gif_button.setToolButtonStyle(Qt.ToolButtonTextOnly)
            font = gif_button.font()
            font.setBold(True)
            gif_button.setFont(font)
        self.nudge = None
        if getattr(self.session, 'supports_attention', True):
            self.nudge = self._add(
                _('Request attention'), handler.on_notify_attention_selected,
                self._icon(theme.tool_nudge, fallback=self._emote_icon(':S'),
                           standard=QStyle.SP_MessageBoxWarning))

        # llamadas de Telegram: solo en chats con una persona y si
        # py-tgcalls está instalado (los muestra la conversación)
        self.addSeparator()
        # primero el emoji (a color, como los demás botones): los íconos
        # del sistema para esto suelen ser «simbólicos», grises claros, y
        # parecían botones desactivados
        self.call = self._add(
            _('Voice call'), lambda: self._on_call(False),
            self._emoji_first(u'\U0001f4de', ('call-start', 'phone')))
        self.video_call = self._add(
            _('Video call'), lambda: self._on_call(True),
            self._emoji_first(u'\U0001f4f9', ('camera-web', 'camera-video')))
        self.group_call = self._add(
            _('Video chat'), self._on_group_call,
            self._emoji_first(u'\U0001f4de', ('call-start', 'phone')))
        self.set_calls_visible(self._calls_visible)
        self.set_group_call_visible(self._group_call_visible)

        self.invite = self.invite_file_transfer = None
        if has(Session.SERVICE_CONTACT_INVITE):
            self.addSeparator()
            self.invite = self._add(_('Invite a buddy'),
                                    handler.on_invite_selected,
                                    self._icon(theme.tool_invite,
                                               theme_names=('list-add',),
                                               standard=QStyle.SP_FileDialogNewFolder))
        if has(Session.SERVICE_FILETRANSFER):
            self.invite_file_transfer = self._add(
                _('Send a file'), handler.on_invite_file_transfer_selected,
                self._emoji_first(u'\U0001f4ce', ('document-send', 'go-up'),
                                  QStyle.SP_ArrowUp,
                                  theme.tool_file_transfer))
        self.addSeparator()
        self.clean = None
        # donde los mensajes se borran de verdad (Telegram) no se ofrece
        # limpiar la ventana: solo los escondía hasta volver a abrirla
        if not getattr(self.session, 'supports_delete', False):
            self.clean = self._add(_('Clean the conversation'),
                                   handler.on_clean_selected,
                                   self._icon(theme.tool_clean,
                                              QStyle.SP_DialogResetButton,
                                              ('edit-clear',)))
        self.ublock = None
        if has(Session.SERVICE_CONTACT_BLOCK):
            self.ublock = self._add(_('Block/Unblock contact'),
                                    handler.on_ublock_selected,
                                    self._icon(theme.tool_block,
                                               QStyle.SP_DialogNoButton))
        self.addSeparator()
        self.encryption = self._add(_('Encryption'), self._on_encryption)
        # botón dividido: clic prende o apaga; la flechita abre el menú
        # con la ventana de huellas
        self.encryption_menu = QMenu(self)
        self.encryption_toggle = self.encryption_menu.addAction('')
        self.encryption_toggle.triggered.connect(
            lambda *args: self._on_encryption())
        fingerprints = self.encryption_menu.addAction(
            _('Device fingerprints...'))
        fingerprints.triggered.connect(lambda *args: self._on_fingerprints())
        button = self.widgetForAction(self.encryption)
        if isinstance(button, QToolButton):
            button.setMenu(self.encryption_menu)
            button.setPopupMode(QToolButton.MenuButtonPopup)
        self.set_encryption_state(self._encryption_state)
        self.toggle_avatar = self._add(_('Hide/Show avatar'),
                                       handler.on_toggle_avatar_selected)
        self.update_toggle_avatar_icon(self.session.config.b_show_info)

    def _on_call(self, video):
        if self.on_call is not None:
            self.on_call(video)

    def _on_group_call(self):
        if self.on_group_call is not None:
            self.on_group_call()

    def set_group_call_visible(self, visible):
        self._group_call_visible = bool(visible)
        action = getattr(self, 'group_call', None)
        if action is not None:
            try:
                action.setVisible(self._group_call_visible)
            except RuntimeError:
                pass

    def set_calls_visible(self, visible):
        '''muestra u oculta los botones de llamar'''
        self._calls_visible = bool(visible)
        for action in (getattr(self, 'call', None),
                       getattr(self, 'video_call', None)):
            if action is not None:
                try:
                    action.setVisible(self._calls_visible)
                except RuntimeError:
                    pass       # la conversación ya se cerró

    def _on_encryption(self):
        if self.on_encryption is not None:
            self.on_encryption()

    def _on_fingerprints(self):
        if self.on_fingerprints is not None:
            self.on_fingerprints()

    # estado -> (cerrado, advertencia, descripción)
    ENCRYPTION_STATES = {
        'on': (True, False,
               _('OMEMO encryption is on. Click to turn it off for this '
                 'contact.')),
        'off': (False, False,
                _('Messages are sent without encryption. Click to turn '
                  'OMEMO encryption on.')),
        'no-support': (False, False,
                       _('This contact has no OMEMO encryption: messages '
                         'are sent without it. Click to require '
                         'encryption anyway.')),
        'required': (True, True,
                     _('Encryption is required but this contact has no '
                       'OMEMO encryption: messages will NOT be sent. Click '
                       'to turn encryption off for this contact.')),
        'unknown': (False, False,
                    _('Checking whether this contact has OMEMO '
                      'encryption...')),
        'unavailable': (False, False,
                        _('OMEMO encryption is not available: install '
                          'slixmpp-omemo.')),
        'room-unsuitable': (False, False,
                            _('This room does not allow OMEMO encryption: '
                              'it must be members-only and show the real '
                              'addresses of its participants. Messages are '
                              'sent without encryption.')),
        'room-required': (True, True,
                          _('Encryption is on for this room but the room '
                            'no longer allows it: messages will NOT be '
                            'sent. Click to turn encryption off for this '
                            'room.')),
        'unavailable-required': (True, True,
                                 _('Encryption is required for this '
                                   'contact but OMEMO is not available: '
                                   'messages will NOT be sent. Install '
                                   'slixmpp-omemo or click to turn '
                                   'encryption off.')),
    }

    ROOM_ENCRYPTION_STATES = {
        'on': (True, False,
               _('OMEMO encryption is on for this room. Click to turn it '
                 'off.')),
        'off': (False, False,
                _('Messages to this room are sent without encryption. '
                  'Click to turn OMEMO encryption on.')),
        'unknown': (False, False,
                    _('Checking whether this room allows OMEMO '
                      'encryption...')),
    }

    def set_encryption_state(self, state):
        '''el candado: None lo oculta (salas, servicios sin OMEMO)'''
        self._encryption_state = state
        action = getattr(self, 'encryption', None)
        if action is None:
            return
        info = self.ENCRYPTION_STATES.get(state)
        if self.encryption_is_room:
            info = self.ROOM_ENCRYPTION_STATES.get(state, info)
        try:
            action.setVisible(info is not None)
        except RuntimeError:
            return   # la conversación ya se cerró
        if info is None:
            return
        closed, warning, text = info
        action.setIcon(utils.lock_icon(self.iconSize().width(), closed,
                                       warning))
        action.setToolTip(text)
        action.setText(text)
        toggle = getattr(self, 'encryption_toggle', None)
        if toggle is not None:
            if state == 'unavailable':
                toggle.setText(_('How to enable OMEMO encryption...'))
            elif state == 'room-unsuitable':
                toggle.setText(_('Why this room is not encrypted...'))
            elif state in ('on', 'required', 'unavailable-required',
                           'room-required'):
                toggle.setText(_('Turn encryption off'))
            else:
                toggle.setText(_('Turn encryption on'))

    def remove_subscriptions(self):
        self.session.config.unsubscribe(self._on_color_changed, 'font_color')

    def redraw_ublock_button(self, contact_unblocked):
        if self.ublock is None:
            return
        theme = gui.theme.image_theme
        if contact_unblocked:
            self.ublock.setToolTip(_('Block contact'))
            self.ublock.setIcon(self._icon(theme.tool_block,
                                           QStyle.SP_DialogNoButton))
        else:
            self.ublock.setToolTip(_('Unblock contact'))
            self.ublock.setIcon(self._icon(theme.tool_unblock,
                                           QStyle.SP_DialogYesButton))

    def update_toggle_avatar_icon(self, show):
        on_left = self.session.config.get_or_set('b_avatar_on_left', False)
        # de derecha a izquierda la ventana va al revés: la foto «a la
        # izquierda» queda a la derecha (y la flecha apunta hacia ella)
        if self.layoutDirection() == Qt.RightToLeft:
            on_left = not on_left
        if show:
            self.toggle_avatar.setToolTip(_('Hide avatar'))
            standard = QStyle.SP_ArrowLeft if on_left else \
                QStyle.SP_ArrowRight
        else:
            self.toggle_avatar.setToolTip(_('Show avatar'))
            standard = QStyle.SP_ArrowRight if on_left else \
                QStyle.SP_ArrowLeft
        self.toggle_avatar.setIcon(self.style().standardIcon(standard))

    def set_ublock_sensitive(self, value):
        if self.ublock is not None:
            self.ublock.setEnabled(bool(value))

    def set_sensitive(self, is_sensitive, force_sensitive_block_button=False):
        if self.ublock is not None:
            self.ublock.setEnabled(force_sensitive_block_button or
                                   is_sensitive)
        self.toggle_avatar.setEnabled(force_sensitive_block_button or
                                      is_sensitive)
        for action in (self.font, self.color, self.emotes, self.gif,
                       self.nudge, self.clean, self.invite,
                       self.invite_file_transfer):
            if action is not None:
                action.setEnabled(bool(is_sensitive))

    def set_visible(self, value):
        self.setVisible(bool(value))


class ContactInfoList(QWidget):
    '''a un lado de la conversación: la foto del contacto arriba (o la
    lista de participantes en un grupo) y la propia abajo'''
    NAME = _('Pictures and list of participants')
    DESCRIPTION = _('Side panel with the picture of the contact and yours. '
                    'In group conversations it shows the list of '
                    'participants with their status.')
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, session, members):
        QWidget.__init__(self)
        self.session = session
        self.members = list(members)
        Avatar = extension.get_default('avatar')
        size = session.config.get_or_set('i_conv_avatar_size', 64)

        self.his_avatar = Avatar(cell_dimension=size)
        self.his_avatar.setToolTip(_('Click to see informations'))
        self.his_avatar.setCursor(Qt.PointingHandCursor)
        self.his_avatar.mousePressEvent = self._on_his_avatar_click
        self.avatar = Avatar(cell_dimension=size)
        self.avatar.set_from_file(session.config.last_avatar)
        if session.session_has_service(e3.Session.SERVICE_PROFILE_PICTURE):
            self.avatar.setToolTip(_('Click here to set your avatar'))
            self.avatar.setCursor(Qt.PointingHandCursor)
            self.avatar.mousePressEvent = self._on_avatar_click

        self.participants = QTreeWidget()
        self.participants.setHeaderHidden(True)
        self.participants.setRootIsDecorated(False)
        self.participants.setFocusPolicy(Qt.NoFocus)
        self.participants.setMinimumWidth(150)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.his_avatar, 0, Qt.AlignHCenter)
        layout.addWidget(self.participants, 1)
        layout.addStretch(1)
        layout.addWidget(self.avatar, 0, Qt.AlignHCenter)
        self._stretch = layout.itemAt(2)

        if len(self.members) == 1:
            self.update_single(self.members)
        elif len(self.members) > 1:
            self.update_group(self.members)

    def update_single(self, members):
        self.members = list(members)
        contact = self.session.contacts.safe_get(members[0])
        self.his_avatar.set_from_file(contact.picture)
        self.his_avatar.show()
        self.participants.hide()

    def update_group(self, members):
        self.members = list(members)
        self.his_avatar.hide()
        self.participants.clear()
        for member in self.members:
            contact = self.session.contacts.safe_get(member)
            item = QTreeWidgetItem([contact.display_name])
            item.setIcon(0, utils.status_icon(contact.status))
            item.setToolTip(0, '%s\n%s' % (contact.display_name,
                                           contact.account))
            self.participants.addTopLevelItem(item)
        self.participants.show()

    def _on_avatar_click(self, event):
        chooser = extension.get_and_instantiate('avatar chooser',
                                                self.session)
        if chooser is not None:
            chooser.show()

    def _on_his_avatar_click(self, event):
        if self.members:
            extension.get_default('dialog').contact_information_dialog(
                self.session, self.members[0])

    def _on_avatarsize_changed(self, value):
        self.avatar.dimension = value
        self.his_avatar.dimension = value

    def set_sensitive(self, value):
        self.setEnabled(bool(value))

    def set_visible(self, value):
        self.setVisible(bool(value))

    def destroy(self):
        self.avatar.stop()
        self.his_avatar.stop()


# --- lista de participantes de una sala (MUC) ---

ROLE_ORDER = {'moderator': 0, 'participant': 1, 'visitor': 2}


def _role_names():
    return {'moderator': _('Moderator'), 'participant': _('Participant'),
            'visitor': _('Visitor')}


def _affiliation_names():
    return {'owner': _('Owner'), 'admin': _('Administrator'),
            'member': _('Member'), 'outcast': _('Banned'), 'none': _('None')}


class MucOccupantList(QTreeWidget):
    '''lista de participantes de una sala'''

    def __init__(self, session, room):
        QTreeWidget.__init__(self)
        self.session = session
        self.room = room
        self._info_windows = []
        self.setRootIsDecorated(False)
        self.setMinimumWidth(100)
        self.setHeaderLabels([_('Participants')])
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_menu)
        self.itemActivated.connect(
            lambda item, column: self.open_private(item.data(0, Qt.UserRole)))
        session.signals.muc_occupants_changed.subscribe(
            self._on_occupants_changed)
        session.signals.muc_occupant_info.subscribe(self._on_occupant_info)
        get_occupants = getattr(session, 'get_muc_occupants', None)
        if get_occupants is not None:
            self._fill(get_occupants(room))

    def unsubscribe(self):
        self.session.signals.muc_occupants_changed.unsubscribe(
            self._on_occupants_changed)
        self.session.signals.muc_occupant_info.unsubscribe(
            self._on_occupant_info)
        for window in self._info_windows:
            window.close()
        self._info_windows = []

    def _fill(self, occupants):
        self.clear()
        roles = _role_names()
        rows = []
        for nick, info in occupants.items():
            status = info.get('status', e3.status.ONLINE)
            role = info.get('role', '')
            item = QTreeWidgetItem([nick])
            item.setData(0, Qt.UserRole, nick)
            item.setIcon(0, utils.status_icon(status))
            font = item.font(0)
            font.setBold(role == 'moderator')
            font.setItalic(role == 'visitor')
            item.setFont(0, font)
            tooltip = [nick, e3.status.STATUS.get(status, '')]
            if role:
                tooltip.append(roles.get(role, role))
            if info.get('message'):
                tooltip.append(info['message'])
            item.setToolTip(0, '\n'.join(tooltip))
            rows.append(('%d%s' % (ROLE_ORDER.get(role, 3), nick.lower()),
                         item))
        for _key, item in sorted(rows, key=lambda row: row[0]):
            self.addTopLevelItem(item)
        self.setHeaderLabels(['%s (%d)' % (_('Participants'),
                                           len(occupants))])

    def _on_occupants_changed(self, room, occupants):
        if room == self.room:
            self._fill(occupants)

    def _on_menu(self, pos):
        item = self.itemAt(pos)
        if item is None:
            return
        nick = item.data(0, Qt.UserRole)
        menu = QMenu(self)
        menu.addAction(_('Private chat')).triggered.connect(
            lambda: self.open_private(nick))
        menu.addAction(_('Information')).triggered.connect(
            lambda: self.request_info(nick))
        menu.exec(self.viewport().mapToGlobal(pos))

    def open_private(self, nick):
        open_private = getattr(self.session, 'open_muc_private', None)
        if open_private is not None and nick:
            open_private(self.room, nick)

    def request_info(self, nick):
        request = getattr(self.session, 'request_muc_occupant_info', None)
        if request is not None:
            request(self.room, nick)

    def _on_occupant_info(self, room, nick, info):
        if room != self.room:
            return
        window = OccupantInfoWindow(nick, info, self.window())
        window.finished.connect(lambda *a: self._info_windows.remove(window)
                                if window in self._info_windows else None)
        self._info_windows.append(window)
        window.show()


class OccupantInfoWindow(QDialog):
    '''datos de un participante: lo que da la sala más su vCard'''

    def __init__(self, nick, info, parent=None):
        QDialog.__init__(self, parent)
        self.setWindowTitle(_('Information about %s') % nick)
        self.setAttribute(Qt.WA_DeleteOnClose)
        box = QHBoxLayout()
        avatar = info.get('avatar')
        if avatar:
            picture = QLabel()
            picture.setPixmap(utils.avatar_pixmap(avatar, 96))
            picture.setAlignment(Qt.AlignTop)
            box.addWidget(picture)
        form = QFormLayout()
        roles, affiliations = _role_names(), _affiliation_names()
        rows = [
            (_('Nickname in the room'), nick),
            (_('Name'), info.get('fullname', '')),
            (_('Nickname'), info.get('nickname', '')),
            (_('Address'), info.get('jid', '') or _('Hidden by the room')),
            (_('Resource'), info.get('resource', '')),
            (_('Program'), info.get('client', '')),
            (_('Operating system'), info.get('os', '')),
            (_('Status'), e3.status.STATUS.get(info.get('status'), '')),
            (_('Message'), info.get('message', '')),
            (_('Role'), roles.get(info.get('role', ''),
                                  info.get('role', ''))),
            (_('Affiliation'), affiliations.get(
                info.get('affiliation', ''), info.get('affiliation', ''))),
            (_('Birthday'), info.get('birthday', '')),
            (_('Website'), info.get('url', '')),
            (_('About'), info.get('description', '')),
        ]
        for label, value in rows:
            if not value:
                continue
            text = QLabel(str(value))
            text.setWordWrap(True)
            text.setTextInteractionFlags(Qt.TextSelectableByMouse)
            form.addRow(label + ':', text)
        box.addLayout(form, 1)
        close = QPushButton(_('Close'))
        close.clicked.connect(self.close)
        layout = QVBoxLayout(self)
        layout.addLayout(box)
        layout.addWidget(close, 0, Qt.AlignRight)


def _size_text(size):
    size = float(size or 0)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if size < 1024 or unit == 'GB':
            return ('%d %s' if unit == 'B' else '%.1f %s') % (size, unit)
        size /= 1024


class TransferWidget(QWidget):
    """una transferencia: barra de progreso con el nombre del archivo y
    botones para aceptar, rechazar, cancelar, abrir o cerrar"""

    def __init__(self, bar, transfer):
        QWidget.__init__(self)
        from PySide6.QtWidgets import QProgressBar
        self.bar = bar
        self.transfer = transfer
        self.handler = gui.base.FileTransferHandler(bar.session, transfer)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(True)
        self.progress.setMinimumWidth(180)
        self.progress.setContextMenuPolicy(Qt.CustomContextMenu)
        self.progress.customContextMenuRequested.connect(self._on_menu)
        self.progress.mouseDoubleClickEvent = self._on_double_click
        self.buttons = QHBoxLayout()
        self.buttons.setSpacing(0)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(self.progress, 1)
        layout.addLayout(self.buttons)
        self.update_progress()

    def _button(self, standard, tooltip, callback):
        button = QToolButton()
        button.setAutoRaise(True)
        button.setIcon(self.style().standardIcon(standard))
        button.setToolTip(tooltip)
        button.clicked.connect(callback)
        self.buttons.addWidget(button)

    def update_progress(self):
        transfer = self.transfer
        if transfer.state == transfer.RECEIVED:
            fraction = 1.0
        else:
            fraction = transfer.get_fraction() or 0.0
        self.progress.setValue(int(fraction * 1000))
        self.progress.setFormat(transfer.filename)
        tips = [transfer.filename, _size_text(transfer.size)]
        states = {transfer.WAITING: _('Waiting'),
                  transfer.TRANSFERRING: _('Transferring'),
                  transfer.RECEIVED: _('Completed'),
                  transfer.FAILED: _('Failed'),
                  transfer.CANCELED: _('Canceled')}
        tips.append(_('Status:') + ' ' + states.get(transfer.state, ''))
        if transfer.state == transfer.TRANSFERRING:
            try:
                tips.append(_('Average speed:') + ' ' +
                            _size_text(transfer.get_speed()) + '/s')
            except Exception:
                pass
        self.progress.setToolTip('\n'.join(tips))
        self._update_buttons()

    def _update_buttons(self):
        while self.buttons.count():
            item = self.buttons.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        transfer = self.transfer
        state = transfer.state
        incoming = transfer.sender != 'Me'
        if state == transfer.WAITING and incoming:
            self._button(QStyle.SP_DialogApplyButton, _('Accept transfer'),
                         self.handler.accept)
        if state in (transfer.WAITING, transfer.TRANSFERRING):
            tip = _('Reject transfer') if state == transfer.WAITING and \
                incoming else _('Cancel transfer')
            self._button(QStyle.SP_DialogCancelButton, tip, self._on_cancel)
        if state in (transfer.RECEIVED, transfer.FAILED):
            self._button(QStyle.SP_DialogCloseButton, _('Close transfer'),
                         self._on_close)
        if state == transfer.CANCELED:
            self._on_close()

    def _on_double_click(self, event):
        if self.transfer.state == self.transfer.RECEIVED:
            self.handler.open()

    def _on_menu(self, pos):
        if self.transfer.state != self.transfer.RECEIVED:
            return
        menu = QMenu(self)
        menu.addAction(_('Open file')).triggered.connect(self.handler.open)
        menu.addAction(_('Open folder')).triggered.connect(
            self.handler.opendir)
        menu.exec(self.progress.mapToGlobal(pos))

    def _on_cancel(self):
        self.handler.cancel()
        self._on_close()

    def _on_close(self):
        self.bar.remove_widget(self)


class TransfersBar(QWidget):
    """las transferencias de archivos de la conversación, debajo de los
    mensajes"""

    def __init__(self, session):
        QWidget.__init__(self)
        self.session = session
        self.transfers = {}
        self.layout_ = QHBoxLayout(self)
        self.layout_.setContentsMargins(0, 0, 0, 0)
        self.layout_.addStretch(1)
        self.hide()

    def add(self, transfer):
        widget = TransferWidget(self, transfer)
        self.transfers[transfer] = widget
        self.layout_.insertWidget(self.layout_.count() - 1, widget)
        self.show()

    def _refresh(self, transfer):
        widget = self.transfers.get(transfer)
        if widget is not None:
            widget.update_progress()

    def accepted(self, transfer):
        widget = self.transfers.get(transfer)
        if widget is not None:
            widget.handler.accepted()
            widget.update_progress()

    def update(self, transfer=None):
        if transfer is not None:
            self._refresh(transfer)

    def finished(self, transfer):
        transfer.state = transfer.RECEIVED
        self._refresh(transfer)

    def canceled(self, transfer):
        transfer.state = transfer.CANCELED
        self._refresh(transfer)

    def remove_widget(self, widget):
        for transfer, other in list(self.transfers.items()):
            if other is widget:
                del self.transfers[transfer]
        self.layout_.removeWidget(widget)
        widget.deleteLater()
        if not self.transfers:
            self.hide()
