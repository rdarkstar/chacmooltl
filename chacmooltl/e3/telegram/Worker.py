'''Worker de Telegram (Telethon)'''
# -*- coding: utf-8 -*-
#
# Chac Mool TL - conexión con Telegram
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.

# Igual que en XMPP, el hilo de este Worker ejecuta su propio bucle
# asyncio: Telethon vive ahí y las acciones de la interfaz (cola
# session.actions) se atienden en el mismo bucle.
#
# Las cuentas de los contactos son el número de usuario de Telegram como
# texto ("123456789"): no cambia aunque la persona cambie su nombre, su
# @usuario o su teléfono.

import asyncio
import datetime
import hashlib
import io
import json
import logging
import math
import os
import platform
import queue
import re
import time

import e3
import Info

from . import apikeys
from .Session import normalize_phone

log = logging.getLogger('telegram.Worker')

POLL_INTERVAL = 0.05
# "en línea" en Telegram dura unos minutos: se renueva mientras se esté
# disponible u ocupado
ONLINE_EVERY = 180
HISTORY_MESSAGES = 30
# si la interfaz no pide el historial de una ventana nueva, los mensajes
# retenidos se muestran de todos modos después de esto
PENDING_WAIT = 3.0
TYPING_EVERY = 4.0
# pausa entre fotos de perfil, para no pedirle demasiado a Telegram
PHOTO_PAUSE = 0.3
# cuánto tiempo se espera el eco de un mensaje que mandamos desde aquí
SENDING_TTL = 30
# la biografía (mensaje personal) admite 70 caracteres sin Premium
BIO_LIMIT = 70

PHOTOS_FILE = 'telegram-photos.json'


def utc_naive(stamp):
    '''fecha de Telegram (con zona) -> UTC sin zona, como en XMPP'''
    if stamp is None:
        return None
    if stamp.tzinfo is not None:
        stamp = stamp.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return stamp


def display_name(user):
    '''nombre para mostrar de un usuario de Telegram'''
    if getattr(user, 'deleted', False):
        return _('Deleted account')
    name = ' '.join(part for part in (getattr(user, 'first_name', None),
                                       getattr(user, 'last_name', None))
                    if part)
    if name:
        return name
    if getattr(user, 'username', None):
        return '@' + user.username
    if getattr(user, 'phone', None):
        return '+' + user.phone
    return str(user.id)


def status_of(user_status):
    '''estado de Telegram -> estado de Chac Mool. Telegram solo dice "en
    línea" o "visto por última vez"; lo demás se muestra desconectado.'''
    from telethon.tl import types
    if isinstance(user_status, types.UserStatusOnline):
        return e3.status.ONLINE
    return e3.status.OFFLINE


def describe_media(msg):
    '''texto que representa lo que no es texto (en esta fase todavía no se
    muestran fotos ni archivos)'''
    if getattr(msg, 'photo', None):
        return _('[Photo]')
    if getattr(msg, 'sticker', None):
        emoji = getattr(getattr(msg, 'file', None), 'emoji', None)
        return _('[Sticker %s]') % emoji if emoji else _('[Sticker]')
    if getattr(msg, 'voice', None):
        return _('[Voice message]')
    if getattr(msg, 'video_note', None):
        return _('[Video message]')
    if getattr(msg, 'gif', None):
        return _('[GIF]')
    if getattr(msg, 'video', None):
        return _('[Video]')
    if getattr(msg, 'audio', None):
        return _('[Audio]')
    if getattr(msg, 'document', None):
        name = getattr(getattr(msg, 'file', None), 'name', None)
        return _('[File: %s]') % name if name else _('[File]')
    if getattr(msg, 'geo', None):
        return _('[Location]')
    if getattr(msg, 'contact', None):
        return _('[Contact]')
    if getattr(msg, 'poll', None):
        return _('[Poll]')
    action = getattr(msg, 'action', None)
    if action is not None and \
            type(action).__name__ == 'MessageActionPhoneCall':
        return _('[Call]')
    return None


def message_text(msg):
    '''texto que se muestra de un mensaje de Telegram, o None si no hay
    nada que mostrar (p. ej. avisos de servicio)'''
    if getattr(msg, 'action', None) is not None:
        return describe_media(msg)
    text = getattr(msg, 'message', None) or ''
    label = describe_media(msg)
    if label:
        return label + ('\n' + text if text else '')
    return text or None


