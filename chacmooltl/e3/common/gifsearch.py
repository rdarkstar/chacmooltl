# -*- coding: utf-8 -*-
#
#    This file is part of Chac Mool Messenger (based on emesene).
#
#    Chac Mool Messenger is free software; you can redistribute it and/or
#    modify it under the terms of the GNU General Public License as published
#    by the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
#
#    See the file COPYING for details.

'''Búsqueda de GIF en servicios externos (KLIPY, GIPHY).

Todos los proveedores tienen la misma interfaz (trending y search), así que
cambiar de servicio es cambiar una opción. Las funciones hacen la consulta de
red de forma síncrona: la interfaz las llama desde otro hilo.

Configuración de la cuenta:
  s_gif_provider     'klipy' (por omisión), 'giphy' o 'off'
  s_gif_api_key_<id> clave propia para ese servicio (vacía: la que trae el
                     programa, si hay)
  s_gif_customer_id  identificador aleatorio de esta instalación; algunos
                     servicios lo piden para sus estadísticas. No contiene
                     datos de la cuenta.
'''

import logging
import uuid

log = logging.getLogger('e3.common.gifsearch')

# Claves que trae el programa. KLIPY da claves gratuitas (partner.klipy.com);
# GIPHY necesita la clave propia de cada usuario.
DEFAULT_KEYS = {
    # clave de producción de KLIPY del proyecto Chac Mool (es pública:
    # quien quiera puede poner la suya en Preferencias)
    'klipy': 'kb969Jqsf1yJfygLOYXnOLcEp0NGKPzoeVQssGX7AZ7lqd08oDQKAXvM1cQHbI00',
    'giphy': '',
}

TIMEOUT = 15
PER_PAGE = 24


class GifItem(object):
    '''un resultado: miniatura para mostrar y dirección para enviar'''

    def __init__(self, item_id, title, thumb_url, url, page_url='',
                 thumb_width=0, thumb_height=0):
        self.id = item_id
        self.title = title or ''
        self.thumb_url = thumb_url
        self.url = url
        self.page_url = page_url
        self.thumb_width = thumb_width
        self.thumb_height = thumb_height

    def __repr__(self):
        return '<GifItem %s %r>' % (self.id, self.title)


class GifError(Exception):
    '''la consulta falló (sin red, clave inválida, límite alcanzado...)'''


class Provider(object):
    '''interfaz común de los servicios de GIF'''
    ID = ''
    NAME = ''
    # textos que exige cada servicio (atribución)
    SEARCH_PLACEHOLDER = ''
    ATTRIBUTION = ''

    def __init__(self, key, customer_id=''):
        self.key = key
        self.customer_id = customer_id

    def trending(self, page=1):
        '''([GifItem], hay_mas) de lo más popular'''
        raise NotImplementedError

    def search(self, query, page=1):
        '''([GifItem], hay_mas) que coinciden con query'''
        raise NotImplementedError

    @staticmethod
    def _get(url, params):
        import requests
        try:
            response = requests.get(url, params=params, timeout=TIMEOUT)
        except Exception as ex:
            raise GifError(str(ex))
        if response.status_code == 429:
            raise GifError(_('Too many searches; try again later'))
        if response.status_code in (401, 403):
            raise GifError(_('The GIF service rejected the API key'))
        if response.status_code != 200:
            raise GifError('HTTP %s' % response.status_code)
        try:
            return response.json()
        except ValueError as ex:
            raise GifError(str(ex))


class KlipyProvider(Provider):
    '''https://klipy.com (API gratuita)'''
    ID = 'klipy'
    NAME = 'KLIPY'
    SEARCH_PLACEHOLDER = 'Search KLIPY'
    ATTRIBUTION = 'Powered by KLIPY'
    BASE = 'https://api.klipy.com/api/v1/%s/gifs/%s'

    def _params(self, page):
        params = {'page': page, 'per_page': PER_PAGE}
        if self.customer_id:
            params['customer_id'] = self.customer_id
        return params

    def trending(self, page=1):
        return self._parse(self._get(self.BASE % (self.key, 'trending'),
                                     self._params(page)))

    def search(self, query, page=1):
        params = self._params(page)
        params['q'] = query
        return self._parse(self._get(self.BASE % (self.key, 'search'),
                                     params))

    @staticmethod
    def _file(files, sizes, kind='gif'):
        for size in sizes:
            entry = (files.get(size) or {}).get(kind)
            if entry and entry.get('url'):
                return entry
        return None

    @classmethod
    def _parse(cls, payload):
        data = (payload or {}).get('data') or {}
        items = []
        for raw in data.get('data') or []:
            if raw.get('type') == 'ad':
                continue  # no mostramos anuncios
            files = raw.get('file') or {}
            thumb = cls._file(files, ('xs', 'sm', 'md'))
            full = cls._file(files, ('md', 'hd', 'sm'))
            if not thumb or not full:
                continue
            items.append(GifItem(
                raw.get('id') or raw.get('slug'), raw.get('title'),
                thumb['url'], full['url'], raw.get('url', ''),
                thumb.get('width') or 0, thumb.get('height') or 0))
        return items, bool(data.get('has_next'))


