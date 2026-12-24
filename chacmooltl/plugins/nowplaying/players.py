# -*- coding: utf-8 -*-
'''Find out what music is playing right now.

Linux: MPRIS (the D-Bus interface that Spotify, VLC, Audacious, Rhythmbox,
Firefox, Chrome and most players publish), read with Gio, so dbus-python
is not needed.

Windows: the system media controls (the same list that shows up next to the
volume flyout), read by a small hidden PowerShell process; this covers
Spotify, Chrome, Edge, Firefox, foobar2000 2.x, MusicBee and the Windows
media player. Winamp and VLC 3 do not use them, so their window titles are
read too.

Every source returns a list of Track.'''

import base64
import json
import logging
import os
import re
import subprocess
import threading

log = logging.getLogger('nowplaying')

TRACK_NO = re.compile(r'^\d{1,3}\s*[-.]\s+')
FILE_EXT = re.compile(
    r'\.(mp3|flac|ogg|oga|opus|m4a|aac|wav|wma|mp4|mkv|avi|webm|mov)$', re.I)


class Track(object):
    '''what one player is doing'''

    def __init__(self, player, name, playing, artist, title):
        self.player = player      # short id used to choose a player
        self.name = name          # friendly name of the player
        self.playing = playing
        self.artist = (artist or '').strip()
        self.title = FILE_EXT.sub('', (title or '').strip())
        if not self.artist:
            # "04 - Canción": el número de pista no es el artista
            self.title = TRACK_NO.sub('', self.title) or self.title
        if not self.artist and ' - ' in self.title:
            # "Artista - Canción" en un solo campo
            self.artist, self.title = [part.strip() for part in
                                       self.title.split(' - ', 1)]

    def media(self):
        '''(artist, title) or None if there is nothing to show'''
        if not self.title and not self.artist:
            return None
        return (self.artist, self.title)

    def __repr__(self):
        return '<Track %s %s %r %r>' % (self.player,
            'playing' if self.playing else 'idle', self.artist, self.title)


# nombres conocidos: lo que aparece en el identificador -> (id, nombre)
KNOWN = [
    ('spotify', 'spotify', 'Spotify'),
    ('msedge', 'edge', 'Microsoft Edge'),
    ('chromium', 'chromium', 'Chromium'),
    ('chrome', 'chrome', 'Google Chrome'),
    ('308046b0af4a39cb', 'firefox', 'Firefox'),
    ('f0dc299d809b9700', 'firefox', 'Firefox'),
    ('6f193ccc56814779', 'firefox', 'Firefox'),
    ('firefox', 'firefox', 'Firefox'),
    ('foobar2000', 'foobar2000', 'foobar2000'),
    ('musicbee', 'musicbee', 'MusicBee'),
    ('zunemusic', 'wmp', 'Reproductor multimedia'),
    ('wmplayer', 'wmp', 'Windows Media Player'),
    ('vlc', 'vlc', 'VLC'),
    ('audacious', 'audacious', 'Audacious'),
    ('rhythmbox', 'rhythmbox', 'Rhythmbox'),
    ('clementine', 'clementine', 'Clementine'),
    ('strawberry', 'strawberry', 'Strawberry'),
    ('elisa', 'elisa', 'Elisa'),
    ('lollypop', 'lollypop', 'Lollypop'),
    ('aimp', 'aimp', 'AIMP'),
    ('winamp', 'winamp', 'Winamp'),
]


def player_id(raw):
    '''turn a bus name or an app id into a short, stable id'''
    low = (raw or '').lower()
    for key, short, name in KNOWN:
        if key in low:
            return short, name
    short = low
    if short.endswith('.exe'):
        short = short[:-4]
    short = short.split('!')[0].split('_')[0]
    short = short.split('.')[-1] if '.' in short else short
    short = short or 'desconocido'
    return short, raw or short


def matches(track, wanted):
    '''True if the track comes from the player the user chose'''
    wanted = (wanted or '').strip().lower()
    if not wanted:
        return True
    return wanted == track.player or wanted in track.player or \
        wanted in track.name.lower()


# --------------------------------------------------------------- Linux ----

class MprisSource(object):
    '''players on the D-Bus session bus'''

    PREFIX = 'org.mpris.MediaPlayer2.'

    def __init__(self):
        from gi.repository import Gio, GLib
        self.Gio = Gio
        self.GLib = GLib
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

    def _call(self, name, path, iface, method, args, reply):
        GLib = self.GLib
        result = self.bus.call_sync(name, path, iface, method, args,
            GLib.VariantType(reply), self.Gio.DBusCallFlags.NONE, 700, None)
        return result.unpack()

    def tracks(self):
        GLib = self.GLib
        names = self._call('org.freedesktop.DBus', '/org/freedesktop/DBus',
                           'org.freedesktop.DBus', 'ListNames', None,
                           '(as)')[0]
        found = []
        for bus_name in sorted(names):
            if not bus_name.startswith(self.PREFIX):
                continue
            raw = bus_name[len(self.PREFIX):].split('.instance')[0]
            short, name = player_id(raw)
            try:
                props = self._call(bus_name, '/org/mpris/MediaPlayer2',
                    'org.freedesktop.DBus.Properties', 'GetAll',
                    GLib.Variant('(s)', ('org.mpris.MediaPlayer2.Player',)),
                    '(a{sv})')[0]
            except Exception as ex:
                log.debug('%s did not answer: %s', bus_name, ex)
                continue
            meta = props.get('Metadata') or {}
            artist = meta.get('xesam:artist') or ''
            if isinstance(artist, (list, tuple)):
                artist = ', '.join(a for a in artist if a)
            found.append(Track(short, name,
                               props.get('PlaybackStatus') == 'Playing',
                               artist, meta.get('xesam:title') or ''))
        return found

    def close(self):
        pass


