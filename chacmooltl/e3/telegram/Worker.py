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
import collections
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
import shutil
import tempfile
import time

import e3
import Info

from . import apikeys
from . import formatting
from .Session import normalize_phone, normalize_username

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
# nombre y apellido de Telegram: 64 caracteres cada uno
NAME_LIMIT = 64

PHOTOS_FILE = 'telegram-photos.json'
# en los grupos con temas, «General» siempre es el tema 1
GENERAL_TOPIC = 1
# respuesta a la ventana del código: entrar con código QR
USE_QR = '\x00qr'
MEDIA_DIR = 'telegram-media'
# cada cuánto se pregunta si ya leyeron (si no llegó el aviso)
RECEIPT_POLL = 30
# cada cuánto se piden los estados de los contactos
STATUS_POLL = 60
# cada cuánto se vuelven a pedir los datos de la agenda (nombres y fotos:
# p. ej. alguien que nos acaba de agregar y deja ver su foto a sus contactos)
PROFILE_POLL = 600
# para una sola persona, no más de una vez en este tiempo
PROFILE_RETRY = 300
# cada cuánto se vuelve a pedir el perfil completo de alguien cuya foto no
# vemos (su foto pública o la que le pusimos nosotros), en segundos
FULL_PHOTO_RETRY = 24 * 60 * 60
# GIF de Telegram (MP4) y stickers de video -> GIF animado con ffmpeg
MAX_ANIMATION_BYTES = 8 * 1024 * 1024
ANIMATION_ARGS = [
    '-t', '20', '-an', '-filter_complex',
    "fps=12,scale='min(320,iw)':-2:flags=lanczos,split[a][b];"
    "[a]palettegen=max_colors=128:reserve_transparent=1[p];"
    "[b][p]paletteuse=alpha_threshold=128",
    '-loop', '0', '-f', 'gif']
FRAME_ARGS = ['-frames:v', '1', '-an', '-vf', "scale='min(480,iw)':-2",
              '-f', 'image2', '-c:v', 'png']
# mensajes recientes guardados para bajar sus fotos y archivos sin pedirlos
MESSAGES_KEPT = 3000
# grupos que el usuario quitó de la lista de contactos (en la config)
HIDDEN_KEY = 'l_telegram_hidden_rooms'
# vista previa del último mensaje de un grupo, en su línea de la lista
PREVIEW_LENGTH = 60
MAX_PARTICIPANTS = 200
DIALOGS_LIMIT = 200


def rooms_group():
    '''nombre del grupo de la lista con los grupos y canales'''
    return _('Groups and channels')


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


# por si Telegram no da la lista (son los primeros de la suya)
DEFAULT_REACTIONS = [u'\U0001f44d', u'\U0001f44e', u'\u2764', u'\U0001f525',
                     u'\U0001f970', u'\U0001f44f', u'\U0001f601',
                     u'\U0001f914', u'\U0001f92f', u'\U0001f631',
                     u'\U0001f622', u'\U0001f389', u'\U0001f929',
                     u'\U0001f64f', u'\U0001f44c']


def reactions_of(reactions):
    '''[(emoji, cuántos, si es nuestra)] de las reacciones de Telegram
    (las de emojis Premium personalizados se cuentan como ⭐)'''
    results = getattr(reactions, 'results', None)
    if not results:
        return None
    found = []
    for item in results:
        reaction = getattr(item, 'reaction', None)
        emoji = getattr(reaction, 'emoticon', None)
        if emoji is None:
            emoji = u'\u2b50' if reaction is not None else None
        if emoji is None:
            continue
        found.append((emoji, int(getattr(item, 'count', 0) or 0),
                      getattr(item, 'chosen_order', None) is not None))
    return found or None


def topic_of(msg):
    '''tema de un mensaje de un grupo con temas'''
    reply = getattr(msg, 'reply_to', None)
    if reply is not None and getattr(reply, 'forum_topic', False):
        return getattr(reply, 'reply_to_top_id', None) or \
            getattr(reply, 'reply_to_msg_id', None) or GENERAL_TOPIC
    return GENERAL_TOPIC


def is_room_entity(entity):
    '''True para grupos, supergrupos y canales en los que estamos'''
    name = type(entity).__name__
    if name == 'Chat':
        return not getattr(entity, 'deactivated', False) and \
            not getattr(entity, 'migrated_to', None) and \
            not getattr(entity, 'left', False)
    if name == 'Channel':
        return not getattr(entity, 'left', False)
    return False


def sender_name(msg, room_title=''):
    '''quién escribió un mensaje de grupo o canal'''
    sender = getattr(msg, 'sender', None)
    if sender is not None and type(sender).__name__ == 'User':
        return display_name(sender)
    author = getattr(msg, 'post_author', None)
    if author:
        return author
    title = getattr(sender, 'title', None)
    return title or room_title or _('Unknown')


def status_of(user_status):
    '''estado de Telegram -> estado de Chac Mool. Telegram solo dice "en
    línea" o "visto por última vez"; lo demás se muestra desconectado.'''
    from telethon.tl import types
    if isinstance(user_status, types.UserStatusOnline):
        return e3.status.ONLINE
    return e3.status.OFFLINE


def last_seen(user_status, now=None):
    '''cuándo se conectó por última vez, como lo dice Telegram: «hoy a las
    14:32», «ayer a las ...», «el 23/12/2026 a las ...», o «hace poco» /
    «la última semana»... si la persona esconde la hora exacta'''
    from telethon.tl import types
    if isinstance(user_status, types.UserStatusOffline) and \
            user_status.was_online is not None:
        when = user_status.was_online
        if when.tzinfo is None:
            when = when.replace(tzinfo=datetime.timezone.utc)
        when = when.astimezone()      # hora de este equipo
        today = (now or datetime.datetime.now().astimezone()).date()
        hour = when.strftime('%H:%M')
        if when.date() == today:
            return _('today at %s') % hour
        if when.date() == today - datetime.timedelta(days=1):
            return _('yesterday at %s') % hour
        return _('on %s at %s') % (when.strftime('%d/%m/%Y'), hour)
    if isinstance(user_status, types.UserStatusOnline):
        return _('recently')
    if isinstance(user_status, types.UserStatusRecently):
        return _('recently')
    if isinstance(user_status, types.UserStatusLastWeek):
        return _('within a week')
    if isinstance(user_status, types.UserStatusLastMonth):
        return _('within a month')
    return _('a long time ago')


def describe_media(msg):
    '''texto que representa lo que no es texto ([Foto], [Archivo: ...])'''
    if getattr(msg, 'web_preview', None) is not None:
        return None   # la vista previa de un enlace: es solo texto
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
        return '[%s]' % describe_call(action, getattr(msg, 'out', False))
    return None


