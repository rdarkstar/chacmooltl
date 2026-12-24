# -*- coding: utf-8 -*-

#    This file is part of emesene.
#
#    emesene is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
#
#    emesene is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU General Public License for more details.
#
#    You should have received a copy of the GNU General Public License
#    along with emesene; if not, write to the Free Software
#    Foundation, Inc., 51 Franklin St, Fifth Floor, Boston, MA  02110-1301  USA

'''Visor de conversación con temas de mensajes de Adium (burbujas, avatares,
etc.), dibujado con WebKit2GTK.

Necesita el paquete gir1.2-webkit2-4.1 (o 4.0). Si no está instalado este
módulo lanza ImportError y el programa usa el visor de texto normal.
'''

import base64
import json
import logging
import xml.sax.saxutils

import gi
try:
    gi.require_version('WebKit2', '4.1')
except ValueError:
    try:
        gi.require_version('WebKit2', '4.0')
    except ValueError as ex:
        raise ImportError('WebKit2 not available: %s' % ex)

try:
    from gi.repository import WebKit2, Gio
except Exception as ex:
    raise ImportError('WebKit2 not available: %s' % ex)

import gtk
import gobject

import gui
from gui.base import Plus
from . import utils

log = logging.getLogger('gtkui.AdiumTextBox')

# inserta [[html, primero], ...] al principio de #Chat. Los mensajes
# seguidos de una misma persona van dentro del <div id="insert"> del
# anterior (así funcionan los temas de Adium); al final no debe quedar
# ningún #insert del lote, o los mensajes nuevos irían a parar arriba.
PREPEND_SCRIPT = '''(function (items) {
  var chat = document.getElementById('Chat');
  if (!chat) { return; }
  var s = document.scrollingElement || document.documentElement;
  var oldHeight = s.scrollHeight, oldTop = s.scrollTop;
  var box = document.createElement('div');
  var range = document.createRange();
  range.selectNode(chat);
  items.forEach(function (item) {
    var frag = range.createContextualFragment(item[0]);
    var insert = box.querySelector('#insert');
    if (!item[1] && insert) {
      insert.parentNode.replaceChild(frag, insert);
    } else {
      if (insert) { insert.parentNode.removeChild(insert); }
      box.appendChild(frag);
    }
  });
  var last = box.querySelector('#insert');
  if (last) { last.parentNode.removeChild(last); }
  var first = chat.firstChild;
  while (box.firstChild) { chat.insertBefore(box.firstChild, first); }
  if (typeof alignChat === 'function') { alignChat(false); }
  s.scrollTop = oldTop + (s.scrollHeight - oldHeight);
})(%s);'''

# enlaces internos del programa (búsquedas, etc.)
SEARCH_SCHEME = 'search://'


def _pt_to_px(points):
    '''WebKit mide la letra en píxeles CSS; la configuración en puntos'''
    try:
        return max(8, int(round(float(points) * 4.0 / 3.0)))
    except (TypeError, ValueError):
        return 13


