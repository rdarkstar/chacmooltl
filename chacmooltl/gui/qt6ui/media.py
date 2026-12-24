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
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, Signal, Qt, QByteArray, QBuffer, \
    QIODevice, QCoreApplication
from PySide6.QtGui import QImage, QImageReader

log = logging.getLogger('qt6ui.media')

DOWNLOADS = 4
MAX_MEDIA_BYTES = 8 * 1024 * 1024   # no se descargan imágenes más grandes
MEDIA_CACHE = 40                    # imágenes recientes guardadas en memoria


class _Invoker(QObject):
    '''ejecuta funciones en el hilo de la interfaz (la señal se encola)'''
    call = Signal(object)

    def __init__(self):
        QObject.__init__(self)
        self.call.connect(self._run, Qt.QueuedConnection)

    def _run(self, func):
        try:
            func()
        except Exception:
            log.exception('callback failed')


_invoker = None


def in_main_thread(func, *args):
    '''llama func(*args) en el hilo de la interfaz (se puede usar desde
    cualquier hilo)'''
    global _invoker
    if _invoker is None:
        invoker = _Invoker()
        # si se crea desde otro hilo quedaría atado a él y las llamadas
        # nunca llegarían: siempre se pasa al hilo de la interfaz
        app = QCoreApplication.instance()
        if app is not None and invoker.thread() is not app.thread():
            invoker.moveToThread(app.thread())
        _invoker = invoker
    _invoker.call.emit(lambda: func(*args))


def init():
    '''crea el auxiliar de in_main_thread desde el hilo de la interfaz'''
    global _invoker
    if _invoker is None:
        _invoker = _Invoker()


def download(url):
    '''baja url (máximo MAX_MEDIA_BYTES) y devuelve los bytes'''
    import requests
    from e3.common import gifsearch
    response = requests.get(url, timeout=gifsearch.TIMEOUT, stream=True)
    response.raise_for_status()
    data = bytearray()
    for chunk in response.iter_content(65536):
        data.extend(chunk)
        if len(data) > MAX_MEDIA_BYTES:
            response.close()
            raise ValueError('image too big')
    return bytes(data)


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

    def work():
        try:
            content = download(url)
        except Exception as ex:
            log.info('could not load %s: %s', url, ex)
            content = None
        in_main_thread(_deliver, url, content, callback)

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
