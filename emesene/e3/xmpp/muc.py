''' XMPP Multi-User Chat (XEP-0045) support for Chac Mool '''
# -*- coding: utf-8 -*-
#
# muc - XMPP group chat support
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.

import logging
from datetime import datetime, timezone

import e3

log = logging.getLogger('xmpp.muc')

# código de estado XEP-0045 que marca "esta presencia eres tú"
STATUS_SELF_PRESENCE = 110

# cuántos mensajes anteriores pedir al entrar a una sala
HISTORY_MESSAGES = 20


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

    def _ensure_room_contact(self, room):
        '''Crea un contacto para la sala en session.contacts si no existe,
        con avatar de grupo y en el grupo "Rooms", para que la interfaz
        tenga datos con qué dibujar la ventana.'''
        contacts = self.session.contacts.contacts
        if room not in contacts:
            contact = e3.Contact(room, room, room)
            contact.nick = room
            contact.blocked = False
            contact.groups = ['Rooms']
            try:
                import gui
                contact.picture = gui.theme.image_theme.group_chat
            except Exception:
                contact.picture = ''
            contacts[room] = contact
            if 'Rooms' not in self.session.groups:
                self.session.groups['Rooms'] = e3.base.Group('Rooms', 'Rooms')
            if room not in self.session.groups['Rooms'].contacts:
                self.session.groups['Rooms'].contacts.append(room)
        return contacts[room]

    def _open_conversation(self, room):
        '''devuelve el cid de la ventana de la sala, abriéndola si hace
        falta'''
        cid, new = self.worker._get_cid(room)
        if new:
            self.session.conv_first_action(cid, [room])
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

    def on_got_online(self, presence):
        room = self._room_of(presence['from'])
        nick = self._nick_of(presence['from'])
        if not nick or room not in self.rooms:
            return
        jid = presence['muc']['jid']
        self.occupants.setdefault(room, {})[nick] = {
            # en salas semianónimas la dirección real solo la ven
            # los moderadores; puede venir vacía
            'jid': str(jid) if jid else '',
            'role': presence['muc']['role'],
            'message': presence['status'] or '',
        }

        if STATUS_SELF_PRESENCE in presence['muc']['status_codes']:
            # el servidor confirma que entramos (y con qué apodo, que
            # puede no ser el que pedimos): abrir la ventana de la sala
            self.rooms[room] = nick
            self._ensure_room_contact(room)
            self._open_conversation(room)

    def on_got_offline(self, presence):
        room = self._room_of(presence['from'])
        nick = self._nick_of(presence['from'])
        if not nick:
            return
        self.occupants.setdefault(room, {}).pop(nick, None)

    def on_presence(self, presence):
        '''cambios de estado de los participantes y de nuestro apodo'''
        room = self._room_of(presence['from'])
        nick = self._nick_of(presence['from'])
        if not nick or room not in self.rooms:
            return
        info = self.occupants.setdefault(room, {}).get(nick)
        if info is not None:
            info['role'] = presence['muc']['role']
            info['message'] = presence['status'] or ''
        # cambio de apodo propio: el servidor manda la presencia nueva
        # con el código 110
        if (presence['type'] != 'unavailable' and
                STATUS_SELF_PRESENCE in presence['muc']['status_codes']):
            self.rooms[room] = nick

    def on_groupchat_message(self, msg):
        room = self._room_of(msg['from'])
        nick = self._nick_of(msg['from'])
        body = msg['body']
        if not body or not nick or room not in self.rooms:
            return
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

    def leave_room(self, room):
        room = self._room_of(room)
        nick = self.rooms.pop(room, None)
        self.occupants.pop(room, None)
        if nick:
            try:
                self.worker.client.plugin['xep_0045'].leave_muc(room, nick)
            except Exception as ex:
                log.debug('leave_muc %s failed: %s', room, ex)

    def leave_all(self):
        for room in list(self.rooms):
            self.leave_room(room)

    def send_group_message(self, room, body):
        if not body:
            return
        self.worker.client.send_message(
            mto=self._room_of(room), mbody=body, mtype='groupchat')

    def change_nick(self, room, new_nick):
        # XEP-0045: el apodo se cambia mandando presencia a sala/apodo_nuevo
        # (slixmpp 1.8 no trae función para esto). El apodo en self.rooms
        # se actualiza cuando el servidor lo confirma (código 110).
        room = self._room_of(room)
        if room in self.rooms and new_nick:
            self.worker.client.send_presence(pto='%s/%s' % (room, new_nick))
