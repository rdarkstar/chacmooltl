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

'''Ventana para buscar y elegir un GIF (KLIPY, GIPHY...).

Muestra lo más popular al abrirse y los resultados de la búsqueda mientras
se escribe, en una cuadrícula de miniaturas animadas. Al elegir uno llama a
on_selected(GifItem) y se cierra.
'''

import collections
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from gi.repository import Gtk, GdkPixbuf, GLib

from e3.common import gifsearch

log = logging.getLogger('gtkui.GifPicker')

SEARCH_DELAY = 450       # ms sin escribir antes de buscar
THUMB_HEIGHT = 96        # alto al que se ajustan las miniaturas fijas
DOWNLOADS = 4            # miniaturas que se descargan a la vez


MAX_MEDIA_BYTES = 8 * 1024 * 1024   # no se descargan imágenes más grandes
MEDIA_CACHE = 40                    # imágenes recientes guardadas en memoria


def _download(url):
    import requests
    response = requests.get(url, timeout=gifsearch.TIMEOUT, stream=True)
    response.raise_for_status()
    data = bytearray()
    for chunk in response.iter_content(65536):
        data.extend(chunk)
        if len(data) > MAX_MEDIA_BYTES:
            response.close()
            raise ValueError('image too big')
    return bytes(data)


_media_executor = None
_media_cache = collections.OrderedDict()


def load_media_async(url, callback):
    '''descarga url en otro hilo y llama callback(animación o None) en el
    hilo de la interfaz. Lo descargado se guarda un rato en memoria para
    no volver a bajarlo al redibujar la conversación.'''
    global _media_executor
    data = _media_cache.get(url)
    if data is not None:
        _media_cache.move_to_end(url)
        GLib.idle_add(_deliver_media, url, data, callback)
        return
    if _media_executor is None:
        _media_executor = ThreadPoolExecutor(DOWNLOADS)

    def work():
        try:
            content = _download(url)
        except Exception as ex:
            log.info('could not load %s: %s', url, ex)
            content = None
        GLib.idle_add(_deliver_media, url, content, callback)

    _media_executor.submit(work)


def _deliver_media(url, data, callback):
    animation = None
    if data is not None:
        try:
            animation = _animation_from_bytes(data)
            _media_cache[url] = data
            _media_cache.move_to_end(url)
            while len(_media_cache) > MEDIA_CACHE:
                _media_cache.popitem(last=False)
        except Exception as ex:
            log.info('bad image %s: %s', url, ex)
    try:
        callback(animation)
    except Exception:
        log.exception('media callback failed')
    return False


def _animation_from_bytes(data):
    loader = GdkPixbuf.PixbufLoader()
    loader.write(data)
    loader.close()
    return loader.get_animation()


