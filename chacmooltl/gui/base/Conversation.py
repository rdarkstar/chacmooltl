'''base implementation of a conversation, it should contain all the logic
derived classes should implement the GUI to operate the conversation and
nothing more'''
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

import copy
import datetime
import extension
import e3
import gui
from . import MarkupParser
from . import ConversationStatus

from e3.common.RingBuffer import RingBuffer

import logging
log = logging.getLogger('gui.base.Conversation')


class Conversation(object):
    '''a widget that contains all the components inside'''

    def __init__(self, session, cid, update_window, members=None):
        '''constructor'''
        self.update_window = update_window
        self.session = session
        self.caches = self.session.caches
        self.emcache = self.caches.get_emoticon_cache(self.session.account.account)

        self.cid = float(cid)
        self.icid = self.cid

        self._header_visible = True
        self._image_visible = True
        self._toolbar_visible = True

        self._message_waiting = False
        # mensaje al que se está respondiendo: (ref, quién, texto) o None
        self._reply = None

        buffer_size = 10
        self.messages = RingBuffer(max=buffer_size)
        self.message_offset = 0
        self.message_input = ""

        if members is None:
            self.members = []
        else:
            self.members = members

        self._style = None

        self.conv_status = ConversationStatus.ConversationStatus(self.session.config)

        # memoria de lo mostrado, para poder redibujar la conversación con
        # mensajes más antiguos arriba (salas, historial local al abrir).
        self.keep_transcript = True
        self._transcript = []
        self._transcript_extra = 0   # los anteriores que se pidieron
        self._replaying = False

        # the base class should override this attributes
        self.info = None
        self.header = None
        self.input = None
        self.output = None
        self.below_conversation = None
        self.soundPlayer = extension.get_and_instantiate('sound', session)

    def subscribe_signals(self):
        ''' subscribes current session's signals '''
        self.session.config.subscribe(self._on_avatarsize_changed,
                                     'i_conv_avatar_size')
        self.session.config.subscribe(self._on_show_toolbar_changed,
                                      'b_show_toolbar')
        self.session.config.subscribe(self._on_show_header_changed,
                                      'b_show_header')
        self.session.config.subscribe(self._on_show_info_changed,
                                      'b_show_info')
        self.session.config.subscribe(self._on_show_avatar_onleft,
                                      'b_avatar_on_left')
        self.session.config.subscribe(self._on_icon_size_change,
                                      'b_toolbar_small')
        self.session.signals.picture_change_succeed.subscribe(
            self.on_picture_change_succeed)
        self.session.signals.contact_attr_changed.subscribe(
            self.on_contact_attr_changed_succeed)

        self.session.signals.filetransfer_invitation.subscribe(
                self.on_filetransfer_invitation)
        self.session.signals.filetransfer_accepted.subscribe(
                self.on_filetransfer_accepted)
        self.session.signals.filetransfer_progress.subscribe(
                self.on_filetransfer_progress)
        self.session.signals.filetransfer_completed.subscribe(
                self.on_filetransfer_completed)
        self.session.signals.filetransfer_rejected.subscribe(
                self.on_filetransfer_rejected)
        self.session.signals.filetransfer_canceled.subscribe(
                self.on_filetransfer_canceled)


        self.session.signals.contact_block_succeed.subscribe(
                self.on_contact_block_succeed)
        self.session.signals.contact_unblock_succeed.subscribe(
                self.on_contact_unblock_succeed)
        self.session.signals.omemo_state.subscribe(self._on_omemo_state)
        self.session.signals.local_history_needed.subscribe(
            self._on_local_history_needed)
        self.session.signals.message_receipt.subscribe(
            self._on_message_receipt)
        self.session.signals.messages_deleted.subscribe(
            self._on_messages_deleted)
        self.session.signals.message_reactions.subscribe(
            self._on_message_reactions)
        self.session.signals.omemo_trust_needed.subscribe(
            self._on_omemo_trust_needed)

        extension.subscribe(self.on_conversation_info_extension_changed,
            'conversation info')
        extension.subscribe(self.on_below_conversation_changed,
            'below conversation')

    def unsubscribe_signals(self):
        ''' unsubscribes current session's signals '''
        self.session.config.unsubscribe(self._on_avatarsize_changed,
            'i_conv_avatar_size')
        self.session.config.unsubscribe(self._on_show_toolbar_changed,
            'b_show_toolbar')
        self.session.config.unsubscribe(self._on_show_header_changed,
            'b_show_header')
        self.session.config.unsubscribe(self._on_show_info_changed,
            'b_show_info')
        self.session.config.unsubscribe(self._on_show_avatar_onleft,
            'b_avatar_on_left')
        self.session.config.unsubscribe(self._on_icon_size_change,
            'b_toolbar_small')
        self.session.signals.picture_change_succeed.unsubscribe(
            self.on_picture_change_succeed)
        self.session.signals.contact_attr_changed.unsubscribe(
            self.on_contact_attr_changed_succeed)

        self.session.signals.filetransfer_invitation.unsubscribe(
                self.on_filetransfer_invitation)
        self.session.signals.filetransfer_accepted.unsubscribe(
                self.on_filetransfer_accepted)
        self.session.signals.filetransfer_progress.unsubscribe(
                self.on_filetransfer_progress)
        self.session.signals.filetransfer_completed.unsubscribe(
                self.on_filetransfer_completed)
        self.session.signals.filetransfer_rejected.unsubscribe(
                self.on_filetransfer_rejected)
        self.session.signals.filetransfer_canceled.unsubscribe(
                self.on_filetransfer_canceled)


        self.session.signals.contact_block_succeed.unsubscribe(
                self.on_contact_block_succeed)
        self.session.signals.contact_unblock_succeed.unsubscribe(
                self.on_contact_unblock_succeed)
        self.session.signals.omemo_state.unsubscribe(self._on_omemo_state)
        self.session.signals.local_history_needed.unsubscribe(
            self._on_local_history_needed)
        self.session.signals.message_receipt.unsubscribe(
            self._on_message_receipt)
        self.session.signals.messages_deleted.unsubscribe(
            self._on_messages_deleted)
        self.session.signals.message_reactions.unsubscribe(
            self._on_message_reactions)
        self.session.signals.omemo_trust_needed.unsubscribe(
            self._on_omemo_trust_needed)

        extension.unsubscribe(self.on_conversation_info_extension_changed,
            'conversation info')
        extension.unsubscribe(self.on_below_conversation_changed,
            'below conversation')
        if self.below_conversation:
            self.below_conversation = None

    @staticmethod
    def quote_text(text, limit=90):
        '''el texto citado: una línea, corta'''
        text = ' '.join((text or '').split())
        return text if len(text) <= limit else text[:limit - 1] + u'\u2026'

    def start_reply(self, ref, who, text):
        '''el siguiente mensaje responde a ref'''
        self._reply = (ref, who, text)
        self.show_reply(who, self.quote_text(text, 70))

    def cancel_reply(self):
        self._reply = None
        self.show_reply(None, None)

    def show_reply(self, who, text):
        '''la interfaz muestra (o quita, con None) «Respondiendo a ...»'''
        pass

    def forward_message(self, ref):
        '''elegir a quién reenviar el mensaje ref'''
        targets = getattr(self.session, 'forward_targets', None)
        if targets is None:
            return
        dialog = extension.get_default('dialog')
        chooser = getattr(dialog, 'choose_contact', None)
        if chooser is None:
            return

        def chosen(account):
            if account:
                self.session.forward_message(ref, account, self.cid)

        chooser(_('Forward to...'), targets(), chosen)

    def delete_messages(self, items, done=None):
        '''pregunta cómo borrar los mensajes items ([(ref, es nuestro)]) y
        los borra; done() se llama si se mandaron a borrar'''
        if not items or not hasattr(self.session, 'delete_options'):
            return
        account = self.members[0]
        dialog = extension.get_default('dialog')
        options = self.session.delete_options(
            account, all(own for _ref, own in items))
        if not options:
            dialog.error(_('In this group you can only delete your own '
                           'messages.'))
            return
        count = len(items)
        if count == 1:
            question = _('Delete this message?')
        else:
            question = _('Delete %d messages?') % count
        if options == ['all']:
            question += ' ' + (
                _('It will be deleted for everyone in the group.')
                if count == 1 else
                _('They will be deleted for everyone in the group.'))
        elif options != ['me']:
            question += ' ' + (
                _('You can delete it only for you, or for everyone in the '
                  'chat.') if count == 1 else
                _('You can delete them only for you, or for everyone in the '
                  'chat.'))
        labels = {'me': _('Delete for me'), 'all': _('Delete for everyone')}
        if options == ['me'] or options == ['all']:
            labels = {options[0]: _('Delete')}
        refs = [ref for ref, _own in items]

        def chosen(option):
            if option not in ('me', 'all'):
                return
            self.session.delete_messages(account, refs, option == 'all')
            if done is not None:
                done()

        chooser = getattr(dialog, 'choice', None)
        if chooser is None:
            return
        chooser(question, [(option, labels[option]) for option in options],
                chosen, _('Delete messages'))

    def _on_message_reactions(self, account, ref, reactions):
        if account not in self.members:
            return
        set_reactions = getattr(self.output, 'set_reactions', None)
        if set_reactions is not None:
            set_reactions(ref, reactions)

    def react(self, ref, emoji, current=None):
        '''reacciona al mensaje ref; si ya era nuestra reacción, la quita
        (current: la reacción nuestra que tiene ahora)'''
        if not getattr(self.session, 'supports_reactions', False):
            return
        if emoji is not None and emoji == current:
            emoji = None
        self.session.react_message(self.members[0], ref, emoji)

    def _on_messages_deleted(self, account, refs, error):
        if account not in self.members:
            return
        if error:
            extension.get_default('dialog').error(
                _('The messages could not be deleted: %s') % error)
            return
        remove = getattr(self.output, 'remove_refs', None)
        if remove is not None and refs:
            remove(refs)

    def _on_message_receipt(self, cid, key, state, ref=None):
        '''un mensaje nuestro cambió de estado (enviado, leído...); ref:
        cómo se llama en el protocolo, ya enviado (para responderlo)'''
        if cid != self.cid:
            return
        set_receipt = getattr(self.output, 'set_receipt', None)
        if set_receipt is not None:
            set_receipt(key, state, ref)

    def _on_local_history_needed(self, cid, account):
        '''el servidor no dio historial para esta conversación: mostrar
        los últimos mensajes guardados en este equipo'''
        if cid != self.cid or account not in self.members:
            return
        load_local = getattr(self, 'load_local_history', None)
        if load_local is None or \
                not self.session.config.get_or_set('b_log_enabled', True):
            return
        limit = self.session.config.get_or_set('i_local_history', 20)
        if limit:
            load_local(int(limit))

    # --- cifrado (OMEMO en XMPP) ---

    def _encryption_account(self):
        '''el contacto de la conversación si puede llevar cifrado; None en
        salas, grupos o servicios sin cifrado'''
        get_state = getattr(self.session, 'get_omemo_state', None)
        if get_state is None or len(self.members) != 1:
            return None
        if get_state(self.members[0]) is None:
            return None
        return self.members[0]

    def setup_encryption(self):
        '''muestra el candado (si aplica) y pide revisar si el contacto
        tiene cifrado; lo llama la interfaz al crear la conversación'''
        toolbar = getattr(self, 'toolbar', None)
        if toolbar is None or not hasattr(toolbar, 'set_encryption_state'):
            return
        account = self._encryption_account()
        if account is None:
            toolbar.set_encryption_state(None)
            return
        toolbar.on_encryption = self.on_encryption_clicked
        toolbar.on_fingerprints = self.on_fingerprints_clicked
        toolbar.encryption_is_room = bool(getattr(
            self.session, 'is_muc_room', lambda a: False)(account))
        toolbar.set_encryption_state(self.session.get_omemo_state(account))
        self.session.check_omemo(account)

    def _on_omemo_state(self, account, state):
        if account != self._encryption_account():
            return
        toolbar = getattr(self, 'toolbar', None)
        if toolbar is not None and hasattr(toolbar, 'set_encryption_state'):
            toolbar.set_encryption_state(state)

    def on_fingerprints_clicked(self):
        account = self._encryption_account()
        if account is not None:
            self.show_fingerprints(account)

    def show_fingerprints(self, account, new_device=False):
        '''ventana de huellas OMEMO; la pone cada interfaz'''
        pass

    def _on_omemo_trust_needed(self, account):
        '''un mensaje no salió porque hay un dispositivo nuevo sin
        decidir (después de haber verificado otro): abrir las huellas'''
        if account == self._encryption_account():
            self.show_fingerprints(account, new_device=True)

    def is_encrypting(self):
        '''True si lo que se escriba ahora saldrá cifrado'''
        account = self._encryption_account()
        return account is not None and \
            self.session.get_omemo_state(account) == 'on'

    def on_encryption_clicked(self):
        account = self._encryption_account()
        if account is None:
            return
        state = self.session.get_omemo_state(account)
        if state == 'unavailable':
            extension.get_default('dialog').information(
                _('To encrypt conversations with OMEMO, install '
                  'slixmpp-omemo and restart Chac Mool TL:\n\n'
                  'pip install --user --break-system-packages '
                  'slixmpp-omemo'))
            return
        if state == 'room-unsuitable':
            extension.get_default('dialog').information(
                _('This room cannot be encrypted with OMEMO. OMEMO '
                  'encrypts for the devices of each person, so the room '
                  'must be members-only and show the real addresses of its '
                  'participants (non-anonymous). The room owner can change '
                  'that in the room settings.'))
            return
        enable = state not in ('on', 'required', 'unavailable-required',
                               'room-required')
        self.session.set_omemo(account, enable)
        is_room = getattr(self.session, 'is_muc_room', lambda a: False)(
            account)
        if enable and is_room:
            text = _('OMEMO encryption turned on for this room.')
        elif is_room:
            text = _('OMEMO encryption turned off for this room: messages '
                     'will be sent without encryption.')
        elif enable:
            text = _('OMEMO encryption turned on for this contact.')
        else:
            text = _('OMEMO encryption turned off for this contact: '
                     'messages will be sent without encryption.')
        message = e3.Message(e3.Message.TYPE_INFO, text, None, None)
        msg = gui.Message.from_information(self.session.contacts.me,
                                           message)
        self.output.information(msg)
        self.conv_status.post_process_message(msg)

    def _get_style(self):
        '''return the value of style'''
        return self._style

    def _set_style(self, style):
        '''set the value of style and update the style on input'''
        self._style = style
        self.session.config.font = style.font
        self.session.config.i_font_size = style.size
        self.session.config.b_font_bold = style.bold
        self.session.config.b_font_italic = style.italic
        self.session.config.b_font_underline = style.underline
        self.session.config.b_font_strike = style.strike
        self.session.config.font_color = '#' + style.color.to_hex()
        self.input.update_style(style)

    cstyle = property(fget=_get_style, fset=_set_style)

    def _load_style(self):
        '''load the default style from the configuration'''
        font = self.session.config.get_or_set("font", "Sans")
        font_color = self.session.config.get_or_set("font_color", "#000000")
        font_size = self.session.config.get_or_set("i_font_size", 10)
        font_bold = self.session.config.get_or_set("b_font_bold", False)
        font_italic = self.session.config.get_or_set("b_font_italic", False)
        font_underline = self.session.config.get_or_set("b_font_underline",
                False)
        font_strike = self.session.config.get_or_set("b_font_strike", False)

        if self.session.config.i_font_size < 6 or \
                self.session.config.i_font_size > 32:
            font_size = self.session.config.i_font_size = 10

        try:
            color = e3.Color.from_hex(font_color)
        except ValueError:
            font_color = self.session.config.font_color = '#000000'
            color = e3.Color.from_hex(font_color)

        self.cstyle = e3.Style(font, color, font_bold, font_italic,
            font_underline, font_strike, font_size)

    def get_preview(self, completepath):
        return None

    def on_font_selected(self, style):
        '''called when a new font is selected'''
        self.cstyle = style

    def on_color_selected(self, color):
        '''called when a new font is selected'''
        self.cstyle.color = color
        self.session.config.font_color = '#' + color.to_hex()
        self.input.update_style(self.cstyle)

    def on_invite(self, account):
        '''called when a contact is selected to be invited'''
        self.session.conversation_invite(self.cid, account)

    def on_filetransfer_invite(self, filename, completepath):
        '''called when a filetransfer is issued'''
        self.session.filetransfer_invite(self.cid, self.members[0],
                filename, completepath, self.get_preview(completepath))

    def on_toggle_avatar(self):
        '''hide or show the avatar bar'''
        # widget visibility is handled in _on_show_info_changed
        self.session.config.b_show_info = not self.session.config.b_show_info

    def _on_avatarsize_changed(self, value):
        self.info._on_avatarsize_changed(value)

    def on_picture_change_succeed(self, account, path):
        '''callback called when the picture of an account is changed'''
        if account == self.session.account.account:
            self.info.avatar.set_from_file(path)
        elif account in self.members:
            self.info.his_avatar.set_from_file(path)

    def on_clean(self):
        '''called when the clean button is clicked'''
        self.output.clear()
        self.conv_status.clear()

    def _on_block_user_accept(self, accept, account):
        if accept == gui.stock.YES:
            self.session.block(account)

    def on_block_user(self):
        '''blocks the first user of the conversation'''
        account = self.members[0]
        contact = self.session.contacts.get(account)

        if contact is None:
            return

        if contact.blocked:
            self.session.unblock(account)
        else:
            dialog = extension.get_default('dialog')
            dialog.yes_no(_("Are you sure you want to block this contact?"),
                          self._on_block_user_accept, account)

    def on_contact_block_succeed(self, account):
        if account == self.members[0]:
            self.set_sensitive(False, True)

    def on_contact_unblock_succeed(self, account):
        if account == self.members[0]:
            self.set_sensitive(True)

    def on_emote(self, emote):
        '''called when a emote is selected on the emote window'''
        self.input.append(emote)

    def on_notify_attention(self):
        '''called when the nudge button is clicked'''
        if not getattr(self.session, 'supports_attention', True):
            return
        self.session.request_attention(self.cid)
        message = e3.Message(e3.Message.TYPE_NUDGE, '', None, None)
        message.body = _('You just sent a nudge!')
        msg = gui.Message.from_information(self.session.contacts.me, message)
        self.output.information(msg)
        self.conv_status.post_process_message(msg)

        self.play_nudge()

    def show(self):
        '''override the show method'''
        raise NotImplementedError("Method not implemented")

    def iconify(self):
        '''override the iconify method'''
        raise NotImplementedError("Method not implemented")

    def update_message_waiting(self, is_waiting):
        """
        update the information on the conversation to inform if a message
        is waiting

        is_waiting -- boolean value that indicates if a message is waiting
        """
        self.update_tab()

    def update_single_information(self, nick, message, account):
        """
        update the information for a conversation with a single user

        nick -- the nick of the other account (escaped)
        message -- the message of the other account (escaped)
        account -- the account
        """
        # Telegram: el número de usuario no dice nada; se muestra su
        # @usuario o su teléfono
        # (mensaje, nombre, estado): el encabezado pone el nombre más grande
        # y en negrita, y el estado junto, en letra normal
        status = ''
        display = getattr(self.session, 'display_account', None)
        if callable(display):
            seen = getattr(self.session, 'last_seen_text', None)
            status = MarkupParser.escape(
                (seen(account) if callable(seen) else '') or '')
            # sin @usuario ni teléfono: su nombre
            account = MarkupParser.escape(display(account) or '') or nick
        self.header.information = (message, account, status)
        self.info.update_single(self.members)
        self.update_tab()

    def update_group_information(self):
        """
        update the information for a conversation with multiple users
        """
        if self.session.account.account in self.members:
            # this can happen sometimes (e.g. when you're invisible. see #1297)
            self.members.remove(self.session.account.account)

        members_nick = []
        i = 0
        for account in self.members:
            i += 1
            contact = self.session.contacts.get(account)

            if contact is None or contact.nick is None:
                nick = account
            elif len(contact.nick) > 20 and i != len(self.members):
                nick = contact.nick[:20] + '...'
            else:
                nick = contact.nick

            members_nick.append(nick)

        self.header.information = \
            (_('%d members') % (len(self.members) + 1, ),
                    ", ".join(members_nick))
        self.info.update_group(self.members)
        self.update_tab()

    def update_tab(self):
        '''update the values of the tab'''
        raise NotImplementedError("Method not implemented")

    def on_contact_attr_changed_succeed(self, account, what, old,
            do_notify=True):
        ''' called when contacts change their attributes'''
        if account in self.members and what in ('status', 'nick'):
            self.update_tab()
            # Telegram: la última vez que se conectó va junto a su cuenta
            if what == 'status' and len(self.members) == 1 and \
                    hasattr(self.session, 'last_seen_text'):
                self.update_data()
        else:
            if what == 'media':
                self.update_data()

    def set_sensitive(self, is_sensitive, force_sensitive_block_button=False):
        """
        used to make the conversation insensitive while the conversation
        is still open while the user is disconnected and to set it back to
        sensitive when the user is reconnected
        """
        raise NotImplementedError("Method not implemented")

    def set_image_visible(self, is_visible):
        """
        set the visibility of the widget that displays the images
        of the members

        is_visible -- boolean that says if the message should
                      be shown or hidden
        """
        raise NotImplementedError("Method not implemented")

    def set_header_visible(self, is_visible):
        '''
        hide or show the widget according to is_visible

        is_visible -- boolean that says if the widget should
                      be shown or hidden
        '''
        raise NotImplementedError("Method not implemented")

    def set_toolbar_visible(self, is_visible):
        '''
        hide or show the widget according to is_visible

        is_visible -- boolean that says if the widget should
                      be shown or hidden
        '''
        raise NotImplementedError("Method not implemented")

    def input_grab_focus(self):
        '''
        sets the focus on the input widget
        '''
        raise NotImplementedError("Method not implemented")

    def on_close(self):
        '''called when the conversation is closed'''
        raise NotImplementedError("Method not implemented")

    def _get_message_waiting(self):
        '''return True if a message is waiting'''
        return self._message_waiting

    def _set_message_waiting(self, value):
        '''set the value of message waiting, update the gui to reflect
        the value'''
        self._message_waiting = value
        self.update_message_waiting(value)

    message_waiting = property(fget=_get_message_waiting,
        fset=_set_message_waiting)

    def _get_group_chat(self):
        '''return True if the conversation contains more than one member,
        false otherwise'''

        return len(self.members) > 1

    is_group_chat = property(fget=_get_group_chat)


    def _send_typing_notification(self):
        '''method called to send typing notifications'''
        self.session.send_typing_notification(self.cid)

    def output_message(self, message, cedict):
        '''display current outgoing message into OutputText'''
        if self.keep_transcript and not self._replaying:
            if message.timestamp is None:
                # que al redibujar conserve la hora en que se mostró
                message.timestamp = datetime.datetime.utcnow()
            self._transcript.append(('out', message, None, cedict, None))
            self._trim_transcript()

        # el color elegido puede no leerse con el tema (negro, el de
        # siempre, en un tema oscuro): se muestra con uno que sí, sin
        # cambiar el que está guardado
        style = self.cstyle
        shown = self.readable_received_color(style.color)
        if shown is not style.color:
            style = copy.copy(style)
            style.color = shown
        msg = self.conv_status.pre_process_message(self.session.contacts.me,
            message, False, cedict, self.emcache.path, message.timestamp,
            message.type, style)
        msg.encrypted = getattr(message, 'encrypted', False)

        self.output.send_message(msg)

        self.conv_status.post_process_message(msg)

    def _on_send_message(self, text):
        '''method called when the user press enter on the input text'''
        # negrita, cursiva... en partes del texto (Telegram): [(formato,
        # inicio, fin)]
        ranges = getattr(getattr(self, 'input', None), 'last_ranges', None)
        if not getattr(self.session, 'supports_formatting', False):
            ranges = None
        # :) o :heart: se mandan como emoji (lo que entienden los demás)
        if self.session.config.get_or_set('b_emoji_convert', True):
            from gui.base import Emoji
            if ranges:
                text, ranges = convert_keeping_ranges(text, ranges,
                                                      Emoji.to_unicode)
            else:
                text = Emoji.to_unicode(text)
        cedict = self.emcache.parse()
        custom_emoticons = gui.base.MarkupParser.get_custom_emotes(text, cedict)

        # si el protocolo avisa cuándo llega y cuándo se lee (Telegram),
        # send_message devuelve la clave con que avisará (message_receipt)
        reply = self._reply if getattr(self.session, 'supports_replies',
                                       False) else None
        extra = {'ranges': ranges} if ranges else {}
        if reply is not None:
            receipt_key = self.session.send_message(
                self.cid, text, self.cstyle, cedict, custom_emoticons,
                reply_to=reply[0], **extra)
            self.cancel_reply()
        else:
            receipt_key = self.session.send_message(
                self.cid, text, self.cstyle, cedict, custom_emoticons,
                **extra)

        message = e3.Message(e3.Message.TYPE_MESSAGE, text, None, self.cstyle)
        if ranges:
            # se ve con su formato también aquí
            message.html = self.session.formatted_html(text, ranges)
        message.encrypted = self.is_encrypting()
        if reply is not None:
            message.quote = (reply[1], self.quote_text(reply[2]))
        if receipt_key is not None:
            message.receipt_key = receipt_key
            message.receipt = 'pending'

        for callback in self.session.cb_gui_send_message.sorted():
            callback(message)

        self.output_message(message, cedict)

        self.messages.push(text)
        self.reset_message_offset()
        self.play_send()
        self.conv_status.update_status()

    def input_message(self, message, contact, cedict, cepath):
        '''display current ingoing message into OutputText'''
        if self.keep_transcript and not self._replaying:
            if message.timestamp is None:
                # que al redibujar conserve la hora en que se mostró
                message.timestamp = datetime.datetime.utcnow()
            self._transcript.append(('in', message, contact, cedict, cepath))
            self._trim_transcript()

        msg = self.conv_status.pre_process_message(contact,
                message, True, cedict, cepath,
                message.timestamp, message.type, message.style)
        msg.encrypted = getattr(message, 'encrypted', False)

        self.output.receive_message(msg)

        self.conv_status.post_process_message(msg)

    def on_receive_message(self, message, account, received_custom_emoticons):
        '''method called when a message arrives to the conversation'''
        # mensaje nuestro (escrito en otro dispositivo, o del historial del
        # servidor): va de nuestro lado, sin sonido ni aviso
        if getattr(message, 'own', False):
            self.output_message(message, None)
            return

        for callback in self.session.cb_gui_recv_message.sorted():
            callback(message)

        contact = self.session.contacts.safe_get(account)

        if message.type == e3.Message.TYPE_MESSAGE or \
           message.type == e3.Message.TYPE_FLNMSG:

            if self.session.config.b_override_text_color:
                message.style.color = \
                e3.base.Color.from_hex(self.session.config.override_text_color)
            elif message.style is not None:
                # que el texto recibido se lea con el tema del sistema
                # (p. ej. negro sobre un tema oscuro)
                message.style.color = \
                    self.readable_received_color(message.style.color)

            user_emcache = self.caches.get_emoticon_cache(account)

            #XXX: when we send messages from the web iface we get those here, so show them propertly
            if contact.account == self.session.contacts.me.account:
                self.output_message(message, None)
                return

            self.input_message(message, contact,
                               received_custom_emoticons, user_emcache.path)

            # mensajes de historial (al entrar a una sala) van sin sonido
            if not getattr(message, 'history', False):
                self.play_type()

        elif message.type == e3.Message.TYPE_NUDGE:
            message.body = _('%s just sent you a nudge!') % (MarkupParser.escape(contact.display_name),)
            msg = gui.Message.from_information(contact, message)

            self.output.information(msg)
            self.conv_status.post_process_message(msg)

            self.play_nudge()

        elif message.type == e3.Message.TYPE_INFO:
            msg = gui.Message.from_information(contact, message)

            self.output.information(msg)
            self.conv_status.post_process_message(msg)

        elif message.type == e3.Message.TYPE_PICTURE:
            msg = gui.Message.from_contact(contact, message)

            self.output.information(msg)
            self.conv_status.post_process_message(msg)

        self.conv_status.update_status()

    def on_send_message_failed(self, errorCode):
        '''method called when a message fails to be delivered'''
        contact = self.session.contacts.me
        message = e3.Message(e3.Message.TYPE_MESSAGE, '', None, None)
        message.body = _('Error delivering message')
        msg = gui.Message.from_information(contact, message)

        self.output.information(msg)
        self.conv_status.post_process_message(msg)
        self.conv_status.update_status()

    def on_user_typing(self, account):
        '''method called when a someone is typing'''
        raise NotImplementedError

    def _get_icon(self):
        '''return the icon that represent the current status of the
            conversation (the status of the contact on a single
            conversation, a group icon on group chat or a waiting icon)
        '''
        if self.message_waiting:
            icon = gui.theme.image_theme.new_message
        elif self.is_group_chat:
            icon = gui.theme.image_theme.group_chat
        elif len(self.members) == 1:
            contact = self.session.contacts.get(self.members[0])

            # can be false if we are un a group chat with someone we dont
            # have and the last contact leaves..
            if contact:
                stat = contact.status
            else:
                stat = e3.status.ONLINE

            icon = gui.theme.image_theme.status_icons.get(stat, e3.status.OFFLINE)
        else:
            log.debug('unknown state on Conversation._get_icon')
            return gui.theme.image_theme.connect

        return icon

    icon = property(fget=_get_icon)

    def _get_text(self):
        '''return the text that represent the conversation title'''
        if self.is_group_chat:
            text = _('Group chat')
        elif len(self.members) == 1:
            contact = self.session.contacts.safe_get(self.members[0])
            text = contact.display_name
        else:
            log.debug('unknown state on Conversation._get_text')
            text = '(?)'

        return text

    text = property(fget=_get_text)

    def update_data(self):
        '''update the data on the conversation'''
        if len(self.members) == 1:
            self._update_single_information(self.members[0])
            is_sensitive = True
        elif len(self.members) > 1:
            self.update_group_information()
            is_sensitive = False

        self.toolbar.set_ublock_sensitive(is_sensitive)

    def update_p2p(self, account, _type, *what):
        ''' update the p2p data in the conversation (custom emoticons) '''
        self.output.update_p2p(account, _type, *what)

    def on_contact_joined(self, account):
        '''called when a contact joins the conversation'''
        if account not in self.members:
            self.members.append(account)
            contact = self.session.contacts.safe_get(account)
            if len(self.members) > 1:
                message = e3.base.Message(e3.base.Message.TYPE_MESSAGE, \
                _('%s has joined the conversation') % (MarkupParser.escape(contact.display_name)), \
                account)
                msg = gui.Message.from_information(contact, message)

                self.output.information(msg)
                self.conv_status.post_process_message(msg)

        self.update_data()


    def on_contact_left(self, account):
        '''called when a contact leaves the conversation'''
        if len(self.members) > 1 and account in self.members:
            self.members.remove(account)
            self.update_data()
            contact = self.session.contacts.safe_get(account)
            message = e3.base.Message(e3.base.Message.TYPE_MESSAGE, \
            _('%s has left the conversation') % (MarkupParser.escape(contact.display_name)), \
            account)
            msg = gui.Message.from_information(contact, message)

            self.output.information(msg)
            self.conv_status.post_process_message(msg)

    # ------------------------------------------------------------------
    # mensajes más antiguos (la salida solo sabe agregar al final, así que
    # se redibuja todo con los antiguos primero)

    def _trim_transcript(self):
        '''suelta lo más viejo (ver OutputText.MESSAGES_SHOWN)'''
        from gui.base.OutputText import MESSAGES_SHOWN
        limit = MESSAGES_SHOWN + getattr(self, '_transcript_extra', 0)
        if len(self._transcript) > limit:
            del self._transcript[:len(self._transcript) - limit]

    def transcript_oldest_time(self):
        '''hora (UTC sin zona) del mensaje más antiguo mostrado, o None'''
        stamps = [entry[1].timestamp for entry in self._transcript
                  if entry[1].timestamp is not None]
        return min(stamps) if stamps else None

    def transcript_keys(self):
        '''(quién, texto, hora) de lo mostrado, para no repetir mensajes'''
        keys = set()
        for kind, message, contact, _cedict, _cepath in self._transcript:
            who = 'me' if kind == 'out' else message.account
            keys.add((who, message.body, message.timestamp))
        return keys

    def prepend_messages(self, entries):
        '''pone entries (mismo formato que la memoria: (tipo, mensaje,
        contacto, cedict, cepath)) antes de lo que ya se mostraba'''
        if not entries:
            return
        self._transcript = list(entries) + self._transcript
        self._transcript_extra = getattr(self, '_transcript_extra', 0) + \
            len(entries)

        if hasattr(self.output, 'prepend_messages'):
            # el visor sabe insertar arriba sin redibujar todo (Adium):
            # se formatean aparte y la vista se queda donde estaba
            status = ConversationStatus.ConversationStatus(
                self.session.config)
            msgs = []
            own_style = self.cstyle
            shown = self.readable_received_color(own_style.color)
            if shown is not own_style.color:
                own_style = copy.copy(own_style)
                own_style.color = shown
            for kind, message, contact, cedict, cepath in entries:
                if kind == 'out':
                    msg = status.pre_process_message(
                        self.session.contacts.me, message, False, cedict,
                        self.emcache.path, message.timestamp, message.type,
                        own_style)
                else:
                    msg = status.pre_process_message(
                        contact, message, True, cedict, cepath,
                        message.timestamp, message.type, message.style)
                msg.encrypted = getattr(message, 'encrypted', False)
                status.post_process_message(msg)
                msgs.append(msg)
            self.output.prepend_messages(msgs)
            return

        # visor de texto: solo sabe agregar al final, así que se redibuja
        # todo y se marca dónde empezaba lo que ya estaba
        self._replaying = True
        try:
            self.output.clear()
            self.conv_status = ConversationStatus.ConversationStatus(
                self.session.config)
            for index, (kind, message, contact, cedict, cepath) in \
                    enumerate(self._transcript):
                if index == len(entries) and \
                        hasattr(self.output, 'mark_boundary'):
                    self.output.mark_boundary()
                if kind == 'out':
                    self.output_message(message, cedict)
                else:
                    self.input_message(message, contact, cedict, cepath)
        finally:
            self._replaying = False

    def readable_received_color(self, color):
        '''devuelve el color con que se muestra un mensaje recibido.
        Cada interfaz (GTK, Qt) puede ajustarlo al tema; por defecto se
        respeta el color que trae el mensaje.'''
        return color

    def on_group_started(self):
        '''called when a group conversation starts'''
        self.update_data()

    def on_group_ended(self):
        '''called when a group conversation ends'''
        self.update_data()

    def _update_single_information(self, account):
        '''set the data of the conversation to the data of the account'''
        contact = self.session.contacts.safe_get(account)

        if contact.media == '':
            message = MarkupParser.escape(contact.message)
        else:
            message = MarkupParser.escape(contact.media)

        nick = MarkupParser.escape(contact.display_name)

        self.update_single_information(nick, message, account)

    def _set_image_visible(self, value):
        '''hide or show the widget according to value'''
        self.set_image_visible(value)
        self._image_visible = value

    def _get_image_visible(self):
        '''return the value of image_visible'''
        return self._image_visible

    image_visible = property(fget=_get_image_visible,
        fset=_set_image_visible)

    def _set_header_visible(self, value):
        '''hide or show the widget according to value'''
        self.set_header_visible(value)
        self._header_visible = value

    def _get_header_visible(self):
        '''return the value of _header_visible'''
        return self._header_visible

    header_visible = property(fget=_get_header_visible,
        fset=_set_header_visible)

    def _set_toolbar_visible(self, value):
        '''hide or show the widget according to value'''
        self.set_toolbar_visible(value)
        self._toolbar_visible = value

    def _get_toolbar_visible(self):
        '''return the value of image_visible'''
        return self._toolbar_visible

    toolbar_visible = property(fget=_get_toolbar_visible,
        fset=_set_toolbar_visible)

    def play_nudge(self):
        """
        play the nudge sound
        """
        if self.session.config.b_play_nudge:
            self.soundPlayer.play(gui.theme.sound_theme.sound_nudge)

    def play_send(self):
        """
        play the send sound
        """
        if self.session.config.b_play_send:
            self.soundPlayer.play(gui.theme.sound_theme.sound_send)

    def play_type(self):
        """
        play the receive sound
        """
        if self.session.config.b_play_type and (self.message_waiting or not \
           self.session.config.b_mute_sounds_when_focussed):
            self.soundPlayer.play(gui.theme.sound_theme.sound_type)

    def cycle_history(self, change=-1):
        """
        return one of the last N messages sent, the one returned
        is the one pointed by message_offset, every time you call
        this function it will go to the previous one, you can
        reset it using reset_message_offset.

        change is the direction of cycling, 1 will go forward
        -1 will go backwards

        if no message in the buffer return an empty string

        if there is message before cycling, it will be stored
        till the message sent
        """
        if change < 0 and self.message_offset == 0:
            self.message_input = self.input.text

        self.message_offset += change
        if abs(self.message_offset) + 1 > len(self.messages):
            self.message_offset=1 - len(self.messages)
        if self.message_offset > 0:
            self.reset_message_offset()
        try:
            if self.message_offset == 0:
                self.input.text = self.message_input
            else:
                self.input.text = self.messages.peak(self.message_offset)
        except IndexError:
            pass

    def reset_message_offset(self):
        self.message_offset = 0

    def _member_to_contact(self,member):
        return self.session.contacts.safe_get(member)

    def steal_emoticon(self, uri):
        """
        receives the path or the uri for the emoticon to be added
        """
        raise NotImplementedError("Method not implemented")



def convert_keeping_ranges(text, ranges, convert):
    '''aplica convert (p. ej. «:)» → emoji) por pedazos, sin cruzar los
    bordes de los formatos, y corrige sus posiciones'''
    edges = sorted({0, len(text)} | {edge for _name, start, end in ranges
                                     for edge in (start, end)})
    new_text = []
    moved = {}
    length = 0
    for left, right in zip(edges, edges[1:]):
        moved[left] = length
        piece = convert(text[left:right])
        new_text.append(piece)
        length += len(piece)
    moved[len(text)] = length
    return ''.join(new_text), [(name, moved[start], moved[end])
                               for name, start, end in ranges]