class OutputView(WebKit2.WebView):
    '''la página web donde el tema Adium dibuja la conversación'''
    __gsignals__ = {
            "search_request": (gobject.SIGNAL_RUN_FIRST,
                gobject.TYPE_NONE,
                (gobject.TYPE_PYOBJECT,))
            }

    def __init__(self, theme, handler, config):
        WebKit2.WebView.__init__(self)
        self.theme = theme
        self.handler = handler
        self.config = config

        settings = self.get_settings()
        settings.set_property('enable-javascript', True)
        # el tema, los avatares y los emoticones son archivos locales
        settings.set_property('allow-file-access-from-file-urls', True)
        settings.set_property('allow-universal-access-from-file-urls', True)
        settings.set_property('enable-developer-extras', False)
        settings.set_property('enable-write-console-messages-to-stdout',
                              False)
        settings.set_property('default-font-size',
                              _pt_to_px(config.get_or_set('i_font_size', 10)))
        try:
            # no adelantar conexiones a los enlaces de los mensajes
            settings.set_property('enable-dns-prefetching', False)
        except Exception:
            pass
        if not config.get_or_set('b_adium_hw_acceleration', True):
            # sin aceleración: para equipos o máquinas virtuales donde la
            # tarjeta gráfica da problemas (se dibuja con el procesador)
            try:
                settings.set_hardware_acceleration_policy(
                    WebKit2.HardwareAccelerationPolicy.NEVER)
            except Exception:
                pass

        self.ready = False   # la página terminó de cargar
        self.pending = []    # guiones a correr cuando termine de cargar
        self.base_uri = None
        self._html_log = []  # lo agregado, para la propiedad text
        self._menu_actions = []

        self.connect('load-changed', self._on_load_changed)
        self.connect('decide-policy', self._on_decide_policy)
        self.connect('context-menu', self._on_context_menu)

    # ------------------------------------------------------------------
    # carga de la página y ejecución de guiones

    def _on_load_changed(self, view, event):
        if event != WebKit2.LoadEvent.FINISHED:
            return
        self.ready = True
        pending, self.pending = self.pending, []
        for script in pending:
            self._run(script)

    def _run(self, script):
        if hasattr(self, 'evaluate_javascript'):
            self.evaluate_javascript(script, -1, None, None, None,
                                     None, None)
        else:
            self.run_javascript(script, None, None, None)

    def run_script(self, script):
        '''corre script en la página; si aún carga, al terminar'''
        if self.ready:
            self._run(script)
        else:
            self.pending.append(script)

    def clear(self, source="", target="", target_display="",
              source_img="", target_img=""):
        '''vuelve a cargar la página vacía del tema'''
        body = self.theme.get_body(source, target, target_display,
                                   source_img, target_img)
        self.base_uri = utils.path_to_url(self.theme.resources_path) + '/'
        self.ready = False
        self.pending = []
        self._html_log = []
        self.load_html(body, self.base_uri)

    def add_message(self, msg, scroll=True):
        '''agrega un mensaje (gui.Message ya formateado)'''
        function = self.theme.format(msg, scroll)
        self._html_log.append(function)
        self.run_script(function)

    def scroll_to_start(self):
        # los temas juntan mensajes 25 ms antes de dibujarlos
        self.run_script('setTimeout(function () { window.scrollTo(0, 0); },'
                        ' 300);')

    def _get_text(self):
        '''guiones de los mensajes mostrados (WebKit2 no deja leer la
        página de forma inmediata)'''
        return '\n'.join(self._html_log)

    text = property(fget=_get_text)

    def search_text(self, text, prev=False):
        options = WebKit2.FindOptions.CASE_INSENSITIVE | \
            WebKit2.FindOptions.WRAP_AROUND
        if prev:
            options |= WebKit2.FindOptions.BACKWARDS
        self.get_find_controller().search(text, options, 1000)

    # ------------------------------------------------------------------
    # enlaces: se abren en el navegador, nunca dentro de la conversación

    def _on_decide_policy(self, view, decision, decision_type):
        if decision_type == WebKit2.PolicyDecisionType.RESPONSE:
            return False

        try:
            action = decision.get_navigation_action()
            uri = action.get_request().get_uri() or ''
            user_click = action.get_navigation_type() == \
                WebKit2.NavigationType.LINK_CLICKED
        except Exception:
            return False

        internal = uri.startswith('about:') or \
            (self.base_uri is not None and uri.startswith(self.base_uri))
        if decision_type == WebKit2.PolicyDecisionType.NAVIGATION_ACTION \
                and internal and not user_click:
            return False  # la carga de la página del tema

        decision.ignore()
        if uri.startswith(SEARCH_SCHEME):
            self.emit('search_request', uri)
        elif uri and not uri.startswith('file:'):
            log.info('link clicked: %s', uri)
            gui.base.Desktop.open(uri)
        return True

    # ------------------------------------------------------------------
    # menú del botón derecho: copiar, seleccionar todo y limpiar

    KEEP_ACTIONS = ('COPY', 'COPY_LINK_TO_CLIPBOARD',
                    'COPY_IMAGE_TO_CLIPBOARD', 'COPY_IMAGE_URL_TO_CLIPBOARD')

    def _on_context_menu(self, view, menu, event, hit_test):
        keep = set(getattr(WebKit2.ContextMenuAction, name)
                   for name in self.KEEP_ACTIONS
                   if hasattr(WebKit2.ContextMenuAction, name))
        for item in list(menu.get_items()):
            if item.get_stock_action() not in keep:
                menu.remove(item)

        self._menu_actions = []

        def add(label, callback):
            action = Gio.SimpleAction.new('chacmool-%d' %
                                          len(self._menu_actions), None)
            action.connect('activate', lambda *args: callback())
            self._menu_actions.append(action)
            menu.append(WebKit2.ContextMenuItem.new_from_gaction(
                action, label, None))

        if menu.get_n_items():
            menu.append(WebKit2.ContextMenuItem.new_separator())
        add(_('Select All'), lambda: self.execute_editing_command(
            WebKit2.EDITING_COMMAND_SELECT_ALL))
        if self.handler is not None:
            add(_('Clear'), self.handler.on_clean_selected)
        return False


