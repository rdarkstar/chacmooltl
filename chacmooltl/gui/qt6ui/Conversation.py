# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''una conversación (una pestaña de la ventana de conversaciones)'''

import copy
import datetime
import logging
import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
                               QPushButton, QLabel, QFrame, QListWidget,
                               QListWidgetItem)

import e3
import gui
import extension

from . import utils

log = logging.getLogger('qt6ui.Conversation')


class Conversation(gui.Conversation, QWidget):
    '''lo que hay en una pestaña: encabezado, mensajes, barra, cuadro para
    escribir, fotos (o participantes de la sala)'''
    NAME = 'Conversation'
    DESCRIPTION = 'The widget that displays a conversation'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, session, cid, update_win, tab_label, members=None):
        QWidget.__init__(self)
        # su fondo lo puede poner la apariencia (Luna M)
        self.setAttribute(Qt.WA_StyledBackground, True)
        gui.Conversation.__init__(self, session, cid, update_win, members)
        self.tab_label = tab_label
        self.tab_index = -1
        config = session.config

        self._header_visible = config.b_show_header
        self._image_visible = config.b_show_info
        self._toolbar_visible = config.b_show_toolbar
        self.show_avatar_in_taskbar = config.get_or_set(
            'b_show_avatar_in_taskbar', True)

        Header = extension.get_default('conversation header')
        OutputText = extension.get_default('conversation output')
        InputText = extension.get_default('conversation input')
        ContactInfo = extension.get_default('conversation info')
        Toolbar = extension.get_default('conversation toolbar')
        TransfersBar = extension.get_default('filetransfer pool')
        BelowConversation = extension.get_default('below conversation')
        if BelowConversation is not None:
            self.below_conversation = BelowConversation(self, session)

        # sala MUC (o privado desde una sala) y ventana de la sala misma
        self._is_muc = self._ask_session('is_muc_conversation')
        self._is_muc_room = self._is_muc and \
            self._ask_session('is_muc_room')
        self.occupant_list = None

        self.header = Header(session, self.members)
        if self.is_group_chat or self._is_muc:
            self.header.setEnabled(False)

        toolbar_handler = gui.base.ConversationToolbarHandler(
            session, gui.theme, self)
        self.toolbar = Toolbar(toolbar_handler, session)
        self.output = OutputText(config, gui.base.OutputViewHandler(self))
        if session.conversation_start_locked:
            self.output.lock()
        self.input = InputText(session, self._on_send_message,
                               self.cycle_history, self._on_files_dropped,
                               self._send_typing_notification)
        self.input.setMinimumHeight(40)

        self.info = ContactInfo(session, self.members)
        if self.is_group_chat or self._is_muc:
            self.info.setEnabled(False)
        self.transfers_bar = TransfersBar(session)

        # cuadro para escribir con la barra arriba y el botón Enviar
        self.send_button = QPushButton(_('Send'))
        self.send_button.setToolTip(_('Send the message'))
        self.send_button.setFocusPolicy(Qt.NoFocus)
        self.send_button.clicked.connect(self._on_send_button_clicked)
        input_frame = QFrame()
        input_frame.setFrameShape(QFrame.StyledPanel)
        input_layout = QVBoxLayout(input_frame)
        input_layout.setContentsMargins(0, 0, 0, 0)
        input_layout.setSpacing(0)
        input_layout.addWidget(self.toolbar)
        # «Respondiendo a ...» con su botón para cancelar (Telegram)
        self.reply_bar = QWidget()
        reply_layout = QHBoxLayout(self.reply_bar)
        reply_layout.setContentsMargins(6, 2, 2, 2)
        self.reply_label = QLabel()
        self.reply_label.setTextFormat(Qt.RichText)
        reply_close = QPushButton(u'\u2715')
        reply_close.setFlat(True)
        reply_close.setFocusPolicy(Qt.NoFocus)
        reply_close.setToolTip(_('Cancel the reply'))
        reply_close.clicked.connect(self.cancel_reply)
        reply_layout.addWidget(self.reply_label, 1)
        reply_layout.addWidget(reply_close)
        self.reply_bar.hide()
        input_layout.addWidget(self.reply_bar)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 2, 2)
        # marco que se pinta del color de resaltado cuando el cuadro para
        # escribir tiene el foco
        row.addWidget(utils.focus_frame(self.input), 1)
        row.addWidget(self.send_button, 0, Qt.AlignBottom)
        input_layout.addLayout(row, 1)
        config.get_or_set('b_show_send_button', False)
        config.get_or_set('b_send_with_enter', True)
        config.get_or_set('b_show_typing', True)
        config.subscribe(self._on_send_options_changed, 'b_show_send_button')
        config.subscribe(self._on_send_options_changed, 'b_send_with_enter')
        self._on_send_options_changed()

        # mensajes, con la barra de "anteriores" (salas) y "escribiendo..."
        output_box = QWidget()
        output_layout = QVBoxLayout(output_box)
        output_layout.setContentsMargins(0, 0, 0, 0)
        output_layout.setSpacing(2)
        self.older_bar = None
        if self._is_muc_room and hasattr(session, 'muc_load_older'):
            self.keep_transcript = True
            self.older_bar = self._build_older_bar()
            output_layout.addWidget(self.older_bar)
            session.signals.muc_older_messages.subscribe(
                self._on_muc_older_messages)
        # grupos con temas (Telegram): el tema que se está viendo
        self.topic_list = None
        self.topic_title = None
        self._current_topic = None
        topics_of = getattr(session, 'get_room_topics', None)
        if self._is_muc_room and callable(topics_of) and \
                topics_of(self.members[0]) is not None:
            self.topic_title = QLabel()
            self.topic_title.setTextFormat(Qt.RichText)
            output_layout.addWidget(self.topic_title)
        # «Videochat en curso · 3 participantes [Unirse]» (grupos de
        # Telegram); se muestra solo cuando hay uno
        self.group_call_bar = self._build_group_call_bar()
        output_layout.addWidget(self.group_call_bar)
        output_layout.addWidget(self.output, 1)
        self.typing_bar = QLabel()
        self.typing_bar.setTextFormat(Qt.RichText)
        self.typing_bar.hide()
        output_layout.addWidget(self.typing_bar)
        self._typing_icon_timer = QTimer(self)
        self._typing_icon_timer.setSingleShot(True)
        self._typing_icon_timer.timeout.connect(self.update_tab)
        self._typing_bar_timer = QTimer(self)
        self._typing_bar_timer.setSingleShot(True)
        self._typing_bar_timer.timeout.connect(self._hide_typing)

        self.panel = QSplitter(Qt.Vertical)
        self.panel.setChildrenCollapsible(False)
        self.panel.addWidget(output_box)
        self.panel.addWidget(input_frame)
        self.panel.setStretchFactor(0, 1)
        self.panel.setStretchFactor(1, 0)
        self.panel.splitterMoved.connect(self._on_input_panel_resize)
        self.side_split = None

        self.hbox = QHBoxLayout()
        self.hbox.setContentsMargins(0, 0, 0, 0)
        if self._is_muc:
            self.info.hide()
            if self._is_muc_room:
                from .ConversationParts import MucOccupantList
                self.occupant_list = MucOccupantList(session,
                                                     self.members[0])
                # separador arrastrable entre la conversación y la lista
                self.side_split = QSplitter(Qt.Horizontal)
                self.side_split.setChildrenCollapsible(False)
                self.side_split.addWidget(self.panel)
                if self.topic_title is not None:
                    self.side_split.addWidget(self._build_topics_panel())
                else:
                    self.side_split.addWidget(self.occupant_list)
                self.side_split.setStretchFactor(0, 1)
                self.side_split.setStretchFactor(1, 0)
                self.side_split.splitterMoved.connect(
                    self._on_occupants_resize)
                self.hbox.addWidget(self.side_split, 1)
            else:
                self.hbox.addWidget(self.panel, 1)
        elif config.get_or_set('b_avatar_on_left', False):
            self.hbox.addWidget(self.info)
            self.hbox.addWidget(self.panel, 1)
        else:
            self.hbox.addWidget(self.panel, 1)
            self.hbox.addWidget(self.info)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)
        layout.addWidget(self.header)
        layout.addLayout(self.hbox, 1)
        layout.addWidget(self.transfers_bar)
        if self.below_conversation is not None:
            layout.addWidget(self.below_conversation)
        self.layout_ = layout

        self.header.setVisible(bool(config.b_show_header))
        self.toolbar.setVisible(bool(config.b_show_toolbar))
        if not self._is_muc:
            self.info.setVisible(bool(config.b_show_info))

        if self.members:
            contact = session.contacts.safe_get(self.members[0])
            self.set_sensitive(not contact.blocked, True)
        else:
            self.header.information = ('connecting', 'creating conversation')

        self._load_style()
        self.subscribe_signals()
        self.setup_encryption()
        self.setup_calls()

    # --- llamadas (Telegram) ---

    def setup_calls(self):
        self.toolbar.on_call = self._on_call_clicked
        self.toolbar.on_group_call = self._on_group_call_clicked
        self._update_calls()

    _CALL_SIGNALS = (('calls_ready', '_update_calls'),
                     ('group_call_changed', '_on_group_call_changed'),
                     ('call_state', '_on_call_state_for_bar'))

    def subscribe_signals(self):
        gui.Conversation.subscribe_signals(self)
        for name, method in self._CALL_SIGNALS:
            signal = getattr(self.session.signals, name, None)
            if signal is not None:
                signal.subscribe(getattr(self, method))
        if getattr(self, 'toolbar', None) is not None:
            self._update_calls()      # al volver a conectarse

    def unsubscribe_signals(self):
        gui.Conversation.unsubscribe_signals(self)
        for name, method in self._CALL_SIGNALS:
            signal = getattr(self.session.signals, name, None)
            if signal is not None:
                signal.unsubscribe(getattr(self, method))

    def _is_group_call_room(self):
        method = getattr(self.session, 'supports_group_call', None)
        if method is None or len(self.members) != 1 or not self._is_muc_room:
            return False
        try:
            return bool(method(self.members[0]))
        except Exception:
            return False

    def _update_calls(self, *args):
        method = getattr(self.session, 'supports_calls', None)
        visible = False
        if method is not None and len(self.members) == 1 and \
                not self.is_group_chat and not self._is_muc:
            try:
                visible = bool(method(self.members[0]))
            except Exception:
                visible = False
        self.toolbar.set_calls_visible(visible)
        group = self._is_group_call_room()
        self.toolbar.set_group_call_visible(group)
        if group:
            self.session.group_call_check(self.members[0])
            self._refresh_group_call_bar()

    # --- videochat del grupo ---

    def _build_group_call_bar(self):
        bar = QFrame()
        bar.setObjectName('groupCallBar')
        bar.setStyleSheet('#groupCallBar { background: palette(highlight);'
                          ' border-radius: 6px; } #groupCallBar QLabel {'
                          ' color: palette(highlighted-text); }')
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(10, 4, 4, 4)
        self.group_call_label = QLabel()
        self.group_call_button = QPushButton(_('Join'))
        self.group_call_button.setFocusPolicy(Qt.NoFocus)
        self.group_call_button.clicked.connect(self._on_group_call_clicked)
        layout.addWidget(self.group_call_label, 1)
        layout.addWidget(self.group_call_button)
        bar.hide()
        return bar

    def _refresh_group_call_bar(self):
        if not self.members or not self._is_group_call_room():
            self.group_call_bar.hide()
            return
        room = self.members[0]
        active, count = self.session.group_call_status(room)
        info = self.session.call_info(room)
        joined = info is not None and info.get('group')
        if joined:
            count = max(count, len(info.get('participants') or ()))
        if not active and not joined:
            self.group_call_bar.hide()
            return
        text = u'\U0001f50a ' + _('Video chat in progress')
        if count:
            text += u' \u00b7 ' + (_('1 participant') if count == 1 else
                                    _('%d participants') % count)
        self.group_call_label.setText(text)
        self.group_call_button.setText(_('Open') if joined else _('Join'))
        self.group_call_bar.show()

    def _on_group_call_changed(self, room, active, count):
        if self.members and str(room) == str(self.members[0]):
            self._refresh_group_call_bar()

    def _on_call_state_for_bar(self, account, state, info):
        if self.members and str(account) == str(self.members[0]) and \
                info.get('group'):
            self._refresh_group_call_bar()

    def _on_group_call_clicked(self):
        if not self.members:
            return
        room = self.members[0]
        info = self.session.call_info(room)
        if info is not None:
            # ya estamos: traer su ventana
            manager = getattr(self.session, 'call_windows', None)
            if manager is not None:
                manager.raise_window(room)
            return
        active, count = self.session.group_call_status(room)
        if not active and not self.session.can_start_group_call(room):
            Dialog = extension.get_default('dialog')
            Dialog.information(_('There is no video chat in this group. '
                                 'Only its admins can start one.'))
            return
        self.session.call_start(room, False)

    def _on_call_clicked(self, video):
        if not self.members:
            return
        info = self.session.call_info(self.members[0])
        if info is None:
            self.session.call_start(self.members[0], video)

    def _ask_session(self, name):
        method = getattr(self.session, name, None)
        if method is None or not self.members:
            return False
        try:
            return bool(method(self.members[0]))
        except Exception:
            return False

    def showEvent(self, event):
        QWidget.showEvent(self, event)
        # las medidas se aplican cuando la ventana ya tiene su tamaño
        # final; antes de eso los separadores todavía no saben cuánto miden
        if not getattr(self, '_panel_sized', False):
            self._panel_sized = True
            # un temporizador hijo de la conversación: si ella se destruye
            # antes, él también, y nunca se dispara sobre una ventana muerta
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(self._apply_sizes)
            timer.timeout.connect(timer.deleteLater)
            timer.start(0)

    def _apply_sizes(self):
        try:
            self._apply_sizes_now()
        except RuntimeError:
            pass   # la ventana ya se cerró

    def _apply_sizes_now(self):
        config = self.session.config
        # el cuadro para escribir guarda su altura (no la posición del
        # separador): así mide lo mismo en ventanas de distinto tamaño
        total = sum(self.panel.sizes())
        if total > 0:
            minimum = self.input.parentWidget().minimumSizeHint().height()
            height = config.get_or_set('i_input_height', 95)
            height = min(max(height, minimum, 60), max(total // 2, 60))
            self.panel.setSizes([total - height, height])
        if self.side_split is not None:
            total = sum(self.side_split.sizes())
            if total > 0:
                width = config.get_or_set('i_muc_occupants_width', 150)
                width = min(max(width, 100), max(total // 2, 100))
                self.side_split.setSizes([total - width, width])

    def _on_input_panel_resize(self, pos, index):
        self.session.config.i_input_height = self.panel.sizes()[1]

    def _on_occupants_resize(self, pos, index):
        self.session.config.i_muc_occupants_width = \
            self.side_split.sizes()[1]

    # --- colores ---

    def show_fingerprints(self, account, new_device=False):
        if self.session.get_omemo_state(account) in ('unavailable',
                                                     'unavailable-required'):
            self.on_encryption_clicked()   # explica cómo instalarlo
            return
        from . import OmemoFingerprints
        OmemoFingerprints.show(self.session, account, self.window(),
                               new_device)

    def readable_received_color(self, color):
        '''si un color casi no se lee sobre el fondo del tema, se usa el
        color de texto del tema (ver utils.readable_color)'''
        return utils.readable_color(color)

    # --- cambios de configuración y de extensiones ---

    def on_conversation_info_extension_changed(self, new_extension):
        if type(self.info) == new_extension or new_extension is None:
            return
        old = self.info
        self.info = new_extension(self.session, self.members)
        index = self.hbox.indexOf(old)
        if index >= 0:
            self.hbox.removeWidget(old)
            self.hbox.insertWidget(index, self.info)
        old.setParent(None)
        if self._is_muc:
            self.info.hide()
        else:
            self.info.setVisible(bool(self.session.config.b_show_info))

    def on_below_conversation_changed(self, newvalue):
        if type(self.below_conversation) == newvalue:
            return
        if self.below_conversation is not None:
            self.layout_.removeWidget(self.below_conversation)
            self.below_conversation.setParent(None)
            self.below_conversation = None
        if newvalue:
            self.below_conversation = newvalue(self, self.session)
            self.layout_.addWidget(self.below_conversation)

    def _on_icon_size_change(self, value):
        self.toolbar.draw()

    def _on_show_toolbar_changed(self, value):
        self.toolbar.setVisible(bool(value))

    def _on_show_header_changed(self, value):
        self.header.setVisible(bool(value))

    def _on_show_info_changed(self, value):
        if not self._is_muc:
            self.info.setVisible(bool(value))
        self.toolbar.update_toggle_avatar_icon(value)

    def _on_show_avatar_onleft(self, value):
        if self._is_muc:
            return
        self.hbox.removeWidget(self.info)
        self.hbox.insertWidget(0 if value else 1, self.info)
        self.toolbar.update_toggle_avatar_icon(
            self.session.config.b_show_info)

    # --- métodos que pide gui.Conversation ---

    def check_visible(self):
        return self.isVisible()

    def show(self):
        QWidget.show(self)

    def iconify(self):
        window = self.window()
        if window is not None:
            window.showMinimized()

    def input_grab_focus(self):
        self.input.setFocus()

    def update_tab(self):
        if self.tab_label is None:
            return
        self.tab_label.set_image(self.icon)
        self.tab_label.set_text(self.text)
        if self.show_avatar_in_taskbar and not self._is_muc and \
                len(self.members) == 1:
            contact = self.session.contacts.safe_get(self.members[0])
            picture = utils.strip_file_uri(contact.picture or '')
            icon = picture if utils.file_readable(picture) else self.icon
        else:
            icon = self.icon
        self.update_window(self.text, icon, self.tab_index)

    def set_sensitive(self, is_sensitive, force_sensitive_block_button=False):
        self.input.setEnabled(bool(is_sensitive))
        self.send_button.setEnabled(bool(is_sensitive))
        self.info.setEnabled(bool(is_sensitive or
                                  force_sensitive_block_button))
        self.toolbar.set_sensitive(is_sensitive, force_sensitive_block_button)
        self.toolbar.redraw_ublock_button(not force_sensitive_block_button or
                                          is_sensitive)

    def set_image_visible(self, is_visible):
        if not self._is_muc:
            self.info.setVisible(bool(is_visible))

    def set_header_visible(self, is_visible):
        self.header.setVisible(bool(is_visible))

    def set_toolbar_visible(self, is_visible):
        self.toolbar.setVisible(bool(is_visible))

    def show_tab_menu(self):
        pass

    def steal_emoticon(self, uri):
        '''agregar a los propios un emoticono personalizado recibido'''
        path = utils.strip_file_uri(uri)
        directory = os.path.dirname(path).lower()
        emcache = self.session.caches.get_emoticon_cache(
            self.session.account.account)
        dialog = extension.get_default('dialog')
        if directory.endswith(gui.theme.emote_theme.path.lower()):
            dialog.information(_("Can't add, default emoticon"))
        elif directory == emcache.path.lower():
            dialog.information(_("Can't add, own emoticon"))
        else:
            from .EmotesWindow import CustomEmoticonDialog
            used = [shortcut for shortcut, _hash in emcache.list()]
            CustomEmoticonDialog(emcache, used, path, '',
                                 self.window()).show()

    def get_preview(self, completepath):
        return None

    # --- responder ---

    def show_reply(self, who, text):
        if who is None:
            self.reply_bar.hide()
            return
        self.reply_label.setText('%s <b>%s</b>: %s' % (
            utils.escape(_('Replying to')), utils.escape(who),
            utils.escape(text)))
        self.reply_bar.show()
        self.input.setFocus()

    # --- botón Enviar ---

    def _on_send_button_clicked(self):
        self.input.send()
        self.input.setFocus()

    def _on_send_options_changed(self, *args):
        config = self.session.config
        show = bool(config.b_show_send_button)
        self.send_button.setVisible(show)
        # sin botón, Enter siempre envía
        self.input.set_enter_sends(not show or
                                   config.b_send_with_enter is not False)

    # --- "está escribiendo" ---

    def on_user_typing(self, account):
        if account not in self.members:
            return
        if self.tab_label is not None:
            self.tab_label.set_image(gui.theme.image_theme.typing)
        self._typing_icon_timer.start(3000)
        self._show_typing(account)

    def _show_typing(self, account):
        if not self.session.config.get_or_set('b_show_typing', True):
            return
        contact = self.session.contacts.get(account)
        name = account
        if contact is not None:
            name = contact.alias or contact.display_name or account
        icon = utils.emote_img(gui.theme.image_theme.typing, 16)
        self.typing_bar.setText('%s <i><small>%s</small></i>' % (
            icon, utils.escape(_('%s is typing...') % name)))
        self.typing_bar.show()
        self._typing_bar_timer.start(6000)

    def _hide_typing(self):
        self._typing_bar_timer.stop()
        self.typing_bar.hide()

    def input_message(self, message, contact, cedict, cepath):
        self._hide_typing()
        gui.Conversation.input_message(self, message, contact, cedict,
                                       cepath)

    # --- emoticonos y GIF ---

    def on_emote(self, emote):
        self.input.append(emote)
        self.input.setFocus()

    def on_gif_button(self):
        from e3.common import gifsearch
        provider = gifsearch.get_provider(self.session.config)
        if provider is None:
            extension.get_default('dialog').error(
                _('GIF search is disabled or has no API key. You can set '
                  'it up in Preferences, General.'))
            return
        picker = getattr(self, '_gif_picker', None)
        try:
            if picker is not None and picker.isVisible():
                picker.raise_()
                picker.activateWindow()
                return
        except RuntimeError:
            pass  # ya se cerró
        from .GifPicker import GifPicker
        self._gif_picker = GifPicker(provider, self._on_gif_chosen,
                                     self.window())
        self._gif_picker.show()

    def _on_gif_chosen(self, item):
        self._gif_picker = None
        self._on_send_message(item.url)
        self.input.setFocus()

    # --- archivos ---

    def _on_files_dropped(self, paths):
        if not self.session.session_has_service(
                e3.Session.SERVICE_FILETRANSFER):
            return
        for path in paths:
            self.on_filetransfer_invite(os.path.basename(path), path)

    def _transfer_info(self, transfer, text):
        if self.members and transfer.contact.account == self.members[0]:
            contact = self._member_to_contact(self.members[0])
            message = e3.base.Message(e3.base.Message.TYPE_MESSAGE, text,
                                      transfer.contact.account)
            msg = gui.Message.from_information(contact, message)
            self.output.information(msg)
            self.conv_status.post_process_message(msg)

    def on_filetransfer_invitation(self, transfer, cid):
        if self.members and transfer.contact.account == self.members[0]:
            self.transfers_bar.add(transfer)

    @staticmethod
    def _is_upload(transfer):
        '''un archivo que mandamos nosotros (subida HTTP): no hay nadie
        que lo "acepte" o lo "cancele" del otro lado'''
        return transfer.sender == 'Me'

    def on_filetransfer_accepted(self, transfer):
        if transfer in self.transfers_bar.transfers:
            self.transfers_bar.accepted(transfer)
        if self._is_upload(transfer):
            return   # empezó a subirse: la barra lo muestra
        self._transfer_info(transfer, _('File transfer accepted by %s') %
                            transfer.contact.display_name)

    def on_filetransfer_progress(self, transfer):
        if transfer in self.transfers_bar.transfers:
            self.transfers_bar.update(transfer)

    def on_filetransfer_rejected(self, transfer):
        if transfer in self.transfers_bar.transfers:
            self.transfers_bar.canceled(transfer)
        self._transfer_info(transfer, _('File transfer rejected by %s') %
                            transfer.contact.display_name)

    def on_filetransfer_canceled(self, transfer):
        # el estado se lee antes: la barra lo cambia a "cancelado"
        canceled_by_user = transfer.state == transfer.CANCELED
        if transfer in self.transfers_bar.transfers:
            self.transfers_bar.canceled(transfer)
        if self._is_upload(transfer):
            if canceled_by_user:
                self._transfer_info(transfer, _('Sending of %s canceled') %
                                    transfer.filename)
            return   # si falló, el núcleo ya dijo por qué
        self._transfer_info(transfer, _('File transfer canceled by %s') %
                            transfer.contact.display_name)

    def on_filetransfer_completed(self, transfer):
        if transfer in self.transfers_bar.transfers:
            self.transfers_bar.finished(transfer)
        if self._is_upload(transfer):
            return   # el enlace ya aparece en la conversación
        self._transfer_info(transfer, _('File transfer completed!'))

    # --- historial guardado en este equipo ---

    def load_local_history(self, limit):
        logger = getattr(self.session, 'logger', None)
        if logger is None or not self.members or limit <= 0:
            return
        account = self.members[0]
        me = self.session.contacts.me.account
        import mainloop
        # el hilo del historial no debe sostener la conversación
        ready = mainloop.hold(lambda rows: self._show_local_history(
            account, me, rows or []))
        logger.get_chats(me, account, int(limit), ready)

    def _show_local_history(self, account, me, rows):
        if not self.members or self.members[0] != account:
            return
        shown = [(message.body, message.timestamp)
                 for _kind, message, _c, _ce, _cp in self._transcript]

        def already_shown(body, stamp):
            for other_body, other_stamp in shown:
                if other_body == body and other_stamp is not None and \
                        abs((other_stamp - stamp).total_seconds()) <= 5:
                    return True
            return False

        entries = []
        was_encrypted = getattr(self.session, 'omemo_was_encrypted', None)
        for _status, stamp, body, _nick, sender in rows:
            if not body:
                continue
            when = datetime.datetime.utcfromtimestamp(stamp)
            if already_shown(body, when):
                continue
            message = e3.Message(e3.Message.TYPE_MESSAGE, body, sender,
                                 timestamp=when)
            message.history = True
            # el registro local no anota si iba cifrado: se sabe si el texto
            # es de un mensaje cifrado leído o enviado aquí
            if was_encrypted is not None:
                message.encrypted = was_encrypted(body)
            message.style.size = self.session.config.i_font_size
            if sender == me:
                entries.append(('out', message, None, None, None))
            else:
                message.style.color = \
                    self.readable_received_color(message.style.color)
                contact = self.session.contacts.safe_get(sender)
                cepath = self.caches.get_emoticon_cache(sender).path
                entries.append(('in', message, contact, None, cepath))
        if entries:
            self.prepend_messages(entries)
            QTimer.singleShot(150, self.output.scroll_to_end)

    # --- temas de un grupo (Telegram) ---

    def _build_topics_panel(self):
        '''la lista de temas arriba y la de participantes abajo'''
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        label = QLabel('<b>%s</b>' % utils.escape(_('Topics')))
        self.topic_list = QListWidget()
        self.topic_list.itemClicked.connect(self._on_topic_clicked)
        self.topic_list.itemActivated.connect(self._on_topic_clicked)
        layout.addWidget(label)
        layout.addWidget(self.topic_list, 1)
        split = QSplitter(Qt.Vertical)
        split.setChildrenCollapsible(False)
        split.addWidget(box)
        split.addWidget(self.occupant_list)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        self.session.signals.room_topics.subscribe(self._on_room_topics)
        topics = self.session.get_room_topics(self.members[0]) or []
        current = self.session.current_room_topic(self.members[0])
        if topics:
            self._on_room_topics(self.members[0], topics, current)
        return split

    def _on_room_topics(self, room, topics, current):
        if self.topic_list is None or str(room) != str(self.members[0]):
            return
        self._current_topic = current
        self.topic_list.blockSignals(True)
        self.topic_list.clear()
        for topic in topics or []:
            text = topic['title']
            if topic.get('closed'):
                text = u'\U0001f512 ' + text
            if topic.get('unread'):
                text += '  (%d)' % topic['unread']
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, topic['id'])
            if topic.get('unread'):
                font = item.font()
                font.setBold(True)
                item.setFont(font)
            self.topic_list.addItem(item)
            if topic['id'] == current:
                self.topic_list.setCurrentItem(item)
                self.topic_title.setText('%s <b>%s</b>' % (
                    utils.escape(_('Topic:')), utils.escape(topic['title'])))
        self.topic_list.blockSignals(False)

    def _on_topic_clicked(self, item):
        topic = item.data(Qt.UserRole)
        if topic is None or topic == self._current_topic:
            return
        room = self.members[0]
        self._current_topic = topic
        self.session.set_room_topic(room, topic)
        # la conversación muestra ahora solo los mensajes de ese tema
        self.cancel_reply()
        self.output.clear()
        self.conv_status.clear()
        self._transcript = []
        self._transcript_extra = 0
        if self.older_bar is not None:
            self.older_button.setEnabled(True)
            self.older_button.show()
            self.older_label.setText('')
        self.session.request_conversation_history(room, self.cid)

    # --- mensajes anteriores de una sala ---

    def _build_older_bar(self):
        bar = QWidget()
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(0, 0, 0, 0)
        self.older_button = QPushButton(_('Load older messages'))
        self.older_button.setFlat(True)
        self.older_button.setFocusPolicy(Qt.NoFocus)
        self.older_button.clicked.connect(self._on_load_older_clicked)
        self.older_label = QLabel('')
        layout.addWidget(self.older_button)
        layout.addWidget(self.older_label, 1)
        return bar

    def _on_load_older_clicked(self):
        self.older_button.setEnabled(False)
        self.older_label.setText(_('Loading...'))
        self.session.muc_load_older(self.members[0],
                                    self.transcript_oldest_time())

    @staticmethod
    def _older_key(body, stamp):
        if stamp is not None:
            stamp = stamp.replace(microsecond=0)
        return (body, stamp)

    def _on_muc_older_messages(self, room, result):
        if self.older_bar is None or \
                str(room).lower() != str(self.members[0]).lower():
            return
        shown = set(self._older_key(key[1], key[2])
                    for key in self.transcript_keys())
        entries = []
        for item in result.get('messages', []):
            key = self._older_key(item['body'], item['stamp'])
            if key in shown:
                continue
            shown.add(key)
            message = e3.Message(e3.Message.TYPE_MESSAGE, item['body'],
                                 item['nick'], timestamp=item['stamp'])
            message.history = True
            message.encrypted = bool(item.get('encrypted'))
            message.media_url = item.get('media_url')
            message.quote = item.get('quote')
            message.forwarded = item.get('forwarded')
            message.ref = item.get('ref')
            message.reactions = item.get('reactions')
            message.html = item.get('html')
            message.style.size = self.session.config.i_font_size
            if item['own']:
                entries.append(('out', message, None, None, None))
            else:
                message.style.color = \
                    self.readable_received_color(message.style.color)
                contact = copy.copy(self.session.contacts.safe_get(
                    item['nick']))
                cepath = self.caches.get_emoticon_cache(item['nick']).path
                entries.append(('in', message, contact, None, cepath))
        if entries:
            self.prepend_messages(entries)

        error = result.get('error', '')
        if error == 'no-archive':
            self.older_label.setText(
                _('This room does not keep messages on the server'))
            self.older_button.hide()
        elif error:
            self.older_label.setText(
                _('Could not load older messages: %s') % error)
            self.older_button.setEnabled(True)
        elif result.get('complete'):
            self.older_label.setText(_('There are no older messages'))
            self.older_button.setEnabled(False)
        else:
            self.older_label.setText(
                _('%d older messages loaded; scroll up to read them') %
                len(entries) if entries else '')
            self.older_button.setEnabled(True)

    # --- cerrar ---

    def on_close(self):
        if self.older_bar is not None:
            self.session.signals.muc_older_messages.unsubscribe(
                self._on_muc_older_messages)
        if self.occupant_list is not None:
            self.occupant_list.unsubscribe()
        if self.topic_list is not None:
            self.session.signals.room_topics.unsubscribe(
                self._on_room_topics)
        self._typing_bar_timer.stop()
        self._typing_icon_timer.stop()
        picker = getattr(self, '_gif_picker', None)
        if picker is not None:
            try:
                picker.close()
            except RuntimeError:
                pass
        self.session.config.unsubscribe(self._on_send_options_changed,
                                        'b_show_send_button')
        self.session.config.unsubscribe(self._on_send_options_changed,
                                        'b_send_with_enter')
        self.unsubscribe_signals()
        if hasattr(self.toolbar, 'remove_subscriptions'):
            self.toolbar.remove_subscriptions()
        if hasattr(self.info, 'destroy'):
            self.info.destroy()
        self.output.clear()
        self.deleteLater()
