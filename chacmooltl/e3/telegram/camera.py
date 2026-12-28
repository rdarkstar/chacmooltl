# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''La cámara para las videollamadas (Linux), leída con ffmpeg.

ffmpeg lee la cámara (V4L2) una sola vez y saca dos cosas: el video que se
manda (YUV 4:2:0, por el puente que tira cuadros viejos) y una foto chica
que se sobrescribe unas 12 veces por segundo, para que la ventana de la
llamada muestre cómo te ve el otro. La cámara no se puede abrir dos veces,
por eso va todo en el mismo ffmpeg.
'''

import glob
import logging
import os
import re
import subprocess

log = logging.getLogger('telegram.camera')

# tamaños que se prefieren, en orden (lo que mande la cámara se escala a
# uno de estos)
PREFERRED = ((1280, 720), (960, 540), (640, 480), (640, 360))
PREVIEW_WIDTH = 320
PREVIEW_FPS = 12


def find_camera():
    '''la primera cámara (/dev/videoN que es la principal de su aparato:
    los demás nodos suelen ser de datos, no de imagen), o None'''
    candidates = []
    for path in glob.glob('/sys/class/video4linux/video*'):
        name = os.path.basename(path)
        try:
            with open(os.path.join(path, 'index')) as handle:
                index = int(handle.read().strip() or 0)
        except (OSError, ValueError):
            index = 0
        number = int(re.sub(r'\D', '', name) or 0)
        device = os.path.join('/dev', name)
        if index == 0 and os.path.exists(device):
            candidates.append((number, device))
    if candidates:
        return sorted(candidates)[0][1]
    devices = sorted(glob.glob('/dev/video*'),
                     key=lambda d: int(re.sub(r'\D', '', d) or 0))
    return devices[0] if devices else None


def parse_formats(text):
    '''{'mjpeg': [(w, h)...], 'raw': [(w, h)...]} de la salida de
    ffmpeg -list_formats all'''
    result = {'mjpeg': [], 'raw': []}
    for line in text.splitlines():
        if 'Compressed' in line and 'mjpeg' in line.lower():
            kind = 'mjpeg'
        elif 'Raw' in line:
            kind = 'raw'
        else:
            continue
        for width, height in re.findall(r'\b(\d{2,5})x(\d{2,5})\b', line):
            size = (int(width), int(height))
            if size not in result[kind]:
                result[kind].append(size)
    return result


def formats(device):
    try:
        output = subprocess.run(
            ['ffmpeg', '-hide_banner', '-f', 'v4l2', '-list_formats', 'all',
             '-i', device], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=5,
            universal_newlines=True).stdout
    except Exception as ex:
        log.info('could not list the formats of %s: %r', device, ex)
        return {'mjpeg': [], 'raw': []}
    return parse_formats(output)


def choose(found):
    '''(opciones de entrada de ffmpeg, ancho, alto, cuadros por segundo)'''
    for size in PREFERRED:
        if size in found['mjpeg']:
            return (['-input_format', 'mjpeg', '-video_size',
                     '%dx%d' % size, '-framerate', '30'],
                    size[0], size[1], 30)
    for size in PREFERRED[1:]:
        if size in found['raw']:
            return (['-video_size', '%dx%d' % size], size[0], size[1], 20)
    # lo que dé la cámara, llevado a 640x480
    return [], 640, 480, 20


def command(device, preview):
    '''(comando de ffmpeg, ancho, alto, fps): el video para NTgCalls sale
    por pipe:1 y la foto chica (en espejo, como en un espejo de verdad) se
    escribe en preview'''
    options, width, height, fps = choose(formats(device))
    return ([
        'ffmpeg', '-hide_banner', '-loglevel', 'error',
        '-fflags', 'nobuffer', '-f', 'v4l2'] + options + [
        '-i', device,
        '-map', '0:v', '-vf',
        'scale=%d:%d:force_original_aspect_ratio=decrease,'
        'pad=%d:%d:(ow-iw)/2:(oh-ih)/2,fps=%d,format=yuv420p'
        % (width, height, width, height, fps),
        '-f', 'rawvideo', '-pix_fmt', 'yuv420p', 'pipe:1',
        '-map', '0:v', '-vf',
        'scale=%d:-2,hflip,fps=%d' % (PREVIEW_WIDTH, PREVIEW_FPS),
        '-q:v', '6', '-f', 'image2', '-update', '1', '-atomic_writing', '1',
        '-y', preview], width, height, fps)
