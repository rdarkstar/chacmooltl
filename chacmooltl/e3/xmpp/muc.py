''' XMPP Multi-User Chat (XEP-0045) support for Chac Mool '''
# -*- coding: utf-8 -*-
#
# muc - XMPP group chat support
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.

import asyncio
import hashlib
import io
import os
import logging
from datetime import datetime, timezone

import slixmpp
from slixmpp.exceptions import IqError, IqTimeout

import e3

from .omemo import has_encrypted_element, is_key_transport

log = logging.getLogger('xmpp.muc')

# código de estado XEP-0045 que marca "esta presencia eres tú"
STATUS_SELF_PRESENCE = 110

# cuántos mensajes anteriores pedir al entrar a una sala
HISTORY_MESSAGES = 20

# grupo de la lista de contactos donde aparecen las salas
ROOMS_GROUP = 'Rooms'

# cuántas salas recientes recordar para el diálogo de unirse
RECENT_ROOMS_MAX = 10

# segundos de espera por cada consulta de descubrimiento
DISCO_TIMEOUT = 15

# avatares de participantes: caché compartida, pedidos a la vez y espera
AVATAR_CACHE = 'muc-avatars'
AVATAR_PARALLEL = 3
AVATAR_TIMEOUT = 15

# mensajes que se piden cada vez al archivo de la sala
OLDER_MESSAGES = 20

# versiones de XEP-0313 que puede anunciar una sala
MAM_FEATURES = ('urn:xmpp:mam:2', 'urn:xmpp:mam:1', 'urn:xmpp:mam:0')

# <show> de XMPP (slixmpp lo da como tipo de presencia) -> estado de emesene
SHOW_TO_STATUS = {
    'available': e3.status.ONLINE,
    'chat': e3.status.ONLINE,
    'away': e3.status.AWAY,
    'xa': e3.status.IDLE,
    'dnd': e3.status.BUSY,
}


