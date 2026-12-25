''' XMPP's worker (slixmpp) '''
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

# El hilo de este Worker ejecuta su propio bucle asyncio: slixmpp vive ahí
# y las acciones de la interfaz (cola session.actions) se atienden desde el
# mismo bucle, así todo lo que toca al cliente XMPP corre en un solo hilo.

import asyncio
import hashlib
import io
import logging
import os
import platform
import queue
import random
import string
import time

import slixmpp

import e3

from .muc import MucManager  # para manejar chats de grupo XMPP (XEP-0045)
from .history import HistoryManager  # copias e historial (XEP-0280/0313)
from .omemo import OmemoManager, has_encrypted_element, is_key_transport
from .upload import UploadManager  # enviar archivos (XEP-0363)

import Info

log = logging.getLogger('xmpp.Worker')

# página del programa, usada como identificador en la firma de capacidades
CLIENT_URL = 'https://github.com/rdarkstar/chacmooltl'

# estado de emesene -> <show> de XMPP (None = disponible sin <show>)
STATUS_MAP = {
    e3.status.BUSY: 'dnd',
    e3.status.AWAY: 'away',
    e3.status.IDLE: 'xa',
    e3.status.ONLINE: None,
}

# tipo de presencia de XMPP -> estado de emesene
STATUS_MAP_REVERSE = {
    'dnd': e3.status.BUSY,
    'away': e3.status.AWAY,
    'xa': e3.status.IDLE,
    'chat': e3.status.ONLINE,
    'available': e3.status.ONLINE,
    'unavailable': e3.status.OFFLINE,
}

POLL_INTERVAL = 0.05

# servidor "automático": se busca a partir del dominio de la cuenta
AUTO_HOST = 'xmpp'


def add_oob(msg, body):
    '''si el mensaje es solo el enlace a un GIF o imagen, lo marca como
    adjunto (XEP-0066) para que otros clientes lo muestren como imagen'''
    if message_is_media(body):
        try:
            msg['oob']['url'] = body.strip()
        except Exception as ex:
            log.debug('OOB: %s', ex)


def message_is_media(body):
    from e3.common.gifsearch import is_media_url
    return is_media_url(body)