class Worker(e3.Worker):
    '''Worker de Telegram'''

    def __init__(self, session, proxy, use_ipv6=False):
        e3.Worker.__init__(self, session)
        self.proxy = proxy
        self.use_ipv6 = use_ipv6
        self.client = None
        self.loop = None
        self.conversations = {}      # cuenta -> cid
        self.rconversations = {}     # cid -> [cuenta]
        self._logged_in = False
        self._quitting = False
        self._input = None           # Future: dato que se pidió al usuario
        self._me_id = None
        self._users = {}             # cuenta -> User de Telethon
        self._pending = {}           # cuenta -> [(cid, mensaje)] retenidos
        self._loading = set()        # cuentas cuyo historial se trae
        self._sending = {}           # cuenta -> [(texto, hora)] en camino
        self._last_typing = {}
        self._online_handle = None
        self._tasks = set()

    # ------------------------------------------------------------------
    # bucle principal

    def run(self):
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
            self.loop.call_later(0.5, self.loop.stop)

    def _spawn(self, coro):
        '''corre coro en el bucle; los errores quedan en el registro'''
        task = self.loop.create_task(coro)
        self._tasks.add(task)

        def done(task):
            self._tasks.discard(task)
            if not task.cancelled() and task.exception() is not None:
                log.error('telegram task failed', exc_info=task.exception())
        task.add_done_callback(done)
        return task

    # ------------------------------------------------------------------
    # utilidades

    def _contact(self, account):
        contact = self.session.contacts.contacts.get(account)
        if contact is None:
            contact = e3.Contact(account, account, account)
            self.session.contacts.contacts[account] = contact
        return contact

    def _add_user(self, user):
        '''crea o actualiza el contacto de un usuario de Telegram; devuelve
        (contacto, nombre anterior)'''
        account = str(user.id)
        contact = self._contact(account)
        old_nick = contact.nick
        contact.nick = display_name(user)
        status = getattr(user, 'status', None)
        if status is not None or account not in self._users:
            contact.status = status_of(status)
        if not contact.picture:
            avatars = self.session.caches.get_avatar_cache(account)
            if 'last' in avatars:
                contact.picture = os.path.join(avatars.path, 'last')
        self._users[account] = user
        return contact, old_nick

    def _store_avatar(self, account, data):
        '''guarda la foto en el caché y avisa a la interfaz'''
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

    def _protect(self, path):
        '''el archivo de sesión equivale a tener la cuenta abierta: solo lo
        puede leer nuestro usuario'''
        try:
            if os.path.exists(path):
                os.chmod(path, 0o600)
        except OSError as ex:
            log.warning('could not protect %s: %s', path, ex)

    def _json_path(self, name):
        return os.path.join(self.session.config_dir.base_dir, name)

    def _read_json(self, name):
        try:
            with open(self._json_path(name), encoding='utf-8') as handle:
                data = json.load(handle)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_json(self, name, data):
        try:
            with open(self._json_path(name), 'w', encoding='utf-8') as handle:
                json.dump(data, handle)
        except OSError as ex:
            log.warning('could not save %s: %s', name, ex)

    def _fail(self, reason):
        '''el inicio de sesión no se pudo completar'''
        if self._quitting:
            return
        self._quitting = True
        log.info('telegram login failed: %s', reason)
        self.session.login_failed(reason)
        if self.client is not None:
            self._spawn(self._disconnect(send_offline=False))

    async def _ask(self, kind, message):
        '''pide un dato al usuario (kind: "code" o "password"); None si
        canceló'''
        future = self.loop.create_future()
        self._input = future
        self.session.login_input_needed(kind, message)
        try:
            return await future
        finally:
            if self._input is future:
                self._input = None

    # ------------------------------------------------------------------
    # inicio de sesión

    def _handle_action_login(self, account, password, status_, host, port):
        try:
            self.session.load_config()
        except Exception as ex:
            log.warning('could not load the account config: %s', ex)
        self.session.contacts.me.status = status_
        self.session.login_started()
        self._spawn(self._login(account, password))

    def _handle_action_login_input(self, value):
        if self._input is not None and not self._input.done():
            self._input.set_result(value)

    def _client_kwargs(self):
        lang = (os.environ.get('LANGUAGE') or os.environ.get('LANG') or
                'en')[:2].lower() or 'en'
        kwargs = {
            'device_model': Info.EMESENE_NAME,
            'system_version': ('%s %s' % (platform.system(),
                                          platform.release())).strip(),
            'app_version': Info.EMESENE_VERSION,
            'lang_code': lang,
            'system_lang_code': lang,
            'use_ipv6': bool(self.use_ipv6),
        }
        proxy = self.proxy
        if proxy is not None and getattr(proxy, 'use_proxy', False):
            config = {'proxy_type': 'http', 'addr': proxy.host,
                      'port': int(proxy.port), 'rdns': True}
            if getattr(proxy, 'use_auth', False):
                config['username'] = proxy.user
                config['password'] = proxy.passwd
            kwargs['proxy'] = config
        return kwargs

    async def _login(self, account, password):
        try:
            from telethon import TelegramClient, errors
        except ImportError:
            self._fail(_('To use Telegram install the Telethon library '
                         '(package python3-telethon, or: pip install '
                         'telethon).'))
            return
        keys = apikeys.load(self.session.config_dir)
        if keys is None:
            self._fail(_('Telegram needs the program keys (api_id and '
                         'api_hash). Get them at my.telegram.org and save '
                         'them in %s') %
                       apikeys.file_path(self.session.config_dir))
            return
        phone = normalize_phone(account)
        if phone is None:
            self._fail(_('Write your phone number with the country code, '
                         'for example +5215512345678'))
            return

        path = os.path.join(self.session.config_dir.base_dir, 'telegram')
        try:
            self.client = TelegramClient(path, keys[0], keys[1],
                                         **self._client_kwargs())
        except Exception as ex:
            log.exception('could not create the Telegram client')
            self._fail(_('Could not start Telegram: %s') % ex)
            return
        self._protect(path + '.session')

        try:
            await self.client.connect()
        except Exception as ex:
            log.info('could not connect to Telegram: %r', ex)
            self._fail(_('Could not connect to Telegram'))
            return

        try:
            if not await self.client.is_user_authorized():
                if not await self._authorize(phone, password):
                    return
            me = await self.client.get_me()
        except errors.FloodWaitError as ex:
            self._fail(_('Telegram asks to wait %d minutes before trying '
                         'again.') % max(1, math.ceil(ex.seconds / 60)))
            return
        except (errors.PhoneNumberInvalidError,
                errors.PhoneNumberBannedError):
            self._fail(_('Telegram did not accept that phone number.'))
            return
        except (ConnectionError, OSError, asyncio.TimeoutError) as ex:
            log.info('connection problem during login: %r', ex)
            self._fail(_('Could not connect to Telegram'))
            return
        except Exception as ex:
            log.exception('telegram login error')
            self._fail(_('Could not log in to Telegram: %s') % ex)
            return
        finally:
            self._protect(path + '.session')

        if self._quitting:
            return
        if me is None:
            self._fail(_('Telegram did not accept the login. Try again.'))
            return
        await self._start(me)

    async def _authorize(self, phone, password):
        '''pide el código (y la contraseña de dos pasos si hace falta)'''
        from telethon import errors
        from telethon.tl import types
        sent = await self.client.send_code_request(phone)
        if isinstance(sent.type, types.auth.SentCodeTypeApp):
            message = _('Telegram sent you a code in its app (look at your '
                        'phone or other device). Write it here:')
        elif isinstance(sent.type, types.auth.SentCodeTypeSms):
            message = _('Telegram sent you a code by SMS. Write it here:')
        else:
            message = _('Telegram sent you a login code. Write it here:')
        while True:
            code = await self._ask('code', message)
            if code is None or self._quitting:
                self._fail(_('Login canceled'))
                return False
            code = re.sub(r'\D', '', code)
            try:
                await self.client.sign_in(
                    phone, code, phone_code_hash=sent.phone_code_hash)
                return True
            except errors.SessionPasswordNeededError:
                return await self._password(password)
            except (errors.PhoneCodeInvalidError,
                    errors.PhoneCodeEmptyError):
                message = _('That code is not right. Write it again:')
            except errors.PhoneCodeExpiredError:
                self._fail(_('The code expired. Try to log in again.'))
                return False
            except errors.PhoneNumberUnoccupiedError:
                self._fail(_('That number has no Telegram account. Create '
                             'it first in the Telegram app.'))
                return False

    async def _password(self, password):
        '''verificación en dos pasos: primero se intenta la contraseña de la
        ventana de inicio de sesión, si se escribió'''
        from telethon import errors
        message = _('Your account has two-step verification. Write its '
                    'password:')
        while True:
            if not password:
                password = await self._ask('password', message)
                if password is None or self._quitting:
                    self._fail(_('Login canceled'))
                    return False
            try:
                await self.client.sign_in(password=password)
                return True
            except errors.PasswordHashInvalidError:
                message = _('That password is not right. Write it again:')
                password = None

    async def _start(self, me):
        '''ya se entró: nuestra información, contactos y avisos'''
        from telethon import events, functions, types
        client = self.client
        self._me_id = me.id
        my = self.session.contacts.me
        my.nick = display_name(me)
        self.session.nick_change_succeed(my.nick)
        try:
            full = await client(functions.users.GetFullUserRequest(
                types.InputUserSelf()))
            about = full.full_user.about or ''
        except Exception as ex:
            log.info('could not get our bio: %r', ex)
            about = ''
        if about:
            my.message = about
            self.session.message_change_succeed(about)
        avatars = self.session.caches.get_avatar_cache(
            self.session.account.account)
        if 'last' in avatars:
            my.picture = os.path.join(avatars.path, 'last')

        users = await self._load_users()
        for user in users:
            self._add_user(user)

        client.add_event_handler(self._on_new_message, events.NewMessage())
        client.add_event_handler(self._on_user_update, events.UserUpdate())

        self._logged_in = True
        self._apply_status()
        self.session.login_succeed()
        self.session.contact_list_ready()
        self._spawn(self._load_photos([me] + users))
        self._spawn(self._watch_disconnect())

    async def _load_users(self):
        '''contactos de la agenda de Telegram y personas con chat abierto'''
        from telethon import functions, types
        found = {}
        try:
            result = await self.client(
                functions.contacts.GetContactsRequest(hash=0))
            for user in getattr(result, 'users', []):
                found[user.id] = user
        except Exception as ex:
            log.info('could not get the contacts: %r', ex)
        try:
            async for dialog in self.client.iter_dialogs(limit=100):
                entity = dialog.entity
                if isinstance(entity, types.User):
                    found.setdefault(entity.id, entity)
        except Exception as ex:
            log.info('could not get the chats: %r', ex)
        return [user for user in found.values()
                if not getattr(user, 'is_self', False) and
                user.id != self._me_id and
                not getattr(user, 'deleted', False)]

    async def _load_photos(self, users):
        '''fotos de perfil pequeñas; solo se bajan las que cambiaron'''
        saved = self._read_json(PHOTOS_FILE)
        changed = False
        for user in users:
            if self._quitting:
                break
            photo_id = getattr(getattr(user, 'photo', None), 'photo_id',
                               None)
            if not photo_id:
                continue
            if user.id == self._me_id:
                account = self.session.account.account
            else:
                account = str(user.id)
            avatars = self.session.caches.get_avatar_cache(account)
            if saved.get(account) == photo_id and 'last' in avatars:
                continue
            try:
                data = await self.client.download_profile_photo(
                    user, file=bytes, download_big=False)
            except Exception as ex:
                log.info('could not get the photo of %s: %r', account, ex)
                continue
            if data:
                self._store_avatar(account, data)
                saved[account] = photo_id
                changed = True
            await asyncio.sleep(PHOTO_PAUSE)
        if changed:
            self._write_json(PHOTOS_FILE, saved)

    async def _watch_disconnect(self):
        try:
            await self.client.disconnected
        except Exception as ex:
            log.info('telegram disconnected: %r', ex)
        if self._quitting:
            return
        self._quitting = True
        self._logged_in = False
        self.session.disconnected(_('Connection lost'), True)

    async def _disconnect(self, send_offline=True):
        client = self.client
        if client is None:
            return
        if send_offline and self._logged_in:
            from telethon import functions
            try:
                await asyncio.wait_for(client(
                    functions.account.UpdateStatusRequest(offline=True)), 3)
            except Exception:
                pass
        try:
            await client.disconnect()
        except Exception as ex:
            log.debug('disconnect: %r', ex)

    # ------------------------------------------------------------------
    # avisos de Telegram

    async def _on_user_update(self, event):
        account = str(event.user_id)
        if account not in self.session.contacts.contacts:
            return
        if event.typing:
            cid = self.conversations.get(account)
            if cid is not None:
                self.session.user_typing(cid, account)
            return
        online = event.online
        if online is None:
            return
        new = e3.status.ONLINE if online else e3.status.OFFLINE
        contact = self._contact(account)
        old = contact.status
        if old == new:
            return
        contact.status = new
        self.session.contact_attr_changed(account, 'status', old)
        log_account = e3.Logger.Account(contact.cid, None, contact.account,
                                        contact.status, contact.nick,
                                        contact.message, contact.picture)
        self.session.log('status change', new, str(new), log_account)

    async def _on_new_message(self, event):
        if not event.is_private:
            return   # grupos y canales: siguiente fase
        msg = event.message
        if event.chat_id == self._me_id:
            return   # «Mensajes guardados»: siguiente fase
        account = str(event.chat_id)
        text = message_text(msg)
        if not text:
            return
        if msg.out and self._consume_sending(account, msg.message or ''):
            return   # el que acabamos de mandar desde aquí

        if account not in self._users:
            try:
                chat = await event.get_chat()
            except Exception:
                chat = None
            if chat is not None:
                is_new = account not in self.session.contacts.contacts
                contact, old_nick = self._add_user(chat)
                if is_new:
                    self.session.contact_add_succeed(account)
                elif old_nick != contact.nick:
                    self.session.contact_attr_changed(account, 'nick',
                                                      old_nick)

        cid = self._open_conversation(account)
        if msg.out:
            # escrito en otro dispositivo
            msgobj = self._message(text, self.session.account.account,
                                   own=True)
            e3.Logger.log_message(self.session, [account], msgobj, True)
        else:
            msgobj = self._message(text, account)
            e3.Logger.log_message(self.session, None, msgobj, False)
        msgobj.tg_id = msg.id
        self._deliver(cid, account, msgobj)

    # ------------------------------------------------------------------
    # conversaciones e historial

    def _message(self, body, account, own=False, history=False,
                 timestamp=None):
        msgobj = e3.Message(e3.Message.TYPE_MESSAGE, body, account,
                            timestamp=timestamp)
        msgobj.style.size = self.session.config.i_font_size
        msgobj.own = own
        msgobj.history = history
        return msgobj

    def _get_cid(self, account):
        if account in self.conversations:
            return self.conversations[account], False
        cid = time.time()
        self.conversations[account] = cid
        self.rconversations[cid] = [account]
        return cid, True

    def _open_conversation(self, account):
        '''cid de la conversación; si es nueva se abre la ventana y los
        mensajes se retienen hasta que llegue su historial'''
        cid, new = self._get_cid(account)
        if new:
            self._pending.setdefault(account, [])
            self.loop.call_later(PENDING_WAIT, self._flush_if_idle, account)
            self.session.conv_first_action(cid, [account])
        return cid

    def _deliver(self, cid, account, msgobj):
        pending = self._pending.get(account)
        if pending is not None:
            pending.append((cid, msgobj))
        else:
            self.session.conv_message(cid, account, msgobj)

    def _flush_if_idle(self, account):
        if account not in self._loading:
            for cid, msgobj in self._pending.pop(account, []):
                self.session.conv_message(cid, account, msgobj)

    def _handle_action_conversation_history(self, account, cid):
        if account in self._loading or self.client is None:
            return
        self._loading.add(account)
        self._pending.setdefault(account, [])
        self._spawn(self._load_history(account, cid))

    async def _load_history(self, account, cid):
        try:
            messages = list(await self.client.get_messages(
                int(account), limit=HISTORY_MESSAGES))
        except Exception as ex:
            log.info('no history for %s: %r', account, ex)
            messages = []
            self.session.local_history_needed(cid, account)
        self._loading.discard(account)
        pending = self._pending.pop(account, [])
        seen = set(getattr(msgobj, 'tg_id', None)
                   for _cid, msgobj in pending)
        my_account = self.session.account.account
        for msg in reversed(messages):
            if msg.id in seen:
                continue
            text = message_text(msg)
            if not text:
                continue
            msgobj = self._message(text, my_account if msg.out else account,
                                   own=bool(msg.out), history=True,
                                   timestamp=utc_naive(msg.date))
            self.session.conv_message(cid, account, msgobj)
        for pending_cid, msgobj in pending:
            self.session.conv_message(pending_cid, account, msgobj)
        # abrir la ventana cuenta como leer lo que había
        if messages and not messages[0].out:
            await self._mark_read(account)

    async def _mark_read(self, account):
        try:
            await self.client.send_read_acknowledge(int(account))
        except Exception as ex:
            log.debug('could not mark %s as read: %r', account, ex)

    def _handle_action_new_conversation(self, account, cid):
        self.conversations[account] = cid
        self.rconversations[cid] = [account]

    def _handle_action_close_conversation(self, cid):
        if cid in self.rconversations:
            account = self.rconversations.pop(cid)[0]
            self.conversations.pop(account, None)

    # ------------------------------------------------------------------
    # mandar

    def _consume_sending(self, account, text):
        '''True si text es el eco de un mensaje que mandamos desde aquí'''
        now = time.time()
        items = [(body, stamp) for body, stamp in self._sending.get(
            account, []) if now - stamp < SENDING_TTL]
        for index, (body, _stamp) in enumerate(items):
            if body == text:
                del items[index]
                self._sending[account] = items
                return True
        self._sending[account] = items
        return False

    def _handle_action_send_message(self, cid, message):
        if self.client is None or not self._logged_in:
            return
        for account in self.rconversations.get(cid, ()):
            if message.type == e3.Message.TYPE_TYPING:
                now = time.time()
                if now - self._last_typing.get(account, 0) < TYPING_EVERY:
                    continue
                self._last_typing[account] = now
                self._spawn(self._send_typing(account))
            elif message.type == e3.Message.TYPE_MESSAGE and message.body:
                self._sending.setdefault(account, []).append(
                    (message.body, time.time()))
                self._spawn(self._send_text(cid, account, message))

    async def _send_text(self, cid, account, message):
        try:
            await self.client.send_message(int(account), message.body,
                                           parse_mode=None)
        except Exception as ex:
            self._consume_sending(account, message.body)
            log.warning('could not send to %s: %r', account, ex)
            reason = re.sub(r'\s*\(caused by [^)]*\)\s*$', '', str(ex))
            info = e3.Message(e3.Message.TYPE_INFO,
                              _('The message could not be sent: %s') %
                              (reason or ex.__class__.__name__), account)
            self.session.conv_message(cid, account, info)
            return
        self._last_typing.pop(account, None)
        e3.Logger.log_message(self.session, [account], message, True)
        await self._mark_read(account)

    async def _send_typing(self, account):
        from telethon import functions, types
        try:
            peer = await self.client.get_input_entity(int(account))
            await self.client(functions.messages.SetTypingRequest(
                peer=peer, action=types.SendMessageTypingAction()))
        except Exception as ex:
            log.debug('typing to %s: %r', account, ex)

    # ------------------------------------------------------------------
    # estado y perfil

    def _apply_status(self):
        '''disponible u ocupado = "en línea" (renovado cada pocos
        minutos); ausente o invisible = "desconectado"'''
        if self._online_handle is not None:
            self._online_handle.cancel()
            self._online_handle = None
        if not self._logged_in or self._quitting:
            return
        online = self.session.contacts.me.status in (e3.status.ONLINE,
                                                     e3.status.BUSY)
        self._spawn(self._send_status(not online))
        if online:
            self._online_handle = self.loop.call_later(ONLINE_EVERY,
                                                       self._apply_status)

    async def _send_status(self, offline):
        from telethon import functions
        try:
            await self.client(functions.account.UpdateStatusRequest(
                offline=offline))
        except Exception as ex:
            log.debug('could not update our status: %r', ex)

    def _handle_action_change_status(self, status_):
        self.session.contacts.me.status = status_
        self._apply_status()
        e3.base.Worker._handle_action_change_status(self, status_)

    def _handle_action_set_message(self, message):
        message = (message or '')[:BIO_LIMIT]
        self._spawn(self._set_bio(message))
        e3.base.Worker._handle_action_set_message(self, message)

    async def _set_bio(self, about):
        from telethon import functions
        try:
            await self.client(functions.account.UpdateProfileRequest(
                about=about))
        except Exception as ex:
            log.warning('could not set the bio: %r', ex)

    # ------------------------------------------------------------------
    # salir

    def _stop(self):
        self._quitting = True
        if self._online_handle is not None:
            self._online_handle.cancel()
            self._online_handle = None
        if self._input is not None and not self._input.done():
            self._input.set_result(None)
        self._spawn(self._disconnect())

    def _handle_action_logout(self):
        self._stop()

    def _handle_action_quit(self):
        self._stop()
        e3.base.Worker._handle_action_quit(self)