# ------------------------------------------------------------- Windows ----

SMTC_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
try {
  Add-Type -AssemblyName System.Runtime.WindowsRuntime
  $asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
      $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
      $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
  function Await($op, [Type]$type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($op))
    [void]$task.Wait(-1)
    $task.Result
  }
  $mgrType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]
  $propType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties,Windows.Media.Control,ContentType=WindowsRuntime]
  $mgr = Await ($mgrType::RequestAsync()) ($mgrType)
} catch {
  [Console]::Error.WriteLine("init: " + $_)
  exit 1
}
$ErrorActionPreference = 'Continue'
$parent = __PARENT__
while ($true) {
  if (-not (Get-Process -Id $parent -ErrorAction SilentlyContinue)) { break }
  $out = New-Object System.Collections.ArrayList
  foreach ($s in $mgr.GetSessions()) {
    try {
      $p = Await ($s.TryGetMediaPropertiesAsync()) ($propType)
      [void]$out.Add(@{
        app = [string]$s.SourceAppUserModelId
        status = $s.GetPlaybackInfo().PlaybackStatus.ToString()
        artist = [string]$p.Artist
        title = [string]$p.Title })
    } catch { }
  }
  [Console]::Out.WriteLine((ConvertTo-Json -Compress -InputObject @($out)))
  [Console]::Out.Flush()
  Start-Sleep -Seconds 2
}
'''

CREATE_NO_WINDOW = 0x08000000

VLC_TITLE = re.compile(r'^(.+?) - (VLC media player|Reproductor multimedia VLC)$')
WINAMP_TITLE = re.compile(r'^\d+\.\s*(.+?)\s+-\s+Winamp(?:\s*\[(.+)\])?$')


class WindowsSource(object):
    '''system media controls + window titles'''

    def __init__(self):
        self._smtc = []
        self._lock = threading.Lock()
        self._proc = None
        self._start_helper()

    def _start_helper(self):
        script = SMTC_SCRIPT.replace('__PARENT__', str(os.getpid()))
        encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
        windir = os.environ.get('SystemRoot', r'C:\Windows')
        exe = os.path.join(windir, 'System32', 'WindowsPowerShell', 'v1.0',
                           'powershell.exe')
        if not os.path.exists(exe):
            exe = 'powershell.exe'
        try:
            self._proc = subprocess.Popen(
                [exe, '-NoLogo', '-NoProfile', '-NonInteractive',
                 '-ExecutionPolicy', 'Bypass', '-EncodedCommand', encoded],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, creationflags=CREATE_NO_WINDOW)
        except Exception as ex:
            log.warning('could not start the media helper: %s', ex)
            return
        threading.Thread(target=self._read, name='nowplaying-smtc',
                         daemon=True).start()
        threading.Thread(target=self._read_errors, name='nowplaying-err',
                         daemon=True).start()

    def _read(self):
        for raw in self._proc.stdout:
            line = raw.decode('utf-8', 'replace').strip().lstrip('\ufeff')
            if not line:
                continue
            try:
                items = json.loads(line)
            except ValueError:
                log.debug('media helper said: %s', line)
                continue
            if isinstance(items, dict):
                items = [items]
            tracks = []
            for item in items or ():
                short, name = player_id(item.get('app'))
                tracks.append(Track(short, name,
                                    item.get('status') == 'Playing',
                                    item.get('artist'), item.get('title')))
            with self._lock:
                self._smtc = tracks
        log.info('media helper finished')

    def _read_errors(self):
        for raw in self._proc.stderr:
            line = raw.decode('utf-8', 'replace').strip()
            if line:
                log.warning('media helper: %s', line)

    def _window_titles(self):
        '''(class, title) of every visible top level window'''
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        found = []

        def callback(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if not length:
                return True
            title = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, title, length + 1)
            klass = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, klass, 256)
            found.append((klass.value, title.value))
            return True

        proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND,
                                  wintypes.LPARAM)(callback)
        user32.EnumWindows(proc, 0)
        return found

    def _title_tracks(self):
        tracks = []
        try:
            windows = self._window_titles()
        except Exception as ex:
            log.debug('could not read window titles: %s', ex)
            return tracks
        for klass, title in windows:
            if klass == 'Winamp v1.x':
                match = WINAMP_TITLE.match(title)
                if match:
                    # "[Pausado]" / "[Detenido]": no está sonando
                    tracks.append(Track('winamp', 'Winamp',
                                        not match.group(2), '',
                                        match.group(1)))
                continue
            match = VLC_TITLE.match(title)
            if match:
                tracks.append(Track('vlc', 'VLC', True, '',
                                    match.group(1)))
        return tracks

    def tracks(self):
        with self._lock:
            found = list(self._smtc)
        players = set(track.player for track in found)
        for track in self._title_tracks():
            if track.player not in players:
                found.append(track)
        return found

    def close(self):
        if self._proc is not None and self._proc.poll() is None:
            try:
                self._proc.kill()
            except Exception:
                pass
        self._proc = None


def make_source():
    '''the right source for this system, or None'''
    try:
        if os.name == 'nt':
            return WindowsSource()
        return MprisSource()
    except Exception as ex:
        log.warning('cannot look for players: %s', ex)
        return None


def choose(tracks, wanted):
    '''the track to show, or None'''
    for track in tracks:
        if track.playing and matches(track, wanted) and track.media():
            return track
    return None
