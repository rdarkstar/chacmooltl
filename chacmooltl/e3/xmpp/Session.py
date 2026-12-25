''' XMPP's session '''
# -*- coding: utf-8 -*-
#
# xmpp - an emesene extension for xmpp
#
# Copyright (C) 2009-2012 emesene
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA

from .Worker import Worker

import time

import e3

import logging
log = logging.getLogger('xmpp.Session')


class Session(e3.Session):
    '''a specialization of e3.Session'''
    NAME = 'XMPP Session'
    DESCRIPTION = 'Session to connect to any XMPP (Jabber) server'
    AUTHOR = 'Riccardo (c10ud), rdarkstar'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    # Cualquier servidor XMPP: con el host AUTO_HOST el servidor se busca a
    # partir del dominio de la cuenta (usuario@dominio). El host también da
    # nombre a la carpeta de datos de la cuenta (xmpp/usuario@dominio).
    SERVICES = {
        "jabber": {
            "label": "XMPP (Jabber)",
            "host": "xmpp",
            "port": "5222"
        },
    }

    CAPABILITIES = [e3.Session.SERVICE_PROFILE_PICTURE,
                    e3.Session.SERVICE_CONTACT_NICK,
                    e3.Session.SERVICE_CONTACT_PM,
                    # agregar y quitar contactos de la lista (roster)
                    e3.Session.SERVICE_CONTACT_MANAGING,
                    # enviar archivos con subida HTTP (XEP-0363)
                    e3.Session.SERVICE_FILETRANSFER,
                    # sin esto la interfaz esconde el selector de estado
                    e3.Session.SERVICE_STATUS]

    def __init__(self, id_=None, account=None):
        '''constructor'''
        e3.Session.__init__(self, id_, account)

    def login(self, account, password, status, proxy, host, port,
              use_http=False, use_ipv6=False):
        '''start the login process'''
        self.account = e3.Account(account, password, status, host)

        self.__worker = Worker(self, proxy, use_http, use_ipv6)
        self.__worker.start()

        self.add_action(e3.Action.ACTION_LOGIN, (account, password, status,
            host, port))

    def send_message(self, cid, text, style=None, cedict=None, celist=None):
        '''send a common message'''
        account = self.account.account
        message = e3.Message(e3.Message.TYPE_MESSAGE, text, account,
            style)
        self.add_action(e3.Action.ACTION_SEND_MESSAGE, (cid, message))

    def send_typing_notification(self, cid):
        '''send typing notification to contact (XEP-0085)'''
        account = self.account.account
        message = e3.Message(e3.Message.TYPE_TYPING, None, account)
        self.add_action(e3.Action.ACTION_SEND_MESSAGE, (cid, message))

    def request_attention(self, cid):
        '''request the attention of the contact'''
        account = self.account.account
        message = e3.Message(e3.Message.TYPE_MESSAGE,
            '%s requests your attention' % (account, ), account)
        self.add_action(e3.Action.ACTION_SEND_MESSAGE, (cid, message))

    # ------------------------------------------------------------------
    # chat de grupo (MUC)

    def is_muc_conversation(self, account):
        '''True si account es una sala a la que nos unimos, o alguien
        dentro de ella (privado sala@servidor/apodo). La interfaz lo usa
        para saber cómo dibujar la ventana, sin adivinar por el dominio.'''
        worker = getattr(self, '_Session__worker', None)
        muc = getattr(worker, 'muc', None)
        return muc is not None and muc.is_room(account)

    def _muc(self):
        worker = getattr(self, '_Session__worker', None)
        return getattr(worker, 'muc', None)

    # --- cifrado OMEMO ---

    def _omemo(self):
        worker = getattr(self, '_Session__worker', None)
        return getattr(worker, 'omemo', None)

    def get_omemo_state(self, account):
        '''estado del candado para account (ver e3/xmpp/omemo.py), o
        None si esa conversación no puede llevar OMEMO'''
        omemo = self._omemo()
        if self.is_muc_conversation(account) and \
                not self.is_muc_room(account):
            return None   # privado desde una sala: sin OMEMO
        if omemo is None:
            from .omemo import AVAILABLE
            return 'unknown' if AVAILABLE else 'unavailable'
        return omemo.state(account)

    def set_omemo(self, account, enabled):
        '''el usuario prende o apaga el cifrado para account; el estado
        nuevo llega con el evento omemo_state'''
        omemo = self._omemo()
        if omemo is None:
            return
        omemo.set_preference(account, enabled)
        self.add_action(e3.Action.ACTION_OMEMO_CHECK, (account,))

    def valid_contact_account(self, account):
        '''True si account sirve como dirección de un contacto XMPP
        (usuario@servidor, sin recurso)'''
        from slixmpp.jid import JID, InvalidJID
        account = (account or '').strip()
        if not account or ' ' in account or '/' in account:
            return False
        try:
            jid = JID(account)
        except InvalidJID:
            return False
        return bool(jid.user and jid.domain and '.' in jid.domain or
                    jid.domain == 'localhost')

    def filetransfer_invite(self, cid, account, filename, completepath,
                            preview=None):
        '''manda un archivo (subida HTTP); el avance llega con los eventos
        filetransfer_* y la barra de transferencias de la conversación'''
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

    def request_omemo_devices(self, account):
        '''pide los dispositivos OMEMO de account y los nuestros; llegan
        con el evento omemo_devices(account, lista o None)'''
        self.add_action(e3.Action.ACTION_OMEMO_DEVICES, (account,))

    def set_omemo_trust(self, account, jid, identity_key, level):
        '''cambia la confianza de un dispositivo (level: 'TRUSTED',
        'DISTRUSTED' o 'BLINDLY_TRUSTED'); la lista nueva llega con
        omemo_devices'''
        self.add_action(e3.Action.ACTION_OMEMO_SET_TRUST,
                        (account, jid, identity_key, level))

    def omemo_was_encrypted(self, body):
        '''True si body es el texto de un mensaje cifrado leído o enviado
        en este equipo'''
        omemo = self._omemo()
        return bool(omemo is not None and omemo.enabled and
                    omemo.was_encrypted(body))

    def check_omemo(self, account):
        '''que el Worker averigüe si account tiene OMEMO (al abrir la
        conversación)'''
        self.add_action(e3.Action.ACTION_OMEMO_CHECK, (account,))

    def is_muc_room(self, account):
        '''True solo si account es la sala misma (sala@servidor), no un
        participante. La ventana de la sala muestra la lista de gente.'''
        muc = self._muc()
        return muc is not None and muc.is_room_bare(account)

    def get_muc_occupants(self, room):
        '''copia de los participantes de la sala: {apodo: {datos}}'''
        muc = self._muc()
        return muc.get_occupants(room) if muc is not None else {}

    def request_muc_occupant_info(self, room, nick):
        '''pide la información (vCard) de un participante; la respuesta
        llega con el evento muc_occupant_info'''
        self.add_action(e3.Action.ACTION_MUC_OCCUPANT_INFO, (room, nick))

    def open_muc_private(self, room, nick):
        '''abre (o trae al frente) un chat privado con un participante'''
        muc = self._muc()
        if muc is None:
            return
        account = '%s/%s' % (room, nick)
        muc.ensure_occupant_contact(account)
        cid = time.time()
        self.new_conversation(account, cid)
        # False: la abrimos nosotros, va al frente
        self.conv_first_action(cid, [account], False)

    # salas en la lista de contactos

    def is_muc_listed_room(self, account):
        '''True si account es una sala que está en la lista de contactos
        (conservada o en la que estamos)'''
        muc = self._muc()
        return muc is not None and muc.is_listed(account)

    def is_muc_room_kept(self, room):
        muc = self._muc()
        return muc is not None and muc.is_kept(room)

    def is_muc_room_joined(self, room):
        muc = self._muc()
        return muc is not None and muc.is_room_bare(room)

    def keep_muc_room(self, room, keep=True):
        '''conserva (o deja de conservar) la sala en la lista de contactos'''
        self.add_action(e3.Action.ACTION_MUC_KEEP_ROOM, (room, keep))

    def join_listed_room(self, room):
        '''entra a una sala de la lista con el apodo que le corresponde'''
        muc = self._muc()
        if muc is None:
            return
        self.join_room(room, muc.nick_for(room))

    def muc_request_avatar(self, room, nick):
        '''pide la foto de un participante; llega con el evento
        muc_occupant_avatar(sala, apodo, ruta)'''
        self.add_action(e3.Action.ACTION_MUC_REQUEST_AVATAR, (room, nick))

    def muc_load_older(self, room, before):
        '''pide al archivo de la sala los mensajes anteriores a before
        (datetime UTC sin zona); llegan con el evento muc_older_messages'''
        self.add_action(e3.Action.ACTION_MUC_LOAD_OLDER, (room, before))

    def request_conversation_history(self, account, cid):
        '''la interfaz creó la ventana de una conversación: pedir al
        servidor sus últimos mensajes (si los guarda)'''
        self.add_action(e3.Action.ACTION_CONVERSATION_HISTORY,
                        (account, cid))

    def discover_muc_rooms(self, server):
        '''busca las salas de un servidor XMPP; el resultado llega con el
        evento muc_rooms_discovered(servidor, resultado)'''
        self.add_action(e3.Action.ACTION_MUC_DISCOVER_ROOMS, (server, ))

    def join_room(self, room, nick):
        '''join a MUC room with the given nick'''
        self.add_action(e3.Action.ACTION_JOIN_ROOM, (room, nick))

    def leave_room(self, room):
        '''leave a MUC room'''
        self.add_action(e3.Action.ACTION_LEAVE_ROOM, (room, ))

    def send_group_message(self, room, text, style=None):
        '''send a message to a group room'''
        account = self.account.account
        message = e3.Message(e3.Message.TYPE_MESSAGE, text, account, style)
        self.add_action(e3.Action.ACTION_SEND_GROUP_MESSAGE, (room, message))

    def change_room_nick(self, room, nick):
        '''change our nick in a group room'''
        self.add_action(e3.Action.ACTION_CHANGE_ROOM_NICK, (room, nick))