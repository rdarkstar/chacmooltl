# -*- coding: utf-8 -*-
'''Cuánto tiempo lleva el usuario sin usar el teclado ni el ratón.

    Windows   GetLastInputInfo (user32)
    X11       extensión MIT-SCREEN-SAVER (libXss), como Xfce, MATE, Cinnamon
    Wayland   GNOME: org.gnome.Mutter.IdleMonitor por D-Bus;
              otros: org.freedesktop.ScreenSaver.GetSessionIdleTime, si el
              escritorio lo implementa (KDE en Wayland no lo hace)

IdleTime().seconds() devuelve los segundos, o None si no se puede saber.'''

import ctypes
import ctypes.util
import logging
import os

log = logging.getLogger('e3.common.idletime')


class _Windows(object):
    name = 'Windows'

    def __init__(self):
        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [('cbSize', ctypes.c_uint), ('dwTime', ctypes.c_uint)]
        self._info = LASTINPUTINFO()
        self._info.cbSize = ctypes.sizeof(LASTINPUTINFO)
        self._user32 = ctypes.windll.user32
        self._kernel32 = ctypes.windll.kernel32
        self._kernel32.GetTickCount.restype = ctypes.c_uint
        self.seconds()

    def seconds(self):
        if not self._user32.GetLastInputInfo(ctypes.byref(self._info)):
            return None
        # los dos contadores dan la vuelta a los 49 días: restar en 32 bits
        now = self._kernel32.GetTickCount()
        return ((now - self._info.dwTime) & 0xFFFFFFFF) / 1000.0


class _X11(object):
    name = 'X11 (XScreenSaver)'

    def __init__(self):
        class XScreenSaverInfo(ctypes.Structure):
            _fields_ = [('window', ctypes.c_ulong), ('state', ctypes.c_int),
                        ('kind', ctypes.c_int),
                        ('til_or_since', ctypes.c_ulong),
                        ('idle', ctypes.c_ulong),
                        ('eventMask', ctypes.c_ulong)]

        xlib_name = ctypes.util.find_library('X11')
        xss_name = ctypes.util.find_library('Xss')
        if not xlib_name or not xss_name:
            raise RuntimeError('libX11 or libXss not found')
        xlib = ctypes.CDLL(xlib_name)
        xss = ctypes.CDLL(xss_name)
        xlib.XOpenDisplay.restype = ctypes.c_void_p
        xlib.XOpenDisplay.argtypes = [ctypes.c_char_p]
        xlib.XDefaultRootWindow.restype = ctypes.c_ulong
        xlib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        xss.XScreenSaverAllocInfo.restype = ctypes.POINTER(XScreenSaverInfo)
        xss.XScreenSaverQueryInfo.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(XScreenSaverInfo)]
        xss.XScreenSaverQueryExtension.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int)]

        self._display = xlib.XOpenDisplay(None)
        if not self._display:
            raise RuntimeError('cannot open the X display')
        event, error = ctypes.c_int(), ctypes.c_int()
        if not xss.XScreenSaverQueryExtension(self._display,
                                              ctypes.byref(event),
                                              ctypes.byref(error)):
            raise RuntimeError('no MIT-SCREEN-SAVER extension')
        self._root = xlib.XDefaultRootWindow(self._display)
        self._xss = xss
        self._info = xss.XScreenSaverAllocInfo()
        if self.seconds() is None:
            raise RuntimeError('XScreenSaverQueryInfo failed')

    def seconds(self):
        if not self._xss.XScreenSaverQueryInfo(self._display, self._root,
                                               self._info):
            return None
        return self._info.contents.idle / 1000.0


class _DBus(object):
    '''un método de D-Bus que devuelve el tiempo de inactividad'''

    def __init__(self, name, bus_name, path, interface, method, reply,
                 divisor):
        from gi.repository import Gio, GLib
        self.name = name
        self._GLib = GLib
        self._Gio = Gio
        self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self._call = (bus_name, path, interface, method)
        self._reply = reply
        self._divisor = divisor
        if self.seconds() is None:
            raise RuntimeError('%s does not answer' % name)

    def seconds(self):
        try:
            result = self._bus.call_sync(*self._call, None,
                self._GLib.VariantType(self._reply),
                self._Gio.DBusCallFlags.NONE, 1000, None)
        except Exception as ex:
            log.debug('%s: %s', self.name, ex)
            return None
        return result.unpack()[0] / float(self._divisor)


def _candidates():
    if os.name == 'nt':
        yield _Windows
        return
    wayland = os.environ.get('XDG_SESSION_TYPE') == 'wayland' or \
        bool(os.environ.get('WAYLAND_DISPLAY'))
    if not wayland and os.environ.get('DISPLAY'):
        yield _X11
    yield lambda: _DBus('GNOME (Mutter)', 'org.gnome.Mutter.IdleMonitor',
                        '/org/gnome/Mutter/IdleMonitor/Core',
                        'org.gnome.Mutter.IdleMonitor', 'GetIdletime',
                        '(t)', 1000)
    yield lambda: _DBus('freedesktop ScreenSaver',
                        'org.freedesktop.ScreenSaver', '/ScreenSaver',
                        'org.freedesktop.ScreenSaver', 'GetSessionIdleTime',
                        '(u)', 1)


class IdleTime(object):
    '''tiempo de inactividad con el primer método que funcione'''

    def __init__(self):
        self.method = None
        for candidate in _candidates():
            try:
                self.method = candidate()
                log.info('idle time from %s', self.method.name)
                break
            except Exception as ex:
                log.debug('idle time: %s', ex)
        if self.method is None:
            log.info('idle time is not available on this desktop')

    @property
    def available(self):
        return self.method is not None

    def seconds(self):
        if self.method is None:
            return None
        try:
            return self.method.seconds()
        except Exception as ex:
            log.debug('idle time failed: %s', ex)
            return None


_shared = []


def get():
    '''IdleTime compartido (se crea la primera vez)'''
    if not _shared:
        _shared.append(IdleTime())
    return _shared[0]
