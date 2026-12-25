# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Cifrado OMEMO (XEP-0384) para las conversaciones uno a uno.

Usa slixmpp-omemo (opcional: sin él, todo sigue funcionando sin cifrar y
la interfaz dice que no está disponible). Habla el OMEMO "clásico"
(eu.siacs.conversations.axolotl), el de Conversations, Gajim, Dino y
Monal.

Estado de cada contacto (lo que muestra el candado):
  'on'           los mensajes salen cifrados
  'off'          el usuario lo apagó para ese contacto
  'no-support'   el contacto no tiene OMEMO: salen sin cifrar
  'required'     el cifrado está exigido pero el contacto no tiene OMEMO:
                 los mensajes NO salen
  'unknown'      todavía no se sabe (se está revisando)
  'unavailable'  falta slixmpp-omemo o no se pudo iniciar
  'unavailable-required'  igual, pero el cifrado está exigido para ese
                 contacto: los mensajes NO salen
  'room-unsuitable'  sala pública o anónima: no se puede cifrar
  'room-required'    el cifrado estaba activado pero la sala ya no lo
                 permite: los mensajes NO salen

Preferencia guardada por cuenta en session.config.d_omemo_contacts:
{dirección: True/False}. Sin entrada = automático: en cuanto se ve que
el contacto tiene OMEMO queda activado para él (como Conversations); así
un error pasajero al consultar sus dispositivos no hace que el siguiente
mensaje salga sin cifrar.

Salas (MUC): solo se puede cifrar en salas privadas (solo miembros) que
muestran las direcciones reales de los participantes, como exigen
Conversations y Gajim: OMEMO cifra para los dispositivos de cada persona.
Estado 'room-unsuitable' si la sala no cumple. Se cifra para los
participantes presentes y para los miembros que el servidor deje ver.
Una sala apta queda cifrada de forma automática (se puede apagar).

Confianza (BTBV, como Conversations y Gajim): mientras no verifiques a
mano ningún dispositivo de un contacto, se confía en todos los suyos
("confiado sin verificar"). En cuanto verificas uno, los nuevos quedan
"sin decidir": no se cifra para ellos y se avisa (evento
omemo_trust_needed) hasta que decidas en la ventana de huellas. Un
dispositivo en el que no confías no recibe tus mensajes y los suyos no se
muestran.

Reglas de seguridad:
  - si el cifrado está activo y falla, o si está activo y falta
    slixmpp-omemo, el mensaje NO se manda sin cifrar: se avisa en la
    conversación;
  - el texto descifrado nunca va al registro de depuración (las
    bibliotecas lo escriben en DEBUG: aquí se suben a INFO).
