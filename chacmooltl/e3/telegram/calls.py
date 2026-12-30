# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Llamadas de voz y de video de Telegram (uno a uno).

Usa py-tgcalls (NTgCalls, WebRTC), que es opcional: si no está instalado,
Chac Mool TL funciona igual pero sin llamadas. Todo corre en el bucle de
asyncio del worker de Telegram.

En Linux el micrófono se lee con ffmpeg desde PulseAudio/PipeWire (la
captura propia de NTgCalls metía clicks en lo que oye el otro); el sonido
que llega va a las bocinas con NTgCalls, y el video recibido se guarda como
el último cuadro, que la ventana de la llamada va pidiendo.

Estados que se avisan con el evento call_state(cuenta, estado, datos):
'outgoing' (llamando), 'incoming' (nos llaman), 'active' (en llamada),
'ended' (terminó; datos['reason']: 'hangup', 'declined', 'busy',
'missed', 'no-answer', 'failed'; datos['duration'] en segundos).
'''

import asyncio
import logging
import os
import shlex
import shutil
import sys
import threading
import time

log = logging.getLogger('telegram.calls')

ANSWER_TIMEOUT = 45          # segundos que suena una llamada nuestra
SAMPLE_RATE = 48000          # el micrófono, en mono (los micrófonos lo son)
CHANNELS = 1


def available():
    '''si se pueden hacer llamadas (py-tgcalls instalado)'''
    try:
        import pytgcalls  # noqa: F401
        import ntgcalls  # noqa: F401
    except Exception:
        return False
    return True


class Calls(object):
    '''las llamadas de una sesión de Telegram'''

    def __init__(self, worker):
        self.worker = worker
        self.client = worker.client
        self.calls = None
        self.started = False
        self.current = {}        # cuenta -> datos de la llamada
        self._incoming_video = {}
        self._frame_lock = threading.Lock()
        self._frames = {}        # cuenta -> (ancho, alto, bytes, número)
        self._group_frames = {}  # grupo -> {persona: (ancho, alto, ...)}
        self._ssrc = {}          # grupo -> {ssrc del video: persona}

    # --- arranque ---

    async def start(self):
        try:
            from pytgcalls import PyTgCalls, filters
            from pytgcalls.types import ChatUpdate, Device, Direction
            from telethon import events
            from telethon.tl import types
        except Exception as ex:
            log.info('calls not available: %r', ex)
            return False
        try:
            self.calls = PyTgCalls(self.client)
            await self.calls.start()
        except Exception as ex:
            log.warning('could not start calls: %r', ex)
            self.calls = None
            return False

        @self.calls.on_update(filters.chat_update(
            ChatUpdate.Status.INCOMING_CALL))
        async def _incoming(_client, update):
            await self._on_incoming(update.chat_id)

        @self.calls.on_update(filters.chat_update(
            ChatUpdate.Status.LEFT_CALL))
        async def _left(_client, update):
            account = str(update.chat_id)
            if self.current.get(account, {}).get('group'):
                closed = bool(update.status &
                              ChatUpdate.Status.CLOSED_VOICE_CHAT)
                kicked = bool(update.status & ChatUpdate.Status.KICKED)
                self._ended(account, 'closed' if closed else
                            'kicked' if kicked else 'left')
                return
            busy = bool(update.status & ChatUpdate.Status.BUSY_CALL)
            self._ended(account, 'busy' if busy else None)

        @self.calls.on_update(filters.call_participant())
        async def _participant(_client, update):
            await self._on_participant(update)

        @self.calls.on_update(filters.stream_frame(Direction.INCOMING,
                                                   Device.CAMERA))
        async def _frames(_client, update):
            self._on_frames(update)

        # si la llamada que llega es de video (py-tgcalls no lo dice)
        self.client.add_event_handler(
            self._on_phone_call, events.Raw(types=[types.UpdatePhoneCall]))
        self.started = True
        return True

    async def _on_phone_call(self, update):
        call = update.phone_call
        if type(call).__name__ == 'PhoneCallRequested':
            self._incoming_video[str(call.admin_id)] = bool(
                getattr(call, 'video', False))

    # --- dispositivos ---

    def _chosen(self, kind):
        '''el aparato elegido en Preferencias, si está conectado (None: el
        primero disponible)'''
        from e3.telegram import devices
        try:
            return devices.chosen(self.worker.session.config, kind)
        except Exception as ex:
            log.info('could not check the chosen %s: %r', kind, ex)
            return None

    @staticmethod
    def _pick(items, wanted):
        '''de la lista de NTgCalls, el elegido (por su metadata) o el
        primero'''
        if wanted:
            for item in items:
                if getattr(item, 'metadata', None) == wanted:
                    return item
        return items[0] if items else None

    def _camera_stream(self, preview):
        '''la cámara leída con ffmpeg (Linux), que además deja en preview
        la foto chica para la ventana; None si no se puede (entonces la
        lee NTgCalls, sin vista propia)'''
        from ntgcalls import MediaSource
        from pytgcalls.types.raw import VideoParameters, VideoStream
        from e3.telegram import camera
        relay = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             'mic_relay.py')
        python = self._python()
        if os.name != 'posix' or not shutil.which('ffmpeg') or \
                not python or not os.path.exists(relay):
            return None
        from e3.telegram import devices
        device = self._chosen(devices.CAMERA) or camera.find_camera()
        if device is None:
            return None
        command, width, height, fps = camera.command(device, preview)
        command = [python, '-I', relay, '--frames',
                   str(width * height * 3 // 2)] + command
        return VideoStream(MediaSource.SHELL,
                           ' '.join(shlex.quote(part) for part in command),
                           VideoParameters(width, height, fps))

    def _preview_path(self, account):
        import tempfile
        base = os.environ.get('XDG_RUNTIME_DIR') or tempfile.gettempdir()
        return os.path.join(base, 'chacmooltl-camara-%d-%s.jpg'
                            % (os.getpid(), account))

    def _stream(self, video, preview=None):
        from ntgcalls import MediaSource
        from pytgcalls import MediaDevices
        from pytgcalls.types import MediaStream
        from pytgcalls.types.raw import AudioParameters, AudioStream, Stream

        audio = AudioParameters(SAMPLE_RATE, CHANNELS)
        camera_stream = None
        if video and preview:
            camera_stream = self._camera_stream(preview)
        if video and camera_stream is None:
            try:
                cameras = list(MediaDevices.camera_devices())
            except Exception as ex:
                log.info('no cameras: %r', ex)
                cameras = []
            if cameras:
                from e3.telegram import devices
                device = self._pick(cameras, self._chosen(devices.CAMERA))
                camera_stream = MediaStream(
                    device, audio_flags=MediaStream.Flags.IGNORE).camera
        from e3.telegram import devices
        if os.name == 'posix' and shutil.which('ffmpeg'):
            source = self._chosen(devices.MICROPHONE) or 'default'
            command = ['ffmpeg', '-hide_banner', '-loglevel', 'error',
                       '-fflags', 'nobuffer', '-probesize', '32',
                       '-analyzeduration', '0', '-f', 'pulse',
                       '-fragment_size',
                       str(SAMPLE_RATE // 50 * 2 * CHANNELS),
                       '-i', source, '-f', 's16le', '-ac', str(CHANNELS),
                       '-ar', str(SAMPLE_RATE), '-flush_packets', '1',
                       'pipe:1']
            # por el puente, que tira lo viejo: mientras la llamada suena
            # nadie lee el micrófono, y eso se oía después con retraso
            relay = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 'mic_relay.py')
            python = self._python()
            if python and os.path.exists(relay):
                command = [python, '-I', relay] + command
            microphone = AudioStream(
                MediaSource.SHELL,
                ' '.join(shlex.quote(part) for part in command), audio)
            return Stream(microphone=microphone, camera=camera_stream)
        # Windows (o sin ffmpeg): la captura de NTgCalls
        microphones = list(MediaDevices.microphone_devices())
        if not microphones:
            raise RuntimeError(_('No microphone was found'))
        microphone = self._pick(microphones,
                                self._chosen(devices.MICROPHONE))
        stream = MediaStream(microphone, audio_parameters=audio,
                             video_flags=MediaStream.Flags.IGNORE)
        return Stream(microphone=stream.microphone, camera=camera_stream)

    @staticmethod
    def _python():
        '''nombre de este Python para el comando del micrófono. NTgCalls
        busca el programa en el PATH y no acepta rutas completas
        («/usr/bin/python3» da «No existe el archivo»); None si este
        Python no se encuentra así'''
        here = os.path.realpath(sys.executable or '')
        for name in (os.path.basename(sys.executable or ''), 'python3'):
            found = shutil.which(name) if name else None
            if found and os.path.realpath(found) == here:
                return name
        return None

    def _record(self, video):
        from pytgcalls import MediaDevices
        from pytgcalls.types import RecordStream
        from pytgcalls.types.raw import AudioParameters
        relay = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             'mic_relay.py')
        python = self._python()
        from e3.telegram import devices
        if os.name == 'posix' and shutil.which('ffmpeg') and python and \
                os.path.exists(relay):
            sink = self._chosen(devices.SPEAKER) or 'default'
            # el sonido que llega lo toca ffmpeg con un búfer chico: con
            # las bocinas de NTgCalls se oía con 3 o 4 segundos de retraso
            from ntgcalls import MediaSource
            from pytgcalls.types.raw import AudioStream, Stream
            rate, channels = SAMPLE_RATE, 2
            command = [python, '-I', relay, '--play',
                       str(rate // 50 * 2 * channels),
                       'ffmpeg', '-hide_banner', '-loglevel', 'error',
                       '-fflags', 'nobuffer', '-probesize', '32',
                       '-analyzeduration', '0', '-f', 's16le',
                       '-ar', str(rate), '-ac', str(channels), '-i', 'pipe:0',
                       '-f', 'pulse', '-buffer_duration', '60',
                       '-name', 'Chac Mool TL', '-stream_name',
                       'Telegram', sink]
            speaker = AudioStream(
                MediaSource.SHELL,
                ' '.join(shlex.quote(part) for part in command),
                AudioParameters(rate, channels))
            record = RecordStream(camera=bool(video))
            return Stream(microphone=speaker, camera=record.camera)
        speakers = list(MediaDevices.speaker_devices())
        if not speakers:
            raise RuntimeError(_('No speakers were found'))
        return RecordStream(audio=self._pick(speakers,
                                             self._chosen(devices.SPEAKER)),
                            audio_parameters=AudioParameters(SAMPLE_RATE, 2),
                            camera=bool(video))

    async def _start_record(self, account):
        '''el sonido del otro a las bocinas, y su video si manda'''
        try:
            await self.calls.record(int(account), self._record(True))
        except Exception as ex:
            log.info('record with camera failed (%r), audio only', ex)
            await self.calls.record(int(account), self._record(False))

    # --- llamar, contestar, colgar ---

    def _emit(self, account, state, **data):
        info = dict(self.current.get(account, {}))
        info.update(data)
        self.worker.session.call_state(account, state, info)

    async def call(self, account, video):
        from pytgcalls.types import CallConfig
        if not self.started:
            self._emit(account, 'ended', reason='failed',
                       error=_('Calls are not available'))
            return
        if self.current:
            return               # ya hay una llamada
        if account.startswith('-'):
            await self.group_join(account, video)
            return
        preview = self._preview_path(account) if video else None
        self.current[account] = {'video': bool(video), 'outgoing': True,
                                 'start': None, 'preview': preview}
        self._emit(account, 'outgoing')
        try:
            # en otro hilo: revisar la cámara con ffmpeg tarda un poco
            stream = await asyncio.get_running_loop().run_in_executor(
                None, self._stream, video, preview)
            await self.calls.play(int(account), stream,
                                  CallConfig(timeout=ANSWER_TIMEOUT))
            if account not in self.current:
                await self._discard(account)    # colgamos mientras sonaba
                return
            self.current[account]['start'] = time.time()
            self._emit(account, 'active')
            await self._start_record(account)
        except Exception as ex:
            name = type(ex).__name__
            reason = {'CallDeclined': 'declined', 'CallBusy': 'busy',
                      'TimedOutAnswer': 'no-answer',
                      'TimeoutError': 'no-answer'}.get(name, 'failed')
            log.info('call to %s failed: %r', account, ex)
            self._ended(account, reason, str(ex) if reason == 'failed'
                        else None)
            await self._discard(account)
            return

    async def _on_incoming(self, chat_id):
        account = str(chat_id)
        if self.current:
            # ya estamos en otra llamada: Telegram le dice «ocupado»
            await self._discard(account)
            return
        await asyncio.sleep(0.2)     # que llegue el aviso de si es video
        self.current[account] = {
            'video': self._incoming_video.pop(account, False),
            'outgoing': False, 'start': None}
        self._emit(account, 'incoming')

    async def answer(self, account, video):
        if account not in self.current:
            return
        preview = self._preview_path(account) if video else None
        self.current[account]['video'] = bool(video)
        self.current[account]['preview'] = preview
        try:
            stream = await asyncio.get_running_loop().run_in_executor(
                None, self._stream, video, preview)
            await self.calls.play(int(account), stream)
            if account not in self.current:
                await self._discard(account)
                return
            self.current[account]['start'] = time.time()
            self._emit(account, 'active')
            await self._start_record(account)
        except Exception as ex:
            log.info('could not answer %s: %r', account, ex)
            self._ended(account, 'failed', str(ex))
            await self._discard(account)

    async def hangup(self, account):
        info = self.current.get(account)
        if info is None:
            return
        if info.get('group'):
            reason = 'left'
        else:
            reason = 'hangup' if info.get('start') else (
                'declined' if not info.get('outgoing') else 'hangup')
        self._ended(account, reason)
        await self._discard(account)

    async def _discard(self, account):
        try:
            await self.calls.leave_call(int(account))
        except Exception as ex:
            log.debug('leave_call %s: %r', account, ex)

    async def mute(self, account, muted):
        if account not in self.current:
            return
        try:
            if muted:
                await self.calls.mute(int(account))
            else:
                await self.calls.unmute(int(account))
        except Exception as ex:
            log.debug('mute %s: %r', account, ex)
            return
        self.current[account]['muted'] = bool(muted)
        self._emit(account, 'active')

    def _ended(self, account, reason, error=None):
        info = self.current.pop(account, None)
        if info is None:
            return
        if reason is None:
            # colgó el otro, o no contestamos a tiempo
            reason = 'hangup' if info.get('start') else (
                'missed' if not info.get('outgoing') else 'declined')
        duration = int(time.time() - info['start']) if info.get('start') \
            else 0
        with self._frame_lock:
            self._frames.pop(account, None)
            self._group_frames.pop(account, None)
        if info.get('preview'):
            self._remove_preview(info['preview'])
            # ffmpeg puede escribir una vez más antes de cerrarse
            try:
                asyncio.get_running_loop().call_later(
                    3, self._remove_preview, info['preview'])
            except RuntimeError:
                pass
        data = dict(info, reason=reason, duration=duration)
        if error:
            data['error'] = error
        self.worker.session.call_state(account, 'ended', data)

    # --- videochats de grupo ---

    async def group_join(self, room, video):
        '''entra al videochat del grupo room (lo inicia si no hay y somos
        administradores)'''
        from pytgcalls.types import GroupCallConfig
        preview = self._preview_path(room) if video else None
        self.current[room] = {'group': True, 'video': bool(video),
                              'outgoing': True, 'start': None,
                              'preview': preview, 'muted': False,
                              'participants': [],
                              'admin': self.worker.can_manage_calls(room)}
        self._emit(room, 'outgoing')
        try:
            stream = await asyncio.get_running_loop().run_in_executor(
                None, self._stream, video, preview)
            await self.calls.play(int(room), stream, GroupCallConfig(
                auto_start=self.current[room]['admin']))
            if room not in self.current:
                await self._discard(room)
                return
            self.current[room]['start'] = time.time()
            self._emit(room, 'active')
            await self._start_record(room)
            await self._load_participants(room)
        except Exception as ex:
            name = type(ex).__name__
            log.info('could not join the video chat of %s: %r', room, ex)
            if name == 'NoActiveGroupCall':
                self._ended(room, 'failed', _(
                    'There is no video chat in this group. Only its '
                    'admins can start one.'))
            else:
                self._ended(room, 'failed', str(ex))
            await self._discard(room)

    async def group_video(self, room, video):
        '''prende o apaga nuestra cámara en el videochat'''
        info = self.current.get(room)
        if info is None or not info.get('group') or \
                bool(info.get('video')) == bool(video):
            return
        preview = self._preview_path(room) if video else None
        try:
            stream = await asyncio.get_running_loop().run_in_executor(
                None, self._stream, video, preview)
            await self.calls.play(int(room), stream)
        except Exception as ex:
            log.info('could not change the camera in %s: %r', room, ex)
            self._emit(room, 'active')        # la ventana vuelve a como estaba
            return
        if info.get('preview') and not video:
            self._remove_preview(info['preview'])
        info['video'] = bool(video)
        info['preview'] = preview
        if info.get('muted'):
            # un micrófono nuevo empieza abierto
            try:
                await self.calls.mute(int(room))
            except Exception:
                pass
        self._emit(room, 'active')

    async def group_end(self, room):
        '''termina el videochat para todos (administradores)'''
        await self.worker.discard_group_call(room)
        await self.hangup(room)

    def _participant_info(self, room, item):
        account = str(item.user_id)
        return {'account': account,
                'name': self.worker.display_name(account),
                'muted': bool(item.muted),
                'video': bool(item.video_camera or item.video),
                'screen': bool(item.screen_sharing),
                'hand': bool(item.raised_hand),
                'me': account == str(self.worker.my_id())}

    def _remember_sources(self, room, item):
        info = getattr(item, 'video_info', None)
        sources = self._ssrc.setdefault(room, {})
        for group in getattr(info, 'sources', None) or ():
            for ssrc in getattr(group, 'ssrcs', None) or ():
                sources[ssrc] = str(item.user_id)

    async def _load_participants(self, room):
        try:
            items = await self.calls.get_participants(int(room)) or []
        except Exception as ex:
            log.debug('participants of %s: %r', room, ex)
            return
        info = self.current.get(room)
        if info is None:
            return
        await self.worker.load_names([item.user_id for item in items])
        for item in items:
            self._remember_sources(room, item)
        info['participants'] = [self._participant_info(room, item)
                                for item in items]
        self._emit(room, 'active')

    async def _on_participant(self, update):
        from pytgcalls.types import GroupCallParticipant
        room = str(update.chat_id)
        info = self.current.get(room)
        if info is None or not info.get('group'):
            return
        item = update.participant
        account = str(item.user_id)
        await self.worker.load_names([item.user_id])
        self._remember_sources(room, item)
        people = [p for p in info.get('participants', [])
                  if p['account'] != account]
        gone = update.action & (GroupCallParticipant.Action.LEFT |
                                GroupCallParticipant.Action.KICKED)
        if not gone:
            people.append(self._participant_info(room, item))
        else:
            with self._frame_lock:
                self._group_frames.get(room, {}).pop(account, None)
        info['participants'] = people
        self._emit(room, 'active')

    def group_frames(self, room):
        '''{persona: (ancho, alto, I420, número)} del videochat'''
        with self._frame_lock:
            return dict(self._group_frames.get(room, {}))

    @staticmethod
    def _remove_preview(path):
        try:
            os.remove(path)
        except OSError:
            pass

    # --- video recibido ---

    def _on_frames(self, update):
        account = str(update.chat_id)
        if self.current.get(account, {}).get('group'):
            sources = self._ssrc.get(account, {})
            with self._frame_lock:
                frames = self._group_frames.setdefault(account, {})
                for frame in update.frames:
                    who = sources.get(frame.ssrc)
                    if who is None:
                        continue
                    number = frames.get(who, (0, 0, b'', 0))[3] + 1
                    frames[who] = (frame.info.width, frame.info.height,
                                   frame.frame, number)
            return
        for frame in update.frames:
            with self._frame_lock:
                number = self._frames.get(account, (0, 0, b'', 0))[3] + 1
                self._frames[account] = (frame.info.width,
                                         frame.info.height,
                                         frame.frame, number)

    def last_frame(self, account):
        '''(ancho, alto, bytes I420, número) del último cuadro recibido'''
        with self._frame_lock:
            return self._frames.get(account)

    async def stop(self):
        for account in list(self.current):
            await self.hangup(account)
