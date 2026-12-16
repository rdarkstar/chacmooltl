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
import time

import e3

log = logging.getLogger('xmpp.muc')


class MucManager(object):
    '''Manage XMPP MUC rooms without touching 1-to-1 conversations.'''

    def __init__(self, worker):
        self.worker = worker
        self.session = worker.session
        self.occupants = {}
        self.room_cids = {}
        self._registered_rooms = set()

    def _room_of(self, jid):
        return jid.bare if hasattr(jid, 'bare') else str(jid).split('/')[0]

    def _nick_of(self, jid):
        s = str(jid)
        return s.split('/', 1)[1] if '/' in s else None

    def _ensure_room_contact(self, room):
        '''Crea un contacto "falso" para la sala en session.contacts si no
        existe, con avatar de grupo y en el grupo "Rooms" para que el menú
        contextual no crashee.'''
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

    def _find_gui_cid(self, room):
        try:
            for convman in self.session.conversation_managers:
                for cid, conv in convman.conversations.items():
                    if room in getattr(conv, 'members', ()):
                        return cid
        except Exception:
            pass
        for cid, members in self.worker.rconversations.items():
            if room in members:
                return cid
        return None

    def _get_cid(self, room):
        if room in self.room_cids:
            return self.room_cids[room], False
        gui_cid = self._find_gui_cid(room)
        if gui_cid is not None:
            self.room_cids[room] = gui_cid
            return gui_cid, False
        cid = time.time()
        self.room_cids[room] = cid
        return cid, True

    def _my_nick(self, room):
        '''Devuelve nuestro nick en la sala, comparando solo la parte bare
        del jid guardado en occupants con nuestro boundjid.bare.'''
        occupants = self.occupants.get(room, {})
        my_bare = str(self.worker.client.boundjid.bare)
        for nick, info in occupants.items():
            jid = info.get('jid') or ''
            jid_bare = jid.split('/', 1)[0] if '/' in jid else jid
            if jid_bare == my_bare:
                return nick
        return None

    def _register_room_events(self, room):
        if room in self._registered_rooms:
            return
        self._registered_rooms.add(room)
        client = self.worker.client
        client.add_event_handler('muc::%s::got_online' % room,
                                 self.on_got_online)
        client.add_event_handler('muc::%s::got_offline' % room,
                                 self.on_got_offline)
        client.add_event_handler('muc::%s::changed_status' % room,
                                 self.on_changed_status)
        log.debug('registered room events for %s', room)

    def on_got_online(self, presence):
        room = self._room_of(presence['from'])
        nick = self._nick_of(presence['from'])
        if not nick:
            return
        jid = presence['muc']['jid']
        real_jid = str(jid) if jid else nick
        occupants = self.occupants.setdefault(room, {})
        occupants[nick] = {
            'jid': real_jid,
            'status': presence['muc']['role'],
            'message': presence['status'] or '',
        }
        # NO llamar a conv_first_action aquí: la ventana se abrirá en
        # on_groupchat_message cuando llegue el primer mensaje.
        self._ensure_room_contact(room)

    def on_got_offline(self, presence):
        room = self._room_of(presence['from'])
        nick = self._nick_of(presence['from'])
        if not nick:
            return
        occupants = self.occupants.setdefault(room, {})
        occupants.pop(nick, None)
        cid = self.room_cids.get(room)
        if cid is not None:
            self.session.conv_contact_left(cid, str(nick))

    def on_changed_status(self, presence):
        room = self._room_of(presence['from'])
        nick = self._nick_of(presence['from'])
        if not nick:
            return
        occupants = self.occupants.setdefault(room, {})
        if nick in occupants:
            occupants[nick]['status'] = presence['muc']['role']
            occupants[nick]['message'] = presence['status'] or ''

    def on_groupchat_message(self, msg):
        room = self._room_of(msg['from'])
        nick = self._nick_of(msg['from'])
        body = msg['body']
        if not body or not nick:
            return
        self._ensure_room_contact(room)
        cid, new = self._get_cid(room)
        if new:
            self.session.conv_first_action(cid, [room])
            self.session.conv_group_started(cid)
        # Si el mensaje es mío (eco del servidor), no duplicar:
        # la GUI ya lo mostró localmente al enviarlo.
        if nick == self._my_nick(room):
            return
        msgobj = e3.Message(e3.Message.TYPE_MESSAGE, body, str(nick))
        msgobj.style.size = self.session.config.i_font_size
        self.session.conv_message(cid, str(nick), msgobj)

    def on_groupchat_error(self, msg):
        log.error('groupchat error: %s', msg)
        try:
            log.error('error condition: %s', msg['error']['condition'])
        except Exception:
            log.error('error condition: (unknown)')

    def join_room(self, room, nick):
        log.debug('join_room: room=%s nick=%s', room, nick)
        self._ensure_room_contact(room)
        self._register_room_events(room)
        self.worker.client.plugin['xep_0045'].join_muc(room, nick)

    def leave_room(self, room, nick=None):
        nick = nick or self._my_nick(room)
        if nick:
            self.worker.client.plugin['xep_0045'].leave_muc(room, nick)

    def send_group_message(self, room, body):
        log.debug('send_group_message called: room=%r body=%r', room, body)
        if not body:
            log.warning('send_group_message: body is empty, not sending')
            return
        bare_room = room.split('/')[0] if '/' in room else room
        log.debug('send_group_message: sending to bare_room=%s', bare_room)
        self.worker.client.send_message(
            mto=bare_room, mbody=body, mtype='groupchat')
        log.debug('send_group_message: sent')

    def change_nick(self, room, new_nick):
        self.worker.client.plugin['xep_0045'].set_nick(room, new_nick)