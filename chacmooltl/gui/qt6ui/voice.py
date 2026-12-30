# -*- coding: utf-8 -*-
'''Mensajes de voz (y audios) que se tocan dentro de la conversación, sin
abrir otro programa. El archivo se baja una vez (queda en una carpeta
temporal mientras el programa está abierto) y se toca:

- Linux: con ffmpeg directo a PulseAudio/PipeWire; si no hay ffmpeg, con
  pw-play o paplay (las dos leen Ogg/Opus).
- Windows: ffmpeg lo pasa a WAV y lo toca winsound.

Solo suena uno a la vez: tocar otro (o el mismo otra vez) detiene el que
sonaba. La señal changed avisa a las conversaciones para que cambien el
botón de «Reproducir» a «Detener» y al revés.'''

import atexit
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import wave

from PySide6.QtCore import QObject, QTimer, Signal

import mainloop

from . import media

log = logging.getLogger('gui.qt6ui.voice')

PREFIX = 'tgplay:'
AUDIO_EXTENSIONS = ('.oga', '.ogg', '.opus', '.mp3', '.m4a', '.aac',
                    '.wav', '.flac')
LIMIT = 64 * 1024 * 1024
IS_WINDOWS = os.name == 'nt'


def is_audio_link(url):
    '''True si el enlace tgfile:// es de un audio que se puede tocar'''
    name = url.split('?', 1)[0].lower()
    return name.startswith('tgfile://') and name.endswith(AUDIO_EXTENSIONS)


def link_key(url):
    '''lo que distingue a un audio: telegram/chat/mensaje (el nombre puede
    llegar con o sin %-codificar, según por dónde pasó el enlace)'''
    rest = (url or '').split('://', 1)[-1]
    return '/'.join(rest.split('/')[:3])


class VoicePlayer(QObject):
    '''toca un audio a la vez; changed(enlace) avisa qué suena ('' nada)
    y failed(mensaje) si no se pudo'''

    changed = Signal(str)
    failed = Signal(str)

    def __init__(self):
        QObject.__init__(self)
        self.current = ''         # enlace tgfile:// que suena (o se baja)
        self.loading = False
        self._files = {}          # enlace -> archivo ya bajado
        self._folder = None
        self._proc = None
        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._check)
        self._ends_in = 0         # Windows: cuántos ms dura el WAV
        self._serial = 0
        self._path = None
        self._with_ffmpeg = False
        atexit.register(self._cleanup)

    # --- lo que usan las conversaciones ---

    def toggle(self, url):
        '''toca url; si ya sonaba, lo detiene'''
        if self.is_current(url):
            self.stop()
            return
        self.stop()
        self.current = url
        self._serial += 1
        serial = self._serial
        path = self._files.get(link_key(url))
        if path and os.path.exists(path):
            self._start(path)
            return
        self.loading = True
        self.changed.emit(url)
        deliver = mainloop.hold(self._downloaded)

        def work():
            try:
                data = media.download(url, LIMIT)
                deliver(serial, url, self._store(url, data), None)
            except Exception as ex:
                log.info('could not download %s: %s', url, ex)
                deliver(serial, url, None, str(ex) or type(ex).__name__)

        threading.Thread(target=work, daemon=True).start()

    def is_current(self, url):
        return bool(self.current) and link_key(url) == link_key(self.current)

    def stop(self):
        was = self.current
        self.current = ''
        self.loading = False
        self._timer.stop()
        if self._proc is not None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=2)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None
        if IS_WINDOWS:
            try:
                import winsound
                winsound.PlaySound(None, 0)
            except Exception:
                pass
        if was:
            self.changed.emit('')

    # --- por dentro ---

    def _store(self, url, data):
        if self._folder is None:
            self._folder = tempfile.mkdtemp(prefix='chacmooltl-voz-')
        name = url.rstrip('/').rsplit('/', 1)[-1]
        ext = os.path.splitext(name)[1].lower() or '.oga'
        path = os.path.join(self._folder, '%d%s' % (len(self._files), ext))
        with open(path, 'wb') as handle:
            handle.write(data)
        return path

    def _downloaded(self, serial, url, path, error):
        if path:
            self._files[link_key(url)] = path
        if serial != self._serial or not self.is_current(url):
            return     # mientras se bajaba se pidió otro (o se detuvo)
        self.loading = False
        if path is None:
            self.current = ''
            self.changed.emit('')
            self.failed.emit(error)
            return
        self._start(path)

    def _start(self, path):
        self.loading = False
        try:
            if IS_WINDOWS:
                self._start_windows(path)
            else:
                self._start_posix(path)
        except Exception as ex:
            log.info('could not play %s: %s', path, ex)
            self.current = ''
            self.changed.emit('')
            self.failed.emit(str(ex) or type(ex).__name__)
            return
        self._timer.start()
        self.changed.emit(self.current)

    def _start_posix(self, path, use_ffmpeg=True):
        self._path = path
        self._with_ffmpeg = False
        ffmpeg = shutil.which('ffmpeg') if use_ffmpeg else None
        if ffmpeg:
            self._with_ffmpeg = True
            command = [ffmpeg, '-nostdin', '-hide_banner', '-loglevel',
                       'error', '-i', path, '-f', 'pulse', '-name',
                       'Chac Mool TL', '-stream_name', 'Voice message',
                       'default']
        else:
            for name in ('pw-play', 'paplay'):
                player = shutil.which(name)
                if player:
                    command = [player, path]
                    break
            else:
                raise RuntimeError(_('ffmpeg is needed to play audio'))
        self._proc = subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                      stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL)

    def _start_windows(self, path):
        import winsound
        wav = path + '.wav'
        if not os.path.exists(wav):
            ffmpeg = shutil.which('ffmpeg')
            if not ffmpeg:
                raise RuntimeError(_('ffmpeg is needed to play audio'))
            subprocess.run([ffmpeg, '-nostdin', '-hide_banner', '-loglevel',
                            'error', '-y', '-i', path, '-ac', '2', '-ar',
                            '48000', wav], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=60,
                           creationflags=getattr(subprocess,
                                                 'CREATE_NO_WINDOW', 0),
                           check=True)
        with wave.open(wav, 'rb') as handle:
            self._ends_in = int(handle.getnframes() * 1000 /
                                max(handle.getframerate(), 1)) + 300
        winsound.PlaySound(wav, winsound.SND_FILENAME | winsound.SND_ASYNC)

    def _check(self):
        '''¿ya terminó?'''
        if IS_WINDOWS:
            self._ends_in -= self._timer.interval()
            done = self._ends_in <= 0
        else:
            code = None if self._proc is None else self._proc.poll()
            done = self._proc is None or code is not None
            if done and code and self._with_ffmpeg:
                # este ffmpeg no sabe tocar en PulseAudio: con pw-play o
                # paplay, si hay
                self._proc = None
                try:
                    self._start_posix(self._path, use_ffmpeg=False)
                    return
                except Exception as ex:
                    log.info('could not play %s: %s', self._path, ex)
                    self.stop()
                    self.failed.emit(_('ffmpeg could not play it'))
                    return
        if done:
            self._proc = None
            self.stop()

    def _cleanup(self):
        # al salir: sin señales (la interfaz ya puede no estar)
        if self._proc is not None:
            try:
                self._proc.kill()
            except Exception:
                pass
        if self._folder:
            shutil.rmtree(self._folder, ignore_errors=True)


_player = None


def player():
    global _player
    if _player is None:
        _player = VoicePlayer()
    return _player