class GifPicker(Gtk.Window):
    '''buscador de GIF'''

    def __init__(self, provider, on_selected, parent=None):
        Gtk.Window.__init__(self, title=_('Send a GIF'))
        self.provider = provider
        self.on_selected = on_selected
        self.set_default_size(460, 500)
        self.set_border_width(6)
        if parent is not None:
            self.set_transient_for(parent)
            self.set_destroy_with_parent(True)
            self.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)

        self._executor = ThreadPoolExecutor(DOWNLOADS)
        self._generation = 0      # se incrementa con cada búsqueda nueva
        self._query = ''
        self._page = 1
        self._search_timer = None
        self._closed = False

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.add(box)

        self.entry = Gtk.SearchEntry()
        # texto que exige el servicio (atribución): "Search KLIPY"
        self.entry.set_placeholder_text(provider.SEARCH_PLACEHOLDER)
        self.entry.connect('search-changed', self._on_search_changed)
        self.entry.connect('activate', lambda *a: self._search_now())
        box.pack_start(self.entry, False, False, 0)

        self.flow = Gtk.FlowBox()
        self.flow.set_valign(Gtk.Align.START)
        self.flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self.flow.set_homogeneous(False)
        self.flow.set_max_children_per_line(10)
        self.flow.set_column_spacing(4)
        self.flow.set_row_spacing(4)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self.flow)
        box.pack_start(scroll, True, True, 0)

        bottom = Gtk.Box(spacing=6)
        self.status = Gtk.Label(label='')
        self.status.set_xalign(0.0)
        self.status.set_ellipsize(3)  # Pango.EllipsizeMode.END
        self.more = Gtk.Button(label=_('Load more'))
        self.more.connect('clicked', lambda *a: self._load(self._page + 1))
        self.more.set_no_show_all(True)
        attribution = Gtk.Label()
        attribution.set_markup('<small><b>%s</b></small>'
                               % GLib.markup_escape_text(provider.ATTRIBUTION))
        bottom.pack_start(self.status, True, True, 0)
        bottom.pack_start(self.more, False, False, 0)
        bottom.pack_end(attribution, False, False, 0)
        box.pack_start(bottom, False, False, 0)

        self.connect('destroy', self._on_destroy)
        self.connect('key-press-event', self._on_key)
        self.show_all()
        self.entry.grab_focus()
        self._load(1)

    # ------------------------------------------------------------------
    # búsqueda

    def _on_search_changed(self, entry):
        if self._search_timer is not None:
            GLib.source_remove(self._search_timer)
        self._search_timer = GLib.timeout_add(SEARCH_DELAY, self._search_now)

    def _search_now(self):
        if self._search_timer is not None:
            GLib.source_remove(self._search_timer)
            self._search_timer = None
        query = self.entry.get_text().strip()
        if query != self._query or self._page == 0:
            self._query = query
            self._load(1)
        return False

    def _load(self, page):
        if page == 1:
            self._generation += 1
            for child in self.flow.get_children():
                self.flow.remove(child)
        generation = self._generation
        query = self._query
        self._page = page
        self.more.hide()
        self.status.set_text(_('Loading...'))

        def work():
            try:
                if query:
                    result = self.provider.search(query, page)
                else:
                    result = self.provider.trending(page)
                GLib.idle_add(self._show_results, generation, result, None)
            except Exception as ex:
                log.info('GIF search failed: %s', ex)
                GLib.idle_add(self._show_results, generation, None, str(ex))

        threading.Thread(target=work, daemon=True).start()

    def _show_results(self, generation, result, error):
        if self._closed or generation != self._generation:
            return False
        if error is not None:
            self.status.set_text(_('Could not load GIFs: %s') % error)
            return False
        items, has_more = result
        if not items and self._page == 1:
            self.status.set_text(_('No GIFs found'))
            return False
        self.status.set_text('')
        for item in items:
            self._add_item(generation, item)
        self.more.set_visible(has_more)
        return False

    # ------------------------------------------------------------------
    # miniaturas

    def _add_item(self, generation, item):
        image = Gtk.Image()
        width = item.thumb_width or THUMB_HEIGHT
        height = item.thumb_height or THUMB_HEIGHT
        image.set_size_request(min(width, 160), min(height, 120))
        button = Gtk.Button()
        button.set_relief(Gtk.ReliefStyle.NONE)
        button.set_tooltip_text(item.title or None)
        button.add(image)
        button.connect('clicked', lambda *a: self._choose(item))
        button.show_all()
        self.flow.add(button)

        future = self._executor.submit(_download, item.thumb_url)

        def done(fut):
            try:
                data = fut.result()
            except Exception as ex:
                log.debug('thumbnail failed: %s', ex)
                return
            GLib.idle_add(self._set_thumbnail, generation, image, data)

        future.add_done_callback(done)

    def _set_thumbnail(self, generation, image, data):
        if self._closed or generation != self._generation:
            return False
        try:
            animation = _animation_from_bytes(data)
        except Exception as ex:
            log.debug('bad thumbnail: %s', ex)
            return False
        if animation.is_static_image():
            pixbuf = animation.get_static_image()
            if pixbuf.get_height() > THUMB_HEIGHT * 2:
                scale = float(THUMB_HEIGHT) / pixbuf.get_height()
                pixbuf = pixbuf.scale_simple(
                    max(1, int(pixbuf.get_width() * scale)), THUMB_HEIGHT,
                    GdkPixbuf.InterpType.BILINEAR)
            image.set_from_pixbuf(pixbuf)
        else:
            image.set_from_animation(animation)
        image.set_size_request(-1, -1)
        return False

    # ------------------------------------------------------------------

    def _choose(self, item):
        callback = self.on_selected
        self.destroy()
        if callback is not None:
            callback(item)

    def _on_key(self, widget, event):
        from gi.repository import Gdk
        if event.keyval == Gdk.KEY_Escape:
            self.destroy()
            return True
        return False

    def _on_destroy(self, *args):
        self._closed = True
        self.on_selected = None
        if self._search_timer is not None:
            GLib.source_remove(self._search_timer)
            self._search_timer = None
        self._executor.shutdown(wait=False)