# GIF o imagen recibida como enlace: se muestra debajo del enlace. Al
# terminar de cargar baja la vista si se estaba viendo el final.
MEDIA_HTML = ('<br><img class="chacmool-media" src="%s" alt="" '
              'style="max-width: 300px; max-height: 300px; '
              'border-radius: 6px; margin-top: 3px;" '
              'onload="var s = scroller(); if (s.scrollHeight - s.scrollTop '
              '- window.innerHeight < this.height + 150) scrollToBottom();">')


def _add_media_html(msg):
    url = getattr(msg, 'media_url', None)
    if url and not getattr(msg, '_media_html', False):
        msg.message += MEDIA_HTML % xml.sax.saxutils.escape(url, {'"': '&quot;'})
        msg._media_html = True


# vista previa de un enlace (p. ej. un video de YouTube): tarjeta con
# miniatura, título y autor. Si los datos aún no se conocen se muestra la
# tarjeta incompleta y, al llegar, se reemplaza entera (WebKit no siempre
# vuelve a dibujar un texto que cambia dentro de la tarjeta).
PREVIEW_HTML = (
    '<a id="%(id)s" class="chacmool-preview" href="%(url)s" title="%(url)s" '
    'style="display: inline-flex; align-items: center; max-width: 440px; '
    'margin-top: 4px; text-decoration: none; color: inherit; '
    'border: 1px solid rgba(128,128,128,0.35); border-radius: 8px; '
    'overflow: hidden; background: rgba(128,128,128,0.08);">'
    '%(image)s'
    '<span style="display: flex; flex-direction: column; '
    'padding: 6px 10px; min-width: 0;">'
    '%(title)s%(author)s'
    '<span style="opacity: 0.6; font-size: 85%%;">&#9654; %(site)s</span>'
    '</span></a>')
PREVIEW_TITLE = ('<b style="display: block; overflow: hidden; '
                 'max-height: 2.6em; line-height: 1.3em;">%s</b>')
PREVIEW_AUTHOR = '<span style="opacity: 0.7; font-size: 90%%;">%s</span>'
PREVIEW_IMAGE = (
    '<img src="%s" alt="" style="width: %dpx; height: %dpx; '
    'object-fit: cover; flex: none;" '
    'onload="var s = scroller(); if (s.scrollHeight - s.scrollTop '
    '- window.innerHeight < this.height + 150) scrollToBottom();" '
    'onerror="this.remove()">')
# el tema agrega cada mensaje un momento después (los junta 25 ms): si la
# tarjeta aún no está en la página se vuelve a intentar
PREVIEW_REPLACE = (
    "(function (id, html) { var tries = 0;"
    " (function replace() { var old = document.getElementById(id);"
    "  if (old) { old.outerHTML = html; }"
    "  else if (tries++ < 50) { setTimeout(replace, 100); } })();"
    "})(%s, %s);")

_preview_count = [0]


def _preview_card(preview, element_id, show_thumbnail):
    '''HTML de la tarjeta con lo que se sabe hasta ahora'''
    def attr(text):
        return xml.sax.saxutils.escape(text or '', {'"': '&quot;'})

    image = ''
    width, height = preview.thumb_size
    if preview.thumbnail and show_thumbnail:
        image = PREVIEW_IMAGE % (attr(preview.thumbnail), width, height)
    return PREVIEW_HTML % {
        'url': attr(preview.url), 'image': image, 'id': element_id,
        'title': PREVIEW_TITLE % attr(preview.title) if preview.title
        else '',
        'author': PREVIEW_AUTHOR % attr(preview.author) if preview.author
        else '',
        'site': attr(preview.site)}


def _add_preview_html(msg, show_thumbnail=True):
    '''agrega la tarjeta al mensaje; devuelve (preview, id, miniaturas)
    si falta pedir los datos, o None'''
    preview = getattr(msg, 'link_preview', None)
    if preview is None or getattr(msg, '_preview_html', False):
        return None
    msg._preview_html = True
    _preview_count[0] += 1
    element_id = 'chacmool-preview-%d' % _preview_count[0]
    msg.message += '<br>' + _preview_card(preview, element_id,
                                          show_thumbnail)
    if preview.ready:
        return None
    return preview, element_id, show_thumbnail


