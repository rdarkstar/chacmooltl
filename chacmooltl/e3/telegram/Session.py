'''Sesión de Telegram'''
# -*- coding: utf-8 -*-
#
# Chac Mool TL - conexión con Telegram
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.

import re

import e3

import logging
log = logging.getLogger('telegram.Session')

try:
    import telethon  # noqa: F401
    AVAILABLE = True
except ImportError:
    AVAILABLE = False


def normalize_username(text):
    '''"@Usuario" o "usuario" -> "usuario"; None si no puede ser un
    nombre de usuario de Telegram'''
    text = (text or '').strip()
    if text.lower().startswith('https://t.me/'):
        text = text[len('https://t.me/'):]
    text = text.lstrip('@')
    if re.match(r'^[A-Za-z][A-Za-z0-9_]{3,31}$', text):
        return text.lower()
    return None


def normalize_phone(text):
    '''"+52 (55) 1234-5678" -> "+525512345678"; None si no parece número'''
    text = (text or '').strip()
    digits = re.sub(r'[\s().-]', '', text)
    if not re.match(r'^\+?\d{6,15}$', digits):
        return None
    if not digits.startswith('+'):
        digits = '+' + digits
    return digits


class Session(e3.Session):
    '''a specialization of e3.Session'''
    NAME = 'Telegram Session'
    DESCRIPTION = 'Session to connect to Telegram'
    AUTHOR = 'rdarkstar'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    # La cuenta es el teléfono con lada; la contraseña es la de la
    # verificación en dos pasos y se puede dejar vacía si no se usa.
    SERVICES = {
        "telegram": {
            "label": "Telegram",
            "host": "telegram",
            "port": "443",
            "password_optional": True,
        },
    }

    @staticmethod
    def login_hints(service):
        '''textos de ayuda de los campos Cuenta y Contraseña en la ventana
        de inicio de sesión: (cuenta, contraseña, explicación de la
        contraseña al pasar el ratón)'''
        return (_('Phone number (+52...)'),
                _('Password (optional)'),
                _('Two-step verification password (if any)'))

    # Telegram solo dice «en línea» o no: disponible e invisible
    STATUSES = [e3.status.ONLINE, e3.status.OFFLINE]
    # el estado automático por inactividad: «Inactivo», que para Telegram
    # es desconectado (los demás ven «últ. vez...», como en sus apps); no
    # se elige a mano
    AUTO_AWAY_STATUSES = [e3.status.IDLE]

    def set_status(self, status):
        '''ocupado se toma como disponible; ausente, como invisible
        (Telegram no tiene esos estados). Inactivo solo lo pone el estado
        automático'''
        if status not in self.STATUSES and \
                status not in self.AUTO_AWAY_STATUSES:
            status = e3.status.ONLINE if status == e3.status.BUSY \
                else e3.status.OFFLINE
        e3.Session.set_status(self, status)

    CAPABILITIES = [e3.Session.SERVICE_STATUS,
                    # el mensaje personal es la biografía de Telegram
                    e3.Session.SERVICE_CONTACT_PM,
                    # el nick es el nombre de la cuenta de Telegram
                    e3.Session.SERVICE_CONTACT_NICK,
                    # agregar y quitar contactos de la agenda de Telegram
                    e3.Session.SERVICE_CONTACT_MANAGING,
                    # mandar fotos y archivos
                    e3.Session.SERVICE_FILETRANSFER]

    def __init__(self, id_=None, account=None):
        e3.Session.__init__(self, id_, account)
        self.__worker = None
        self.signals.message_read.subscribe(self._on_message_read)

    def login(self, account, password, status, proxy, host, port,
              use_http=False, use_ipv6=False):
        '''start the login process'''
        self.account = e3.Account(account, password, status, host)
        from .Worker import Worker
        self.__worker = Worker(self, proxy, use_ipv6)
        self.__worker.start()
        # fotos y archivos de los mensajes (los baja gui/qt6ui/media.py)
        from e3.common import mediaresolver
        mediaresolver.register('tgmedia', self.__worker.resolve)
        mediaresolver.register('tgfile', self.__worker.resolve)
        self.add_action(e3.Action.ACTION_LOGIN, (account, password, status,
                                                 host, port))

    # la conversación ofrece «Responder» y «Reenviar...» en cada mensaje
    supports_replies = True
    # se borran mensajes de verdad (no hace falta «Limpiar la conversación»)
    supports_delete = True
    # Telegram no tiene zumbidos: la ventana no muestra el botón
    supports_attention = False

    # negrita, cursiva, subrayado, tachado, monoespaciado, spoiler y cita
    supports_formatting = True

    # la cuenta de un contacto es su ID de Telegram (no un correo), y no
    # hay mensaje personal que copiar
    account_is_id = True
    # la información del contacto no muestra «Historial de mensajes»
    # (mensajes personales): ya está el historial de conversaciones
    personal_message_history = False
    # Acciones > Contacto no repite «Agregar» (ya está Acciones > Agregar
    # contacto...)
    contact_menu_add = False

    def formatted_html(self, text, ranges):
        '''el HTML de un mensaje con formatos [(formato, inicio, fin)]'''
        from e3.telegram import formatting
        # cada mensaje con sus propios spoilers (se destapan por separado)
        self._own_spoilers = getattr(self, '_own_spoilers', 0) + 1
        return formatting.to_html(text, formatting.from_ranges(text, ranges),
                                  'own%d' % self._own_spoilers)

    def send_message(self, cid, text, style=None, cedict=None, celist=None,
                     reply_to=None, ranges=None):
        '''manda un mensaje (reply_to: ref del mensaje al que responde);
        devuelve la clave con que se avisará su estado (evento
        message_receipt: saliendo, enviado, leído o no enviado)'''
        account = self.account.account
        message = e3.Message(e3.Message.TYPE_MESSAGE, text, account, style)
        message.reply_to = reply_to
        message.ranges = ranges
        self._receipt_count = getattr(self, '_receipt_count', 0) + 1
        message.receipt_key = 'local:%d' % self._receipt_count
        self.add_action(e3.Action.ACTION_SEND_MESSAGE, (cid, message))
        return message.receipt_key

    def send_typing_notification(self, cid):
        '''«escribiendo...»'''
        account = self.account.account
        message = e3.Message(e3.Message.TYPE_TYPING, None, account)
        self.add_action(e3.Action.ACTION_SEND_MESSAGE, (cid, message))

    def quit(self):
        worker = self.__worker
        if worker is not None:
            from e3.common import mediaresolver
            mediaresolver.unregister('tgmedia', worker.resolve)
            mediaresolver.unregister('tgfile', worker.resolve)
        e3.Session.quit(self)

    def filetransfer_invite(self, cid, account, filename, completepath,
                            preview=None):
        '''manda un archivo; el avance llega con los eventos filetransfer_*
        (la barra de transferencias de la conversación)'''
        import os
        try:
            size = os.path.getsize(completepath)
        except OSError:
            size = 0
        contact = self.contacts.safe_get(account)
        transfer = e3.base.FileTransfer(None, filename, contact, size,
                                        preview, completepath=completepath)
        transfer.cid = cid
        self.add_action(e3.Action.ACTION_FT_INVITE, (transfer,))
        return transfer

    def request_attention(self, cid):
        '''Telegram no tiene zumbidos'''
        pass

    def request_conversation_history(self, account, cid):
        '''la interfaz creó la ventana de una conversación: traer de
        Telegram sus últimos mensajes'''
        self.add_action(e3.Action.ACTION_CONVERSATION_HISTORY,
                        (account, cid))

    # ------------------------------------------------------------------
    # grupos y canales: la interfaz los trata como las salas de XMPP

    def is_muc_conversation(self, account):
        worker = self.__worker
        return worker is not None and worker.is_room(account)

    def is_muc_room(self, account):
        return self.is_muc_conversation(account)

    def is_muc_listed_room(self, account):
        return self.is_muc_conversation(account)

    def is_muc_room_joined(self, room):
        return True    # en Telegram ya estamos dentro de nuestros grupos

    def is_muc_room_kept(self, room):
        worker = self.__worker
        return worker is not None and not worker.is_room_hidden(room)

    def keep_muc_room(self, room, keep=True):
        '''«Quitar de la lista de contactos»: el grupo deja de verse en la
        lista (no se sale de él; vuelve a aparecer si te mencionan)'''
        worker = self.__worker
        if worker is not None:
            worker.set_room_hidden(room, not keep)

    def join_listed_room(self, room):
        self.open_conversation(room)

    def get_muc_occupants(self, room):
        worker = self.__worker
        return worker.get_occupants(room) if worker is not None else {}

    def open_muc_private(self, room, nick):
        worker = self.__worker
        account = worker.open_private(room, nick) if worker else None
        if account:
            self.open_conversation(account)

    def open_conversation(self, account):
        import time
        cid = time.time()
        self.new_conversation(account, cid)
        self.conv_first_action(cid, [account], False)

    def get_room_topics(self, room):
        '''temas de un grupo con temas ([{'id', 'title', 'unread',
        'pinned', 'closed'}]) o None si el grupo no tiene temas; la lista
        llega (y se actualiza) con el evento room_topics'''
        worker = self.__worker
        return worker.get_topics(room) if worker is not None else None

    def current_room_topic(self, room):
        worker = self.__worker
        return worker.current_topic(room) if worker is not None else None

    def set_room_topic(self, room, topic):
        '''ver otro tema del grupo; después la interfaz pide el historial
        (request_conversation_history), que ya es el del tema'''
        self.add_action(e3.Action.ACTION_ROOM_TOPIC, (room, topic))

    def muc_load_older(self, room, before):
        '''mensajes anteriores de un grupo; llegan con el evento
        muc_older_messages'''
        self.add_action(e3.Action.ACTION_MUC_LOAD_OLDER, (room, before))

    def _on_message_read(self, conversation):
        '''la conversación se vio: marcarla como leída en Telegram'''
        cid = getattr(conversation, 'cid', None)
        if cid is not None and self.__worker is not None:
            self.add_action(e3.Action.ACTION_CONVERSATION_READ, (cid,))

    def forward_targets(self):
        '''a quién se puede reenviar: [(cuenta, nombre)], primero
        «Mensajes guardados», luego personas y grupos por nombre'''
        worker = self.__worker
        saved = worker._saved if worker is not None else None
        items = []
        for account, contact in self.contacts.contacts.items():
            if account == saved:
                continue
            if worker is not None and account not in worker._users and \
                    not worker.is_room(account):
                continue
            items.append((account, contact.display_name or account))
        items.sort(key=lambda item: item[1].lower())
        if saved:
            items.insert(0, (saved, _('Saved Messages')))
        return items

    def forward_message(self, ref, target, cid=None):
        '''reenvía el mensaje ref a target; el resultado se avisa en la
        conversación cid'''
        self.add_action(e3.Action.ACTION_FORWARD_MESSAGE, (ref, target, cid))

    supports_reactions = True

    def available_reactions(self):
        '''los emojis con que se puede reaccionar (los gratuitos de
        Telegram, en su orden)'''
        worker = self.__worker
        return worker.available_reactions() if worker is not None else []

    def react_message(self, account, ref, emoji):
        '''reacciona con emoji al mensaje ref (None quita la reacción); el
        resultado llega con el evento message_reactions'''
        self.add_action(e3.Action.ACTION_REACT_MESSAGE, (account, ref, emoji))

    def delete_options(self, account, all_own):
        '''cómo se pueden borrar unos mensajes de esta conversación:
        lista con 'me' (solo para mí) y/o 'all' (para todos); vacía si no
        se pueden borrar. all_own: si todos son nuestros'''
        worker = self.__worker
        return worker.delete_options(account, all_own) \
            if worker is not None else []

    # --- grupos nuevos ---

    def create_group(self, title, accounts, photo=None):
        '''crea un grupo llamado title con las personas accounts (y la
        foto photo, una ruta, si se da); el resultado llega con el evento
        group_created'''
        self.add_action(e3.Action.ACTION_CREATE_GROUP,
                        (title, list(accounts), photo))

    def group_candidates(self):
        '''[(cuenta, nombre)] de las personas que se pueden agregar a un
        grupo: los contactos de Telegram (sin grupos, canales ni Mensajes
        guardados)'''
        worker = self.__worker
        return worker.group_candidates() if worker is not None else []

    # --- llamadas (con py-tgcalls; si no está, no hay) ---

    def supports_calls(self, account=None):
        '''si se puede llamar (a account, si se da): solo a personas, no
        a grupos ni a Mensajes guardados'''
        worker = self.__worker
        if worker is None or not worker.calls_available():
            return False
        if account is None:
            return True
        if account == getattr(worker, '_saved', None):
            return False
        return account.isdigit()       # los grupos van con «-»

    def call_start(self, account, video=False):
        '''llama a account (con video si video); el avance llega con el
        evento call_state'''
        self.add_action(e3.Action.ACTION_CALL_START, (account, bool(video)))

    def call_answer(self, account, video=False):
        self.add_action(e3.Action.ACTION_CALL_ANSWER, (account, bool(video)))

    def call_hangup(self, account):
        '''cuelga, cancela o rechaza la llamada con account'''
        self.add_action(e3.Action.ACTION_CALL_HANGUP, (account,))

    def call_mute(self, account, muted):
        self.add_action(e3.Action.ACTION_CALL_MUTE, (account, bool(muted)))

    def supports_group_call(self, room):
        '''si el grupo room tiene videochats (no los canales)'''
        worker = self.__worker
        return bool(worker is not None and worker.calls_available() and
                    worker.supports_group_call(room))

    def can_start_group_call(self, room):
        worker = self.__worker
        return bool(worker is not None and worker.can_manage_calls(room))

    def group_call_status(self, room):
        '''(hay videochat en curso, cuántos están), lo último que se supo;
        group_call_check lo pregunta y avisa con group_call_changed'''
        worker = self.__worker
        return worker.group_call_status(room) if worker is not None \
            else (False, 0)

    def group_call_check(self, room):
        self.add_action(e3.Action.ACTION_GROUP_CALL_CHECK, (room,))

    def call_video(self, account, video):
        '''prende o apaga nuestra cámara en un videochat de grupo'''
        self.add_action(e3.Action.ACTION_CALL_VIDEO, (account, bool(video)))

    def call_end_all(self, room):
        '''termina el videochat de room para todos (administradores)'''
        self.add_action(e3.Action.ACTION_CALL_END_ALL, (room,))

    def group_call_frames(self, room):
        worker = self.__worker
        return worker.group_call_frames(room) if worker is not None else {}

    def call_info(self, account):
        worker = self.__worker
        return worker.call_info(account) if worker is not None else None

    def call_frame(self, account):
        worker = self.__worker
        return worker.call_frame(account) if worker is not None else None

    def delete_messages(self, account, refs, revoke):
        '''borra los mensajes refs (para todos si revoke); el resultado
        llega con el evento messages_deleted'''
        self.add_action(e3.Action.ACTION_DELETE_MESSAGES,
                        (account, list(refs), bool(revoke)))

    def last_seen_text(self, account):
        '''«en línea» o «últ. vez hoy a las 14:32» (para la ventana de
        conversación); vacío si no aplica'''
        worker = self.__worker
        return worker.last_seen_text(account) if worker is not None else ''

    def contact_details(self, account):
        '''renglones para la ventana de información del contacto, en lugar
        de la dirección: [(etiqueta, valor)] (usuario, teléfono, última
        vez...)'''
        worker = self.__worker
        return worker.contact_details(account) if worker is not None else []

    def display_account(self, account):
        '''cómo mostrar la cuenta de un contacto (su número de usuario no
        le dice nada a nadie): @usuario, o el teléfono si lo comparte'''
        worker = self.__worker
        user = worker._users.get(account) if worker is not None else None
        if user is None:
            return ''
        if getattr(user, 'username', None):
            return '@' + user.username
        if getattr(user, 'phone', None):
            return '+' + user.phone
        return ''

    def valid_contact_account(self, account):
        '''teléfono con lada o @usuario'''
        return normalize_phone(account) is not None or \
            normalize_username(account) is not None

    def add_contact_options(self):
        '''cómo pedir un contacto nuevo en la ventana de Agregar contacto'''
        return {'hint': _('Phone (+52...) or @username'),
                'example': _('Write a phone number with its country code '
                             '(+5215512345678) or a Telegram @username'),
                'ask_name': True,
                'name_required': True,
                'ask_message': _('Hi! I added you to my Telegram contacts.'),
                'note': _('Telegram does not send invitations: the contact '
                          'is saved in your address book and gets this '
                          'message, so they can add you to theirs.'),
                'groups': False}

    def add_contact(self, account):
        self.add_contact_named(account, '')

    def add_contact_named(self, account, name, message=''):
        '''agrega a la agenda de Telegram un teléfono o un @usuario, con el
        nombre que se escriba (si no, el suyo), y le manda message; si
        falla, el evento contact_add_failed(cuenta, motivo)'''
        self.add_action(e3.Action.ACTION_ADD_CONTACT,
                        (account, name, message))
