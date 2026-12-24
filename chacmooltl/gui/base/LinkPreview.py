# -*- coding: utf-8 -*-
'''Vista previa de enlaces en la conversación (tarjeta con miniatura, título
y autor debajo del mensaje).

Los complementos registran "proveedores" que reconocen enlaces de un sitio
(por ejemplo YouTube). Un proveedor tiene:

    name                  nombre del sitio ("YouTube")
    match(text)           Preview si el texto trae un enlace suyo, o None
                          (rápido: solo expresiones regulares, sin red)
    fetch(preview)        completa preview.title y preview.author (y
                          preview.thumbnail si no se sabía antes); se llama
                          en otro hilo, puede tardar

Para leer páginas hay ayudas: http_get(url) y page_meta(html), que saca
las etiquetas Open Graph (og:title, og:description, og:image).

La vista de conversación (TextBox) dibuja la tarjeta.'''

import html
import logging
import re
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger('gui.base.LinkPreview')

_providers = []
_executor = None
_cache = OrderedDict()      # key -> (title, author, thumbnail)
_pending = {}               # url -> [callbacks]
_lock = threading.Lock()
CACHE_SIZE = 200


class Preview(object):
    '''un enlace con vista previa'''

    # tamaño de la miniatura en la tarjeta: horizontal (videos), vertical
    # (TikTok) o cuadrada (fotos de perfil)
    WIDE = (160, 90)
    TALL = (72, 128)
    SQUARE = (90, 90)

    def __init__(self, url, site, thumbnail=None, title=None, author=None,
                 key=None, thumb_size=None):
        self.url = url              # se abre al hacer clic
        self.site = site            # "YouTube"
        self.thumbnail = thumbnail  # dirección de la miniatura
        self.title = title
        self.author = author
        self.key = key or url       # identifica el contenido (p. ej. id)
        self.thumb_size = thumb_size or self.WIDE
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
                preview.title, preview.author, thumbnail = cached
                preview.thumbnail = preview.thumbnail or thumbnail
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
            title = _shorten(title, TITLE_MAX)
            author = _shorten(author, AUTHOR_MAX)
        except Exception as ex:
            log.info('no details for %s: %s', preview.url, ex)
        if title is None:
            title = ''      # no disponible: no volver a preguntar
        thumbnail = preview.thumbnail
        _cache[preview.key] = (title, author, thumbnail)
        _cache.move_to_end(preview.key)
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
        with _lock:
            waiting = _pending.pop(preview.key, [])
        for cb, item in waiting:
            item.title, item.author = title, author
            item.thumbnail = item.thumbnail or thumbnail
            GLib.idle_add(_deliver, cb, item)

    _executor.submit(work)


def _deliver(callback, preview):
    try:
        callback(preview)
    except Exception:
        log.exception('link preview callback failed')
    return False


# ---------------------------------------------------------------------
# ayudas para los proveedores

TITLE_MAX = 200
AUTHOR_MAX = 80
USER_AGENT = 'ChacMoolTL (link preview)'
TIMEOUT = 10
MAX_PAGE = 512 * 1024


def _shorten(text, limit):
    if not text:
        return text
    text = ' '.join(text.split())
    if len(text) > limit:
        text = text[:limit - 1].rstrip() + '\u2026'
    return text


def http_get(url, params=None, as_json=False):
    '''descarga url (siguiendo redirecciones); texto, JSON o None si la
    página no existe o es privada'''
    import requests
    response = requests.get(url, params=params, timeout=TIMEOUT,
                            headers={'User-Agent': USER_AGENT,
                                     'Accept-Language': 'es,en;q=0.8'},
                            stream=not as_json)
    if response.status_code in (401, 403, 404, 410):
        log.info('link preview: %s -> %s', url, response.status_code)
        return None
    response.raise_for_status()
    if as_json:
        return response.json()
    data = response.raw.read(MAX_PAGE, decode_content=True)
    encoding = response.encoding or 'utf-8'
    return data.decode(encoding, 'replace')


def final_url(url):
    '''adónde lleva un enlace corto (vm.tiktok.com/..., etc.)'''
    import requests
    response = requests.get(url, timeout=TIMEOUT, stream=True,
                            headers={'User-Agent': USER_AGENT})
    response.close()
    return response.url


_META = re.compile(r'<meta\s[^>]*>', re.I)
_ATTR = re.compile(r'([a-zA-Z:_-]+)\s*=\s*("([^"]*)"|\'([^\']*)\')')


def page_meta(page):
    '''etiquetas <meta property="og:..."> y name="twitter:..." de una
    página, como diccionario'''
    found = {}
    for tag in _META.findall(page or ''):
        attrs = {}
        for match in _ATTR.finditer(tag):
            value = match.group(3) if match.group(3) is not None \
                else match.group(4)
            attrs[match.group(1).lower()] = html.unescape(value)
        key = attrs.get('property') or attrs.get('name')
        if key and 'content' in attrs and key.lower() not in found:
            found[key.lower()] = attrs['content']
    return found


def html_text(fragment):
    '''texto de un pedazo de HTML (sin etiquetas)'''
    text = re.sub(r'<br\s*/?>', '\n', fragment or '', flags=re.I)
    text = re.sub(r'<[^>]+>', '', text)
    return html.unescape(text).strip()


def config_dialog(session, title):
    '''ventana Configurar de los complementos de vista previa: mostrar u
    ocultar las miniaturas (vale para todos los sitios)'''
    config = session.config
    hint_text = _('Applies to every link preview (YouTube, TikTok, X, '
                  'Telegram). Without thumbnails only the title and the '
                  'author are shown. It applies to new messages.')

    import toolkit
    if toolkit.is_qt():
        import extension

        def save(value):
            config.b_link_preview_thumbnail = value

        extension.get_default('dialog').option_check(
            title, _('Show thumbnails in link previews'), hint_text,
            config.get_or_set('b_link_preview_thumbnail', True), save)
        return

    from gi.repository import Gtk

    dialog = Gtk.Dialog(title=title)
    dialog.add_button(_('Cancel'), Gtk.ResponseType.CANCEL)
    dialog.add_button(_('Save'), Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.OK)
    dialog.set_resizable(False)
    box = dialog.get_content_area()
    box.set_spacing(8)
    box.set_border_width(12)

    check = Gtk.CheckButton(label=_('Show thumbnails in link previews'))
    check.set_active(config.get_or_set('b_link_preview_thumbnail', True))
    box.pack_start(check, False, False, 0)

    hint = Gtk.Label(label=hint_text)
    hint.set_xalign(0)
    hint.set_line_wrap(True)
    hint.set_max_width_chars(48)
    hint.set_opacity(0.7)
    box.pack_start(hint, False, False, 0)

    dialog.show_all()
    if dialog.run() == Gtk.ResponseType.OK:
        config.b_link_preview_thumbnail = check.get_active()
    dialog.destroy()
