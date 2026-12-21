# -*- coding: utf-8 -*-
'''Vista previa de enlaces en la conversación (tarjeta con miniatura, título
y autor debajo del mensaje).

Los complementos registran "proveedores" que reconocen enlaces de un sitio
(por ejemplo YouTube). Un proveedor tiene:

    name                  nombre del sitio ("YouTube")
    match(text)           Preview si el texto trae un enlace suyo, o None
                          (rápido: solo expresiones regulares, sin red)
    fetch(preview)        completa preview.title y preview.author
                          (se llama en otro hilo, puede tardar)

Las vistas de conversación (TextBox, AdiumTextBox) dibujan la tarjeta.'''

import logging
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger('gui.base.LinkPreview')

_providers = []
_executor = None
_cache = OrderedDict()      # url -> (title, author)
_pending = {}               # url -> [callbacks]
_lock = threading.Lock()
CACHE_SIZE = 200


class Preview(object):
    '''un enlace con vista previa'''

    def __init__(self, url, site, thumbnail=None, title=None, author=None,
                 key=None):
        self.url = url              # se abre al hacer clic
        self.site = site            # "YouTube"
        self.thumbnail = thumbnail  # dirección de la miniatura
        self.title = title
        self.author = author
        self.key = key or url       # identifica el contenido (p. ej. id)
        self.provider = None

    @property
    def ready(self):
        return self.title is not None


def register(provider):
    if provider not in _providers:
        _providers.append(provider)


def unregister(provider):
    if provider in _providers:
        _providers.remove(provider)


def find(text):
    '''la vista previa del primer enlace reconocido en text, o None'''
    if not text or not _providers:
        return None
    for provider in list(_providers):
        try:
            preview = provider.match(text)
        except Exception:
            log.exception('link preview %s failed', provider)
            continue
        if preview is not None:
            preview.provider = provider
            cached = _cache.get(preview.key)
            if cached is not None:
                preview.title, preview.author = cached
            return preview
    return None


def details_async(preview, callback):
    '''completa título y autor en otro hilo y llama callback(preview) en el
    hilo de la interfaz (de inmediato si ya se conocían)'''
    from gi.repository import GLib
    global _executor

    if preview.ready or preview.provider is None:
        GLib.idle_add(_deliver, callback, preview)
        return

    with _lock:
        waiting = _pending.get(preview.key)
        if waiting is not None:
            waiting.append((callback, preview))
            return
        _pending[preview.key] = [(callback, preview)]

    if _executor is None:
        _executor = ThreadPoolExecutor(2)

    def work():
        title = author = None
        try:
            preview.provider.fetch(preview)
            title, author = preview.title, preview.author
        except Exception as ex:
            log.info('no details for %s: %s', preview.url, ex)
        if title is None:
            title = ''      # no disponible: no volver a preguntar
        _cache[preview.key] = (title, author)
        _cache.move_to_end(preview.key)
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
        with _lock:
            waiting = _pending.pop(preview.key, [])
        for cb, item in waiting:
            item.title, item.author = title, author
            GLib.idle_add(_deliver, cb, item)

    _executor.submit(work)


def _deliver(callback, preview):
    try:
        callback(preview)
    except Exception:
        log.exception('link preview callback failed')
    return False
