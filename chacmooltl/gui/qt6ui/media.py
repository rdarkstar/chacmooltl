# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''descarga de imágenes (GIF, miniaturas) en otro hilo, y cómo volver al
hilo de la interfaz desde otro hilo'''

import collections
import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QByteArray, QBuffer, QIODevice
from PySide6.QtGui import QImage, QImageReader

import mainloop

log = logging.getLogger('qt6ui.media')

DOWNLOADS = 4
MAX_MEDIA_BYTES = 8 * 1024 * 1024   # no se descargan imágenes más grandes
MEDIA_CACHE = 40                    # imágenes recientes guardadas en memoria


def in_main_thread(func, *args):
    '''llama func(*args) en el hilo de la interfaz (se puede usar desde
    cualquier hilo)'''
    mainloop.call_soon(func, *args)


def init():
    '''crea el auxiliar de in_main_thread desde el hilo de la interfaz'''
    mainloop.init()


def download(url, limit=MAX_MEDIA_BYTES):
    '''baja url (máximo limit bytes) y devuelve los bytes. Un enlace
    aesgcm:// (archivo cifrado de OMEMO, XEP-0454) se baja por https y se
    descifra con la llave que trae.'''
    import requests
    from e3.common import gifsearch, aesgcm, mediaresolver
    resolver = mediaresolver.resolver_for(url)
    if resolver is not None:
        return resolver(url, limit)    # p. ej. imágenes de Telegram
    secret = None
    if aesgcm.is_aesgcm_url(url):
        url, iv, key = aesgcm.parse(url)
        secret = (iv, key)
    response = requests.get(url, timeout=gifsearch.TIMEOUT, stream=True)
    response.raise_for_status()
    data = bytearray()
    for chunk in response.iter_content(65536):
        data.extend(chunk)
        if len(data) > limit:
            response.close()
            raise ValueError('file too big')
    if secret is not None:
        return aesgcm.decrypt(bytes(data), *secret)
    return bytes(data)


SAVE_LIMIT = 512 * 1024 * 1024


def save_encrypted_file(url, done):
    '''baja y descifra un archivo aesgcm:// a la carpeta de descargas;
    done(ruta o None, error) corre en el hilo de la interfaz'''
    from e3.common import aesgcm
    save_file(url, aesgcm.file_name(url), done)


def save_file(url, name, done):
    '''baja url (https, aesgcm:// o de un protocolo, ver mediaresolver) a
    la carpeta de descargas con el nombre name; done(ruta o None, error)
    corre en el hilo de la interfaz'''
    from PySide6.QtCore import QStandardPaths
    folder = QStandardPaths.writableLocation(
        QStandardPaths.DownloadLocation) or os.path.expanduser('~')
    name = os.path.basename(name or '') or 'archivo'
    deliver = mainloop.hold(done)

    def work():
        try:
            data = download(url, SAVE_LIMIT)
            os.makedirs(folder, exist_ok=True)
            base, ext = os.path.splitext(name)
            path = os.path.join(folder, name)
            count = 1
            while os.path.exists(path):
                path = os.path.join(folder, '%s (%d)%s' % (base, count, ext))
                count += 1
            with open(path, 'wb') as handle:
                handle.write(data)
            deliver(path, None)
        except Exception as ex:
            log.info('could not save %s: %s', name, ex)
            deliver(None, str(ex) or ex.__class__.__name__)

    threading.Thread(target=work, daemon=True).start()


_executor = None
_cache = collections.OrderedDict()


def load_async(url, callback):
    '''descarga url en otro hilo y llama callback(bytes o None) en el hilo
    de la interfaz. Lo descargado se guarda un rato en memoria.'''
    global _executor
    data = _cache.get(url)
    if data is not None:
        _cache.move_to_end(url)
        in_main_thread(callback, data)
        return
    if _executor is None:
        _executor = ThreadPoolExecutor(DOWNLOADS)
    # el hilo de descarga no debe sostener callback (suele llevar un
    # widget): solo recibe la forma de avisar (ver mainloop.hold)
    done = mainloop.hold(lambda content: _deliver(url, content, callback))

    def work():
        try:
            content = download(url)
        except Exception as ex:
            log.info('could not load %s: %s', url, ex)
            content = None
        done(content)

    _executor.submit(work)


def _deliver(url, data, callback):
    if data is not None:
        _cache[url] = data
        _cache.move_to_end(url)
        while len(_cache) > MEDIA_CACHE:
            _cache.popitem(last=False)
    callback(data)


def image_from_bytes(data):
    '''QImage (primer cuadro) de unos bytes, o None'''
    if not data:
        return None
    image = QImage.fromData(data)
    return None if image.isNull() else image


def is_animated(data):
    '''True si los bytes son una imagen animada (GIF, WebP animado)'''
    buffer = QBuffer()
    buffer.setData(QByteArray(data))
    buffer.open(QIODevice.ReadOnly)
    reader = QImageReader(buffer)
    return reader.supportsAnimation() and reader.imageCount() > 1