def describe_call(action, outgoing):
    '''«Llamada saliente (3:24)», «Videollamada perdida»...'''
    video = bool(getattr(action, 'video', False))
    duration = getattr(action, 'duration', None) or 0
    reason = type(getattr(action, 'reason', None)).__name__
    if duration:
        if video:
            text = _('Outgoing video call') if outgoing \
                else _('Incoming video call')
        else:
            text = _('Outgoing call') if outgoing else _('Incoming call')
        minutes, seconds = divmod(int(duration), 60)
        if minutes >= 60:
            length = '%d:%02d:%02d' % (minutes // 60, minutes % 60, seconds)
        else:
            length = '%d:%02d' % (minutes, seconds)
        return '%s (%s)' % (text, length)
    if reason == 'PhoneCallDiscardReasonMissed':
        if outgoing:
            return _('Canceled video call') if video else _('Canceled call')
        return _('Missed video call') if video else _('Missed call')
    if reason == 'PhoneCallDiscardReasonBusy':
        return _('Declined video call') if video else _('Declined call')
    if video:
        return _('Outgoing video call') if outgoing \
            else _('Incoming video call')
    return _('Outgoing call') if outgoing else _('Incoming call')


def message_text(msg):
    '''texto que se muestra de un mensaje de Telegram, o None si no hay
    nada que mostrar (p. ej. avisos de servicio). Sin enlaces: para la
    vista previa de la lista.'''
    if getattr(msg, 'action', None) is not None:
        return describe_media(msg)
    text = getattr(msg, 'message', None) or ''
    label = describe_media(msg)
    if label:
        return label + ('\n' + text if text else '')
    return text or None


def short_text(text, limit=90):
    '''una línea corta, para citas'''
    text = ' '.join((text or '').split())
    return text if len(text) <= limit else text[:limit - 1] + u'\u2026'


def size_text(size):
    size = float(size or 0)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if size < 1024 or unit == 'GB':
            return ('%d %s' if unit == 'B' else '%.1f %s') % (size, unit)
        size /= 1024


def duration_text(seconds):
    seconds = int(seconds or 0)
    return '%d:%02d' % (seconds // 60, seconds % 60)


def file_name(msg, default, default_ext=''):
    '''nombre seguro del archivo de un mensaje (sin carpetas)'''
    from urllib.parse import quote
    info = getattr(msg, 'file', None)
    name = getattr(info, 'name', None)
    if not name:
        ext = getattr(info, 'ext', None) or default_ext
        name = '%s_%s%s' % (default, msg.id, ext)
    name = os.path.basename(name.replace('\\', '/')) or default
    return quote(name, safe='')


def describe(msg, chat):
    '''(texto, imagen) de un mensaje. La imagen es un enlace tgmedia://
    que gui/qt6ui/media.py baja por medio de la sesión; los archivos van en
    el texto como enlaces tgfile:// que se bajan al darles clic.'''
    text = message_text(msg)
    if text is None or getattr(msg, 'action', None) is not None:
        return text, None
    if getattr(msg, 'web_preview', None) is not None:
        # la vista previa de un enlace (p. ej. un GIF de KLIPY: Telegram le
        # pone el video como vista previa). Telethon la cuenta como foto o
        # GIF del mensaje, pero es solo texto: el enlace se muestra igual
        # que al mandarlo.
        return text, None
    info = getattr(msg, 'file', None)
    # el primer tramo es fijo: Qt convertiría un host numérico en una IP
    base = 'telegram/%s/%s' % (chat, msg.id)
    media = None
    link = None
    if getattr(msg, 'photo', None):
        media = 'tgmedia://%s/inline/%s' % (base, file_name(msg, 'foto',
                                                              '.jpg'))
    elif getattr(msg, 'sticker', None):
        mime = (getattr(info, 'mime_type', None) or '').lower()
        # webp: imagen; webm: animado (con ffmpeg); tgs (Lottie): miniatura
        kind = 'inline' if 'webp' in mime else \
            'anim' if 'webm' in mime else 'thumb'
        media = 'tgmedia://%s/%s/%s' % (base, kind,
                                        file_name(msg, 'sticker'))
    elif getattr(msg, 'gif', None):
        # los GIF de Telegram son videos MP4: con ffmpeg se vuelven GIF
        # animado; sin él, su miniatura
        media = 'tgmedia://%s/anim/%s' % (base, file_name(msg, 'gif'))
    elif getattr(msg, 'video', None) or getattr(msg, 'video_note', None):
        media = 'tgmedia://%s/thumb/%s' % (base, file_name(msg, 'video'))
        duration = getattr(info, 'duration', None)
        if duration and not getattr(msg, 'gif', None):
            text = text.replace(']', ' %s]' % duration_text(duration), 1)
    elif getattr(msg, 'voice', None) or getattr(msg, 'audio', None):
        link = 'tgfile://%s/%s' % (base, file_name(msg, 'audio'))
        duration = getattr(info, 'duration', None)
        if duration:
            text = text.replace(']', ' %s]' % duration_text(duration), 1)
    elif getattr(msg, 'document', None):
        link = 'tgfile://%s/%s' % (base, file_name(msg, 'archivo'))
        size = getattr(info, 'size', None)
        if size:
            text = text.replace(']', ' (%s)]' % size_text(size), 1)
    if link:
        first, _sep, rest = text.partition('\n')
        text = first + '\n' + link + ('\n' + rest if rest else '')
    return text, media


class _Canceled(Exception):
    '''el usuario canceló el envío de un archivo'''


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
        self._rooms = {}             # cuenta (id marcado) -> Chat/Channel
        self._broadcast = set()      # canales donde solo publican admins
        self._occupants = {}         # sala -> {nombre: datos}
        self._occupant_ids = {}      # sala -> {nombre: id de usuario}
        self._unread = set()         # cuentas con mensajes sin marcar leídos
        self._saved = None           # cuenta de «Mensajes guardados»
        self._sent_ids = set()       # mensajes que mandamos desde aquí
        self._read_outbox = {}       # chat -> último mensaje nuestro leído
        self._outbox = {}            # chat -> [(id, clave)] aún sin leer
        self._assumed_online = {}    # cuenta -> hasta cuándo (nos escribió)
        self._last_seen = {}         # cuenta -> último estado de Telegram
        self._forums = set()         # grupos con temas
        self._reactions = []         # emojis para reaccionar (Telegram)
        self.calls = None            # llamadas (calls.Calls), si se puede
        self._names = {}             # nombres de gente fuera de la lista
        self._group_calls = {}       # sala -> (hay videochat, cuántos)
        self._topic = {}             # grupo con temas -> tema que se ve
        self._topics = {}            # grupo con temas -> [temas]
        self._profile_checked = {}   # cuenta -> cuándo se pidieron sus datos
        self._msgs = collections.OrderedDict()   # (chat, id) -> mensaje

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
        if status is not None:
            self._last_seen[account] = status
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
        else:
            # una foto que ya tuvo antes: que vuelva a ser la actual
            try:
                shutil.copy2(os.path.join(avatars.path, photo_hash),
                             os.path.join(avatars.path, 'last'))
            except OSError as ex:
                log.debug('could not reuse the photo of %s: %r', account, ex)
        avatar_path = os.path.join(avatars.path, photo_hash)
        log.debug('telegram: new photo for %s', account)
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
            import telethon
            from telethon import TelegramClient, errors
            log.info('telethon %s', getattr(telethon, '__version__', '?'))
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
        try:
            sent = await self.client.send_code_request(phone)
        except Exception as ex:
            # Telegram no le manda el código a programas como este (p. ej.
            # cuando solo podría ir por SMS): se entra con el código QR.
            # Telethon a veces lo da como RPCError genérico (406).
            # (las versiones viejas de Telethon no tienen la clase
            # UpdateAppToLoginError: se reconoce por el texto)
            if 'UPDATE_APP_TO_LOGIN' not in str(ex) and \
                    getattr(ex, 'message', '') != 'UPDATE_APP_TO_LOGIN' and \
                    type(ex).__name__ != 'UpdateAppToLoginError':
                raise
            log.info('telegram refuses the login code, trying a QR code')
            return await self._qr_login(password)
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
            if code == USE_QR:
                return await self._qr_login(password)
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

    async def _qr_login(self, password):
        '''inicio de sesión escaneando un código QR desde la app de Telegram
        de un celular donde la cuenta ya está abierta'''
        from telethon import errors
        qr = await self.client.qr_login()
        try:
            while True:
                future = self.loop.create_future()
                self._input = future
                self.session.login_input_needed('qr', qr.url)
                waiting = asyncio.ensure_future(qr.wait())
                done, _pending = await asyncio.wait(
                    {waiting, future}, return_when=asyncio.FIRST_COMPLETED)
                if future in done or self._quitting:
                    waiting.cancel()
                    self._fail(_('Login canceled'))
                    return False
                future.cancel()
                try:
                    waiting.result()
                    return True
                except asyncio.TimeoutError:
                    await qr.recreate()     # el código vence cada ~30 s
                except errors.SessionPasswordNeededError:
                    self.session.login_input_needed('qr_done', '')
                    return await self._password(password)
        finally:
            self._input = None
            self.session.login_input_needed('qr_done', '')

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

        users, rooms = await self._load_dialogs()
        for user in users:
            self._add_user(user)
        hidden = set(self.session.config.get_or_set(HIDDEN_KEY, []))
        for room in rooms:
            self._add_room(room, listed=self._room_account(room)
                           not in hidden)
        self._add_saved_messages(me)

        client.add_event_handler(self._on_new_message, events.NewMessage())
        client.add_event_handler(self._on_user_update, events.UserUpdate())
        client.add_event_handler(self._on_deleted, events.MessageDeleted())
        client.add_event_handler(self._on_outbox_read,
                                 events.MessageRead(inbox=False))
        # el mismo aviso sin pasar por MessageRead, por si acaso
        client.add_event_handler(self._on_raw_update, events.Raw(
            types=[types.UpdateReadHistoryOutbox,
                   types.UpdateReadChannelOutbox,
                   types.UpdateMessageReactions]))
        client.add_event_handler(self._on_edited, events.MessageEdited())
        client.add_event_handler(self._on_group_call_update, events.Raw(
            types=[types.UpdateGroupCall]))

        self._logged_in = True
        self._apply_status()
        self.session.login_succeed()
        self.session.contact_list_ready()
        self._spawn(self._load_photos([me] + users + rooms))
        self._spawn(self._watch_disconnect())
        self._spawn(self._poll_receipts())
        self._spawn(self._poll_statuses())
        self._spawn(self._poll_profiles())
        self._spawn(self._load_reactions())
        self._spawn(self._start_calls())

    async def _load_dialogs(self):
        '''(usuarios, grupos): la agenda de Telegram más los chats
        abiertos (personas, grupos y canales)'''
        from telethon import functions, types
        found = {}
        rooms = {}
        try:
            result = await self.client(
                functions.contacts.GetContactsRequest(hash=0))
            for user in getattr(result, 'users', []):
                found[user.id] = user
        except Exception as ex:
            log.info('could not get the contacts: %r', ex)
        try:
            async for dialog in self.client.iter_dialogs(
                    limit=DIALOGS_LIMIT):
                entity = dialog.entity
                # hasta qué mensaje nuestro ya leyeron (palomitas)
                read = getattr(getattr(dialog, 'dialog', None),
                               'read_outbox_max_id', None)
                if read is not None:
                    from telethon import utils
                    self._read_outbox[str(utils.get_peer_id(entity))] = read
                if isinstance(entity, types.User):
                    found.setdefault(entity.id, entity)
                elif is_room_entity(entity):
                    rooms[self._room_account(entity)] = entity
        except Exception as ex:
            log.info('could not get the chats: %r', ex)
        users = [user for user in found.values()
                 if not getattr(user, 'is_self', False) and
                 user.id != self._me_id and
                 not getattr(user, 'deleted', False)]
        return users, list(rooms.values())

    @staticmethod
    def _room_account(entity):
        from telethon import utils
        return str(utils.get_peer_id(entity))

    def _add_room(self, entity, listed=True):
        '''grupo o canal: un contacto en el grupo «Grupos y canales»'''
        account = self._room_account(entity)
        self._rooms[account] = entity
        if getattr(entity, 'broadcast', False):
            self._broadcast.add(account)
        if getattr(entity, 'forum', False):
            self._forums.add(account)
            self._topic.setdefault(account, GENERAL_TOPIC)
        contact = self._contact(account)
        old_nick = contact.nick
        contact.nick = getattr(entity, 'title', None) or account
        contact.status = e3.status.ONLINE
        if not contact.picture:
            avatars = self.session.caches.get_avatar_cache(account)
            if 'last' in avatars:
                contact.picture = os.path.join(avatars.path, 'last')
            else:
                try:
                    import gui
                    contact.picture = gui.theme.image_theme.group_chat
                except Exception:
                    pass
        if listed:
            self._list_in_group(contact, rooms_group())
        return contact, old_nick

    def _list_in_group(self, contact, name, notify=False):
        groups = self.session.groups
        if name not in groups:
            groups[name] = e3.base.Group(name, name)
            if notify:
                self.session.group_add_succeed(name)
        if contact.account not in groups[name].contacts:
            groups[name].contacts.append(contact.account)
        if name not in contact.groups:
            contact.groups.append(name)
        if notify:
            self.session.group_add_contact_succeed(name, contact.account)

    def _add_saved_messages(self, me):
        '''«Mensajes guardados» (el chat con uno mismo)'''
        account = str(me.id)
        self._saved = account
        self._users[account] = me
        contact = self._contact(account)
        contact.nick = _('Saved Messages')
        contact.status = e3.status.ONLINE
        avatars = self.session.caches.get_avatar_cache(
            self.session.account.account)
        if 'last' in avatars:
            contact.picture = os.path.join(avatars.path, 'last')

    def is_room(self, account):
        return account in self._rooms

    def set_room_hidden(self, room, hidden):
        '''quitar un grupo de la lista de contactos (no se sale de él), o
        volver a ponerlo'''
        config = self.session.config
        current = list(config.get_or_set(HIDDEN_KEY, []))
        contact = self.session.contacts.contacts.get(room)
        if hidden:
            if room not in current:
                current.append(room)
            group = self.session.groups.get(rooms_group())
            if group is not None and room in group.contacts:
                group.contacts.remove(room)
            if contact is not None and rooms_group() in contact.groups:
                contact.groups.remove(rooms_group())
            self.session.contact_remove_succeed(room)
        else:
            if room in current:
                current.remove(room)
            if contact is not None:
                self._list_in_group(contact, rooms_group(), notify=True)
                self.session.contact_add_succeed(room)
        setattr(config, HIDDEN_KEY, current)

    def is_room_hidden(self, room):
        return room in self.session.config.get_or_set(HIDDEN_KEY, [])

    async def _load_photos(self, users):
        '''fotos de perfil pequeñas; solo se bajan las que cambiaron'''
        saved = self._read_json(PHOTOS_FILE)
        changed = False
        for user in users:
            if self._quitting:
                break
            photo_id = getattr(getattr(user, 'photo', None), 'photo_id',
                               None)
            log.debug('telegram: photo of %s (%s): %s', user.id,
                      type(user).__name__, photo_id or 'none visible')
            if not photo_id:
                # su foto solo la ven sus contactos: quizá tiene una foto
                # pública, o le pusimos una nosotros desde el celular
                if type(user).__name__ == 'User' and \
                        user.id != self._me_id and \
                        await self._load_full_photo(user, saved):
                    changed = True
                continue
            if user.id == self._me_id and \
                    type(user).__name__ == 'User':
                account = self.session.account.account
            elif is_room_entity(user):
                account = self._room_account(user)
            else:
                account = str(user.id)
            avatars = self.session.caches.get_avatar_cache(account)
            if saved.get(account) == photo_id and 'last' in avatars:
                log.debug('telegram: photo of %s already saved', account)
                continue
            log.debug('telegram: downloading the photo of %s', account)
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
            else:
                log.info('telegram: the photo of %s came empty', account)
            await asyncio.sleep(PHOTO_PAUSE)
        if changed:
            self._write_json(PHOTOS_FILE, saved)

    async def _load_full_photo(self, user, saved):
        '''foto de alguien que no nos deja ver la suya: la que le pusimos
        nosotros o su foto pública, del perfil completo (una vez al día como
        mucho); True si cambió saved'''
        from telethon import functions, types
        account = str(user.id)
        key = account + '#full'
        if time.time() - saved.get(key, 0) < FULL_PHOTO_RETRY:
            return False
        saved[key] = time.time()
        try:
            full = await self.client(
                functions.users.GetFullUserRequest(id=user))
        except Exception as ex:
            log.info('telegram: no full profile for %s: %r', account, ex)
            return True
        info = full.full_user
        photo = None
        for candidate in (getattr(info, 'personal_photo', None),
                          getattr(info, 'profile_photo', None),
                          getattr(info, 'fallback_photo', None)):
            if isinstance(candidate, types.Photo):
                photo = candidate
                break
        if photo is None:
            log.info('telegram: %s does not let us see a profile photo',
                     account)
            return True
        avatars = self.session.caches.get_avatar_cache(account)
        if saved.get(account) == photo.id and 'last' in avatars:
            return True
        try:
            data = await self.client.download_media(
                photo, file=bytes, thumb=self._small_size(photo))
        except Exception as ex:
            log.info('could not get the photo of %s: %r', account, ex)
            return True
        if data:
            self._store_avatar(account, data)
            saved[account] = photo.id
        await asyncio.sleep(PHOTO_PAUSE)
        return True

    @staticmethod
    def _small_size(photo):
        '''el tamaño más chico de una foto que todavía sirve de avatar'''
        sizes = [size for size in getattr(photo, 'sizes', None) or ()
                 if getattr(size, 'w', 0)]
        sizes.sort(key=lambda size: size.w)
        for size in sizes:
            if size.w >= 150:
                return size
        return sizes[-1] if sizes else None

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
        if self.calls is not None:
            try:
                await asyncio.wait_for(self.calls.stop(), 3)
            except Exception:
                pass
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
        if account not in self.session.contacts.contacts or \
                account == self._saved or account in self._rooms:
            return
        if event.typing:
            cid = self.conversations.get(account)
            if cid is not None:
                self.session.user_typing(cid, account)
            return
        user_status = getattr(event, 'status', None)
        if user_status is None:
            return
        log.debug('telegram: status of %s: %s', account,
                  type(user_status).__name__)
        self._set_user_status(account, user_status)

    def _set_user_status(self, account, user_status):
        '''estado de un contacto según Telegram; avisa si cambió'''
        if account not in self.session.contacts.contacts or \
                account == self._saved or account in self._rooms:
            return
        new = status_of(user_status)
        contact = self._contact(account)
        old = contact.status
        self._last_seen[account] = user_status
        if new == e3.status.ONLINE:
            self._check_profile(account)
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
            await self._on_room_message(event)
            return
        msg = event.message
        account = str(event.chat_id)
        self._remember(account, msg)
        text, media = describe(msg, account)
        if not text:
            return
        if msg.out and self._consume_sending(account, msg):
            return   # el que acabamos de mandar desde aquí

        if not msg.out and account != self._saved:
            # quien acaba de escribirnos está en línea (si no es así, la
            # siguiente consulta de estados lo corrige)
            from telethon.tl import types
            self._set_user_status(account, types.UserStatusOnline(
                expires=datetime.datetime.now(datetime.timezone.utc) +
                datetime.timedelta(minutes=5)))
            self._assumed_online[account] = time.time() + 5 * 60
        if account not in self._users and account != self._saved:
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
        if msg.out or account == self._saved:
            # escrito en otro dispositivo
            msgobj = self._message(text, self.session.account.account,
                                   own=True, media=media)
            self._track_receipt(account, msgobj, msg.id)
            e3.Logger.log_message(self.session, [account], msgobj, True)
        else:
            msgobj = self._message(text, account, media=media)
            e3.Logger.log_message(self.session, None, msgobj, False)
            self._unread.add(account)
        msgobj.tg_id = msg.id
        await self._add_extras(account, msg, msgobj)
        self._deliver(cid, account, msgobj)

    async def _on_room_message(self, event):
        '''mensaje en un grupo o canal. No abre ventanas (serían
        demasiadas): solo si la del grupo ya está abierta o si nos
        mencionan; si no, se ve en la lista como vista previa.'''
        msg = event.message
        room = str(event.chat_id)
        self._remember(room, msg)
        text, media = describe(msg, room)
        if not text:
            return
        if room not in self._rooms:
            try:
                chat = await event.get_chat()
            except Exception:
                chat = None
            if chat is None or not is_room_entity(chat):
                return
            self._add_room(chat, listed=False)
            self._list_in_group(self._contact(room), rooms_group(),
                                notify=True)
            self.session.contact_add_succeed(room)
        if msg.out and self._consume_sending(room, msg):
            return
        title = self._contact(room).nick
        if msg.out:
            who = None
        else:
            try:
                await event.get_sender()
            except Exception:
                pass
            who = sender_name(msg, title)

        topic = topic_of(msg) if room in self._forums else None
        preview_who = who
        if topic is not None:
            title_of_topic = self._topic_title(room, topic)
            preview_who = '%s \u00b7 %s' % (title_of_topic, who) \
                if who else title_of_topic
        self._set_preview(room, preview_who, message_text(msg))
        mentioned = bool(getattr(msg, 'mentioned', False))
        if topic is not None and (
                room not in self.conversations or
                topic != self._topic.get(room, GENERAL_TOPIC)):
            # otro tema: solo cuenta como no leído en su tema
            if not msg.out:
                self._count_topic_unread(room, topic)
            if room not in self.conversations and mentioned:
                self._open_conversation(room)
            return
        if room not in self.conversations and not mentioned:
            return
        if mentioned and self.is_room_hidden(room):
            self.set_room_hidden(room, False)
        cid = self._open_conversation(room)
        if who is None:
            msgobj = self._message(text, self.session.account.account,
                                   own=True, media=media)
            self._track_receipt(room, msgobj, msg.id)
        else:
            msgobj = self._message(text, who, media=media)
            self._unread.add(room)
        msgobj.tg_id = msg.id
        await self._add_extras(room, msg, msgobj)
        self._deliver(cid, room, msgobj)

    def _set_preview(self, room, who, text):
        contact = self._contact(room)
        line = ' '.join(text.split())
        if who:
            line = '%s: %s' % (who, line)
        if len(line) > PREVIEW_LENGTH:
            line = line[:PREVIEW_LENGTH - 1] + '\u2026'
        if contact.message != line:
            old = contact.message
            contact.message = line
            self.session.contact_attr_changed(room, 'message', old)

    # ------------------------------------------------------------------
    # conversaciones e historial

    def _message(self, body, account, own=False, history=False,
                 timestamp=None, media=None):
        msgobj = e3.Message(e3.Message.TYPE_MESSAGE, body, account,
                            timestamp=timestamp)
        msgobj.media_url = media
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
            if account in self._rooms:
                self.session.conv_group_started(cid)
        return cid

    def _emit(self, cid, account, msgobj):
        '''muestra un mensaje; en un grupo, la interfaz toma de aquí quién
        lo escribió (como el apodo en las salas de XMPP)'''
        if account in self._rooms:
            account = msgobj.account
        self.session.conv_message(cid, account, msgobj)

    def _deliver(self, cid, account, msgobj):
        pending = self._pending.get(account)
        if pending is not None:
            pending.append((cid, msgobj))
        else:
            self._emit(cid, account, msgobj)

    def _flush_if_idle(self, account):
        if account not in self._loading:
            for cid, msgobj in self._pending.pop(account, []):
                self._emit(cid, account, msgobj)

    def _handle_action_conversation_history(self, account, cid):
        if account in self._loading or self.client is None:
            return
        self._loading.add(account)
        self._pending.setdefault(account, [])
        self._spawn(self._load_history(account, cid))

    async def _get_room_messages(self, room, offset_date=None):
        '''últimos mensajes; en un grupo con temas, los del tema que se ve
        («General» no tiene hilo propio: se filtra el historial)'''
        if room not in self._forums:
            return list(await self.client.get_messages(
                int(room), limit=HISTORY_MESSAGES, offset_date=offset_date))
        topic = self._topic.get(room, GENERAL_TOPIC)
        if topic != GENERAL_TOPIC:
            return list(await self.client.get_messages(
                int(room), limit=HISTORY_MESSAGES, offset_date=offset_date,
                reply_to=topic))
        messages = await self.client.get_messages(
            int(room), limit=HISTORY_MESSAGES * 4, offset_date=offset_date)
        return [msg for msg in messages
                if topic_of(msg) == GENERAL_TOPIC][:HISTORY_MESSAGES]

    async def _load_history(self, account, cid):
        await self._ensure_read_outbox(account, force=True)
        if account in self._forums:
            await self._load_topics(account)
        try:
            messages = await self._get_room_messages(account)
        except Exception as ex:
            log.info('no history for %s: %r', account, ex)
            messages = []
            self.session.local_history_needed(cid, account)
        self._loading.discard(account)
        pending = self._pending.pop(account, [])
        seen = set(getattr(msgobj, 'tg_id', None)
                   for _cid, msgobj in pending)
        my_account = self.session.account.account
        is_room = account in self._rooms
        title = self._contact(account).nick
        for msg in messages:
            self._remember(account, msg)
        await self._fetch_parents(account, messages)
        for msg in reversed(messages):
            if msg.id in seen:
                continue
            text, media = describe(msg, account)
            if not text:
                continue
            own = bool(msg.out) or account == self._saved
            if own:
                who = my_account
            elif is_room:
                who = sender_name(msg, title)
            else:
                who = account
            msgobj = self._message(text, who, own=own, history=True,
                                   timestamp=utc_naive(msg.date),
                                   media=media)
            if own:
                self._track_receipt(account, msgobj, msg.id)
            await self._add_extras(account, msg, msgobj)
            self._emit(cid, account, msgobj)
        for pending_cid, msgobj in pending:
            self._emit(pending_cid, account, msgobj)
        # abrir la ventana cuenta como leer lo que había
        if messages and not messages[0].out:
            await self._mark_read(account)
        if is_room:
            await self._load_participants(account)

    async def _load_participants(self, room):
        '''participantes de un grupo (no en canales, donde solo los ven
        los administradores); en grupos enormes, los primeros'''
        if room in self._broadcast:
            return
        try:
            people = await self.client.get_participants(
                int(room), limit=MAX_PARTICIPANTS)
        except Exception as ex:
            log.info('no participants for %s: %r', room, ex)
            return
        occupants = {}
        ids = {}
        for user in people:
            if getattr(user, 'deleted', False):
                continue
            name = display_name(user)
            base, count = name, 2
            while name in occupants:
                name = '%s (%d)' % (base, count)
                count += 1
            kind = type(getattr(user, 'participant', None)).__name__
            role = 'moderator' if ('Admin' in kind or 'Creator' in kind) \
                else 'participant'
            occupants[name] = {'status': status_of(getattr(user, 'status',
                                                           None)),
                               'role': role}
            ids[name] = user
        self._occupants[room] = occupants
        self._occupant_ids[room] = ids
        self.session.muc_occupants_changed(room, dict(occupants))

    def get_occupants(self, room):
        return dict(self._occupants.get(room, {}))

    def open_private(self, room, name):
        '''conversación uno a uno con un participante del grupo'''
        user = self._occupant_ids.get(room, {}).get(name)
        if user is None:
            return None
        account = str(user.id)
        if account == str(self._me_id):
            account = self._saved
        elif account not in self._users:
            is_new = account not in self.session.contacts.contacts
            self._add_user(user)
            if is_new:
                self.session.contact_add_succeed(account)
        return account

    def _handle_action_muc_load_older(self, room, before):
        self._spawn(self._load_older(room, before))

    async def _load_older(self, room, before):
        result = {'messages': [], 'complete': False, 'error': ''}
        try:
            stamp = before.replace(tzinfo=datetime.timezone.utc) \
                if before else None
            messages = await self._get_room_messages(room, stamp)
            result['complete'] = len(messages) < HISTORY_MESSAGES
            title = self._contact(room).nick
            for msg in messages:
                self._remember(room, msg)
            await self._fetch_parents(room, messages)
            for msg in reversed(messages):
                text, media = describe(msg, room)
                if not text:
                    continue
                extras = e3.Message(e3.Message.TYPE_MESSAGE, '', '')
                await self._add_extras(room, msg, extras)
                result['messages'].append({
                    'reactions': extras.reactions,
                    'quote': extras.quote,
                    'forwarded': extras.forwarded,
                    'ref': extras.ref,
                    'media_url': media,
                    'id': msg.id,
                    'nick': self.session.account.account if msg.out
                    else sender_name(msg, title),
                    'body': text,
                    'html': formatting.message_html(msg, text, room),
                    'stamp': utc_naive(msg.date),
                    'own': bool(msg.out),
                })
        except Exception as ex:
            log.info('older messages of %s: %r', room, ex)
            result['error'] = str(ex) or ex.__class__.__name__
        self.session.muc_older_messages(room, result)

    # ------------------------------------------------------------------
    # fotos y archivos

    def _remember(self, chat, msg):
        '''guarda el mensaje un rato, para bajar su foto o archivo'''
        key = (str(chat), msg.id)
        self._msgs[key] = msg
        self._msgs.move_to_end(key)
        while len(self._msgs) > MESSAGES_KEPT:
            self._msgs.popitem(last=False)

    def resolve(self, url, limit):
        '''baja la imagen o el archivo de un enlace tgmedia:// o tgfile://
        (lo llama gui/qt6ui/media.py desde otro hilo)'''
        scheme, _sep, rest = url.partition('://')
        parts = rest.split('/')[1:]      # telegram/chat/mensaje/...
        if len(parts) < 2 or not parts[1].isdigit():
            raise ValueError('bad link')
        kind = 'full' if scheme == 'tgfile' else \
            (parts[2] if len(parts) > 2 else 'inline')
        if kind not in ('inline', 'thumb', 'anim', 'full'):
            raise ValueError('bad link')
        if self.loop is None or self.client is None or self._quitting:
            raise ValueError(_('not connected to Telegram'))
        future = asyncio.run_coroutine_threadsafe(
            self._fetch_media(parts[0], int(parts[1]), kind, limit),
            self.loop)
        return future.result(timeout=600)

    def _cache_path(self, chat, msg_id, kind):
        return os.path.join(self.session.config_dir.base_dir, MEDIA_DIR,
                            '%s_%d_%s' % (chat.replace('-', 'm'), msg_id,
                                          kind))

    @staticmethod
    def _read_cache(path):
        if os.path.exists(path):
            with open(path, 'rb') as handle:
                return handle.read()
        return None

    def _write_cache(self, path, data):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'wb') as handle:
                handle.write(data)
        except OSError as ex:
            log.info('could not keep %s: %s', path, ex)

    async def _get_message(self, chat, msg_id):
        msg = self._msgs.get((chat, msg_id))
        if msg is None:
            msg = await self.client.get_messages(int(chat), ids=msg_id)
            if msg is None:
                raise ValueError(_('the message is no longer there'))
            self._remember(chat, msg)
        return msg

    async def _fetch_media(self, chat, msg_id, kind, limit):
        '''bytes de la imagen (inline), miniatura (thumb), animación
        (anim: el video convertido a GIF con ffmpeg) o archivo completo'''
        if kind == 'full':
            msg = await self._get_message(chat, msg_id)
            size = getattr(getattr(msg, 'file', None), 'size', None) or 0
            if size > limit:
                raise ValueError(_('the file is too big (%s)') %
                                 size_text(size))
            data = await self.client.download_media(msg, file=bytes)
            if not data:
                raise ValueError(_('Telegram did not send the file'))
            return data

        path = self._cache_path(chat, msg_id, kind)
        data = self._read_cache(path)
        if data is not None:
            return data
        msg = await self._get_message(chat, msg_id)
        size = getattr(getattr(msg, 'file', None), 'size', None) or 0

        if kind == 'anim':
            if size <= MAX_ANIMATION_BYTES and shutil.which('ffmpeg'):
                data = await self._ffmpeg(
                    await self.client.download_media(msg, file=bytes),
                    ANIMATION_ARGS)
            if data is None:
                # sin ffmpeg (o no se pudo): la miniatura
                kind = 'thumb'
                path = self._cache_path(chat, msg_id, kind)
                data = self._read_cache(path)
                if data is not None:
                    return data

        if data is None and kind == 'thumb':
            data = await self.client.download_media(msg, file=bytes,
                                                    thumb=-1)
            if not data and size <= MAX_ANIMATION_BYTES:
                # sin miniatura (pasa con algunos GIF): el primer cuadro
                data = await self._ffmpeg(
                    await self.client.download_media(msg, file=bytes),
                    FRAME_ARGS)
        elif data is None:
            if size > limit:
                raise ValueError(_('the file is too big (%s)') %
                                 size_text(size))
            data = await self.client.download_media(msg, file=bytes)

        if not data:
            raise ValueError(_('Telegram did not send the file'))
        if len(data) > limit:
            raise ValueError(_('the file is too big (%s)') %
                             size_text(len(data)))
        self._write_cache(path, data)
        return data

    async def _ffmpeg(self, data, args):
        '''convierte un video con ffmpeg (si está instalado); devuelve los
        bytes resultantes o None'''
        exe = shutil.which('ffmpeg')
        if not exe or not data:
            return None
        # a un archivo y no por tubería: el MP4 puede traer su índice al
        # final y ffmpeg necesita poder ir y venir
        handle = tempfile.NamedTemporaryFile(suffix='.video', delete=False)
        try:
            handle.write(data)
            handle.close()
            proc = await asyncio.create_subprocess_exec(
                exe, '-hide_banner', '-loglevel', 'error', '-i', handle.name,
                *args, 'pipe:1', stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE)
            try:
                out, err = await asyncio.wait_for(proc.communicate(), 60)
            except asyncio.TimeoutError:
                proc.kill()
                return None
            if proc.returncode != 0 or not out:
                log.info('ffmpeg could not convert: %s',
                         (err or b'').decode('utf-8', 'replace')[-300:])
                return None
            return out
        except OSError as ex:
            log.info('ffmpeg: %s', ex)
            return None
        finally:
            try:
                os.unlink(handle.name)
            except OSError:
                pass

    def _handle_action_ft_invite(self, transfer):
        self._spawn(self._send_file(transfer))

    def _handle_action_ft_cancel(self, transfer):
        transfer.canceled = True

    async def _send_file(self, transfer):
        '''manda un archivo; las imágenes salen como foto de Telegram'''
        session = self.session
        cid = transfer.cid
        account = transfer.contact.account
        session.filetransfer_invitation(transfer, cid)
        path = transfer.completepath
        transfer.state = transfer.TRANSFERRING
        transfer.time_start = time.time()
        session.filetransfer_accepted(transfer)

        def progress(done, total):
            if getattr(transfer, 'canceled', False):
                raise _Canceled()
            transfer.size = total or transfer.size
            transfer.received_data = done
            session.filetransfer_progress(transfer)

        key = '\x00file'
        self._expect_echo(account, key)
        try:
            sent = await self.client.send_file(int(account), path,
                                               progress_callback=progress,
                                               reply_to=self._topic_reply(
                                                   account))
            self._sent(account, key, sent)
        except _Canceled:
            self._forget_echo(account, key)
            transfer.state = transfer.CANCELED
            session.filetransfer_canceled(transfer)
            return
        except Exception as ex:
            self._forget_echo(account, key)
            log.warning('could not send %s: %r', path, ex)
            transfer.state = transfer.FAILED
            session.filetransfer_canceled(transfer)
            reason = re.sub(r'\s*\(caused by [^)]*\)\s*$', '', str(ex))
            info = e3.Message(e3.Message.TYPE_INFO,
                              _('The file %s was not sent: %s') %
                              (transfer.filename,
                               reason or ex.__class__.__name__), account)
            session.conv_message(cid, account, info)
            return
        transfer.state = transfer.RECEIVED
        transfer.time_finished = time.time()
        transfer.received_data = transfer.size
        session.filetransfer_completed(transfer)
        # se muestra como los demás mensajes con foto o archivo
        self._remember(account, sent)
        text, media = describe(sent, account)
        own = self._message(text or transfer.filename,
                            session.account.account, own=True, media=media)
        self._track_receipt(account, own, sent.id)
        own.ref = 'tg:%s:%d' % (account, sent.id)
        self._emit(cid, account, own)
        e3.Logger.log_message(session, [account], own, True)

    def _handle_action_conversation_read(self, cid):
        for account in self.rconversations.get(cid, ()):
            # si se está trayendo su historial, al terminar se marca leído
            if account in self._unread and account not in self._loading:
                self._unread.discard(account)
                self._spawn(self._mark_read(account))

    async def _mark_read(self, account):
        self._unread.discard(account)
        topic = self._topic.get(account, GENERAL_TOPIC)
        if account in self._forums and topic != GENERAL_TOPIC:
            await self._mark_topic_read(account, topic)
            return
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

    @staticmethod
    def _echo_key(msg):
        '''cómo se reconoce el eco de lo que mandamos: el texto, o una
        marca de archivo más el texto que lo acompaña'''
        has_file = getattr(msg, 'web_preview', None) is None and \
            bool(getattr(msg, 'photo', None) or
                 getattr(msg, 'document', None))
        return ('\x00file' if has_file else '') + (msg.message or '')

    def _expect_echo(self, account, key):
        self._sending.setdefault(account, []).append((key, time.time()))

    def _forget_echo(self, account, key):
        items = self._sending.get(account, [])
        for index, (body, _stamp) in enumerate(items):
            if body == key:
                del items[index]
                return

    def _consume_sending(self, account, msg):
        '''True si msg es el eco de un mensaje que mandamos desde aquí'''
        if msg.id in self._sent_ids:
            self._sent_ids.discard(msg.id)
            return True
        key = self._echo_key(msg)
        now = time.time()
        items = [(body, stamp) for body, stamp in self._sending.get(
            account, []) if now - stamp < SENDING_TTL]
        self._sending[account] = items
        for index, (body, _stamp) in enumerate(items):
            if body == key:
                del items[index]
                return True
        return False

    def _handle_action_send_message(self, cid, message):
        if self.client is None or not self._logged_in:
            for account in self.rconversations.get(cid, ()):
                self._receipt(account, getattr(message, 'receipt_key', None),
                              'failed')
            return
        for account in self.rconversations.get(cid, ()):
            if message.type == e3.Message.TYPE_TYPING:
                if account in self._rooms or account == self._saved:
                    continue
                now = time.time()
                if now - self._last_typing.get(account, 0) < TYPING_EVERY:
                    continue
                self._last_typing[account] = now
                self._spawn(self._send_typing(account))
            elif message.type == e3.Message.TYPE_MESSAGE and message.body:
                self._expect_echo(account, message.body)
                self._spawn(self._send_text(cid, account, message))

    def _sent(self, account, key, sent):
        '''ya salió: si su eco todavía no llega, se reconocerá por su id'''
        items = self._sending.get(account, [])
        if any(body == key for body, _stamp in items) and \
                getattr(sent, 'id', None) is not None:
            self._forget_echo(account, key)
            self._sent_ids.add(sent.id)

    async def _send_text(self, cid, account, message):
        reply_to = self._ref_id(getattr(message, 'reply_to', None), account)
        if reply_to is None:
            reply_to = self._topic_reply(account)
        try:
            entities = formatting.telethon_entities(
                message.body, getattr(message, 'ranges', None))
            sent = await self.client.send_message(
                int(account), message.body, parse_mode=None,
                formatting_entities=entities or None, reply_to=reply_to)
            self._sent(account, message.body, sent)
        except Exception as ex:
            self._forget_echo(account, message.body)
            self._receipt(account, getattr(message, 'receipt_key', None),
                          'failed')
            log.warning('could not send to %s: %r', account, ex)
            reason = re.sub(r'\s*\(caused by [^)]*\)\s*$', '', str(ex))
            info = e3.Message(e3.Message.TYPE_INFO,
                              _('The message could not be sent: %s') %
                              (reason or ex.__class__.__name__), account)
            self.session.conv_message(cid, account, info)
            return
        self._last_typing.pop(account, None)
        key = getattr(message, 'receipt_key', None)
        if key is not None and getattr(sent, 'id', None) is not None:
            self._outbox_add(account, sent.id, key)
        e3.Logger.log_message(self.session, [account], message, True)
        await self._mark_read(account)

    # ------------------------------------------------------------------
    # respuestas y reenvíos

    @staticmethod
    def _ref_id(ref, chat=None):
        '''id de mensaje de un ref 'tg:chat:id' (si es de chat)'''
        if not ref or not ref.startswith('tg:'):
            return None
        try:
            _tg, ref_chat, msg_id = ref.rsplit(':', 2)
            if chat is not None and ref_chat != chat:
                return None
            return int(msg_id)
        except ValueError:
            return None

    async def _fetch_parents(self, chat, messages):
        '''los mensajes a los que responden estos y que no tenemos'''
        missing = set()
        for msg in messages:
            reply = getattr(msg, 'reply_to', None)
            parent = getattr(reply, 'reply_to_msg_id', None)
            if getattr(reply, 'forum_topic', False) and \
                    not getattr(reply, 'reply_to_top_id', None):
                continue
            if parent and not getattr(reply, 'reply_to_peer_id', None) and \
                    (chat, parent) not in self._msgs:
                missing.add(parent)
        if not missing:
            return
        try:
            found = await self.client.get_messages(int(chat),
                                                   ids=sorted(missing))
        except Exception as ex:
            log.debug('no replied messages in %s: %r', chat, ex)
            return
        for parent in found or ():
            if parent is not None:
                self._remember(chat, parent)

    def _author(self, chat, msg):
        '''quién escribió msg, para mostrarlo en una cita'''
        if getattr(msg, 'out', False):
            return self.session.contacts.me.nick
        if chat in self._rooms:
            return sender_name(msg, self._contact(chat).nick)
        contact = self.session.contacts.contacts.get(chat)
        return contact.display_name if contact is not None else chat

    async def _peer_name(self, peer):
        from telethon import utils
        try:
            account = str(utils.get_peer_id(peer))
        except Exception:
            return None
        contact = self.session.contacts.contacts.get(account)
        if contact is not None:
            return contact.display_name
        try:
            entity = await self.client.get_entity(peer)
        except Exception:
            return None
        if type(entity).__name__ == 'User':
            return display_name(entity)
        return getattr(entity, 'title', None)

    async def _add_extras(self, chat, msg, msgobj):
        '''ref, cita del mensaje al que responde y «Reenviado de ...»'''
        msgobj.ref = 'tg:%s:%d' % (chat, msg.id)
        msgobj.reactions = reactions_of(getattr(msg, 'reactions', None))
        # negrita, cursiva, spoiler, cita... (si el mensaje los trae)
        msgobj.html = formatting.message_html(msg, msgobj.body or '', chat) \
            if msgobj.body else None
        msgobj.quote = None
        msgobj.forwarded = None
        reply = getattr(msg, 'reply_to', None)
        parent_id = getattr(reply, 'reply_to_msg_id', None)
        if getattr(reply, 'forum_topic', False) and \
                not getattr(reply, 'reply_to_top_id', None):
            parent_id = None    # solo dice en qué tema va, no responde
        if parent_id:
            quote_text = getattr(reply, 'quote_text', None)
            parent = None
            if not getattr(reply, 'reply_to_peer_id', None):
                parent = self._msgs.get((chat, parent_id))
                if parent is None:
                    try:
                        parent = await self.client.get_messages(
                            int(chat), ids=parent_id)
                    except Exception:
                        parent = None
                    if parent is not None:
                        self._remember(chat, parent)
            if parent is not None:
                text = quote_text or message_text(parent) or ''
                msgobj.quote = (self._author(chat, parent), short_text(text))
            elif quote_text:
                msgobj.quote = ('', short_text(quote_text))
            else:
                msgobj.quote = ('', _('(message not available)'))
        forward = getattr(msg, 'fwd_from', None)
        if forward is not None:
            name = getattr(forward, 'from_name', None)
            if not name and getattr(forward, 'from_id', None) is not None:
                name = await self._peer_name(forward.from_id)
            if not name and getattr(forward, 'saved_from_peer', None):
                name = await self._peer_name(forward.saved_from_peer)
            msgobj.forwarded = name or _('someone')

    # ------------------------------------------------------------------
    # grupos con temas

    def get_topics(self, room):
        if room not in self._forums:
            return None
        return [dict(topic) for topic in self._topics.get(room, [])]

    def current_topic(self, room):
        return self._topic.get(room, GENERAL_TOPIC)

    def _topic_title(self, room, topic):
        for item in self._topics.get(room, []):
            if item['id'] == topic:
                return item['title']
        return _('General') if topic == GENERAL_TOPIC else _('Topic')

    def _topic_reply(self, room):
        '''a qué responder para que el mensaje vaya en el tema que se ve'''
        if room in self._forums:
            topic = self._topic.get(room, GENERAL_TOPIC)
            if topic != GENERAL_TOPIC:
                return topic
        return None

    def _emit_topics(self, room):
        self.session.room_topics(room, self.get_topics(room),
                                 self.current_topic(room))

    async def _load_topics(self, room):
        from telethon import functions, types
        try:
            peer = await self.client.get_input_entity(int(room))
            result = await self.client(
                functions.messages.GetForumTopicsRequest(
                    peer=peer, offset_date=None, offset_id=0,
                    offset_topic=0, limit=100))
        except Exception as ex:
            log.info('no topics for %s: %r', room, ex)
            return
        topics = []
        for topic in getattr(result, 'topics', []):
            if not isinstance(topic, types.ForumTopic) or \
                    getattr(topic, 'hidden', False) and \
                    topic.id != GENERAL_TOPIC:
                continue
            topics.append({'id': topic.id, 'title': topic.title,
                           'unread': topic.unread_count or 0,
                           'pinned': bool(topic.pinned),
                           'closed': bool(topic.closed)})
        if not any(item['id'] == GENERAL_TOPIC for item in topics):
            topics.insert(0, {'id': GENERAL_TOPIC, 'title': _('General'),
                              'unread': 0, 'pinned': True, 'closed': False})
        # fijados primero; los demás como los ordena Telegram (por el
        # último mensaje)
        topics.sort(key=lambda item: not item['pinned'])
        current = self._topic.get(room, GENERAL_TOPIC)
        for item in topics:
            if item['id'] == current:
                item['unread'] = 0    # se está leyendo
        self._topics[room] = topics
        self._emit_topics(room)

    def _count_topic_unread(self, room, topic):
        for item in self._topics.get(room, []):
            if item['id'] == topic:
                item['unread'] += 1
                self._emit_topics(room)
                return

    async def _mark_topic_read(self, room, topic):
        from telethon import functions
        try:
            last = await self.client.get_messages(int(room), limit=1,
                                                  reply_to=topic)
            if last:
                await self.client(functions.messages.ReadDiscussionRequest(
                    peer=await self.client.get_input_entity(int(room)),
                    msg_id=topic, read_max_id=last[0].id))
        except Exception as ex:
            log.debug('could not mark topic %s read: %r', topic, ex)

    def _handle_action_room_topic(self, room, topic):
        if room not in self._forums:
            return
        self._topic[room] = topic
        for item in self._topics.get(room, []):
            if item['id'] == topic:
                item['unread'] = 0
        self._emit_topics(room)

    # ------------------------------------------------------------------
    # borrar mensajes

    # ------------------------------------------------------------------
    # información del contacto

    def last_seen_text(self, account):
        '''«en línea», «últ. vez hoy a las 14:32»...; vacío en grupos'''
        if account in self._rooms or account == self._saved or \
                account not in self.session.contacts.contacts:
            return ''
        if self._contact(account).status == e3.status.ONLINE:
            return _('online')
        return _('last seen %s') % last_seen(self._last_seen.get(account))

    def contact_details(self, account):
        '''renglones de la ventana de información: [(etiqueta, valor)]'''
        if account in self._rooms:
            entity = self._rooms[account]
            rows = []
            if getattr(entity, 'username', None):
                rows.append((_('Link'), 't.me/' + entity.username))
            count = getattr(entity, 'participants_count', None)
            if count:
                rows.append((_('Members'), str(count)))
            return rows
        user = self._users.get(account)
        rows = []
        if getattr(user, 'username', None):
            rows.append((_('Username'), '@' + user.username))
        phone = getattr(user, 'phone', None)
        rows.append((_('Phone'), '+' + phone if phone else
                     _('Not visible')))
        if account != self._saved:
            if self._contact(account).status == e3.status.ONLINE:
                seen = _('Online now')
            else:
                seen = last_seen(self._last_seen.get(account))
            rows.append((_('Last seen'), seen))
        return rows

    # ------------------------------------------------------------------
    # reacciones

    def available_reactions(self):
        return list(self._reactions or DEFAULT_REACTIONS)

    async def _load_reactions(self):
        '''los emojis con que se puede reaccionar sin Premium'''
        from telethon import functions, types
        try:
            result = await self.client(
                functions.messages.GetAvailableReactionsRequest(hash=0))
        except Exception as ex:
            log.debug('no available reactions: %r', ex)
            return
        reactions = []
        for item in getattr(result, 'reactions', None) or ():
            if isinstance(item, types.AvailableReaction) and \
                    not item.inactive and not item.premium:
                reactions.append(item.reaction)
        if reactions:
            self._reactions = reactions

    def _emit_reactions(self, chat, msg_id, reactions):
        if chat not in self.conversations:
            return
        self.session.message_reactions(chat, 'tg:%s:%d' % (chat, msg_id),
                                       reactions_of(reactions) or [])

    async def _on_edited(self, event):
        '''un mensaje cambió (en los chats con una persona, las reacciones
        llegan así)'''
        msg = event.message
        self._emit_reactions(str(event.chat_id), msg.id,
                             getattr(msg, 'reactions', None))

    def _handle_action_react_message(self, account, ref, emoji):
        self._spawn(self._react(account, ref, emoji))

    async def _react(self, account, ref, emoji):
        from telethon import functions, types
        msg_id = self._ref_id(ref, account)
        if msg_id is None:
            return
        try:
            result = await self.client(functions.messages.SendReactionRequest(
                peer=await self.client.get_input_entity(int(account)),
                msg_id=msg_id,
                reaction=[types.ReactionEmoji(emoticon=emoji)] if emoji
                else []))
        except Exception as ex:
            if type(ex).__name__ == 'MessageNotModifiedError':
                # la reacción ya estaba puesta: pasa cuando se corta la
                # conexión justo después de mandarla y Telethon la reenvía
                # al reconectar. No es un error: se muestran las reacciones
                # que tiene el mensaje ahora.
                log.debug('reaction in %s was already there', account)
                await self._refresh_reactions(account, msg_id)
                return
            reason = re.sub(r'\s*\(caused by [^)]*\)\s*$', '', str(ex))
            log.info('could not react in %s: %r', account, ex)
            cid = self.conversations.get(account)
            if cid is not None:
                text = _('Could not react to the message: %s') % (
                    reason or ex.__class__.__name__)
                self.session.conv_message(cid, account, e3.Message(
                    e3.Message.TYPE_INFO, text, account))
            return
        # la respuesta trae el mensaje con sus reacciones: en grupos como
        # UpdateMessageReactions; en los chats con una persona, como el
        # mensaje editado. Si no viene, se vuelve a pedir el mensaje.
        for update in getattr(result, 'updates', None) or ():
            if isinstance(update, types.UpdateMessageReactions) and \
                    update.msg_id == msg_id:
                self._emit_reactions(account, msg_id, update.reactions)
                return
            if isinstance(update, (types.UpdateEditMessage,
                                   types.UpdateEditChannelMessage)) and \
                    getattr(update.message, 'id', None) == msg_id:
                self._emit_reactions(account, msg_id, getattr(
                    update.message, 'reactions', None))
                return
        await self._refresh_reactions(account, msg_id)

    async def _refresh_reactions(self, account, msg_id):
        '''vuelve a pedir un mensaje para mostrar sus reacciones'''
        try:
            msg = await self.client.get_messages(int(account), ids=msg_id)
        except Exception as ex:
            log.debug('no reactions for %s/%s: %r', account, msg_id, ex)
            return
        if msg is not None:
            self._emit_reactions(account, msg_id,
                                 getattr(msg, 'reactions', None))

    def delete_options(self, account, all_own):
        from telethon.tl import types
        if account == self._saved:
            return ['me']
        entity = self._rooms.get(account)
        if entity is None:
            return ['me', 'all']     # chat con una persona
        rights = getattr(entity, 'admin_rights', None)
        admin = bool(getattr(entity, 'creator', False) or
                     getattr(rights, 'delete_messages', False))
        if isinstance(entity, types.Channel):
            # en supergrupos y canales lo borrado se borra para todos
            return ['all'] if (all_own or admin) else []
        return ['me', 'all'] if (all_own or admin) else ['me']

    def _handle_action_delete_messages(self, account, refs, revoke):
        self._spawn(self._delete_messages(account, refs, revoke))

    async def _delete_messages(self, account, refs, revoke):
        refs = [ref for ref in refs if self._ref_id(ref, account)]
        ids = [self._ref_id(ref, account) for ref in refs]
        if not ids:
            return
        try:
            await self.client.delete_messages(int(account), ids,
                                              revoke=bool(revoke))
        except Exception as ex:
            reason = re.sub(r'\s*\(caused by [^)]*\)\s*$', '', str(ex))
            log.info('could not delete %s in %s: %r', ids, account, ex)
            self.session.messages_deleted(
                account, [], reason or ex.__class__.__name__)
            return
        self.session.messages_deleted(account, refs, '')

    async def _on_deleted(self, event):
        '''alguien (o nosotros desde otro dispositivo) borró mensajes.
        Telegram solo dice de qué chat en supergrupos y canales; en lo demás
        los números de mensaje son de toda la cuenta, así que se buscan en
        los chats abiertos que no son supergrupos ni canales.'''
        ids = list(getattr(event, 'deleted_ids', None) or [])
        if not ids:
            return
        chat = getattr(event, 'chat_id', None)
        if chat is not None:
            accounts = [str(chat)]
        else:
            accounts = [account for account in self.conversations
                        if not account.startswith('-100')]
        for account in accounts:
            if account in self.conversations:
                self.session.messages_deleted(
                    account, ['tg:%s:%d' % (account, msg_id)
                              for msg_id in ids], '')

    def _handle_action_forward_message(self, ref, target, cid):
        self._spawn(self._forward(ref, target, cid))

    async def _forward(self, ref, target, cid):
        try:
            _tg, chat, msg_id = ref.rsplit(':', 2)
            msg_id = int(msg_id)
        except (AttributeError, ValueError):
            return
        origin = self.rconversations.get(cid, [chat])[0] if cid else chat
        name = self._contact(target).display_name \
            if target != self._saved else _('Saved Messages')
        try:
            sent = await self.client.forward_messages(
                int(target), msg_id, from_peer=int(chat))
        except Exception as ex:
            reason = re.sub(r'\s*\(caused by [^)]*\)\s*$', '', str(ex))
            text = _('The message could not be forwarded to %s: %s') % (
                name, reason or ex.__class__.__name__)
        else:
            sent = sent if isinstance(sent, list) else [sent]
            if target not in self.conversations:
                # no se abre su ventana por esto (llegará al abrirla)
                for item in sent:
                    if getattr(item, 'id', None) is not None:
                        self._sent_ids.add(item.id)
            text = _('Message forwarded to %s') % name
        if cid is not None:
            info = e3.Message(e3.Message.TYPE_INFO, text, origin)
            self.session.conv_message(cid, origin, info)

    # ------------------------------------------------------------------
    # palomitas: una = llegó a Telegram, dos = lo leyeron

    def _receipt(self, chat, key, state, msg_id=None):
        cid = self.conversations.get(chat)
        if key is not None and cid is not None:
            ref = 'tg:%s:%d' % (chat, msg_id) if msg_id else None
            self.session.message_receipt(cid, key, state, ref)

    def _outbox_add(self, chat, msg_id, key):
        '''un mensaje nuestro ya en Telegram: leído o en espera'''
        if chat == self._saved:
            # notas propias: sin palomitas
            self._receipt(chat, key, None, msg_id)
            return None
        if msg_id <= self._read_outbox.get(chat, 0):
            self._receipt(chat, key, 'read', msg_id)
            return 'read'
        self._outbox.setdefault(chat, []).append((msg_id, key))
        self._receipt(chat, key, 'sent', msg_id)
        return 'sent'

    def _track_receipt(self, chat, msgobj, msg_id):
        '''palomitas para un mensaje nuestro que se va a mostrar'''
        if chat == self._saved or msg_id is None:
            return
        key = 'tg:%s:%d' % (chat, msg_id)
        msgobj.receipt_key = key
        if msg_id <= self._read_outbox.get(chat, 0):
            msgobj.receipt = 'read'
        else:
            msgobj.receipt = 'sent'
            items = self._outbox.setdefault(chat, [])
            if (msg_id, key) not in items:
                items.append((msg_id, key))

    async def _ensure_read_outbox(self, chat, force=False):
        '''hasta dónde leyeron en un chat (al abrir su ventana se pregunta
        otra vez, por si se perdió algún aviso)'''
        if chat == self._saved or (chat in self._read_outbox and not force):
            return
        await self._refresh_read_outbox([chat])

    async def _refresh_read_outbox(self, chats):
        from telethon import functions, types
        peers = []
        for chat in chats:
            try:
                peer = await self.client.get_input_entity(int(chat))
                peers.append(types.InputDialogPeer(peer=peer))
            except Exception as ex:
                log.debug('no peer for %s: %r', chat, ex)
        if not peers:
            return
        try:
            result = await self.client(
                functions.messages.GetPeerDialogsRequest(peers=peers))
        except Exception as ex:
            log.debug('no read state for %s: %r', chats, ex)
            return
        from telethon import utils
        for dialog in getattr(result, 'dialogs', []):
            chat = str(utils.get_peer_id(dialog.peer))
            self._apply_read(chat, dialog.read_outbox_max_id or 0)

    async def _poll_statuses(self):
        '''Telegram no siempre avisa cuando un contacto se conecta (p. ej.
        si acaba de agregarnos): cada minuto se piden los estados de la
        agenda, como hacen las apps de Telegram'''
        while not self._quitting:
            await asyncio.sleep(STATUS_POLL)
            if self._logged_in:
                await self._refresh_statuses()

    async def _poll_profiles(self):
        while not self._quitting:
            await asyncio.sleep(PROFILE_POLL)
            if self._logged_in:
                await self._refresh_profiles()

    async def _refresh_profiles(self):
        '''vuelve a pedir la agenda: nombres y fotos nuevas'''
        from telethon import functions
        try:
            result = await self.client(
                functions.contacts.GetContactsRequest(hash=0))
        except Exception as ex:
            log.debug('no contacts: %r', ex)
            return
        users = [user for user in getattr(result, 'users', [])
                 if user.id != self._me_id and
                 not getattr(user, 'deleted', False)]
        now = time.time()
        for user in users:
            self._profile_checked[str(user.id)] = now
            self._update_user(user)
        await self._load_photos(users)

    def _update_user(self, user):
        account = str(user.id)
        is_new = account not in self.session.contacts.contacts
        contact, old_nick = self._add_user(user)
        if is_new:
            self.session.contact_add_succeed(account)
        elif old_nick != contact.nick:
            self.session.contact_attr_changed(account, 'nick', old_nick)

    def _check_profile(self, account):
        '''datos frescos de una persona sin foto (en segundo plano y no
        muy seguido): al agregarnos puede empezar a dejarnos verla'''
        contact = self.session.contacts.contacts.get(account)
        if contact is None or account == self._saved or \
                account in self._rooms:
            return
        avatars = self.session.caches.get_avatar_cache(account)
        if 'last' in avatars:
            return
        now = time.time()
        if now - self._profile_checked.get(account, 0) < PROFILE_RETRY:
            return
        self._profile_checked[account] = now
        self._spawn(self._fetch_profile(account))

    async def _fetch_profile(self, account):
        from telethon import functions
        try:
            users = await self.client(functions.users.GetUsersRequest(
                id=[int(account)]))
        except Exception as ex:
            log.debug('no profile for %s: %r', account, ex)
            return
        users = [user for user in users or ()
                 if type(user).__name__ == 'User']
        for user in users:
            self._update_user(user)
        await self._load_photos(users)

    async def _refresh_statuses(self):
        from telethon import functions
        try:
            statuses = await self.client(
                functions.contacts.GetStatusesRequest())
        except Exception as ex:
            log.debug('no contact statuses: %r', ex)
            return
        seen = set()
        for item in statuses or ():
            account = str(item.user_id)
            seen.add(account)
            self._assumed_online.pop(account, None)
            self._set_user_status(account, item.status)
        # a quien no está en la agenda se le supuso «en línea» porque nos
        # escribió: pasado un rato, desconectado
        from telethon.tl import types
        now = time.time()
        for account, until in list(self._assumed_online.items()):
            if account not in seen and until < now:
                del self._assumed_online[account]
                # se le vio cuando escribió (se supuso en línea 5 minutos)
                self._set_user_status(account, types.UserStatusOffline(
                    was_online=datetime.datetime.fromtimestamp(
                        until - 5 * 60, datetime.timezone.utc)))

    async def _poll_receipts(self):
        '''cada tanto, en las conversaciones abiertas con mensajes nuestros
        sin leer, se pregunta si ya los leyeron (por si no llega el aviso)'''
        while not self._quitting:
            await asyncio.sleep(RECEIPT_POLL)
            chats = [chat for chat, items in self._outbox.items()
                     if items and chat in self.conversations]
            if chats and self._logged_in:
                await self._refresh_read_outbox(chats[:50])

    def _apply_read(self, chat, max_id):
        '''leyeron nuestros mensajes de chat hasta max_id'''
        if max_id <= self._read_outbox.get(chat, 0):
            return
        self._read_outbox[chat] = max_id
        pending = self._outbox.get(chat, [])
        still = []
        for msg_id, key in pending:
            if msg_id <= max_id:
                self._receipt(chat, key, 'read')
            else:
                still.append((msg_id, key))
        if len(still) != len(pending):
            log.info('telegram: messages read in %s up to %d', chat, max_id)
        self._outbox[chat] = still

    async def _on_outbox_read(self, event):
        self._apply_read(str(event.chat_id), event.max_id or 0)

    async def _on_raw_update(self, update):
        from telethon import utils
        from telethon.tl import types
        if isinstance(update, types.UpdateMessageReactions):
            chat = str(utils.get_peer_id(update.peer))
            self._emit_reactions(chat, update.msg_id, update.reactions)
            return
        if isinstance(update, types.UpdateReadHistoryOutbox):
            chat = str(utils.get_peer_id(update.peer))
        elif isinstance(update, types.UpdateReadChannelOutbox):
            chat = str(utils.get_peer_id(types.PeerChannel(
                update.channel_id)))
        else:
            return
        self._apply_read(chat, update.max_id or 0)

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

    # ------------------------------------------------------------------
    # agenda: agregar y quitar contactos

    def _handle_action_add_contact(self, account, name='', message=''):
        self._spawn(self._add_contact(account, name, message))

    def _add_failed(self, account, reason):
        log.info('could not add %s: %s', account, reason)
        self.session.contact_add_failed(account, reason)

    async def _add_contact(self, account, name, message=''):
        from telethon import functions, types
        phone = normalize_phone(account)
        username = None if phone else normalize_username(account)
        name = ' '.join((name or '').split())
        first, last = self.split_name(name) if name else ('', '')
        try:
            if phone:
                result = await self.client(
                    functions.contacts.ImportContactsRequest(contacts=[
                        types.InputPhoneContact(
                            client_id=int(time.time() * 1000) % 2 ** 31,
                            phone=phone, first_name=first or phone,
                            last_name=last)]))
                users = list(getattr(result, 'users', []))
                if not users:
                    self._add_failed(account, _('that number does not use '
                                                'Telegram (or does not let '
                                                'others find it by number)'))
                    return
                user = users[0]
            elif username:
                try:
                    found = await self.client(
                        functions.contacts.ResolveUsernameRequest(
                            username=username))
                except Exception:
                    self._add_failed(account, _('there is no Telegram user '
                                                'with that name'))
                    return
                users = [user for user in getattr(found, 'users', [])
                         if type(user).__name__ == 'User']
                if not users:
                    self._add_failed(account, _('that name is a group or a '
                                                'channel, not a person'))
                    return
                user = users[0]
                if not first:
                    first = user.first_name or username
                    last = user.last_name or ''
                await self.client(functions.contacts.AddContactRequest(
                    id=user,
                    first_name=first, last_name=last, phone='',
                    add_phone_privacy_exception=False))
            else:
                self._add_failed(account, _('it is not a phone number or a '
                                            '@username'))
                return
        except Exception as ex:
            reason = re.sub(r'\s*\(caused by [^)]*\)\s*$', '', str(ex))
            self._add_failed(account, reason or ex.__class__.__name__)
            return

        contact_id = str(user.id)
        if contact_id == str(self._me_id):
            return
        contact, old_nick = self._add_user(user)
        if first:
            contact.nick = ' '.join(part for part in (first, last) if part)
        # siempre: si ya estaba (p. ej. se había quitado de la lista en esta
        # sesión), así vuelve a aparecer
        self.session.contact_add_succeed(contact_id)
        if old_nick != contact.nick:
            self.session.contact_attr_changed(contact_id, 'nick', old_nick)
        self._spawn(self._load_photos([user]))
        self._spawn(self._refresh_statuses())
        if message:
            # el primer mensaje: con él, Telegram le ofrece agregarnos
            await self._send_first_message(contact_id, message)

    async def _send_first_message(self, account, text):
        self._expect_echo(account, text)
        try:
            sent = await self.client.send_message(int(account), text,
                                                  parse_mode=None)
            self._sent(account, text, sent)
        except Exception as ex:
            self._forget_echo(account, text)
            reason = re.sub(r'\s*\(caused by [^)]*\)\s*$', '', str(ex))
            self._add_failed(account, _('the contact was saved, but the '
                                        'message was not sent: %s') %
                             (reason or ex.__class__.__name__))
            return
        msgobj = e3.Message(e3.Message.TYPE_MESSAGE, text,
                            self.session.account.account)
        e3.Logger.log_message(self.session, [account], msgobj, True)

    def _handle_action_remove_contact(self, account):
        self._spawn(self._remove_contact(account))

    async def _remove_contact(self, account):
        '''la quita de la agenda de Telegram (la conversación queda)'''
        from telethon import functions
        if account in self._rooms or account == self._saved:
            return
        try:
            await self.client(functions.contacts.DeleteContactsRequest(
                id=[int(account)]))
        except Exception as ex:
            log.warning('could not remove %s: %r', account, ex)
            self.session.contact_remove_failed(account)
            return
        self._users.pop(account, None)
        self.session.contact_remove_succeed(account)

    def _handle_action_set_nick(self, nick):
        self._spawn(self._set_name(nick))

    @staticmethod
    def split_name(nick):
        '''el nick va completo en el nombre de Telegram (así se ve igual en
        todos lados); si no cabe en 64 caracteres, lo que sobra va al
        apellido, cortando en un espacio'''
        nick = ' '.join((nick or '').split())
        if len(nick) <= NAME_LIMIT:
            return nick, ''
        cut = nick.rfind(' ', 0, NAME_LIMIT + 1)
        if cut <= 0:
            cut = NAME_LIMIT
        return nick[:cut].strip(), nick[cut:].strip()[:NAME_LIMIT]

    async def _set_name(self, nick):
        from telethon import functions
        me = self.session.contacts.me
        old = me.nick
        first, last = self.split_name(nick)
        if not first:
            # Telegram exige un nombre: se deja el que había
            self.session.nick_change_succeed(old)
            return
        try:
            await self.client(functions.account.UpdateProfileRequest(
                first_name=first, last_name=last))
        except Exception as ex:
            log.warning('could not change the name: %r', ex)
            self.session.nick_change_succeed(old)
            return
        me.nick = ' '.join(part for part in (first, last) if part)
        self.session.nick_change_succeed(me.nick)
        log_account = e3.Logger.Account.from_contact(me)
        self.session.log('nick change', me.status, me.nick, log_account)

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

    # --- grupos nuevos ---

    def group_candidates(self):
        result = []
        for account, user in list(self._users.items()):
            if account == self._saved or getattr(user, 'bot', False) or \
                    getattr(user, 'deleted', False):
                continue
            contact = self.session.contacts.contacts.get(account)
            name = (contact.nick if contact is not None else '') or account
            result.append((account, name))
        result.sort(key=lambda item: item[1].lstrip('@').lower())
        return result

    def _handle_action_create_group(self, title, accounts, photo):
        self._spawn(self._create_group(title, accounts, photo))

    async def _create_group(self, title, accounts, photo):
        from telethon import functions, types
        users = []
        for account in accounts:
            try:
                users.append(await self.client.get_input_entity(
                    int(account)))
            except Exception as ex:
                log.info('could not find %s for the group: %r', account, ex)
        missing = []
        try:
            if users:
                # grupo normal, como el «Nuevo grupo» de Telegram (él solo
                # lo convierte en supergrupo cuando hace falta)
                result = await self.client(functions.messages.CreateChatRequest(
                    users=users, title=title))
                updates = getattr(result, 'updates', result)
                for item in getattr(result, 'missing_invitees', None) or ():
                    account = str(getattr(item, 'user_id', ''))
                    contact = self.session.contacts.contacts.get(account)
                    missing.append(contact.nick if contact is not None
                                   else account)
            else:
                # sin nadie todavía: Telegram pide un supergrupo
                updates = await self.client(
                    functions.channels.CreateChannelRequest(
                        title=title, about='', megagroup=True))
        except Exception as ex:
            log.info('could not create the group %r: %r', title, ex)
            self.session.group_created(None, str(ex), [])
            return
        chats = getattr(updates, 'chats', None) or []
        if not chats:
            self.session.group_created(None, _('Telegram did not return the '
                                               'new group'), [])
            return
        chat = chats[0]
        room = self._room_account(chat)
        self._add_room(chat, listed=False)
        if photo and await self._set_group_photo(chat, photo):
            try:
                with open(photo, 'rb') as handle:
                    self._store_avatar(room, handle.read())
            except OSError:
                pass
        self._list_in_group(self._contact(room), rooms_group(), notify=True)
        self.session.contact_add_succeed(room)
        self.session.group_created(room, '', missing)

    async def _set_group_photo(self, chat, path):
        from telethon import functions, types
        try:
            uploaded = await self.client.upload_file(path)
            photo = types.InputChatUploadedPhoto(file=uploaded)
            if isinstance(chat, types.Channel):
                await self.client(functions.channels.EditPhotoRequest(
                    channel=chat, photo=photo))
            else:
                await self.client(functions.messages.EditChatPhotoRequest(
                    chat_id=chat.id, photo=photo))
        except Exception as ex:
            log.info('could not set the group photo: %r', ex)
            return False
        return True

    # --- llamadas ---

    async def _start_calls(self):
        from e3.telegram import calls
        if not calls.available():
            return
        manager = calls.Calls(self)
        if await manager.start():
            self.calls = manager
            self.session.calls_ready()

    def calls_available(self):
        return self.calls is not None

    def call_info(self, account):
        '''datos de la llamada con account, o None si no hay'''
        if self.calls is None:
            return None
        return self.calls.current.get(account)

    def call_frame(self, account):
        '''(ancho, alto, I420, número) del último cuadro de video que
        llegó en la llamada con account, o None'''
        if self.calls is None:
            return None
        return self.calls.last_frame(account)

    # --- videochats de grupo ---

    def my_id(self):
        return self._me_id

    def display_name(self, account):
        '''nombre de una persona para el videochat'''
        if str(account) == str(self._me_id):
            return _('You')
        contact = self.session.contacts.contacts.get(str(account))
        if contact is not None and contact.nick and \
                contact.nick != str(account):
            return contact.nick
        name = self._names.get(str(account))
        return name or str(account)

    async def load_names(self, ids):
        '''busca los nombres de quienes no conocemos (participantes de un
        videochat que no están en la lista)'''
        for uid in ids:
            account = str(uid)
            if account in self._names or account == str(self._me_id) or \
                    account in self.session.contacts.contacts:
                continue
            try:
                entity = await self.client.get_entity(int(uid))
            except Exception:
                self._names[account] = account
                continue
            name = ' '.join(part for part in (
                getattr(entity, 'first_name', None),
                getattr(entity, 'last_name', None)) if part) or \
                getattr(entity, 'title', None) or \
                ('@' + entity.username if getattr(entity, 'username', None)
                 else account)
            self._names[account] = name

    def can_manage_calls(self, room):
        '''si podemos iniciar (y terminar) el videochat de room'''
        entity = self._rooms.get(room)
        if entity is None:
            return False
        if getattr(entity, 'creator', False):
            return True
        rights = getattr(entity, 'admin_rights', None)
        return bool(rights is not None and getattr(rights, 'manage_call',
                                                   False))

    def supports_group_call(self, room):
        entity = self._rooms.get(room)
        return entity is not None and not getattr(entity, 'broadcast', False)

    def group_call_status(self, room):
        '''(hay videochat, cuántos están) según lo último que se supo'''
        return self._group_calls.get(room, (False, 0))

    async def _input_group_call(self, room):
        from telethon import functions, types
        entity = self._rooms.get(room)
        if entity is None:
            return None
        if isinstance(entity, types.Channel):
            full = await self.client(functions.channels.GetFullChannelRequest(
                channel=entity))
        else:
            full = await self.client(functions.messages.GetFullChatRequest(
                chat_id=entity.id))
        return getattr(full.full_chat, 'call', None)

    async def _check_group_call(self, room):
        from telethon import functions
        try:
            call = await self._input_group_call(room)
            count = 0
            if call is not None:
                result = await self.client(functions.phone.GetGroupCallRequest(
                    call=call, limit=1))
                count = getattr(result.call, 'participants_count', 0) or 0
        except Exception as ex:
            log.debug('group call of %s: %r', room, ex)
            return
        self._set_group_call(room, call is not None, count)

    def _set_group_call(self, room, active, count):
        if self._group_calls.get(room) == (active, count):
            return
        self._group_calls[room] = (active, count)
        self.session.group_call_changed(room, active, count)

    async def _on_group_call_update(self, update):
        '''alguien inició, terminó o cambió el videochat de un grupo'''
        chat_id = getattr(update, 'chat_id', None)
        if chat_id is None:
            peer = getattr(update, 'peer', None)
            chat_id = getattr(peer, 'channel_id', None) or \
                getattr(peer, 'chat_id', None)
        room = None
        for candidate in ('-100%s' % chat_id, '-%s' % chat_id):
            if candidate in self._rooms:
                room = candidate
                break
        if room is None:
            return
        call = update.call
        if type(call).__name__ == 'GroupCallDiscarded':
            self._set_group_call(room, False, 0)
        else:
            self._set_group_call(room, True,
                                 getattr(call, 'participants_count', 0) or 0)

    async def discard_group_call(self, room):
        from telethon import functions
        try:
            call = await self._input_group_call(room)
            if call is not None:
                await self.client(functions.phone.DiscardGroupCallRequest(
                    call=call))
        except Exception as ex:
            log.info('could not end the video chat of %s: %r', room, ex)

    def group_call_frames(self, room):
        if self.calls is None:
            return {}
        return self.calls.group_frames(room)

    def _handle_action_call_video(self, account, video):
        if self.calls is not None:
            self._spawn(self.calls.group_video(account, video))

    def _handle_action_call_end_all(self, room):
        if self.calls is not None:
            self._spawn(self.calls.group_end(room))

    def _handle_action_group_call_check(self, room):
        if self._logged_in:
            self._spawn(self._check_group_call(room))

    def _handle_action_call_start(self, account, video):
        if self.calls is None:
            self.session.call_state(account, 'ended', {
                'reason': 'failed', 'duration': 0, 'video': video,
                'outgoing': True, 'error': _('Calls are not available')})
            return
        self._spawn(self.calls.call(account, video))

    def _handle_action_call_answer(self, account, video):
        if self.calls is not None:
            self._spawn(self.calls.answer(account, video))

    def _handle_action_call_hangup(self, account):
        if self.calls is not None:
            self._spawn(self.calls.hangup(account))

    def _handle_action_call_mute(self, account, muted):
        if self.calls is not None:
            self._spawn(self.calls.mute(account, muted))

    def _handle_action_quit(self):
        self._stop()
        e3.base.Worker._handle_action_quit(self)