class OutputText(gui.base.OutputText, gtk.Frame):
    '''conversación dibujada con un tema de Adium'''
    NAME = 'Adium Output'
    DESCRIPTION = _('A widget to display conversation messages using '
                    'adium style')
    AUTHOR = 'Mariano Guerra'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    # el tema trae sus propios colores de fondo: el color de los mensajes
    # recibidos no se ajusta al tema de GTK
    OWN_COLORS = True
    # muestra la foto de quien escribe junto a cada mensaje
    SHOWS_AVATARS = True

    __gsignals__ = {
            "search_request": (gobject.SIGNAL_RUN_FIRST,
                gobject.TYPE_NONE,
                (gobject.TYPE_PYOBJECT,))
            }

    def __init__(self, config, handler):
        gtk.Frame.__init__(self)
        gui.base.OutputText.__init__(self, config)
        self.set_shadow_type(gtk.SHADOW_IN)

        self.view = OutputView(gui.theme.conv_theme, handler, config)
        self.view.connect('search_request', self._search_request_cb)
        self.clear()
        self.view.show()
        self.add(self.view)

    def _search_request_cb(self, view, link):
        self.emit("search_request", link)

    def search_text(self, text, prev=False):
        self.view.search_text(text, prev)

    def scroll_to_start(self):
        self.view.scroll_to_start()

    def prepend_messages(self, msgs):
        '''inserta mensajes (gui.Message ya preparados, del más viejo al más
        nuevo) arriba de la conversación, sin recargar la página y sin mover
        lo que se estaba viendo'''
        items = []
        for msg in msgs:
            if msg.type == "status":
                msg.message = Plus.msnplus_strip(msg.message)
            _add_media_html(msg)
            self._fill_preview(_add_preview_html(msg, self._thumbnails()))
            items.append(self.view.theme.format_html(msg))
        self.view.run_script(PREPEND_SCRIPT % json.dumps(items))

    def refresh_image(self, old_path, new_path):
        '''cambia a new_path las imágenes que muestran old_path (p. ej.
        llegó la foto de un participante)'''
        self.view.run_script(
            "(function (oldUrl, newUrl) { var imgs = document.images;"
            " for (var i = 0; i < imgs.length; i++) {"
            "  if (imgs[i].src.split('?')[0] === oldUrl) {"
            "   imgs[i].src = newUrl; } } })(%s, %s);" % (
                json.dumps(utils.path_to_url(old_path)),
                json.dumps(utils.path_to_url(new_path))))

    def clear(self, source="", target="", target_display="",
              source_img="", target_img=""):
        self.view.clear(source, target, target_display, source_img,
                        target_img)
        gui.base.OutputText.clear(self)

    def add_message(self, msg, scroll):
        if msg.type == "status":
            msg.message = Plus.msnplus_strip(msg.message)
        _add_media_html(msg)
        pending = _add_preview_html(msg, self._thumbnails())
        self.view.add_message(msg, self.config.b_allow_auto_scroll)
        self._fill_preview(pending)

    def _thumbnails(self):
        return self.config.get_or_set('b_link_preview_thumbnail', True)

    def _fill_preview(self, pending):
        '''pide título y autor y los pone en la tarjeta ya mostrada'''
        if pending is None:
            return
        from gui.base import LinkPreview
        preview, element_id, show_thumbnail = pending
        view = self.view

        def done(item):
            if item.title or item.author or item.thumbnail:
                view.run_script(PREVIEW_REPLACE % (json.dumps(element_id),
                    json.dumps(_preview_card(item, element_id,
                                             show_thumbnail))))

        LinkPreview.details_async(preview, done)

    def update_p2p(self, account, _type, *what):
        '''new p2p data has been received (custom emoticons)'''
        if _type == 'emoticon':
            _creator, _friendly, path = what
            # ver gui/base/MarkupParser.py
            _id = base64.b64encode((_creator + xml.sax.saxutils.unescape(
                _friendly)).encode('utf-8')).decode('ascii')
            script = ("var now=new Date();var x=document.images;"
                      "for(var i=0;i<x.length;i++){if(x[i].name=='%s')"
                      "{x[i].src='%s?'+now.getTime();}}" % (_id, path))
            self.view.run_script(script)