class GiphyProvider(Provider):
    '''https://giphy.com (cada usuario pone su clave)'''
    ID = 'giphy'
    NAME = 'GIPHY'
    SEARCH_PLACEHOLDER = 'Search GIPHY'
    ATTRIBUTION = 'Powered by GIPHY'
    BASE = 'https://api.giphy.com/v1/gifs/%s'

    def _params(self, page):
        params = {'api_key': self.key, 'limit': PER_PAGE,
                  'offset': (max(page, 1) - 1) * PER_PAGE, 'rating': 'pg'}
        if self.customer_id:
            params['random_id'] = self.customer_id
        return params

    def trending(self, page=1):
        return self._parse(self._get(self.BASE % 'trending',
                                     self._params(page)))

    def search(self, query, page=1):
        params = self._params(page)
        params['q'] = query
        return self._parse(self._get(self.BASE % 'search', params))

    @staticmethod
    def _parse(payload):
        items = []
        for raw in (payload or {}).get('data') or []:
            images = raw.get('images') or {}
            thumb = images.get('fixed_width_small') or \
                images.get('fixed_height_small') or {}
            full = images.get('downsized_medium') or \
                images.get('original') or {}
            if not thumb.get('url') or not full.get('url'):
                continue
            items.append(GifItem(
                raw.get('id'), raw.get('title'), thumb['url'], full['url'],
                raw.get('url', ''), int(thumb.get('width') or 0),
                int(thumb.get('height') or 0)))
        page = (payload or {}).get('pagination') or {}
        more = (page.get('offset', 0) + page.get('count', 0)) < \
            page.get('total_count', 0)
        return items, more


PROVIDERS = {KlipyProvider.ID: KlipyProvider, GiphyProvider.ID: GiphyProvider}


def provider_id(config):
    return config.get_or_set('s_gif_provider', KlipyProvider.ID)


def own_key(config, pid):
    '''la clave que puso el usuario para ese servicio ('' si ninguna)'''
    return (config.get_or_set('s_gif_api_key_' + pid, '') or '').strip()


def set_own_key(config, pid, key):
    setattr(config, 's_gif_api_key_' + pid, (key or '').strip())


def customer_id(config):
    value = config.get_or_set('s_gif_customer_id', '')
    if not value:
        value = uuid.uuid4().hex
        config.s_gif_customer_id = value
    return value


def get_provider(config):
    '''el proveedor configurado, o None si está desactivado o sin clave'''
    pid = provider_id(config)
    cls = PROVIDERS.get(pid)
    if cls is None:
        return None
    key = own_key(config, pid) or DEFAULT_KEYS.get(pid, '')
    if not key:
        return None
    return cls(key, customer_id(config))


# direcciones de GIF que se pueden mostrar como imagen (y marcar como
# adjunto en XMPP)
MEDIA_EXTENSIONS = ('.gif', '.webp', '.png', '.jpg', '.jpeg', '.mp4')


def is_media_url(text):
    '''True si text es solo una dirección https de una imagen o GIF (o un
    enlace aesgcm:// de una imagen cifrada, XEP-0454)'''
    text = (text or '').strip()
    if text.startswith('tgmedia://') and not any(c.isspace() for c in text):
        return True     # imagen de Telegram (ver e3/common/mediaresolver.py)
    if not text.startswith(('https://', 'aesgcm://')) or \
            any(c.isspace() for c in text):
        return False
    path = text.split('?', 1)[0].split('#', 1)[0].lower()
    return path.endswith(MEDIA_EXTENSIONS)