class MucManager(object):
    '''Salas XMPP (MUC) sin tocar las conversaciones 1 a 1.

    Fuente única de verdad: self.rooms guarda las salas a las que nos
    unimos y nuestro apodo en cada una. El resto del programa pregunta
    con is_room() en lugar de adivinar por el nombre del dominio.

    Cada sala usa el mismo registro de conversaciones que los chats 1 a 1
    (worker.conversations / worker.rconversations) con la dirección de la
    sala como "cuenta". Así el cid de la ventana siempre se puede ligar a
    su sala sin heurísticas.
    '''

    def __init__(self, worker):
        self.worker = worker
        self.session = worker.session
        self.rooms = {}       # sala -> nuestro apodo en ella
        self.occupants = {}   # sala -> {apodo: {'jid', 'role', 'message'}}
        self._registered_rooms = set()
        self._rejoining = set()  # salas a las que volvemos sin abrir ventana
        self._archive_support = {}  # sala -> True si guarda historial
        self._listed = set()  # salas que están en la lista de contactos
        # avatares de participantes: (sala, apodo) -> (huella, ruta o None)
        self._avatars = {}
        self._avatar_tasks = set()
        self._avatar_limit = None  # asyncio.Semaphore, se crea en el bucle

    # ------------------------------------------------------------------
    # utilidades

    @staticmethod
    def _room_of(jid):
        return jid.bare if hasattr(jid, 'bare') else str(jid).split('/')[0]

    @staticmethod
    def _nick_of(jid):
        if hasattr(jid, 'resource'):
            return jid.resource or None
        s = str(jid)
        return s.split('/', 1)[1] if '/' in s else None

    def is_room(self, jid):
        '''True si jid (con o sin recurso) es una sala a la que nos unimos'''
        return self._room_of(jid) in self.rooms

    def is_room_bare(self, jid):
        '''True solo si jid es la sala misma, no un participante
        (sala@servidor sí; sala@servidor/apodo no)'''
        return str(jid) in self.rooms

    def my_nick(self, room):
        return self.rooms.get(room)

    def _ensure_room_contact(self, room, status=e3.status.ONLINE):
        '''Crea el contacto de la sala (grupo "Rooms", avatar de grupo) y
        le avisa a la lista de contactos para que aparezca de inmediato,
        sin tener que cambiar la vista. Mientras estemos dentro de la
        sala, su contacto queda como conectado.'''
        session = self.session
        contacts = session.contacts.contacts

        if ROOMS_GROUP not in session.groups:
            session.groups[ROOMS_GROUP] = e3.base.Group(ROOMS_GROUP,
                                                        ROOMS_GROUP)
            session.group_add_succeed(ROOMS_GROUP)

        contact = contacts.get(room)
        if contact is None:
            contact = e3.Contact(room, room, room)
            contact.nick = room
            contact.blocked = False
            try:
                import gui
                contact.picture = gui.theme.image_theme.group_chat
            except Exception:
                contact.picture = ''
            contacts[room] = contact
        if room not in self._listed:
            # (otra vez) en la lista de contactos
            self._listed.add(room)
            contact.groups = [ROOMS_GROUP]
            contact.status = status
            if room not in session.groups[ROOMS_GROUP].contacts:
                session.groups[ROOMS_GROUP].contacts.append(room)
            session.group_add_contact_succeed(ROOMS_GROUP, room)
        else:
            self._set_room_status(room, status)
        return contact

    def _remove_room_contact(self, room):
        '''quita la sala de la lista de contactos'''
        if room not in self._listed:
            return
        self._listed.discard(room)
        group = self.session.groups.get(ROOMS_GROUP)
        if group is not None and room in group.contacts:
            group.contacts.remove(room)
        self.session.contact_remove_succeed(room)
        # la interfaz busca el contacto al procesar el aviso: se olvida
        # un poco después (si no volvió a la lista mientras tanto)
        try:
            self.worker.loop.call_later(10, self._forget_room_contact, room)
        except Exception:
            pass

    def _forget_room_contact(self, room):
        if room not in self._listed:
            self.session.contacts.contacts.pop(room, None)

    # ------------------------------------------------------------------
    # salas que se conservan en la lista de contactos (configuración de
    # la cuenta: [[sala, apodo], ...])

    def _kept(self):
        return [[str(item[0]), str(item[1])]
                for item in (self.session.config.l_muc_kept_rooms or [])
                if isinstance(item, (list, tuple)) and len(item) == 2]

    def is_kept(self, room):
        room = self._room_of(room)
        return any(item[0] == room for item in self._kept())

    def is_listed(self, room):
        '''True si la sala está en la lista de contactos'''
        return str(room) in self._listed

    def nick_for(self, room):
        '''apodo con que se entraría a la sala: el actual, el guardado al
        conservarla, el de las recientes o el nuestro'''
        room = self._room_of(room)
        if room in self.rooms:
            return self.rooms[room]
        for item in self._kept():
            if item[0] == room:
                return item[1]
        for item in self.session.config.l_muc_recent_rooms or []:
            if isinstance(item, (list, tuple)) and len(item) == 2 and \
                    item[0] == room:
                return str(item[1])
        nick = self.session.contacts.me.nick
        if isinstance(nick, (list, tuple)):
            nick = nick[0] if nick else ''
        return str(nick or self.session.account.account.split('@')[0])

    def load_kept_rooms(self):
        '''al iniciar sesión: las salas conservadas aparecen en la lista
        (desconectadas hasta entrar)'''
        for room, _nick in self._kept():
            self._ensure_room_contact(room, e3.status.OFFLINE)

    def set_kept(self, room, keep):
        room = self._room_of(room)
        kept = [item for item in self._kept() if item[0] != room]
        if keep:
            kept.append([room, self.nick_for(room)])
            self.session.config.l_muc_kept_rooms = kept
            self._ensure_room_contact(
                room, e3.status.ONLINE if room in self.rooms
                else e3.status.OFFLINE)
        else:
            self.session.config.l_muc_kept_rooms = kept
            if room not in self.rooms:
                self._remove_room_contact(room)

    def _remember_room(self, room, nick):
        '''guarda la sala y el apodo con que entramos al principio de la
        lista de recientes (configuración de la cuenta). Solo se llama con
        la entrada ya confirmada por el servidor, así no se guardan
        direcciones mal escritas.'''
        config = self.session.config
        recent = [item for item in (config.l_muc_recent_rooms or [])
                  if isinstance(item, (list, tuple)) and len(item) == 2
                  and item[0] != room]
        recent.insert(0, [room, nick])
        config.l_muc_recent_rooms = recent[:RECENT_ROOMS_MAX]

    def _set_room_status(self, room, new_status):
        '''conectada mientras estamos dentro de la sala, desconectada al
        salir; la lista de contactos se actualiza con el aviso'''
        contact = self.session.contacts.contacts.get(room)
        if contact is None or contact.status == new_status:
            return
        old_status = contact.status
        contact.status = new_status
        self.session.contact_attr_changed(room, 'status', old_status)

    def _open_conversation(self, room, user_started=False):
        '''devuelve el cid de la ventana de la sala, abriéndola si hace
        falta. user_started=True la abre al frente; si no, la interfaz la
        trata como abierta por otro (según la configuración, minimizada),
        igual que un chat 1 a 1 que empieza otra persona.'''
        cid, new = self.worker._get_cid(room)
        if new:
            self.session.conv_first_action(cid, [room], not user_started)
            self.session.conv_group_started(cid)
        return cid

    def _register_room_events(self, room):
        if room in self._registered_rooms:
            return
        self._registered_rooms.add(room)
        client = self.worker.client
        client.add_event_handler('muc::%s::got_online' % room,
                                 self.on_got_online)
        client.add_event_handler('muc::%s::got_offline' % room,
                                 self.on_got_offline)
        client.add_event_handler('muc::%s::presence' % room,
                                 self.on_presence)
        log.debug('registered room events for %s', room)

    # ------------------------------------------------------------------
    # eventos de slixmpp

    def on_presence(self, presence):
        '''cualquier presencia de un participante (llega antes que
        got_online/got_offline): alta o cambio de estado en la lista'''
        room = self._room_of(presence['from'])
        nick = self._nick_of(presence['from'])
        if not nick or room not in self.rooms:
            return
        if presence['type'] == 'unavailable':
            return  # la baja la atiende on_got_offline
        jid = presence['muc']['jid']
        self.occupants.setdefault(room, {})[nick] = {
            # en salas semianónimas la dirección real solo la ven
            # los moderadores; puede venir vacía
            'jid': str(jid) if jid else '',
            'role': presence['muc']['role'] or '',
            'affiliation': presence['muc']['affiliation'] or '',
            'status': SHOW_TO_STATUS.get(presence['type'], e3.status.ONLINE),
            'message': presence['status'] or '',
            # huella de la foto (XEP-0153): None si no la anuncia,
            # '' si anuncia que no tiene foto
            'photo': self._photo_hash(presence),
        }
        self._check_avatar_change(room, nick)
        # cambio de apodo propio: el servidor manda la presencia nueva
        # con el código 110
        if STATUS_SELF_PRESENCE in presence['muc']['status_codes']:
            if room in self.rooms and self.rooms.get(room) != nick:
                self._remember_room(room, nick)
            self.rooms[room] = nick
        self._occupants_changed(room)

    def on_got_online(self, presence):
        '''el servidor confirma nuestra entrada (presencia con el código
        110, y con el apodo final, que puede no ser el que pedimos): abrir
        la ventana de la sala'''
        room = self._room_of(presence['from'])
        nick = self._nick_of(presence['from'])
        if not nick or room not in self.rooms:
            return
        if STATUS_SELF_PRESENCE in presence['muc']['status_codes']:
            self.rooms[room] = nick
            self._remember_room(room, nick)
            self._ensure_room_contact(room)
            if room in self._rejoining:
                return  # volvimos a entrar por el modo invisible
            # nos unimos nosotros: la ventana se abre al frente
            self._open_conversation(room, user_started=True)

    def on_got_offline(self, presence):
        room = self._room_of(presence['from'])
        nick = self._nick_of(presence['from'])
        if not nick:
            return
        if self.occupants.setdefault(room, {}).pop(nick, None) is not None:
            self._occupants_changed(room)

    # ------------------------------------------------------------------
    # lista de participantes para la interfaz

    def get_occupants(self, room):
        '''copia de los participantes de la sala: {apodo: {datos}}'''
        room = self._room_of(room)
        return dict((nick, dict(info)) for nick, info
                    in self.occupants.get(room, {}).items())

    def _occupants_changed(self, room):
        '''avisa a la ventana de la sala que la lista cambió'''
        self.session.muc_occupants_changed(room, self.get_occupants(room))

    def ensure_occupant_contact(self, full_jid):
        '''contacto para un privado con un participante (sala/apodo), con
        el apodo como nombre. No se agrega a ningún grupo: no aparece en
        la lista de contactos, solo da nombre a la ventana del privado.'''
        full_jid = str(full_jid)
        room = self._room_of(full_jid)
        nick = self._nick_of(full_jid) or full_jid
        contacts = self.session.contacts.contacts
        contact = contacts.get(full_jid)
        if contact is None:
            contact = e3.Contact(full_jid, full_jid, nick)
            contact.groups = []
            contacts[full_jid] = contact
        contact.nick = '%s (%s)' % (nick, room.split('@')[0])
        info = self.occupants.get(room, {}).get(nick)
        if info is not None:
            contact.status = info['status']
            contact.message = info['message']
        else:
            contact.status = e3.status.ONLINE
        return contact

    def request_occupant_info(self, room, nick):
        '''pide al servidor el vCard del participante (a través de la sala,
        así funciona aunque no conozcamos su dirección real) y avisa a la
        interfaz con lo que se sepa'''
        self.worker.loop.create_task(self._fetch_occupant_info(room, nick))

    async def _fetch_occupant_info(self, room, nick):
        room = self._room_of(room)
        info = dict(self.occupants.get(room, {}).get(nick, {}))
        info['nick'] = nick
        info['room'] = room
        if info.get('jid'):
            # la dirección real (solo si la sala la deja ver) trae el
            # recurso, el nombre que el otro le dio a esa conexión
            real = slixmpp.JID(info['jid'])
            info['jid'] = real.bare
            if real.resource:
                info['resource'] = real.resource
        target = '%s/%s' % (room, nick)

        async def fetch_vcard():
            try:
                vcard = await self.worker.client['xep_0054'].get_vcard(
                    target, timeout=15)
                card = vcard['vcard_temp']
                for key, field in (('fullname', 'FN'),
                                   ('nickname', 'NICKNAME'),
                                   ('birthday', 'BDAY'), ('url', 'URL'),
                                   ('description', 'DESC')):
                    value = card[field]
                    if isinstance(value, (list, tuple)):
                        value = value[0] if value else ''
                    if value:
                        info[key] = str(value)
                photo = card['PHOTO']['BINVAL']
                if photo:
                    info['avatar'] = bytes(photo)
            except Exception as ex:
                # mucha gente no tiene vCard o su cliente no lo responde
                log.debug('no vcard for %s: %s', target, ex)

        async def fetch_version():
            # XEP-0092: la sala le pasa la pregunta al participante, así
            # que funciona aunque su dirección real esté oculta
            try:
                iq = await self.worker.client['xep_0092'].get_version(
                    target, timeout=10)
                version = iq['software_version']
                program = ' '.join(part for part in (
                    str(version['name'] or '').strip(),
                    str(version['version'] or '').strip()) if part)
                if program:
                    info['client'] = program
                system = str(version['os'] or '').strip()
                if system:
                    info['os'] = system
            except Exception as ex:
                log.debug('no software version for %s: %s', target, ex)

        await asyncio.gather(fetch_vcard(), fetch_version())
        self.session.muc_occupant_info(room, nick, info)

    def on_groupchat_message(self, msg):
        room = self._room_of(msg['from'])
        nick = self._nick_of(msg['from'])
        if not nick or room not in self.rooms:
            return
        if has_encrypted_element(msg):
            if is_key_transport(msg):
                # mensaje de sesión de OMEMO (sin texto): solo procesarlo
                omemo = self.worker.omemo
                if omemo is not None and omemo.enabled:
                    self.worker.loop.create_task(omemo.decrypt(msg))
                return
            if nick == self.rooms.get(room) and \
                    self._delay_stamp(msg) is None:
                return   # eco de lo que mandamos: ya se mostró
            self.worker.loop.create_task(self._on_encrypted(msg))
            return
        body = msg['body']
        if not body:
            return
        self._deliver_group_message(msg, body)

    async def _on_encrypted(self, msg):
        room = self._room_of(msg['from'])
        omemo = self.worker.omemo
        body = None
        if omemo is not None and omemo.enabled:
            body = omemo.remembered(room, msg['id'])
            if body is None:
                body = await omemo.decrypt(msg)
        if body is None:
            if omemo is None or not omemo.enabled:
                body = _('(OMEMO encrypted message)')
            elif omemo.last_error == 'SenderDistrusted':
                body = _('(message from a device you do not trust)')
            else:
                body = _('(encrypted message that this device cannot read)')
        self._deliver_group_message(msg, body, encrypted=True)

    def _deliver_group_message(self, msg, body, encrypted=False):
        room = self._room_of(msg['from'])
        nick = self._nick_of(msg['from'])
        # eco de nuestros propios mensajes: la ventana ya los mostró al
        # enviarlos. Se compara con el apodo que el servidor nos confirmó,
        # así funciona también en salas semianónimas.
        # Los mensajes viejos que manda el servidor al entrar (historial)
        # llevan <delay>; esos sí se muestran aunque sean nuestros.
        stamp = self._delay_stamp(msg)
        is_history = stamp is not None
        if nick == self.rooms.get(room) and not is_history:
            return
        cid = self._open_conversation(room)
        msgobj = e3.Message(e3.Message.TYPE_MESSAGE, body, str(nick),
                            timestamp=stamp)
        # history=True: se muestra en la ventana, pero sin sonido, aviso
        # emergente ni contador de no leídos (no es un mensaje nuevo)
        msgobj.history = is_history
        msgobj.encrypted = encrypted
        msgobj.style.size = self.session.config.i_font_size
        self.session.conv_message(cid, str(nick), msgobj)

    @staticmethod
    def _delay_stamp(msg):
        '''hora original (UTC, sin zona) de un mensaje de historial, o None
        si el mensaje es nuevo. La interfaz espera ese formato para mostrar
        la hora en que se escribió y no la hora en que llegó.'''
        delay = msg.xml.find('{urn:xmpp:delay}delay')
        if delay is None:
            return None
        try:
            stamp = msg['delay']['stamp']
            if stamp.tzinfo is not None:
                stamp = stamp.astimezone(timezone.utc).replace(tzinfo=None)
            return stamp
        except Exception:
            # el mensaje es de historial aunque no se pueda leer su hora
            return datetime.utcnow()

    def on_groupchat_error(self, msg):
        try:
            condition = msg['error']['condition']
        except Exception:
            condition = '(unknown)'
        log.error('groupchat error from %s: %s', msg['from'], condition)

    # ------------------------------------------------------------------
    # acciones

    # ------------------------------------------------------------------
    # avatares de los participantes (solo de quienes escriben: la ventana
    # los pide al mostrar un mensaje). Se guardan en disco por su huella,
    # así la misma foto no se descarga dos veces.

    @staticmethod
    def _photo_hash(presence):
        node = presence.xml.find('{vcard-temp:x:update}x')
        if node is None:
            return None
        photo = node.find('{vcard-temp:x:update}photo')
        if photo is None:
            return None
        return (photo.text or '').strip().lower()

    def _avatar_cache(self):
        return self.session.caches.get_avatar_cache(AVATAR_CACHE)

    def _check_avatar_change(self, room, nick):
        '''si cambió la foto de alguien cuyo avatar ya se mostró, se
        vuelve a pedir'''
        known = self._avatars.get((room, nick))
        if known is None:
            return
        photo = self.occupants.get(room, {}).get(nick, {}).get('photo')
        if photo is not None and photo != known[0]:
            del self._avatars[(room, nick)]
            self.request_avatar(room, nick)

    def request_avatar(self, room, nick):
        '''avisa con muc_occupant_avatar(sala, apodo, ruta) cuando se
        tenga la foto del participante'''
        room = self._room_of(room)
        key = (room, nick)
        known = self._avatars.get(key)
        if known is not None:
            if known[1]:
                self.session.muc_occupant_avatar(room, nick, known[1])
            return
        if key in self._avatar_tasks:
            return
        self._avatar_tasks.add(key)
        self.worker.loop.create_task(self._fetch_avatar(room, nick))

    async def _fetch_avatar(self, room, nick):
        key = (room, nick)
        photo = self.occupants.get(room, {}).get(nick, {}).get('photo')
        path = None
        try:
            cache = self._avatar_cache()
            if photo:
                if photo in cache:
                    path = os.path.join(cache.path, photo)
            if path is None and photo != '':
                if self._avatar_limit is None:
                    self._avatar_limit = asyncio.Semaphore(AVATAR_PARALLEL)
                async with self._avatar_limit:
                    vcard = await self.worker.client['xep_0054'].get_vcard(
                        '%s/%s' % (room, nick), timeout=AVATAR_TIMEOUT)
                data = vcard['vcard_temp']['PHOTO']['BINVAL']
                if data:
                    data = bytes(data)
                    digest = hashlib.sha1(data).hexdigest()
                    if digest not in cache:
                        result = cache.insert_raw(io.BytesIO(data))
                        if result:
                            digest = result[1]
                    path = os.path.join(cache.path, digest)
                    photo = photo or digest
        except Exception as ex:
            # sin vCard, cliente que no responde, o ya salió de la sala
            log.debug('no avatar for %s/%s: %s', room, nick, ex)
        finally:
            self._avatar_tasks.discard(key)
        self._avatars[key] = (photo, path)
        if path:
            self.session.muc_occupant_avatar(room, nick, path)

    # ------------------------------------------------------------------
    # mensajes anteriores del archivo de la sala (XEP-0313 en la sala)

    def load_older(self, room, before):
        '''pide los OLDER_MESSAGES mensajes anteriores a before (datetime
        UTC sin zona; None = ahora) y avisa con muc_older_messages'''
        self.worker.loop.create_task(self._load_older(room, before))

    async def _room_has_archive(self, room):
        if room not in self._archive_support:
            try:
                iq = await self.worker.client['xep_0030'].get_info(
                    jid=room, timeout=DISCO_TIMEOUT)
                features = iq['disco_info']['features']
                self._archive_support[room] = any(
                    feature in features for feature in MAM_FEATURES)
            except Exception:
                self._archive_support[room] = False
        return self._archive_support[room]

    async def _load_older(self, room, before):
        room = self._room_of(room)
        result = {'messages': [], 'complete': False, 'error': ''}
        try:
            if not await self._room_has_archive(room):
                result['error'] = 'no-archive'
                result['complete'] = True
            else:
                end = before.replace(tzinfo=timezone.utc) if before else None
                raw = []
                async for item in self.worker.client['xep_0313'].iterate(
                        jid=room, end=end, reverse=True,
                        rsm={'max': OLDER_MESSAGES}, total=OLDER_MESSAGES):
                    raw.append(item)
                raw.reverse()  # del más viejo al más nuevo
                result['complete'] = len(raw) < OLDER_MESSAGES
                my_nick = self.rooms.get(room)
                for item in raw:
                    forwarded = item['mam_result']['forwarded']
                    inner = forwarded['stanza']
                    nick = self._nick_of(inner['from'])
                    encrypted = has_encrypted_element(inner)
                    if encrypted:
                        if is_key_transport(inner):
                            continue
                        body = await self._archived_plaintext(room, inner)
                    else:
                        body = inner['body']
                    if not body or not nick:
                        continue
                    stamp = forwarded['delay']['stamp']
                    if stamp is not None and stamp.tzinfo is not None:
                        stamp = stamp.astimezone(timezone.utc).replace(
                            tzinfo=None)
                    result['messages'].append({
                        'id': item['mam_result']['id'],
                        'nick': str(nick),
                        'body': body,
                        'stamp': stamp,
                        'own': nick == my_nick,
                        'encrypted': encrypted,
                    })
        except Exception as ex:
            log.debug('older messages of %s failed: %s', room, ex)
            result['error'] = str(ex) or ex.__class__.__name__
        self.session.muc_older_messages(room, result)

    async def _archived_plaintext(self, room, inner):
        '''texto de un mensaje cifrado del archivo de la sala: el que ya se
        leyó o escribió aquí, o descifrándolo si es nuevo para este
        dispositivo'''
        omemo = self.worker.omemo
        if omemo is None or not omemo.enabled:
            return _('(OMEMO encrypted message)')
        body = omemo.remembered(room, inner['id'])
        if body:
            return body
        body = await omemo.decrypt(inner)
        return body or _('(encrypted message that this device cannot read)')

    # ------------------------------------------------------------------
    # descubrimiento de salas (XEP-0030), como el "Lista de salas" de Pidgin

    def discover_rooms(self, server):
        '''busca las salas de un servidor y avisa a la interfaz con el
        evento muc_rooms_discovered(servidor, resultado)'''
        self.worker.loop.create_task(self._discover_rooms(server))

    async def _discover_rooms(self, server):
        server = (server or '').strip()
        result = {'services': [], 'rooms': [], 'error': ''}
        try:
            services = await self._find_muc_services(server)
            result['services'] = services
            if not services:
                result['error'] = _('No group chat service found on %s') % \
                    server
            for service in services:
                result['rooms'].extend(await self._list_rooms(service))
        except Exception as ex:
            result['error'] = self._describe_error(ex, server)
        # orden alfabético sin contar signos iniciales (¡Latinos -> latinos)
        result['rooms'].sort(key=lambda room: (room['name'] or room['jid'])
                             .lstrip('¡¿!?"\'#.- ').casefold())
        self.session.muc_rooms_discovered(server, result)

    async def _is_muc_service(self, jid):
        try:
            iq = await self.worker.client['xep_0030'].get_info(
                jid=jid, timeout=DISCO_TIMEOUT)
        except Exception:
            return False
        return any(identity[0] == 'conference' and identity[1] == 'text'
                   for identity in iq['disco_info']['identities'])

    async def _find_muc_services(self, server):
        '''si server ya es un servicio de salas (conf.servidor), es ese;
        si es un dominio normal (servidor.org), se buscan sus servicios
        de salas entre los que anuncia'''
        if await self._is_muc_service(server):
            return [server]
        # el error de esta consulta sí se reporta (servidor inexistente,
        # sin respuesta...)
        iq = await self.worker.client['xep_0030'].get_items(
            jid=server, timeout=DISCO_TIMEOUT)
        candidates = [str(item[0]) for item in iq['disco_items']['items']]
        checks = await asyncio.gather(
            *[self._is_muc_service(jid) for jid in candidates])
        return [jid for jid, is_muc in zip(candidates, checks) if is_muc]

    async def _list_rooms(self, service):
        try:
            iq = await self.worker.client['xep_0030'].get_items(
                jid=service, timeout=DISCO_TIMEOUT)
        except Exception as ex:
            log.debug('room list of %s failed: %s', service, ex)
            return []
        return [{'jid': str(jid), 'name': name or '', 'service': service}
                for jid, _node, name in iq['disco_items']['items']]

    @staticmethod
    def _describe_error(ex, server):
        if isinstance(ex, IqTimeout):
            return _('%s did not answer') % server
        if isinstance(ex, IqError):
            condition = ex.iq['error']['condition']
            if condition in ('remote-server-not-found',
                             'remote-server-timeout'):
                return _('Server %s not found') % server
            return _('%s answered with an error: %s') % (server, condition)
        return str(ex) or ex.__class__.__name__

    def join_room(self, room, nick):
        room = self._room_of(room)
        log.debug('join_room: room=%s nick=%s', room, nick)
        # se anota desde ya para que las presencias de la sala que llegan
        # antes de la confirmación no se confundan con contactos
        self.rooms[room] = nick
        self._ensure_room_contact(room)
        self._register_room_events(room)
        # pedir los últimos mensajes de la sala al entrar
        self.worker.client.plugin['xep_0045'].join_muc(
            room, nick, maxhistory=str(HISTORY_MESSAGES))

    def refresh_room_presence(self, show, status):
        '''manda nuestra presencia (estado y mensaje) a cada sala en que
        estamos, sin volver a entrar'''
        for room, nick in list(self.rooms.items()):
            kwargs = {'pto': '%s/%s' % (room, nick), 'pstatus': status}
            if show:
                kwargs['pshow'] = show
            self.worker.client.send_presence(**kwargs)

    def rejoin_rooms(self, show, status):
        '''vuelve a entrar a las salas sin pedir historial (después de
        avisar "desconectado" a todos para aparecer invisible)'''
        options = {'pstatus': status or ''}
        if show:
            options['pshow'] = show
        for room, nick in list(self.rooms.items()):
            self.worker.loop.create_task(self._rejoin(room, nick, options))

    async def _rejoin(self, room, nick, options):
        self._rejoining.add(room)
        try:
            await self.worker.client.plugin['xep_0045'].join_muc_wait(
                room, nick, maxstanzas=0, presence_options=options,
                timeout=30)
        except Exception as ex:
            log.warning('could not rejoin %s: %s', room, ex)
        finally:
            self._rejoining.discard(room)

    def leave_room(self, room):
        room = self._room_of(room)
        nick = self.rooms.pop(room, None)
        self.occupants.pop(room, None)
        self.session.muc_occupants_changed(room, {})
        self._set_room_status(room, e3.status.OFFLINE)
        if not self.is_kept(room):
            self._remove_room_contact(room)
        if nick:
            try:
                self.worker.client.plugin['xep_0045'].leave_muc(room, nick)
            except Exception as ex:
                log.debug('leave_muc %s failed: %s', room, ex)

    def leave_all(self):
        for room in list(self.rooms):
            self.leave_room(room)

    def send_group_message(self, room, body, cid=None):
        if not body:
            return
        room = self._room_of(room)
        omemo = self.worker.omemo
        mode = omemo.wants_room_encryption(room) if omemo is not None \
            else None
        if mode:
            # cifrar es asíncrono; si no se puede, no sale y se avisa
            if cid is None:
                cid = self.worker.conversations.get(room)
            self.worker.loop.create_task(
                omemo.send_group(cid, room, body, mode))
            return
        self.send_plain_group_message(room, body)

    def send_plain_group_message(self, room, body):
        msg = self.worker.client.make_message(
            mto=self._room_of(room), mbody=body, mtype='groupchat')
        from .Worker import add_oob
        add_oob(msg, body)
        msg.send()

    def change_nick(self, room, new_nick):
        # XEP-0045: el apodo se cambia mandando presencia a sala/apodo_nuevo
        # (slixmpp 1.8 no trae función para esto). El apodo en self.rooms
        # se actualiza cuando el servidor lo confirma (código 110).
        room = self._room_of(room)
        if room in self.rooms and new_nick:
            self.worker.client.send_presence(pto='%s/%s' % (room, new_nick))