'''

import asyncio
import json
import logging
import os
import tempfile

log = logging.getLogger('e3.xmpp.omemo')

# las bibliotecas escriben el texto en claro en DEBUG
for _name in ('slixmpp_omemo', 'omemo'):
    logging.getLogger(_name).setLevel(logging.INFO)

OLDMEMO_NS = 'eu.siacs.conversations.axolotl'
TWOMEMO_NS = 'urn:xmpp:omemo:2'

# cuántos textos de mensajes cifrados se recuerdan para el historial (los
# mensajes OMEMO no se pueden volver a descifrar desde el archivo del
# servidor una vez leídos)
PLAINTEXT_CACHE_SIZE = 5000

try:
    from omemo.storage import Just, Nothing, Storage
    from omemo.session_manager import NoEligibleDevices, TrustDecisionFailed
    from slixmpp.plugins import register_plugin
    from slixmpp_omemo import XEP_0384
    AVAILABLE = True
except Exception as _ex:   # ImportError u otra cosa al cargar
    AVAILABLE = False
    log.info('OMEMO not available: %s', _ex)


def has_encrypted_element(stanza):
    '''True si el mensaje trae contenido OMEMO (sin necesitar la
    biblioteca, para avisar aunque no esté instalada)'''
    xml = stanza.xml
    return (xml.find('{%s}encrypted' % OLDMEMO_NS) is not None or
            xml.find('{%s}encrypted' % TWOMEMO_NS) is not None)


def is_key_transport(stanza):
    '''True si el mensaje OMEMO no trae texto (sin <payload>): son los
    que manda la biblioteca para iniciar o renovar una sesión entre
    dispositivos. Se procesan pero no se muestran.'''
    for namespace in (OLDMEMO_NS, TWOMEMO_NS):
        element = stanza.xml.find('{%s}encrypted' % namespace)
        if element is not None:
            return element.find('{%s}payload' % namespace) is None
    return False


def _write_json(path, data):
    '''escribe sin dejar el archivo a medias y solo legible por el
    usuario (tiene llaves privadas)'''
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix='.omemo-')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            json.dump(data, handle)
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, path)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def _read_json(path):
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


if AVAILABLE:

    class JsonStorage(Storage):
        '''las llaves y sesiones OMEMO de una cuenta, en un archivo JSON'''

        def __init__(self, path):
            Storage.__init__(self)
            self.path = path
            self.data = _read_json(path)

        async def _load(self, key):
            if key in self.data:
                return Just(self.data[key])
            return Nothing()

        async def _store(self, key, value):
            self.data[key] = value
            _write_json(self.path, self.data)

        async def _delete(self, key):
            if key in self.data:
                del self.data[key]
                _write_json(self.path, self.data)

    class XEP_0384ChacMool(XEP_0384):
        '''el complemento de slixmpp-omemo con nuestro almacenamiento y la
        confianza ciega antes de verificar (BTBV)'''
        name = 'xep_0384'
        default_config = {
            'fallback_message': 'This message is OMEMO encrypted.',
            'storage_path': None,
            'on_blind_trust': None,
            'on_trust_needed': None,
        }

        _storage = None

        @property
        def storage(self):
            if self._storage is None:
                self._storage = JsonStorage(self.storage_path)
            return self._storage

        @property
        def _btbv_enabled(self):
            return True

        async def _devices_blindly_trusted(self, blindly_trusted,
                                           identifier):
            log.info('%d device(s) blindly trusted', len(blindly_trusted))
            if self.on_blind_trust is not None:
                self.on_blind_trust(blindly_trusted, identifier)

        async def _prompt_manual_trust(self, manually_trusted, identifier):
            # pasa cuando ya verificaste a mano algún dispositivo de ese
            # contacto (o tuyo) y aparece uno nuevo: no se cifra para él
            # hasta que decidas en la ventana de huellas
            if self.on_trust_needed is not None:
                self.on_trust_needed(manually_trusted, identifier)
            raise TrustDecisionFailed(
                'new device(s) waiting for a trust decision')

    register_plugin(XEP_0384ChacMool)


class OmemoManager(object):
    '''OMEMO de una sesión XMPP; vive en el hilo del Worker (asyncio)'''

    def __init__(self, worker):
        self.worker = worker
        self.session = worker.session
        self.enabled = False         # complemento cargado
        self.ready = False           # llaves listas en el servidor
        self.support = {}            # dirección -> tiene OMEMO
        self.room_ok = {}            # sala -> se puede cifrar en ella
        self._send_locks = {}
        self._decrypt_lock = asyncio.Lock()
        self._plaintexts = None
        self.last_error = None
        base = self.session.config_dir.base_dir
        self.storage_path = os.path.join(base, 'omemo.json')
        self.cache_path = os.path.join(base, 'omemo-messages.json')

    @property
    def client(self):
        return self.worker.client

    @property
    def plugin(self):
        return self.client['xep_0384']

    # --- arranque ---

    def register(self, client):
        '''carga el complemento en el cliente (antes de conectar)'''
        if not AVAILABLE:
            return
        try:
            client.register_plugin('xep_0384', {
                'storage_path': self.storage_path,
                'on_blind_trust': self._on_blind_trust,
                'on_trust_needed': self._on_trust_needed})
            client.add_event_handler('omemo_initialized', self._on_ready)
            self.enabled = True
        except Exception as ex:
            log.warning('could not load OMEMO: %s', ex)

    def _on_ready(self, event=None):
        self.ready = True
        log.info('OMEMO ready')
        self.worker.loop.create_task(self._set_label())
        for account in list(self.worker.conversations):
            self.emit_state(account)

    async def _set_label(self):
        try:
            import Info
            manager = await self.plugin.get_session_manager()
            await manager.set_own_label(Info.EMESENE_NAME)
        except Exception as ex:
            log.debug('could not set the OMEMO device label: %s', ex)

    def _on_blind_trust(self, devices, identifier):
        for device in devices:
            log.info('new OMEMO device trusted for %s', device.bare_jid)

    def _on_trust_needed(self, devices, identifier):
        '''hay dispositivos nuevos sin decidir: la interfaz abre la ventana
        de huellas de la conversación (identifier es su contacto)'''
        account = identifier or next(iter(devices)).bare_jid
        log.info('OMEMO: %d new device(s) waiting for a decision',
                 len(devices))
        self.session.omemo_trust_needed(account)

    # --- dispositivos y confianza (ventana de huellas) ---

    def request_devices(self, account):
        if self.enabled:
            self.worker.loop.create_task(self._send_devices(account))

    async def _send_devices(self, account, refresh=True):
        try:
            devices = await self.devices(account, refresh)
        except Exception as ex:
            log.info('could not list the OMEMO devices of %s: %s', account,
                     ex.__class__.__name__)
            devices = None
        self.session.omemo_devices(account, devices)

    async def devices(self, account, refresh=True):
        '''dispositivos del contacto y los nuestros, como diccionarios:
        jid, device_id, fingerprint (8 grupos de 8 caracteres, la forma de
        la especificación, la misma que muestran Conversations y Gajim),
        label, trust (TRUSTED, BLINDLY_TRUSTED, UNDECIDED o DISTRUSTED),
        active, identity_key (hex), own (de nuestra cuenta), this_device'''
        import slixmpp
        manager = await self.plugin.get_session_manager()
        me = self.client.boundjid.bare
        if refresh:
            try:
                await self.plugin.refresh_device_lists(
                    {slixmpp.JID(account), slixmpp.JID(me)},
                    force_download=True)
            except Exception as ex:
                log.debug('could not refresh the device lists: %s', ex)
        this_device, own_others = await manager.get_own_device_information()
        if self._is_room(account):
            # una sala: los dispositivos de cada miembro
            members = await self.room_members(account)
            if refresh and members:
                try:
                    await self.plugin.refresh_device_lists(
                        {slixmpp.JID(jid) for jid in members},
                        force_download=True)
                except Exception as ex:
                    log.debug('could not refresh the device lists: %s', ex)
            theirs = set()
            for jid in members:
                theirs.update(await manager.get_device_information(jid))
        elif account != me:
            theirs = await manager.get_device_information(account)
        else:
            theirs = frozenset()

        def describe(device, own, this=False):
            return {
                'jid': device.bare_jid,
                'device_id': device.device_id,
                'fingerprint': manager.format_identity_key(
                    device.identity_key),
                'label': device.label or '',
                'trust': device.trust_level_name,
                'active': any(active for _ns, active in device.active),
                'identity_key': device.identity_key.hex(),
                'own': own,
                'this_device': this,
            }

        result = [describe(device, False) for device in theirs]
        result += [describe(device, True) for device in own_others]
        result.append(describe(this_device, True, True))
        return result

    def set_trust(self, account, jid, identity_key_hex, level):
        if self.enabled:
            self.worker.loop.create_task(
                self._set_trust(account, jid, identity_key_hex, level))

    async def _set_trust(self, account, jid, identity_key_hex, level):
        if level not in ('TRUSTED', 'DISTRUSTED', 'BLINDLY_TRUSTED'):
            return
        try:
            manager = await self.plugin.get_session_manager()
            await manager.set_trust(jid, bytes.fromhex(identity_key_hex),
                                    level)
            log.info('OMEMO trust of a device of %s set to %s', jid, level)
        except Exception as ex:
            log.warning('could not change the OMEMO trust: %s', ex)
        await self._send_devices(account, refresh=False)

    # --- estado por contacto ---

    def preference(self, account):
        prefs = self.session.config.get_or_set('d_omemo_contacts', {})
        value = prefs.get(account)
        return None if value is None else bool(value)

    def set_preference(self, account, enabled):
        prefs = dict(self.session.config.get_or_set('d_omemo_contacts', {}))
        prefs[account] = bool(enabled)
        self.session.config.d_omemo_contacts = prefs

    def _found_support(self, account, value):
        '''anota si el contacto tiene OMEMO; si lo tiene y estaba en
        automático, queda activado'''
        self.support[account] = bool(value)
        if value and self.preference(account) is None:
            self.set_preference(account, True)

    def _is_room(self, account):
        muc = self.worker.muc
        return muc is not None and muc.is_room_bare(account)

    def state(self, account):
        if self._is_room(account):
            return self.room_state(account)
        preference = self.preference(account)
        if not self.enabled:
            return 'unavailable-required' if preference else 'unavailable'
        if preference is False:
            return 'off'
        support = self.support.get(account)
        if support is None:
            return 'unknown'
        if not support:
            return 'required' if preference else 'no-support'
        return 'on'

    def emit_state(self, account):
        self.session.omemo_state(account, self.state(account))

    def check(self, account):
        '''averigua (en segundo plano) si el contacto tiene OMEMO, o si la
        sala permite cifrar'''
        if not self.enabled or '/' in account:
            return
        if self._is_room(account):
            self.worker.loop.create_task(self._check_room(account))
            return
        if self.worker._is_muc(account):
            return
        self.worker.loop.create_task(self._check(account))

    # --- salas ---

    def room_state(self, room):
        preference = self.preference(room)
        if not self.enabled:
            return 'unavailable-required' if preference else 'unavailable'
        suitable = self.room_ok.get(room)
        if suitable is None:
            return 'unknown'
        if preference is False:
            return 'off'
        if not suitable:
            return 'room-required' if preference else 'room-unsuitable'
        return 'on'

    async def _check_room(self, room):
        self.room_ok[room] = await self._room_suitable(room)
        if self.room_ok[room] and self.preference(room) is None:
            self.set_preference(room, True)
        self.emit_state(room)

    async def _room_suitable(self, room):
        '''True si la sala es solo para miembros y deja ver las direcciones
        reales (XEP-0045: muc_membersonly y muc_nonanonymous)'''
        try:
            iq = await self.client['xep_0030'].get_info(jid=room, timeout=15)
            features = iq['disco_info']['features']
        except Exception as ex:
            log.debug('could not get the features of %s: %s', room, ex)
            return False
        return 'muc_membersonly' in features and \
            'muc_nonanonymous' in features

    async def room_members(self, room):
        '''direcciones reales (sin recurso) de la gente de la sala: los
        presentes y los miembros que el servidor deje ver'''
        import slixmpp
        me = self.client.boundjid.bare
        members = set()
        for info in self.worker.muc.get_occupants(room).values():
            jid = info.get('jid')
            if jid:
                members.add(slixmpp.JID(jid).bare)
        for affiliation in ('owner', 'admin', 'member'):
            try:
                jids = await self.client['xep_0045'].get_affiliation_list(
                    slixmpp.JID(room), affiliation, timeout=10)
                members.update(slixmpp.JID(jid).bare for jid in jids)
            except Exception as ex:
                log.debug('no %s list for %s: %s', affiliation, room, ex)
        members.discard(me)
        return members

    def wants_room_encryption(self, room):
        '''None: sin cifrar; True: cifrar (o avisar si no se puede);
        'auto': averiguar primero si la sala permite cifrar'''
        preference = self.preference(room)
        if preference is False:
            return None
        if preference:
            return True
        if not self.enabled or self.room_ok.get(room) is False:
            return None
        return 'auto'

    async def send_group(self, cid, room, body, mode=True):
        lock = self._send_locks.setdefault(room, asyncio.Lock())
        async with lock:
            return await self._send_group(cid, room, body, mode)

    async def _send_group(self, cid, room, body, mode):
        import slixmpp
        if mode == 'auto':
            # aún no se sabía si la sala permite cifrar: averiguarlo antes
            # de mandar nada (que el primer mensaje no salga en claro en
            # una sala que sí se puede cifrar)
            if self.room_ok.get(room) is None:
                self.room_ok[room] = await self._room_suitable(room)
            if not self.room_ok[room]:
                self.emit_state(room)
                self.worker.muc.send_plain_group_message(room, body)
                return True
            self.set_preference(room, True)
            self.emit_state(room)
        if not self.enabled:
            self._warn(cid, room, _(
                'The message was not sent: encryption is on for this '
                'room but OMEMO is not available (install slixmpp-omemo, '
                'or turn encryption off for this room).'))
            return False
        if self.room_ok.get(room) is None:
            self.room_ok[room] = await self._room_suitable(room)
            self.emit_state(room)
        if not self.room_ok[room]:
            self._warn(cid, room, _(
                'The message was not sent: this room does not allow '
                'OMEMO encryption (it must be members-only and show the '
                'real addresses of its participants). Turn encryption off '
                'for this room to send it without encryption.'))
            return False
        members = await self.room_members(room)
        if not members:
            self._warn(cid, room, _(
                'The message was not sent: there is nobody else in the '
                'room to encrypt it for.'))
            return False
        message = self.client.make_message(slixmpp.JID(room), body,
                                           mtype='groupchat')
        try:
            encrypted, errors = await self.plugin.encrypt_message(
                message, {slixmpp.JID(jid) for jid in members},
                identifier=room)
        except NoEligibleDevices as ex:
            missing = ', '.join(sorted(
                getattr(ex, 'bare_jids', None) or ())) or _('someone')
            self._warn(cid, room, _(
                'The message was not sent: %s has no device with OMEMO '
                'encryption. Turn encryption off for this room to send it '
                'without encryption.') % missing)
            return False
        except TrustDecisionFailed:
            self._warn(cid, room, _(
                'The message was not sent: there is a new device that you '
                'have not decided on yet (see the device fingerprints, in '
                'the menu of the lock).'))
            return False
        except Exception as ex:
            log.warning('OMEMO group encryption failed: %s',
                        ex.__class__.__name__)
            self._warn(cid, room, _(
                'The message was not sent: it could not be encrypted '
                '(%s).') % ex.__class__.__name__)
            return False
        for error in errors or ():
            log.info('OMEMO: skipped a device in %s', room)
        if encrypted is None:
            return False
        encrypted.send()
        self.remember(room, encrypted['id'], body)
        return True

    async def _check(self, account):
        self._found_support(account, await self._has_devices(account))
        self.emit_state(account)

    async def _has_devices(self, account):
        try:
            import slixmpp
            await self.plugin.refresh_device_lists(
                {slixmpp.JID(account)}, force_download=True)
            manager = await self.plugin.get_session_manager()
            devices = await manager.get_device_information(account)
            return any(any(active for _ns, active in device.active)
                       for device in devices)
        except Exception as ex:
            log.debug('could not get the OMEMO devices of %s: %s',
                      account, ex)
            return False

    # --- enviar ---

    def wants_encryption(self, account):
        '''None: sin cifrar; si no, True (el usuario lo pidió) o 'auto'
        (cifrar si el contacto tiene OMEMO)'''
        if self.worker._is_muc(account) or '/' in account:
            return None
        preference = self.preference(account)
        if preference is False:
            return None
        if preference is True:
            # aunque falte la biblioteca: send() avisa y no lo manda
            return True
        return 'auto' if self.enabled else None

    async def send(self, cid, recipient, body, mode, extra=None):
        '''manda body a recipient, cifrado si toca. Los mensajes a un
        mismo contacto salen en orden aunque cifrar tarde.'''
        lock = self._send_locks.setdefault(recipient, asyncio.Lock())
        async with lock:
            return await self._send(cid, recipient, body, mode, extra)

    async def _send(self, cid, recipient, body, mode, extra):
        import slixmpp
        if not self.enabled:
            self._warn(cid, recipient, _(
                'The message was not sent: encryption is on for this '
                'contact but OMEMO is not available (install '
                'slixmpp-omemo, or turn encryption off for this contact).'))
            return False
        if mode == 'auto' and self.support.get(recipient) is None:
            self._found_support(recipient,
                                await self._has_devices(recipient))
            self.emit_state(recipient)
        encrypt = mode is True or bool(self.support.get(recipient))
        if not encrypt:
            self.worker._send_plain_message(recipient, body, extra)
            return True

        message = self.client.make_message(recipient, body, mtype='chat')
        try:
            encrypted, errors = await self.plugin.encrypt_message(
                message, slixmpp.JID(recipient), identifier=recipient)
        except NoEligibleDevices:
            self.support[recipient] = False
            self.emit_state(recipient)
            self._warn(cid, recipient, _(
                'The message was not sent: %s has no device with '
                'OMEMO encryption. Turn encryption off for this contact '
                'to send it without encryption.') % recipient)
            return False
        except TrustDecisionFailed:
            self._warn(cid, recipient, _(
                'The message was not sent: there is a new device that you '
                'have not decided on yet (see the device fingerprints, in '
                'the menu of the lock).'))
            return False
        except Exception as ex:
            log.warning('OMEMO encryption failed: %s', ex.__class__.__name__)
            self._warn(cid, recipient, _(
                'The message was not sent: it could not be encrypted '
                '(%s).') % ex.__class__.__name__)
            return False
        for error in errors or ():
            log.info('OMEMO: skipped device %s of %s',
                     getattr(error, 'device_id', '?'),
                     getattr(error, 'bare_jid', '?'))
        if encrypted is None:
            return False
        encrypted['chat_state'] = 'active'
        encrypted.send()
        self._found_support(recipient, True)
        self.remember(self.client.boundjid.bare, encrypted['id'], body)
        return True

    def _warn(self, cid, account, text):
        import e3
        msgobj = e3.Message(e3.Message.TYPE_INFO, text, account)
        self.session.conv_message(cid, account, msgobj)

    # --- recibir ---

    async def decrypt(self, stanza):
        '''texto del mensaje cifrado, o None si no se pudo (la causa queda
        en last_error)'''
        self.last_error = None
        if not self.enabled:
            return None
        async with self._decrypt_lock:
            try:
                decrypted, _device = await self.plugin.decrypt_message(
                    stanza)
            except Exception as ex:
                log.info('could not decrypt an OMEMO message from %s: %s',
                         stanza['from'].bare, ex.__class__.__name__)
                self.last_error = ex.__class__.__name__
                return None
        body = decrypted['body']
        if body:
            self.remember(stanza['from'].bare, stanza['id'], body)
            sender = stanza['from'].bare
            if sender != self.client.boundjid.bare and \
                    not self.support.get(sender):
                self._found_support(sender, True)
                self.emit_state(sender)
        return body or None

    # --- textos para el historial ---

    def _load_cache(self):
        if self._plaintexts is None:
            data = _read_json(self.cache_path)
            self._plaintexts = data.get('messages', {}) \
                if isinstance(data.get('messages'), dict) else {}
        return self._plaintexts

    def remember(self, sender, message_id, body):
        if not message_id or not body:
            return
        cache = self._load_cache()
        cache['%s|%s' % (sender, message_id)] = body
        self._cache_texts = None
        if len(cache) > PLAINTEXT_CACHE_SIZE:
            for key in list(cache)[:len(cache) - PLAINTEXT_CACHE_SIZE]:
                del cache[key]
        try:
            _write_json(self.cache_path, {'messages': cache})
        except OSError as ex:
            log.warning('could not save the OMEMO message cache: %s', ex)

    def remembered(self, sender, message_id):
        if not message_id:
            return None
        return self._load_cache().get('%s|%s' % (sender, message_id))

    def was_encrypted(self, body):
        '''True si body es el texto de un mensaje cifrado leído o enviado
        aquí (para poner el candado en el historial guardado en el equipo,
        que no anota si un mensaje iba cifrado)'''
        if not body:
            return False
        texts = getattr(self, '_cache_texts', None)
        cache = self._load_cache()
        if texts is None or getattr(self, '_cache_size', -1) != len(cache):
            texts = set(cache.values())
            self._cache_texts = texts
            self._cache_size = len(cache)
        return body in texts
