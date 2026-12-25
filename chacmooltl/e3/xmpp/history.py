''' Copias entre dispositivos (XEP-0280) e historial del servidor
(XEP-0313) para los chats 1 a 1 de Chac Mool '''
# -*- coding: utf-8 -*-
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.

import logging
from datetime import timezone

import e3

from .omemo import has_encrypted_element, is_key_transport

log = logging.getLogger('xmpp.history')

# cuántos mensajes recientes traer del servidor al abrir una conversación
HISTORY_MESSAGES = 20

# segundos de espera por la respuesta del archivo del servidor
HISTORY_TIMEOUT = 10

# segundos que se retienen los mensajes nuevos de una conversación recién
# abierta si la interfaz no pide su historial
PENDING_WAIT = 5

SID_NS = 'urn:xmpp:sid:0'


def _utc_naive(stamp):
    '''hora en UTC sin zona, el formato que espera la interfaz'''
    if stamp is not None and stamp.tzinfo is not None:
        stamp = stamp.astimezone(timezone.utc).replace(tzinfo=None)
    return stamp


class HistoryManager(object):
    '''Mantiene las conversaciones 1 a 1 al día con los otros dispositivos
    de la cuenta:

    * Copias (XEP-0280): lo que escribimos desde otro dispositivo aparece
      aquí como mensaje nuestro, y lo que nos mandan a otro dispositivo
      también llega aquí.
    * Historial (XEP-0313): al abrir una conversación se traen del servidor
      los últimos mensajes con esa persona. Llegan marcados como historial
      (sin sonido ni aviso) y con su hora original.

    Si el servidor no tiene alguna de las dos, simplemente no se usa.
    '''

    def __init__(self, worker):
        self.worker = worker
        self.session = worker.session
        # cuenta -> mensajes nuevos retenidos mientras llega su historial,
        # para mostrarlos después del historial y no antes
        self._pending = {}
        self._loading = set()  # cuentas cuyo historial se está pidiendo

    @property
    def client(self):
        return self.worker.client

    def _my_bare(self):
        return self.client.boundjid.bare

    # ------------------------------------------------------------------
    # copias (XEP-0280)

    async def enable_carbons(self):
        try:
            await self.client['xep_0280'].enable(timeout=HISTORY_TIMEOUT)
            log.debug('message carbons enabled')
        except Exception as ex:
            log.debug('message carbons not available: %s', ex)

    def on_carbon_received(self, message):
        '''copia de un mensaje que nos mandaron a otro de nuestros
        dispositivos: se trata como si nos hubiera llegado aquí'''
        inner = message['carbon_received']
        if inner['from'].bare == self._my_bare():
            return
        self.worker._on_message(inner)

    def on_carbon_sent(self, message):
        '''copia de un mensaje que escribimos desde otro dispositivo'''
        inner = message['carbon_sent']
        if inner['type'] not in ('chat', 'normal'):
            return
        if has_encrypted_element(inner):
            self.worker.loop.create_task(self._on_encrypted_sent(inner))
            return
        body = inner['body']
        if not body:
            return
        self._deliver_sent(inner, body)

    async def _on_encrypted_sent(self, inner):
        omemo = self.worker.omemo
        body = await omemo.decrypt(inner) if omemo is not None else None
        if body is None and is_key_transport(inner):
            return   # mensaje de sesión de OMEMO, sin texto
        if body is None:
            body = _('(encrypted message that this device cannot read)')
        self._deliver_sent(inner, body, encrypted=True)

    def _deliver_sent(self, inner, body, encrypted=False):
        account = self.worker._sender_account(inner['to'])
        cid = self.open_conversation(account)
        msgobj = self._message(body, self.session.account.account,
                               own=True)
        msgobj.encrypted = encrypted
        self._deliver(cid, account, msgobj)

    # ------------------------------------------------------------------
    # mensajes nuevos e historial

    def open_conversation(self, account):
        '''cid de la conversación con account. Si es nueva, se abre la
        ventana; la interfaz pedirá su historial al crearla
        (request_history), y mientras tanto los mensajes nuevos de esa
        cuenta se retienen para mostrarse después del historial.'''
        cid, new = self.worker._get_cid(account)
        if new:
            if self._wants_history(account):
                self._pending.setdefault(account, [])
                # por si la interfaz no pide historial (p. ej. sin pestañas)
                self.worker.loop.call_later(PENDING_WAIT, self._flush_if_idle,
                                            account)
            self.session.conv_first_action(cid, [account])
        return cid

    def request_history(self, account, cid):
        '''la interfaz creó la ventana de una conversación: traer los
        últimos mensajes del servidor y luego los retenidos'''
        if account in self._loading:
            return
        if not self._wants_history(account):
            self._flush(account)
            return
        self._loading.add(account)
        self._pending.setdefault(account, [])
        self.worker.loop.create_task(self._load_history(account, cid))

    def _flush_if_idle(self, account):
        if account not in self._loading:
            self._flush(account)

    def _flush(self, account):
        for cid, msgobj in self._pending.pop(account, []):
            self.session.conv_message(cid, account, msgobj)

    def deliver_incoming(self, cid, account, msgobj, stanza=None):
        '''mostrar un mensaje recibido; si su historial todavía se está
        cargando, se retiene para mostrarlo después del historial'''
        msgobj.stanza_id = self._stanza_id(stanza)
        self._deliver(cid, account, msgobj)

    def _deliver(self, cid, account, msgobj):
        pending = self._pending.get(account)
        if pending is not None:
            pending.append((cid, msgobj))
        else:
            self.session.conv_message(cid, account, msgobj)

    def _wants_history(self, account):
        # las salas traen su propio historial; los privados de sala no
        # están en el archivo de nuestra cuenta
        return not self.worker._is_muc(account) and '/' not in account

    def _message(self, body, account, own=False, history=False,
                 timestamp=None):
        msgobj = e3.Message(e3.Message.TYPE_MESSAGE, body, account,
                            timestamp=timestamp)
        msgobj.style.size = self.session.config.i_font_size
        # own: lo escribimos nosotros (en otro dispositivo o antes)
        # history: no es nuevo, va sin sonido ni aviso
        msgobj.own = own
        msgobj.history = history
        return msgobj

    def _stanza_id(self, stanza):
        '''id con que el servidor archivó el mensaje (XEP-0359), para no
        mostrar dos veces un mensaje que también viene en el historial'''
        if stanza is None:
            return None
        for element in stanza.xml.findall('{%s}stanza-id' % SID_NS):
            if element.get('by') == self._my_bare():
                return element.get('id')
        return None

    async def _load_history(self, account, cid):
        try:
            archived = await self._fetch_archive(account)
        except Exception as ex:
            log.info('the server gave no history for %s: %s', account,
                     ex.__class__.__name__)
            archived = []
        if not archived:
            # el servidor no archiva (o no tiene esos mensajes): la
            # interfaz carga los guardados en este equipo
            log.info('no server history for %s, using the local one',
                     account)
            self.session.local_history_needed(cid, account)

        self._loading.discard(account)
        pending = self._pending.pop(account, [])
        # lo que ya llegó en vivo no se repite como historial
        seen_ids = set(msg.stanza_id for _cid, msg in pending
                       if getattr(msg, 'stanza_id', None))
        seen_bodies = set((msg.body, getattr(msg, 'own', False))
                          for _cid, msg in pending)

        for archive_id, msgobj in archived:
            if archive_id and archive_id in seen_ids:
                continue
            if (msgobj.body, msgobj.own) in seen_bodies:
                continue
            self.session.conv_message(cid, account, msgobj)

        for pending_cid, msgobj in pending:
            self.session.conv_message(pending_cid, account, msgobj)

    async def _fetch_archive(self, account):
        '''últimos mensajes con account en el archivo del servidor, del más
        viejo al más nuevo: [(id_archivo, mensaje), ...]'''
        mam = self.client['xep_0313']
        results = []
        iterator = mam.iterate(with_jid=account, reverse=True,
                               rsm={'max': HISTORY_MESSAGES},
                               total=HISTORY_MESSAGES)
        async for result in iterator:
            results.append(result)
        results.reverse()

        me = self._my_bare()
        messages = []
        for result in results:
            forwarded = result['mam_result']['forwarded']
            inner = forwarded['stanza']
            if inner['type'] == 'groupchat':
                continue
            encrypted = has_encrypted_element(inner)
            if encrypted:
                body = await self._archived_plaintext(inner)
            else:
                body = inner['body']
            if not body:
                continue
            stamp = _utc_naive(forwarded['delay']['stamp'])
            own = inner['from'].bare == me
            msgobj = self._message(
                body, self.session.account.account if own else account,
                own=own, history=True, timestamp=stamp)
            msgobj.encrypted = encrypted
            messages.append((result['mam_result']['id'], msgobj))
        return messages

    async def _archived_plaintext(self, inner):
        '''texto de un mensaje cifrado del archivo: el que ya se leyó o
        escribió aquí (los mensajes OMEMO no se pueden descifrar dos
        veces) o, si es nuevo para este dispositivo, descifrándolo'''
        if is_key_transport(inner):
            return None   # mensaje de sesión de OMEMO, sin texto
        omemo = self.worker.omemo
        if omemo is None or not omemo.enabled:
            return _('(OMEMO encrypted message)')
        body = omemo.remembered(inner['from'].bare, inner['id'])
        if body:
            return body
        # los nuestros escritos en otro dispositivo también vienen
        # cifrados para este
        body = await omemo.decrypt(inner)
        if body:
            return body
        return _('(encrypted message that this device cannot read)')
