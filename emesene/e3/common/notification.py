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

from e3 import Message, status
import extension
import gui
import logging
import os
import time

log = logging.getLogger('e3.common.notification')

#TODO add config
#TODO update multiple message on notification
class Notification():
    '''emesene's notification system'''
    NAME = 'Notification'
    DESCRIPTION = 'emesene\'s notification system'
    AUTHOR = 'Cando'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, session):
        """
        Class Constructor
        """
        self.session = session

        self.notifier = self._pick_notifier()
        self.picture_factory = extension.get_default('notificationImage')
        self.sound_player = extension.get_and_instantiate('sound', session)

        if self.session:
            self.session.signals.conv_message.subscribe(
                self._on_message)
            self.session.signals.user_typing.subscribe(
                self._on_user_typing)
            self.session.signals.contact_attr_changed.subscribe(
                self._on_contact_attr_changed)
            self.session.signals.mail_received.subscribe(
                self._on_mail_received)
            self.session.signals.filetransfer_completed.subscribe(
                self._on_filetransfer_completed)
            self.session.signals.filetransfer_canceled.subscribe(
                self._on_filetransfer_canceled)
            self.session.signals.filetransfer_invitation.subscribe(
                self._on_filetransfer_invitation)
            self.session.signals.endpoint_added.subscribe(
                self._on_endpoint_added)
            self.session.signals.endpoint_updated.subscribe(
                self._on_endpoint_updated)

        extension.subscribe(self._on_notification_gui_changed, 'notificationGUI')
        if self.session:
            self.session.config.subscribe(self._on_popups_changed,
                                          'b_chacmool_popups')
        extension.subscribe(self._on_notification_image_changed, 'notificationImage')

        self.notify_online = False
        self.last_online = None

    def _pick_notifier(self):
        '''las ventanas emergentes de Chac Mool (estilo MSN) si están
        activadas en Preferencias; si no, el sistema de notificaciones
        elegido en Extensiones'''
        config = self.session.config if self.session else None
        if config is not None and config.get_or_set(
                'b_chacmool_popups', os.name == 'nt'):
            exts = extension.get_extensions('notificationGUI') or {}
            for ext in exts.values():
                if getattr(ext, '__name__', '') == 'GtkNotification':
                    configure = getattr(ext, 'configure', None)
                    if configure is not None:
                        configure(config)
                    log.info('notifications: Chac Mool pop-ups')
                    return ext
            log.warning('notifications: Chac Mool pop-ups not available')
        notifier = extension.get_default('notificationGUI')
        log.info('notifications: %s', getattr(notifier, '__name__', notifier))
        return notifier

    def _on_popups_changed(self, value):
        self.notifier = self._pick_notifier()

    def _on_notification_gui_changed(self, new_extension):
        self.notifier = self._pick_notifier()

    def _open_conversation_cb(self, account):
        '''al hacer clic en la notificación: abre (o trae al frente) la
        conversación con ese contacto'''
        session = self.session

        def open_conversation():
            for convman in session.conversation_managers:
                conversation = convman.has_similar_conversation(0.0, [account])
                if conversation is not None:
                    convman.present(conversation)
                    return
            if session.conversation_managers:
                cid = time.time()
                convman = session.conversation_managers[0]
                conversation = convman.new_conversation(cid, [account])
                session.new_conversation(account, cid)
                convman.present(conversation)

        return open_conversation

    def _on_notification_image_changed(self, new_extension):
        if type(self.picture_factory) != new_extension:
            self.picture_factory = extension.get_default('notificationImage')

    def remove_subscriptions(self):
        if self.session:
            self.session.config.unsubscribe(self._on_popups_changed,
                                            'b_chacmool_popups')
        if self.session:
            self.session.signals.conv_message.unsubscribe(
                self._on_message)
            self.session.signals.user_typing.unsubscribe(
                self._on_user_typing)
            self.session.signals.contact_attr_changed.unsubscribe(
                self._on_contact_attr_changed)
            self.session.signals.mail_received.unsubscribe(
                self._on_mail_received)
            self.session.signals.filetransfer_completed.unsubscribe(
                self._on_filetransfer_completed)
            self.session.signals.filetransfer_canceled.unsubscribe(
                self._on_filetransfer_canceled)
            self.session.signals.filetransfer_invitation.unsubscribe(
                self._on_filetransfer_invitation)
            self.session.signals.endpoint_added.unsubscribe(
                self._on_endpoint_added)
            self.session.signals.endpoint_updated.unsubscribe(
                self._on_endpoint_updated)
        extension.unsubscribe(self._on_notification_gui_changed, 'notificationGUI')
        extension.unsubscribe(self._on_notification_image_changed, 'notificationImage')

    def _on_filetransfer_completed(self, args):
        uri = self.picture_factory('notification-message-email', 'mail-received')
        self.notifier(_("File transfer successful"), "", uri,
                      'file-transf-completed')

    def _on_filetransfer_canceled(self, args):
        uri = self.picture_factory('notification-message-email', 'mail-received')
        self.notifier(_("File transfer canceled"), "", uri,
                      'file-transf-canceled')

    def _on_filetransfer_invitation(self, arg1, arg2):

        if isinstance(arg1.sender, str): # prevent notifying when we send a file
            return

        contact = self.session.contacts.get(arg1.sender.account)
        self._notify(contact, contact.nick, _("File transfer invitation"), arg1.sender.account)

    def _on_user_typing(self, cid, account, *args):
        ''' called when a user is typing '''
        if self.session.config.b_notify_typing:
            contact = self.session.contacts.get(account)
            self._notify(contact, contact.nick, _("is typing a message"), account)

    def _on_mail_received(self, message):
        ''' called when a new mail is received '''
        uri = self.picture_factory('notification-message-email', 'mail-received')
        self.notifier(_("New mail from %s") % (message.address),
                      message._subject, uri, 'mail-received', None,
                      message.address)

    def _on_message(self, cid, account, msgobj, cedict={}):
        """
        This is called when a new message arrives to a user.
        """
        if getattr(msgobj, 'history', False) or getattr(msgobj, 'own', False):
            return  # historial de una sala: no es un mensaje nuevo
        conversation = self.session.get_conversation(cid, [account])
        contact = self.session.contacts.get(account)

        text = None
        # avisar si la conversación aún no existe (primer mensaje: la
        # ventana se crea después de este aviso) o si no está a la vista
        check = (conversation is None or
                 self.session.config.b_notify_when_focussed or
                 not self._is_focused(conversation))
        log.debug('message from %s: conversation=%s, notify=%s (enabled=%s)',
                  account, conversation is not None, check,
                  self.session.config.b_notify_receive_message)

        if self.session.config.b_notify_receive_message and check:
            if msgobj.type == Message.TYPE_NUDGE:
                # TODO: unplus contact.nick, so we don't display weird tags
                text = _('%s just sent you a nudge!') % (msgobj.display_name,)
            else:
                text = msgobj.body

        self._notify(contact, msgobj.display_name, text, msgobj.account)

    def _is_focused(self, conversation):
        '''True si la ventana de esa conversación está activa y su pestaña
        es la que se ve'''
        for convman in self.session.conversation_managers:
            if conversation not in list(convman.conversations.values()):
                continue
            try:
                if not convman.is_active():
                    return False
                current = convman.get_current_page()
                index = getattr(conversation, 'tab_index', current)
                return current == index
            except Exception:
                return not conversation.message_waiting
        return False

    def _on_contact_attr_changed(self, account, change_type, old_value,
            do_notify=True):
        """
        This is called when an attribute of a contact changes
        """
        if change_type != 'status':
            return

        contact = self.session.contacts.get(account)
        if not contact:
            return

        if contact.status != status.OFFLINE and old_value == status.OFFLINE:
            def _do_notify_online():
                text = None
                sound = None
                if self.session.config.b_notify_contact_online:
                    text = _('is online')
                if self.session.config.b_play_contact_online:
                    sound = gui.theme.sound_theme.sound_online
                self._notify(contact, contact.nick, text, contact.account, sound)

            if not self.notify_online:
                # detects the first notification flood and enable the
                # online notifications after it to prevent log in flood
                if self.last_online is not None:
                    t = time.time()
                    if (t - self.last_online > 2):
                        self.notify_online = True
                        _do_notify_online()
                    self.last_online = t
                else:
                    self.last_online = time.time()
            else:
                _do_notify_online()
        elif contact.status == status.OFFLINE:
            text = None
            sound = None
            if self.session.config.b_notify_contact_offline:
                text = _('is offline')
            if self.session.config.b_play_contact_offline:
                sound = gui.theme.sound_theme.sound_offline

            self._notify(contact, contact.nick, text, contact.account, sound)

    def _on_endpoint_added(self, ep_id, ep_name):
        '''called when endpoints added'''
        if self.session.config.b_notify_endpoint_added:
            title = _('Notification')
            if ep_name:
                text = _('You have signed in from another location: %s') % \
                    ep_name
            else:
                text = _('You have signed in from another location')
            tooltip = ""
            sound = None
            self._notify("logo", title, text, tooltip, sound)

    def _on_endpoint_updated(self, ep_id, ep_name):
        '''called when endpoints updated'''
        if self.session.config.b_notify_endpoint_updated:
            title = _('Notification')
            text = _('Information of another signed in location has been changed')
            tooltip = ""
            sound = None
            self._notify("logo", title, text, tooltip, sound)

    def _notify(self, contact, title, text, tooltip, sound=None):
        """
        This creates and shows the nofification
        """
        if self.session.config.b_mute_notification:
            #don't show notification if user disable all of them
            log.debug('notification skipped: notifications muted')
            return

        only_when_available = self.session.config.b_notify_only_when_available
        #Only show notifications when available
        if not only_when_available or (only_when_available and self.session.account.status == status.ONLINE):
            if contact is not None and contact == 'logo':
                uri = self.picture_factory('notification-endpoint-added', 'logo')
            else:
                if contact is not None and contact.picture is not None and contact.picture != "":
                    uri = "file://" + contact.picture
                else:
                    uri = 'notification-message-im'

                uri = self.picture_factory(uri, 'message-im')

            if text is not None:
                callback = None
                if contact is not None and contact != 'logo' and \
                        getattr(contact, 'account', None):
                    callback = self._open_conversation_cb(contact.account)
                self.notifier(title if title else '', text, uri, 'message-im', callback, tooltip)
        if sound is not None:
            self.sound_player.play(sound)
