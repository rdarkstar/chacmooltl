# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Micrófonos, altavoces y cámaras para las llamadas, y el que eligió el
usuario en Preferencias > Voz y videollamadas.

- Linux: el sonido va por PulseAudio/PipeWire con ffmpeg, así que la lista
  la da el mismo ffmpeg (-sources pulse / -sinks pulse); las cámaras salen
  de /sys/class/video4linux (con su ruta fija de /dev/v4l/by-id si la hay,
  que no cambia al reconectarla).
- Windows: lo que encuentra NTgCalls (py-tgcalls).

Cada aparato es (identificador, nombre para mostrar). En la configuración
se guarda el identificador ('' = el primero disponible) y el nombre, para
mostrarlo aunque no esté conectado.'''

import glob
import logging
import os
import re
import shutil
import subprocess

log = logging.getLogger('telegram.devices')

MICROPHONE = 'microphone'
SPEAKER = 'speaker'
CAMERA = 'camera'
KINDS = (MICROPHONE, SPEAKER, CAMERA)
IS_WINDOWS = os.name == 'nt'

# «* nombre [descripción] (audio)»: el asterisco marca el predeterminado
# y el tipo entre paréntesis lo ponen las versiones nuevas de ffmpeg
_LINE_RE = re.compile(r'^\s*\*?\s*(\S+)\s+\[(.*)\](?:\s*\([^()]*\))?\s*$')


def config_key(kind):
    '''opción de la configuración con el aparato elegido'''
    return 'call_%s' % kind


def label_key(kind):
    return 'call_%s_label' % kind


def parse_ffmpeg_devices(text):
    '''[(nombre, descripción)] de la salida de ffmpeg -sources/-sinks'''
    found = []
    for line in text.splitlines():
        match = _LINE_RE.match(line)
        if match:
            found.append((match.group(1), match.group(2).strip()
                          or match.group(1)))
    return found


def _ffmpeg_devices(flag):
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        return []
    try:
        output = subprocess.run(
            [ffmpeg, '-hide_banner', '-nostdin', flag, 'pulse'],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, timeout=8,
            universal_newlines=True).stdout
    except Exception as ex:
        log.info('ffmpeg %s pulse: %r', flag, ex)
        return []
    return parse_ffmpeg_devices(output)


def _linux_cameras():
    '''[(ruta, nombre)]: solo el nodo principal de cada cámara (los otros
    /dev/videoN del mismo aparato son de datos, no de imagen)'''
    stable = {}
    for link in glob.glob('/dev/v4l/by-id/*'):
        try:
            stable[os.path.realpath(link)] = link
        except OSError:
            pass
    found = []
    for path in glob.glob('/sys/class/video4linux/video*'):
        node = os.path.basename(path)
        device = os.path.join('/dev', node)
        try:
            with open(os.path.join(path, 'index')) as handle:
                index = int(handle.read().strip() or 0)
        except (OSError, ValueError):
            index = 0
        if index != 0 or not os.path.exists(device):
            continue
        try:
            with open(os.path.join(path, 'name')) as handle:
                name = handle.read().strip()
        except OSError:
            name = ''
        number = int(re.sub(r'\D', '', node) or 0)
        found.append((number, stable.get(device, device),
                      '%s (%s)' % (name, node) if name else node))
    return [(ident, name) for _number, ident, name in sorted(found)]


def _ntgcalls_devices(kind):
    try:
        from pytgcalls import MediaDevices
        items = {MICROPHONE: MediaDevices.microphone_devices,
                 SPEAKER: MediaDevices.speaker_devices,
                 CAMERA: MediaDevices.camera_devices}[kind]()
    except Exception as ex:
        log.info('no %s list from NTgCalls: %r', kind, ex)
        return []
    return [(item.metadata, item.title or item.metadata) for item in items]


def list_devices(kind):
    '''[(identificador, nombre)] de los aparatos de esa clase conectados'''
    if IS_WINDOWS:
        return _ntgcalls_devices(kind)
    if kind == MICROPHONE:
        # sin los «Monitor de ...»: son lo que suena, no un micrófono
        return [item for item in _ffmpeg_devices('-sources')
                if not item[0].endswith('.monitor')]
    if kind == SPEAKER:
        return _ffmpeg_devices('-sinks')
    if kind == CAMERA:
        return _linux_cameras()
    return []


def chosen(config, kind):
    '''el identificador elegido en Preferencias si está conectado; None =
    usar el primero disponible'''
    wanted = getattr(config, config_key(kind), '') if config else ''
    if not wanted:
        return None
    for ident, _name in list_devices(kind):
        if ident == wanted:
            return ident
    log.info('the chosen %s is not connected, using the first one', kind)
    return None