class Worker(e3.Worker):
    '''xmpp's Worker thread'''

    def __init__(self, session, proxy, use_http=False, use_ipv6=False):
        '''class constructor'''
        e3.Worker.__init__(self, session)

        self.client = None
        self.loop = None
        self.proxy = proxy
        self.use_ipv6 = use_ipv6

        self.conversations = {}
        self.rconversations = {}
        self.my_avatars = None
        self._logged_in = False
        self._quitting = False
        self.muc = None  # se crea al hacer login (necesita self.client)
        self.history = None  # copias e historial, también al hacer login
        self.omemo = None  # cifrado OMEMO, también al hacer login
        self.upload = None  # subida de archivos, también al hacer login
        # modo invisible: activo, cómo se logró ('xep0186' o 'unavailable')
        # y si el servidor tiene XEP-0186 (None = aún no se sabe)
        self._invisible = False
        self._invisible_mode = None
        self._can_invisible = None

    # ------------------------------------------------------------------
    # bucle principal

    def run(self):
        '''main loop: asyncio for slixmpp plus polling of the action queue'''
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.loop.call_soon(self._poll_actions)
        try:
            self.loop.run_forever()
        finally:
            try:
                pending = asyncio.all_tasks(self.loop)
                for task in pending:
                    task.cancel()
                self.loop.run_until_complete(
                    asyncio.gather(*pending, return_exceptions=True))
            except Exception:
                pass
            self.loop.close()

    def _poll_actions(self):
        '''process the pending actions from the gui'''
        while self._continue:
            try:
                action = self.session.actions.get_nowait()
            except queue.Empty:
                break
            try:
                self._process_action(action)
            except Exception:
                log.exception('error processing action %s', action.id_)

        if self._continue:
            self.loop.call_later(POLL_INTERVAL, self._poll_actions)
        else:
            # dar un momento para que salga la desconexión
            self.loop.call_later(0.5, self.loop.stop)

    # ------------------------------------------------------------------
    # utilidades

    def _resource(self):
        '''recurso XMPP: "Chac Mool TL.xxxx". El sufijo se elige al
        azar una vez y se guarda en la configuración de la cuenta, así es
        el mismo en cada conexión pero distinto en cada equipo (dos
        conexiones con el mismo recurso se desconectarían entre sí).'''
        config = self.session.config
        suffix = config.xmpp_resource_suffix
        if not suffix:
            alphabet = string.ascii_lowercase + string.digits
            suffix = ''.join(random.choice(alphabet) for _ in range(4))
            config.xmpp_resource_suffix = suffix
        return '%s.%s' % (Info.EMESENE_NAME, suffix)

    def _contact(self, account):
        '''return the e3 contact for account, creating it if needed'''
        contact = self.session.contacts.contacts.get(account)
        if contact is None:
            contact = e3.Contact(account, account, account)
            self.session.contacts.contacts[account] = contact
        return contact

    def _add_group(self, group):
        ''' method to add a group to the (gui) contact list '''
        self.session.groups[group] = e3.base.Group(group, group)

    def _add_contact_to_group(self, contact, group):
        ''' method to add a contact to a (gui) group '''
        if group not in self.session.groups:
            self._add_group(group)
        if contact.account not in self.session.groups[group].contacts:
            self.session.groups[group].contacts.append(contact.account)
        if group not in contact.groups:
            contact.groups.append(group)

    def _send_my_presence(self):
        '''send our presence with the current status and message'''
        self.loop.create_task(self._apply_presence())

    async def _apply_presence(self):
        '''manda la presencia según el estado actual. "Invisible" (estado
        OFFLINE estando conectado) se resuelve aparte, ver _go_invisible'''
        me = self.session.contacts.me
        message = me.message or None

        if me.status == e3.status.OFFLINE:
            if not self._invisible:
                await self._go_invisible(message)
            return

        if self._invisible:
            self._invisible = False
            if self._invisible_mode == 'xep0186':
                try:
                    await self.client['xep_0186'].set_visible()
                except Exception as ex:
                    log.debug('could not leave invisible mode: %s', ex)

        # la presencia general también llega a las salas en que estamos
        show = STATUS_MAP.get(me.status)
        if show is None:
            self.client.send_presence(pstatus=message)
        else:
            self.client.send_presence(pshow=show, pstatus=message)

    async def _go_invisible(self, message):
        '''aparecer desconectado sin desconectarse.
        Si el servidor tiene el modo invisible (XEP-0186) se usa ese. Si no,
        se avisa "desconectado" a todos; eso también nos saca de las salas,
        así que se vuelve a entrar a ellas de inmediato (sin historial).
        Con este segundo método, los mensajes que alguien mande a nuestra
        dirección sin recurso pueden quedar guardados en el servidor hasta
        que volvamos a estar visibles.'''
        self._invisible = True
        if await self._server_supports_invisible():
            self._invisible_mode = 'xep0186'
            try:
                await self.client['xep_0186'].set_invisible()
                if self.muc is not None:
                    self.muc.refresh_room_presence(None, message)
                return
            except Exception as ex:
                log.debug('XEP-0186 invisible failed, falling back: %s', ex)
        self._invisible_mode = 'unavailable'
        self.client.send_presence(ptype='unavailable')
        if self.muc is not None:
            self.muc.rejoin_rooms(None, message)

    async def _server_supports_invisible(self):
        if self._can_invisible is None:
            try:
                iq = await self.client['xep_0030'].get_info(
                    jid=self.client.boundjid.domain, timeout=10)
                self._can_invisible = ('urn:xmpp:invisible:0' in
                                       iq['disco_info']['features'])
            except Exception:
                self._can_invisible = False
        return self._can_invisible

    def _store_avatar(self, account, data):
        '''save avatar bytes in the cache and tell the gui'''
        if not data:
            return
        avatars = self.session.caches.get_avatar_cache(account)
        photo_hash = hashlib.sha1(data).hexdigest()
        if photo_hash not in avatars:
            result = avatars.insert_raw(io.BytesIO(data))
            if result:
                photo_hash = result[1]
        avatar_path = os.path.join(avatars.path, photo_hash)

        if account == self.session.account.account:
            self.session.contacts.me.picture = avatar_path
        else:
            self._contact(account).picture = avatar_path
        self.session.picture_change_succeed(account, avatar_path)

    # ------------------------------------------------------------------
    # eventos de slixmpp

    def _on_session_start(self, event):
        '''logged in: get the roster and announce ourselves'''
        self.loop.create_task(self._session_start())

    async def _session_start(self):
        try:
            await self.client.get_roster()
        except Exception as ex:
            log.warning('could not get the roster: %s', ex)

        me = self.session.contacts.me
        my_account = self.session.account.account
        config = self.session.config
        # último apodo y mensaje guardados en esta computadora. XMPP no
        # guarda el mensaje personal en el servidor (viaja con la presencia
        # y se pierde al desconectarse); el apodo sí está en el vCard y, si
        # lo hay, lo reemplaza más abajo.
        if not me.nick:
            me.nick = config.xmpp_last_nick or my_account.split('@')[0]
            self.session.nick_change_succeed(me.nick)
        if not me.message and config.xmpp_last_message:
            me.message = config.xmpp_last_message
            self.session.message_change_succeed(me.message)

        roster = self.client.client_roster
        for jid in roster.keys():
            item = roster[jid]
            if jid == my_account:
                continue
            if item['subscription'] == 'remove':
                continue

            contact = self._contact(jid)
            contact.nick = item['name'] or jid

            avatars = self.session.caches.get_avatar_cache(jid)
            if 'last' in avatars:
                contact.picture = os.path.join(avatars.path, 'last')

            for group in item['groups']:
                self._add_contact_to_group(contact, group)

        self._send_my_presence()
        self.loop.create_task(self.history.enable_carbons())
        self._logged_in = True
        self.session.login_succeed()
        self.session.contact_list_ready()
        # salas que el usuario conserva en la lista de contactos
        self.muc.load_kept_rooms()

        # nuestra propia imagen publicada en el vCard, si hay
        try:
            vcard = await self.client['xep_0054'].get_vcard(
                self.client.boundjid.bare)
            data = vcard['vcard_temp']['PHOTO']['BINVAL']
            if data:
                self._store_avatar(my_account, data)
            # slixmpp entrega NICKNAME como lista (el vCard admite varios
            # apodos); el resto del programa espera texto
            nick = vcard['vcard_temp']['NICKNAME']
            if isinstance(nick, (list, tuple)):
                nick = nick[0] if nick else ''
            nick = str(nick).strip() if nick else ''
            if nick:
                me.nick = nick
                config.xmpp_last_nick = nick
                self.session.nick_change_succeed(nick)
        except Exception as ex:
            log.debug('no own vcard: %s', ex)

    def _on_presence(self, presence):
        '''handle the reception of a presence change'''
        account = presence['from'].bare
        if account == self.session.account.account:
            return
        if self._is_muc(presence['from']):
            return  # presencias de una sala: las atiende muc.py

        stat = STATUS_MAP_REVERSE.get(presence['type'], e3.status.ONLINE)
        message = presence['status'] or ''
        contact = self._contact(account)

        old_message = contact.message
        old_status = contact.status
        contact.message = message
        contact.status = stat

        log_account = e3.Logger.Account(contact.cid, None,
            contact.account, contact.status, contact.nick, contact.message,
            contact.picture)

        if stat == e3.status.OFFLINE and contact.media:
            self._set_contact_media(account, '')

        if old_status != stat:
            self.session.contact_attr_changed(account, 'status', old_status)
            self.session.log('status change', stat, str(stat), log_account)

        if old_message != contact.message:
            self.session.contact_attr_changed(account, 'message', old_message)
            self.session.log('message change', contact.status,
                contact.message, log_account)

    def _on_roster_update(self, iq):
        '''the server changed an item of our roster (name, groups, removal)'''
        if not self._logged_in:
            return
        for jid, item in iq['roster']['items'].items():
            jid = str(jid)
            if jid == self.session.account.account:
                continue
            if item.get('subscription') == 'remove':
                if jid in self.session.contacts.contacts:
                    self._forget_contact_groups(jid)
                    self.session.contact_remove_succeed(jid)
                continue
            # puede ser un contacto que se agregó desde otro programa
            is_new = jid not in self.session.contacts.contacts
            contact = self._contact(jid)
            old_nick = contact.nick
            contact.nick = item.get('name') or jid
            if is_new:
                self.session.contact_add_succeed(jid)
            for group in item.get('groups', ()):
                if group not in contact.groups:
                    self._add_contact_to_group(contact, group)
                    self.session.group_add_contact_succeed(group, jid)
            if old_nick != contact.nick:
                self.session.contact_attr_changed(jid, 'nick', old_nick)

    def _on_subscribe(self, presence):
        '''someone asked to see our presence (slixmpp accepts it on its own)'''
        account = presence['from'].bare
        if account not in self.session.contacts.contacts:
            self._contact(account)
            self.session.contact_add_succeed(account)

    def _on_vcard_avatar(self, presence):
        '''a contact announced a vCard avatar (XEP-0153)'''
        if self._is_muc(presence['from']):
            return  # participantes de una sala: no son contactos
        self.loop.create_task(self._fetch_vcard_avatar(presence['from'].bare))

    async def _fetch_vcard_avatar(self, account):
        try:
            vcard = await self.client['xep_0054'].get_vcard(account)
        except Exception as ex:
            log.debug('no vcard for %s: %s', account, ex)
            return
        self._store_avatar(account, vcard['vcard_temp']['PHOTO']['BINVAL'])

    def _on_avatar_metadata(self, msg):
        '''a contact published a PEP avatar (XEP-0084)'''
        account = msg['from'].bare
        try:
            info = msg['pubsub_event']['items']['item']['avatar_metadata']['info']
            avatar_id = info['id']
        except Exception:
            return
        if not avatar_id:
            return
        self.loop.create_task(self._fetch_pep_avatar(account, avatar_id))

    async def _fetch_pep_avatar(self, account, avatar_id):
        try:
            result = await self.client['xep_0084'].retrieve_avatar(
                account, avatar_id)
            data = result['pubsub']['items']['item']['avatar_data']['value']
        except Exception as ex:
            log.debug('no PEP avatar for %s: %s', account, ex)
            return
        self._store_avatar(account, data)

    def _on_user_tune(self, msg):
        '''a contact started (or stopped) listening to a song (XEP-0118)'''
        account = msg['from'].bare
        if account == self.session.account.account or self._is_muc(msg['from']):
            return
        try:
            tune = msg['pubsub_event']['items']['item']['tune']
            parts = (tune['artist'], tune['title'])
        except Exception:
            parts = ()
        self._set_contact_media(account,
                                ' - '.join(p.strip() for p in parts if p and p.strip()))

    def _set_contact_media(self, account, media):
        contact = self._contact(account)
        media = '♫ ' + media if media else ''
        old_media = contact.media
        if old_media == media:
            return
        contact.media = media
        self.session.contact_attr_changed(account, 'media', old_media)

    def _is_muc(self, jid):
        '''True si jid es una sala a la que nos unimos, o alguien en ella'''
        return self.muc is not None and self.muc.is_room(jid)

    def _sender_account(self, jid):
        '''cuenta con la que se identifica a quien manda un mensaje 1 a 1.
        Un privado desde una sala llega de sala@servidor/apodo: se usa la
        dirección completa para que no caiga en la ventana de la sala.'''
        if self._is_muc(jid) and jid.resource:
            return str(jid)
        return jid.bare

    def _get_cid(self, account):
        '''return the conversation id for account, opening one if needed'''
        if account in self.conversations:
            return self.conversations[account], False
        cid = time.time()
        self.conversations[account] = cid
        self.rconversations[cid] = [account]
        return cid, True

    def _on_message(self, message):
        '''handle the reception of a message'''
        if message['type'] not in ('chat', 'normal'):
            return

        if has_encrypted_element(message):
            # OMEMO: se descifra en segundo plano y luego se muestra igual
            self.loop.create_task(self._on_encrypted_message(message))
            return

        body = message['body']
        if not body:
            return  # solo estado de escritura, lo atiende _on_composing
        self._deliver_message(message, body)

    async def _on_encrypted_message(self, message):
        body = await self.omemo.decrypt(message) if self.omemo else None
        if body is None and is_key_transport(message):
            return   # mensaje de sesión de OMEMO, sin texto: no se muestra
        if body is None:
            account = self._sender_account(message['from'])
            cid = self.history.open_conversation(account)
            if self.omemo is not None and \
                    self.omemo.last_error == 'SenderDistrusted':
                text = _('A message arrived from a device you do not '
                         'trust; it is not shown. You can change this in '
                         'the device fingerprints window.')
            elif self.omemo is not None and self.omemo.enabled:
                text = _('An encrypted message arrived that this device '
                         'cannot read (it was not encrypted for it).')
            else:
                text = _('An OMEMO encrypted message arrived; to read '
                         'encrypted messages install slixmpp-omemo.')
            self.history.deliver_incoming(
                cid, account, e3.Message(e3.Message.TYPE_INFO, text,
                                         account), message)
            return
        self._deliver_message(message, body, encrypted=True)

    def _deliver_message(self, message, body, encrypted=False):
        account = self._sender_account(message['from'])
        if self._is_muc(message['from']) and message['from'].resource:
            # privado desde una sala: que la ventana muestre el apodo
            self.muc.ensure_occupant_contact(account)
        cid = self.history.open_conversation(account)

        msgobj = e3.Message(e3.Message.TYPE_MESSAGE, body, account)
        msgobj.encrypted = encrypted
        # override font size!
        msgobj.style.size = self.session.config.i_font_size
        # si la ventana es nueva, se muestra después de su historial
        self.history.deliver_incoming(cid, account, msgobj, message)
        e3.Logger.log_message(self.session, None, msgobj, False)

    def _on_composing(self, message):
        ''' handle user typing event '''
        account = self._sender_account(message['from'])
        if account in self.conversations:
            self.session.user_typing(self.conversations[account], account)

    def _on_failed_auth(self, event=None):
        '''wrong user or password'''
        self._quitting = True
        self.session.login_failed(_('Authentication failed'))
        self.client.disconnect()

    def _on_connection_failed(self, event=None):
        '''could not reach the server'''
        if self._logged_in or self._quitting:
            return
        self._quitting = True
        self.client.abort()
        self.session.login_failed(_('Could not connect to the server'))

    def _on_disconnected(self, event=None):
        '''the connection was closed'''
        if self._quitting:
            return
        self._quitting = True
        if self._logged_in:
            self.session.disconnected(_('Connection lost'), True)
        else:
            self.session.login_failed(_('Could not connect to the server'))

    # ------------------------------------------------------------------
    # acciones de la interfaz

    def _handle_action_login(self, account, password, status_, host, port):
        '''handle Action.ACTION_LOGIN
        '''
        # La interfaz carga la configuración de la cuenta hasta dibujar la
        # ventana principal, después de conectar. Aquí se necesita antes:
        # el sufijo del recurso, el último mensaje personal y el último
        # apodo. Cargarla dos veces no cambia nada.
        try:
            self.session.load_config()
        except Exception as ex:
            log.warning('could not load the account config: %s', ex)

        self.session.contacts.me.status = status_
        self.my_avatars = self.session.caches.get_avatar_cache(account)

        # recurso con el nombre del programa, como hacen otros clientes
        # ("Conversations.XXXX"): sin él, el servidor inventa un número
        client = slixmpp.ClientXMPP('%s/%s' % (account, self._resource()),
                                    password)
        client.loop = self.loop
        client.use_ipv6 = self.use_ipv6
        self.client = client

        if self.proxy is not None and self.proxy.use_proxy:
            client.use_proxy = True
            client.proxy_config = {'host': self.proxy.host,
                                   'port': int(self.proxy.port)}
            if self.proxy.use_auth:
                client.proxy_config['username'] = self.proxy.user
                client.proxy_config['password'] = self.proxy.passwd

        client.register_plugin('xep_0030')  # Service Discovery
        # cómo nos ven los demás clientes: nombre y versión del programa
        # (XEP-0092) y "firma" de capacidades (XEP-0115)
        client.register_plugin('xep_0115', {'caps_node': CLIENT_URL})
        client.register_plugin('xep_0092', {
            'software_name': Info.EMESENE_NAME,
            'version': Info.EMESENE_VERSION,
            'os': platform.system()})
        client['xep_0030'].add_identity(category='client', itype='pc',
                                        name=Info.EMESENE_NAME)
        client.register_plugin('xep_0054')  # vcard-temp
        client.register_plugin('xep_0153')  # avatares por vCard
        client.register_plugin('xep_0060')  # PubSub
        client.register_plugin('xep_0084')  # avatares por PEP
        client.register_plugin('xep_0085')  # "está escribiendo"
        client.register_plugin('xep_0199', {'keepalive': True,
                                            'interval': 60})  # ping
        client.register_plugin('xep_0045')  # Multi-User Chat (grupos)
        client.register_plugin('xep_0280')  # copias entre dispositivos
        client.register_plugin('xep_0313')  # historial en el servidor
        client.register_plugin('xep_0066')  # adjuntos por enlace (GIF)
        client.register_plugin('xep_0118')  # canción que suena (♫)
        client.register_plugin('xep_0186')  # modo invisible, si el servidor
        # cifrado de extremo a extremo (si slixmpp-omemo está instalado)
        self.omemo = OmemoManager(self)
        self.omemo.register(client)
        self.upload = UploadManager(self)

        client.add_event_handler('session_start', self._on_session_start)
        client.add_event_handler('changed_status', self._on_presence)
        client.add_event_handler('message', self._on_message)
        client.add_event_handler('chatstate_composing', self._on_composing)
        client.add_event_handler('roster_update', self._on_roster_update)
        client.add_event_handler('presence_subscribe', self._on_subscribe)
        client.add_event_handler('vcard_avatar_update', self._on_vcard_avatar)
        client.add_event_handler('avatar_metadata_publish',
                                 self._on_avatar_metadata)
        client.add_event_handler('user_tune_publish', self._on_user_tune)
        client.add_event_handler('failed_all_auth', self._on_failed_auth)
        client.add_event_handler('connection_failed',
                                 self._on_connection_failed)
        client.add_event_handler('disconnected', self._on_disconnected)

        # MUC: crear el manager ANTES de registrar sus handlers.
        # Los handlers especificos por sala (muc::room::got_online, etc.)
        # los registra MucManager.join_room() al unirse a cada sala.
        self.muc = MucManager(self)
        client.add_event_handler('groupchat_message',
                                 self.muc.on_groupchat_message)
        client.add_event_handler('groupchat_error',
                                 self.muc.on_groupchat_error)

        # copias entre dispositivos (XEP-0280) e historial (XEP-0313)
        self.history = HistoryManager(self)
        client.add_event_handler('carbon_received',
                                 self.history.on_carbon_received)
        client.add_event_handler('carbon_sent',
                                 self.history.on_carbon_sent)

        self.session.login_started()

        # sin servidor escrito, slixmpp lo busca a partir del dominio de la
        # cuenta (registros SRV de DNS)
        host = (host or '').strip()
        if host and host != AUTO_HOST:
            try:
                port = int(port)
            except (TypeError, ValueError):
                port = 5222
            client.connect((host, port))
        else:
            client.connect()

    def _handle_action_quit(self):
        '''handle Action.ACTION_QUIT
        '''
        self._quitting = True
        if self.muc is not None:
            self.muc.leave_all()
        if self.client is not None:
            self.client.disconnect()
        e3.base.Worker._handle_action_quit(self)

    def _handle_action_logout(self):
        '''handle Action.ACTION_LOGOUT
        '''
        self._quitting = True
        if self.muc is not None:
            self.muc.leave_all()
        if self.client is not None:
            self.client.disconnect()

    def _handle_action_change_status(self, status_):
        '''handle Action.ACTION_CHANGE_STATUS
        '''
        # OFFLINE estando conectado = invisible (lo resuelve
        # _apply_presence sin sacarnos de las salas)
        self.session.contacts.me.status = status_
        self._send_my_presence()
        e3.base.Worker._handle_action_change_status(self, status_)

    def _handle_action_set_message(self, message):
        '''handle Action.ACTION_SET_MESSAGE
        '''
        self.session.contacts.me.message = message
        # XMPP no lo guarda en el servidor: recordarlo para la próxima vez
        self.session.config.xmpp_last_message = message
        self._send_my_presence()
        e3.base.Worker._handle_action_set_message(self, message)

    def _handle_action_set_media(self, message):
        '''handle Action.ACTION_SET_MEDIA
        '''
        e3.base.Worker._handle_action_set_media(self, message)
        self.loop.create_task(self._publish_tune(message))

    async def _publish_tune(self, message):
        '''publicar la canción como User Tune (XEP-0118), o quitarla'''
        tune = self.client['xep_0118']
        try:
            if message:
                await tune.publish_tune(artist=message[0] or None,
                                        title=message[1] or None)
            else:
                await tune.stop()
        except Exception as ex:
            log.debug('could not publish the tune: %s', ex)

    def _handle_action_set_nick(self, nick):
        '''handle Action.ACTION_SET_NICK: guardar el apodo en nuestro vCard
        '''
        self.loop.create_task(self._publish_nick(nick))

    async def _publish_nick(self, nick):
        xep_0054 = self.client['xep_0054']
        try:
            vcard = await xep_0054.get_vcard(self.client.boundjid.bare)
            vcard = vcard['vcard_temp']
        except Exception:
            vcard = xep_0054.make_vcard()
        vcard['NICKNAME'] = nick
        # se guarda también en esta computadora, por si el servidor no
        # acepta el vCard o no lo devuelve al volver a conectar
        self.session.config.xmpp_last_nick = nick
        try:
            await xep_0054.publish_vcard(vcard)
        except Exception as ex:
            log.warning('could not publish nick in the vCard: %s', ex)
        self.session.contacts.me.nick = nick
        self.session.nick_change_succeed(nick)

    # --- acciones de chat de grupo (MUC) ---

    def _handle_action_join_room(self, room, nick):
        '''handle Action.ACTION_JOIN_ROOM'''
        self.muc.join_room(room, nick)

    def _handle_action_leave_room(self, room):
        '''handle Action.ACTION_LEAVE_ROOM'''
        self.muc.leave_room(room)

    def _handle_action_send_group_message(self, room, message):
        '''handle Action.ACTION_SEND_GROUP_MESSAGE'''
        if message is not None and message.type == e3.Message.TYPE_MESSAGE:
            self.muc.send_group_message(room, message.body)

    def _handle_action_change_room_nick(self, room, nick):
        '''handle Action.ACTION_CHANGE_ROOM_NICK'''
        self.muc.change_nick(room, nick)

    def _handle_action_muc_occupant_info(self, room, nick):
        '''handle Action.ACTION_MUC_OCCUPANT_INFO'''
        self.muc.request_occupant_info(room, nick)

    def _handle_action_muc_discover_rooms(self, server):
        '''handle Action.ACTION_MUC_DISCOVER_ROOMS'''
        self.muc.discover_rooms(server)

    # --- resto de acciones ---

    def _handle_action_set_picture(self, picture_name):
        '''handle Action.ACTION_SET_PICTURE
        '''
        try:
            with open(picture_name, 'rb') as picture:
                data = picture.read()
        except (IOError, TypeError):
            data = b''

        self.client['xep_0153'].set_avatar(avatar=data or None)
        if data:
            self._store_avatar(self.session.account.account, data)

    def _handle_action_add_contact(self, account, groups=None):
        '''handle Action.ACTION_ADD_CONTACT: lo guarda en la lista del
        servidor (roster) y le pide permiso para ver su estado'''
        account = account.strip().lower()
        if not account or account == self.session.account.account:
            return
        if groups:
            self.client.update_roster(account, groups=list(groups))
        else:
            self.client.update_roster(account)
        self.client.send_presence_subscription(pto=account)
        contact = self._contact(account)
        if not contact.nick:
            contact.nick = account
        self.session.contact_add_succeed(account)
        for group in groups or ():
            self._add_contact_to_group(contact, group)
            self.session.group_add_contact_succeed(group, account)

    def _handle_action_add_to_group(self, account, gid):
        '''handle Action.ACTION_ADD_TO_GROUP; si todavía no es contacto,
        lo agrega ya dentro del grupo'''
        account = account.strip().lower()
        group = self.session.groups.get(gid)
        name = group.name if group is not None else gid
        roster = self.client.client_roster
        if account not in roster or \
                roster[account]['subscription'] == 'remove':
            self._handle_action_add_contact(account, [name])
            return
        groups = list(roster[account]['groups'])
        if name not in groups:
            groups.append(name)
            self.client.update_roster(account, groups=groups)
        self._add_contact_to_group(self._contact(account), name)
        self.session.group_add_contact_succeed(name, account)

    def _handle_action_remove_contact(self, account):
        '''handle Action.ACTION_REMOVE_CONTACT: al quitarlo del roster el
        servidor también cancela las suscripciones de estado'''
        self.client.del_roster_item(account)
        self._forget_contact_groups(account)
        self.session.contact_remove_succeed(account)

    def _forget_contact_groups(self, account):
        '''saca al contacto de los grupos locales (si se vuelve a agregar
        no reaparece en grupos viejos)'''
        contact = self.session.contacts.contacts.get(account)
        for group in self.session.groups.values():
            if account in group.contacts:
                group.contacts.remove(account)
        if contact is not None:
            contact.groups = []

    def _handle_action_set_contact_alias(self, account, alias):
        '''handle Action.ACTION_SET_CONTACT_ALIAS
        '''
        e3.base.Worker._handle_action_set_contact_alias(self, account, alias)

    def _handle_action_new_conversation(self, account, cid):
        '''handle Action.ACTION_NEW_CONVERSATION
        '''
        self.conversations[account] = cid
        self.rconversations[cid] = [account]

    def _handle_action_muc_keep_room(self, room, keep):
        '''handle Action.ACTION_MUC_KEEP_ROOM'''
        self.muc.set_kept(room, keep)

    def _handle_action_muc_request_avatar(self, room, nick):
        '''handle Action.ACTION_MUC_REQUEST_AVATAR'''
        self.muc.request_avatar(room, nick)

    def _handle_action_muc_load_older(self, room, before):
        '''handle Action.ACTION_MUC_LOAD_OLDER'''
        self.muc.load_older(room, before)

    def _handle_action_omemo_check(self, account):
        '''handle Action.ACTION_OMEMO_CHECK: averiguar si el contacto
        tiene OMEMO y avisar el estado del candado'''
        if self.omemo is None:
            return
        self.omemo.emit_state(account)
        self.omemo.check(account)

    def _handle_action_ft_invite(self, transfer):
        '''handle Action.ACTION_FT_INVITE: subir y mandar un archivo'''
        if getattr(self, 'upload', None) is None:
            return
        self.upload.send_file(transfer, getattr(transfer, 'cid', None),
                              transfer.contact.account)

    def _handle_action_ft_cancel(self, transfer):
        '''handle Action.ACTION_FT_CANCEL: se corta la subida'''
        transfer.canceled = True

    def _handle_action_omemo_devices(self, account):
        '''handle Action.ACTION_OMEMO_DEVICES: la lista llega con el
        evento omemo_devices'''
        if self.omemo is not None:
            self.omemo.request_devices(account)

    def _handle_action_omemo_set_trust(self, account, jid, identity_key,
                                       level):
        '''handle Action.ACTION_OMEMO_SET_TRUST'''
        if self.omemo is not None:
            self.omemo.set_trust(account, jid, identity_key, level)

    def _handle_action_conversation_history(self, account, cid):
        '''handle Action.ACTION_CONVERSATION_HISTORY'''
        if self.history is not None:
            self.history.request_history(account, cid)

    def _handle_action_close_conversation(self, cid):
        '''handle Action.ACTION_CLOSE_CONVERSATION
        '''
        if cid in self.rconversations:
            account = self.rconversations[cid][0]
            self.conversations.pop(account, None)
            del self.rconversations[cid]
        else:
            log.warning('Conversation %s not found', cid)

    def _handle_action_send_message(self, cid, message):
        '''handle Action.ACTION_SEND_MESSAGE
        cid is the conversation id, message is a Message object
        '''
        if message.type not in (e3.Message.TYPE_MESSAGE,
                                e3.Message.TYPE_TYPING,
                                e3.Message.TYPE_NUDGE):
            return  # Do NOT process other message types

        recipients = self.rconversations.get(cid, ())

        # ¿Es la ventana de una sala? Las salas se registran en
        # rconversations igual que los chats 1 a 1 (con la dirección de la
        # sala), así que basta con preguntarle a muc.py.
        if self.muc is not None and any(
                self.muc.is_room_bare(r) for r in recipients):
            if message.type == e3.Message.TYPE_MESSAGE:
                for room in recipients:
                    self.muc.send_group_message(room, message.body, cid)
            # en salas no se mandan "está escribiendo" ni zumbidos
            return

        # Si no es sala, es 1 a 1
        for recipient in recipients:
            if message.type == e3.Message.TYPE_TYPING:
                msg = self.client.make_message(recipient, mtype='chat')
                msg['chat_state'] = 'composing'
                msg.send()
                continue
            mode = self.omemo.wants_encryption(recipient) \
                if self.omemo is not None else None
            if mode is None:
                self._send_plain_message(recipient, message.body)
            else:
                # cifrar es asíncrono; si falla, el mensaje no sale y se
                # avisa en la conversación
                self.loop.create_task(self._send_encrypted(
                    cid, recipient, message))
                continue
            e3.Logger.log_message(self.session, [recipient], message, True)

    async def _send_encrypted(self, cid, recipient, message):
        mode = self.omemo.wants_encryption(recipient)
        sent = await self.omemo.send(cid, recipient, message.body, mode)
        if sent:
            e3.Logger.log_message(self.session, [recipient], message, True)

    def _send_plain_message(self, recipient, body, extra=None):
        '''mensaje sin cifrar a un contacto'''
        msg = self.client.make_message(recipient, body, mtype='chat')
        msg['chat_state'] = 'active'
        add_oob(msg, body)
        msg.send()
