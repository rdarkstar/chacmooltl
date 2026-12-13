# -*- coding: utf-8 -*-
#
# Puente de compatibilidad: ofrece los nombres del antiguo módulo
# "gobject" (PyGTK, Python 2) usando PyGObject (gi.repository, Python 3).
# Así el resto de papyon puede seguir escribiendo gobject.idle_add,
# gobject.TYPE_NONE, etc.

import gi
gi.require_version('GLib', '2.0')
from gi.repository import GLib, GObject

GObject_ = GObject
GObject = GObject.GObject
GError = GLib.GError
MainLoop = GLib.MainLoop
def IOChannel(fd):
    return GLib.IOChannel.unix_new(fd)

idle_add = GLib.idle_add
timeout_add = GLib.timeout_add
timeout_add_seconds = GLib.timeout_add_seconds
source_remove = GLib.source_remove

def io_add_watch(channel, condition, callback, *args):
    # La API vieja era io_add_watch(canal, condición, callback, ...)
    return GLib.io_add_watch(channel, GLib.PRIORITY_DEFAULT, condition,
                             callback, *args)

def type_register(cls):
    # En PyGObject las subclases se registran solas.
    return cls

TYPE_NONE = GObject_.TYPE_NONE
TYPE_STRING = GObject_.TYPE_STRING
TYPE_PYOBJECT = GObject_.TYPE_PYOBJECT
TYPE_INT = GObject_.TYPE_INT
TYPE_UINT = GObject_.TYPE_UINT
TYPE_ULONG = GObject_.TYPE_ULONG
TYPE_BOOLEAN = GObject_.TYPE_BOOLEAN

SIGNAL_RUN_FIRST = GObject_.SignalFlags.RUN_FIRST
SIGNAL_RUN_LAST = GObject_.SignalFlags.RUN_LAST

PARAM_READABLE = GObject_.ParamFlags.READABLE
PARAM_WRITABLE = GObject_.ParamFlags.WRITABLE
PARAM_READWRITE = GObject_.ParamFlags.READWRITE

IO_IN = GLib.IOCondition.IN
IO_OUT = GLib.IOCondition.OUT
IO_PRI = GLib.IOCondition.PRI
IO_ERR = GLib.IOCondition.ERR
IO_HUP = GLib.IOCondition.HUP
IO_NVAL = GLib.IOCondition.NVAL
IO_FLAG_NONBLOCK = GLib.IOFlags.NONBLOCK

G_MAXUINT = GLib.MAXUINT
