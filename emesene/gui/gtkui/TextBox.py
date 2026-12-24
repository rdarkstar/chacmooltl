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

import gtk
import glib
import gobject
import os

import e3
from e3.common import MessageFormatter
import gui
from gui.gtkui import check_gtk3
from . import utils
from . import RichBuffer

from gui.base import Plus

import logging
log = logging.getLogger('gtkui.Textbox')

class TextBox(gtk.ScrolledWindow):
    '''a text box inside a scroll that provides methods to get and set the
    text in the widget'''
    __gsignals__ = {
            "search_request": (gobject.SIGNAL_RUN_FIRST,
                gobject.TYPE_NONE,
                (gobject.TYPE_PYOBJECT,))
            }

    def __init__(self, config, on_drag_data_received=None):
        '''constructor'''
        gtk.ScrolledWindow.__init__(self)

        self.config = config

        self.set_policy(gtk.POLICY_AUTOMATIC, gtk.POLICY_AUTOMATIC)
        self._textbox = InputView()
        self._textbox.set_left_margin(4)
        self._textbox.set_right_margin(4)
        self._textbox.set_pixels_above_lines(4)
        self._textbox.set_pixels_below_lines(4)
        self._textbox.set_wrap_mode(gtk.WRAP_WORD_CHAR)
        self._textbox.show()

        if on_drag_data_received is not None:
            self.on_drag_data_received = on_drag_data_received
            self._textbox.drag_dest_add_uri_targets()
            self._textbox.connect('drag-data-received', self.on_drag_data_received)

        self._buffer = RichBuffer.RichBuffer()
        self._buffer.connect('search_request', self._search_request_cb)

        self._textbox.set_buffer(self._buffer)
        self._textbox.connect_after('copy-clipboard', self._on_copy_clipboard)
        self.add(self._textbox)
        self.widgets = {}

    def _search_request_cb(self, texbox, link):
        self.emit("search_request", link)

    def clear(self):
        '''clear the content'''
        self._buffer.set_text('')
        self.widgets = {}

    def _append(self, text, scroll=True, fg_color=None, bg_color=None,
        font=None, size=None, bold=False, italic=False, underline=False,
        strike=False):
        '''append text to the widget'''
        self._buffer.put_text(text, fg_color, bg_color, font, size, bold,
            italic, underline, strike)

        if scroll:
            self.scroll_to_end()

    def append(self, text, scroll=True):
        '''append formatted text to the widget'''
        self._buffer.put_formatted(text)
        for anchor in list(self._buffer.widgets.keys()):
            obj = self._buffer.widgets[anchor]
            if obj is not None:
                if isinstance(obj, gtk.Widget):
                    self.add_widget_at_anchor(anchor, obj)
                else:
                    path, tip = obj
                    try:
                        self.add_image_at_anchor(anchor, path, tip)
                    except gobject.GError:
                        #custom emoticon not yet downloaded
                        pass

        if scroll:
            self.scroll_to_end()

    def add_image_at_anchor(self, anchor, path, tip):
        ''' Reads path as image and adds the image in anchor '''
        pixbuf = gtk.gdk.PixbufAnimation.new_from_file(path)
        widget = gtk.Image()
        widget.set_from_animation(pixbuf)
        widget.set_tooltip_text(tip)
        self.add_widget_at_anchor(anchor,widget)

    def add_widget_at_anchor(self, anchor, widget):
        self._textbox.add_child_at_anchor(widget, anchor)
        self.widgets[anchor] = widget
        if anchor in list(self._buffer.widgets.keys()):
            del self._buffer.widgets[anchor]
        widget.show()

    def mark_boundary(self):
        '''recuerda la posición actual del final (donde empiezan los
        mensajes que ya estaban antes de cargar los anteriores)'''
        buf = self._buffer
        if getattr(self, '_boundary', None) is not None:
            buf.delete_mark(self._boundary)
        self._boundary = buf.create_mark(None, buf.get_end_iter(), True)

    def scroll_to_boundary(self):
        '''deja a la vista los mensajes que ya se estaban leyendo'''
        if getattr(self, '_boundary', None) is not None:
            self._textbox.scroll_to_mark(self._boundary, 0.0, True,
                                         0.0, 0.0)
        return False

    def scroll_to_start(self):
        '''scroll to the beginning of the content'''
        adjustment = self.get_vadjustment()
        adjustment.set_value(adjustment.get_lower())

    def scroll_to_end(self):
        '''scroll to the end of the content'''
        end_iter = self._buffer.get_end_iter()
        self._buffer.place_cursor(end_iter)
        self._textbox.scroll_mark_onscreen(self._buffer.get_insert())

    def _set_text(self, text):
        '''set the text on the widget'''
        self._buffer.set_text(text)

    def _replace_emo_with_shortcut(self):
        if not self._buffer.get_has_selection():
            bounds = self._buffer.get_bounds()
            self._buffer.select_range(bounds[0],bounds[1])

        try:
            start, end = self._buffer.get_selection_bounds()
        except ValueError:
            return ""

        if start.get_offset() > end.get_offset():
            start, end = end, start #set the right begining

        selection = self._buffer.get_slice(start, end, include_hidden_chars=False)
        char = "\uFFFC" #it means "widget or pixbuf here"

        return_string = ""
        for part in str(selection):
            if part == char:
                anchor = start.get_child_anchor()
                if anchor is not None:
                    widget = self.widgets[anchor]
                    if isinstance(widget, gtk.Image):
                        part = widget.get_tooltip_text()
                    elif isinstance(widget, gtk.Label):
                        part = widget.get_text()
            return_string += part #new string with replacements
            start.forward_char()
        return return_string

    def _on_copy_clipboard(self, textview):
        ''' replaces the copied text with a new text with the
        alt text of the images selected at copying '''
        buffer = self._buffer
        if buffer.get_has_selection():
            text = self._replace_emo_with_shortcut()

            # replace clipboard content
            gtk.clipboard_get().set_text(text, -1)
            gtk.clipboard_get().store()

    def _get_text(self):
        '''return the text of the widget'''
        bounds = self._buffer.get_bounds()
        self._buffer.select_range(bounds[0],bounds[1])
        text = self._replace_emo_with_shortcut()
        end = self._buffer.get_end_iter()
        self._buffer.select_range(end, end)
        return text

    text = property(fget=_get_text, fset=_set_text)

class InputView(gtk.TextView):

    __gsignals__ = {
        'message-send':(gobject.SIGNAL_RUN_LAST|gobject.SIGNAL_ACTION,
                        gobject.TYPE_NONE, ())
    }

    def __init__(self):
        gobject.GObject.__init__(self)
        gtk.TextView.__init__(self)
        # True: Enter envía y Mayús+Enter hace salto de línea.
        # False: Enter hace salto de línea; se envía con el botón Enviar
        # o con Ctrl+Enter.
        self.enter_sends = True
        self.connect('key-press-event', self.on_key_press_event)

        if check_gtk3():
            targets = [gtk.TargetEntry.new('emesene-invite', 0, 3)]
        else:
            targets = [('emesene-invite', 0, 3)]

        self.drag_dest_set(0, targets, gtk.gdk.ACTION_DEFAULT)

    def on_key_press_event(self, widget, event):
        if event.keyval not in [gtk.keysyms.Return, gtk.keysyms.KP_Enter]:
            return False
        if self.enter_sends:
            send = not event.state & gtk.gdk.SHIFT_MASK
        else:
            send = bool(event.state & gtk.gdk.CONTROL_MASK)
        if not send:
            return False  # salto de línea normal

        if not check_im_context_filter_keypress(self, event):
            self.emit('message-send')
        return True

class InputText(TextBox):
    '''a widget that is used to insert the messages to send'''
    NAME = 'Input Text'
    DESCRIPTION = 'A widget to enter messages on the conversation'
    AUTHOR = 'Mariano Guerra'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, session, on_send_message, on_cycle_history,
                on_drag_data_received, send_typing_notification):
        '''constructor'''
        TextBox.__init__(self, session.config, on_drag_data_received)
        self.on_send_message = on_send_message
        self.on_cycle_history = on_cycle_history
        self.send_typing_notification = send_typing_notification
        self._tag = None
        self._textbox.connect('key-press-event', self._on_key_press_event)
        self._buffer.connect('changed', self.on_changed_event)
        self.session = session

        self.changed = False
        self.parse_timeout = None
        self.typing_timeout = None
        self.invisible_tag = gtk.TextTag()
        self.invisible_tag.set_property('invisible', True)
        self._buffer.get_tag_table().add(self.invisible_tag)

        self.spell_checker = None

        #FIXME: gtk2 only as there isn't gtk3 package yet
        if not check_gtk3() and self.config.b_enable_spell_check:
            try:
                import gtkspell
                spell_lang = self.config.get_or_set("spell_lang", "en")
                self.spell_checker = gtkspell.Spell(self._textbox, spell_lang)
            except Exception as e:
                log.warning("Could not load spell-check: %s" % e)

        self._textbox.connect_after('message-send', self._on_message_send)

    def _on_message_send(self, widget):
        '''callback called when enter is pressed in the input widget'''

        if self.text == "":
            return True

        self.on_send_message(self.text)
        self.text = ''

        return True

    def grab_focus(self):
        """
        override grab_focus method
        """
        self._textbox.grab_focus()

    def set_enter_sends(self, enter_sends):
        '''True: Enter envía (Mayús+Enter, salto de línea). False: Enter
        hace salto de línea y se envía con el botón o con Ctrl+Enter'''
        self._textbox.enter_sends = enter_sends

    def send(self):
        '''envía lo escrito (botón Enviar)'''
        self._on_message_send(self._textbox)

    def _on_key_press_event(self, widget, event):
        '''method called when a key is pressed on the input widget'''
        self.changed = True
        self.apply_tag()

        if ( event.state & gtk.gdk.CONTROL_MASK ) and \
                 ( event.keyval == gtk.keysyms.p or \
                    event.keyval == gtk.keysyms.Up ):

            if not check_im_context_filter_keypress(self._textbox, event):
                self.on_cycle_history()
            return True
        elif ( event.state & gtk.gdk.CONTROL_MASK ) and \
                ( event.keyval == gtk.keysyms.n or \
                    event.keyval == gtk.keysyms.Down ):

            if not check_im_context_filter_keypress(self._textbox, event):
                self.on_cycle_history(1)
            return True
        else:
            if self.typing_timeout is None:
                self.send_typing_notification()
                self.typing_timeout = gobject.timeout_add_seconds(3, self.reset_typing_timeout)

        if self.parse_timeout is None:
            self.parse_timeout = gobject.timeout_add(500, self.parse_emotes)

    def reset_typing_timeout(self):
        '''emit typing notification'''
        self.typing_timeout = None
        return False

    def parse_emotes(self):
        """
        parse the emoticons in the widget and replace them with
        images
        """
        if self.changed:
          self.changed = False
          emote_theme = gui.theme.emote_theme

          emcache = self.session.caches.get_emoticon_cache(self.session.account.account)

          for code, path in emote_theme.shortcuts_by_length(emcache.list()):
              if not path.startswith(emote_theme.path):
                  path = os.path.join(emcache.path, path)

              start = self._buffer.get_start_iter()
              result = start.forward_search(code,
                      gtk.TEXT_SEARCH_VISIBLE_ONLY, None)

              if result is None:
                  continue

              while result is not None:
                  position, end = result
                  mark_begin = self._buffer.create_mark(None, start, False)
                  mark_end = self._buffer.create_mark(None, end, False)

                  self._buffer.delete(position, end)
                  pos = self._buffer.get_iter_at_mark(mark_end)
                  anchor = self._buffer.create_child_anchor(pos)

                  self.add_image_at_anchor(anchor, path, code)

                  start = self._buffer.get_iter_at_mark(mark_end)
                  result = start.forward_search(code,
                          gtk.TEXT_SEARCH_VISIBLE_ONLY, None)
                  self._buffer.delete_mark(mark_begin)
                  self._buffer.delete_mark(mark_end)

        self.parse_timeout = None
        return False

    def update_style(self, style):
        '''update the global style of the widget'''
        if style is None:
            return

        try:
            color = gtk.gdk.color_parse('#' + style.color.to_hex())
            gtk.gdk.colormap_get_system().alloc_color(color)
        except ValueError:
            return

        is_new = False
        if self._tag is None:
            self._tag = gtk.TextTag()
            is_new = True

        self._tag.set_property('font-desc',
            utils.style_to_pango_font_description(style))

        self._tag.set_property('foreground', '#' + style.color.to_hex())
        self._tag.set_property('strikethrough', style.strike)
        self._tag.set_property('underline', style.underline)

        if is_new:
            self._buffer.get_tag_table().add(self._tag)

        if self.spell_checker:
            buffer = self._textbox.get_buffer()

            if not buffer:
                return

            table = buffer.get_tag_table()
            if not table:
                return

            tag = table.lookup('gtkspell-misspelled')
            if not tag:
                return

            tag.set_priority(table.get_size() - 1)

        self.apply_tag()

    def on_changed_event(self, *args):
        '''called when the content of the buffer changes'''
        self.apply_tag()

    def apply_tag(self):
        '''apply the tag that contains the global style to the text in
        the widget'''
        if self._tag:
            self._buffer.apply_tag(self._tag, self._buffer.get_start_iter(),
                self._buffer.get_end_iter())


# burbujas de los mensajes (ver OutputText.add_message)
BUBBLE_IN = 'bubble-in'
BUBBLE_OUT = 'bubble-out'
BUBBLE_GAP = 'bubble-gap'
BUBBLE_SIDE = 56    # espacio libre del lado contrario, en píxeles
BUBBLE_PAD = 6      # separación del borde de la ventana
BUBBLE_INDENT = 6   # aire entre el borde de la burbuja y el texto


MEDIA_MAX = 300     # tamaño máximo de GIF e imágenes en la conversación


PREVIEW_W, PREVIEW_H = 160, 90     # miniatura de la vista previa
PREVIEW_TEXT_W = 240               # ancho del título y el canal


def _cover(pixbuf, width, height):
    '''recorta y escala pixbuf para llenar width x height (como una
    miniatura de video, sin franjas negras)'''
    src_w, src_h = pixbuf.get_width(), pixbuf.get_height()
    scale = max(width / float(src_w), height / float(src_h))
    new_w = max(width, int(round(src_w * scale)))
    new_h = max(height, int(round(src_h * scale)))
    scaled = pixbuf.scale_simple(new_w, new_h, gtk.gdk.INTERP_BILINEAR)
    return scaled.new_subpixbuf((new_w - width) // 2, (new_h - height) // 2,
                                width, height)


def _preview_card(preview, pixbuf):
    '''botón con miniatura, título y autor; al hacer clic abre el enlace'''
    from gi.repository import Gtk, Pango
    import gui.base.Desktop

    button = Gtk.Button()
    button.set_relief(Gtk.ReliefStyle.NORMAL)
    button.set_tooltip_text(preview.url)
    button.connect('clicked', lambda _b: gui.base.Desktop.open(preview.url))

    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    if pixbuf is not None:
        box.pack_start(Gtk.Image.new_from_pixbuf(pixbuf), False, False, 0)

    texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    texts.set_valign(Gtk.Align.CENTER)
    # dentro del TextView las etiquetas no reciben ancho por sí solas
    texts.set_size_request(PREVIEW_TEXT_W, -1)

    def label(markup, dim=False):
        widget = Gtk.Label()
        widget.set_markup(markup)
        widget.set_xalign(0)
        widget.set_line_wrap(True)
        widget.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        widget.set_max_width_chars(34)
        widget.set_width_chars(20)
        widget.set_lines(2)
        widget.set_ellipsize(Pango.EllipsizeMode.END)
        if dim:
            widget.set_opacity(0.7)
        texts.pack_start(widget, False, False, 0)

    from xml.sax.saxutils import escape
    if preview.title:
        label('<b>%s</b>' % escape(preview.title))
    if preview.author:
        label('<small>%s</small>' % escape(preview.author), True)
    label('<small>\u25b6 %s</small>' % escape(preview.site), True)
    box.pack_start(texts, True, True, 0)

    button.add(box)
    button.show_all()
    return button


def _fit(pixbuf, size):
    '''reduce pixbuf para que quepa en size x size'''
    width, height = pixbuf.get_width(), pixbuf.get_height()
    if width <= size and height <= size:
        return pixbuf
    scale = min(float(size) / width, float(size) / height)
    from gi.repository import GdkPixbuf
    return pixbuf.scale_simple(max(1, int(width * scale)),
                               max(1, int(height * scale)),
                               GdkPixbuf.InterpType.BILINEAR)


def _mix(color_a, color_b, amount):
    '''color entre a y b (amount=0 → a, 1 → b)'''
    from gi.repository import Gdk
    return Gdk.RGBA(color_a.red + (color_b.red - color_a.red) * amount,
                    color_a.green + (color_b.green - color_a.green) * amount,
                    color_a.blue + (color_b.blue - color_a.blue) * amount,
                    1.0)


class OutputText(gui.base.OutputText, TextBox):
    '''a widget that is used to display the messages on the conversation'''
    NAME = 'Output Text'
    DESCRIPTION = _('A widget to display the conversation messages')
    AUTHOR = 'Mariano Guerra'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, config, handler):
        '''constructor'''
        TextBox.__init__(self, config)
        gui.base.OutputText.__init__(self, config)
        self.formatter = MessageFormatter()
        self._last_bubble = None
        self._generation = 0
        self.set_shadow_type(gtk.SHADOW_IN)
        self._textbox.set_editable(False)
        self._textbox.set_cursor_visible(False)
        self.clear()

    def add_message(self, msg, scroll):
        bubble = None
        if msg.type == "status":
            msg.message = Plus.msnplus_strip(msg.message)
            text = self.formatter.format_information(msg.message)
        else:
            msg.alias = Plus.msnplus_strip(msg.alias)
            if isinstance(msg.display_name, list):
                msg.display_name = msg.display_name[0] if msg.display_name else ''
                msg.display_name = Plus.msnplus_strip(str(msg.display_name))
            text = self.formatter.format(msg)
            if self.config.get_or_set('b_conversation_bubbles', True):
                bubble = BUBBLE_IN if msg.incoming else BUBBLE_OUT

        if bubble is None:
            self._last_bubble = None
            TextBox.append(self, text, False)
            self._append_media(msg)
            self._append_preview(msg)
            if scroll:
                self.scroll_to_end()
            return

        self._ensure_bubble_tags()
        buf = self._buffer
        # cada vez que cambia quien escribe va una línea delgada sin fondo
        # que separa las burbujas; los mensajes seguidos de la misma persona
        # quedan juntos en una sola burbuja
        if buf.get_char_count() > 0 and (msg.first or
                                         self._last_bubble != bubble):
            buf.insert_with_tags_by_name(buf.get_end_iter(), '\n',
                                         BUBBLE_GAP)
        start = buf.create_mark(None, buf.get_end_iter(), True)
        TextBox.append(self, text, False)
        self._append_media(msg)
        self._append_preview(msg)
        buf.apply_tag_by_name(bubble, buf.get_iter_at_mark(start),
                              buf.get_end_iter())
        buf.delete_mark(start)
        self._last_bubble = bubble
        if scroll:
            self.scroll_to_end()

    def _append_media(self, msg):
        '''si el mensaje es un GIF o imagen, deja su lugar debajo del enlace
        y la muestra cuando termine de descargarse'''
        url = getattr(msg, 'media_url', None)
        if not url:
            return
        from .GifPicker import load_media_async
        buf = self._buffer
        # TextBox.append termina con salto de línea: la imagen irá en su
        # propia línea, dentro de la misma burbuja. Se marca el lugar y se
        # inserta ya descargada (el TextView no recoloca bien sus widgets
        # si uno cambia de tamaño después de insertado)
        mark = buf.create_mark(None, buf.get_end_iter(), True)
        buf.insert(buf.get_end_iter(), '\n')
        generation = self._generation

        def loaded(animation):
            if generation != self._generation or mark.get_deleted():
                return
            if animation is None:
                buf.delete_mark(mark)
                return
            at_end = self._is_at_end()
            image = gtk.Image()
            image.set_tooltip_text(url)
            if animation.is_static_image():
                image.set_from_pixbuf(
                    _fit(animation.get_static_image(), MEDIA_MAX))
            else:
                image.set_from_animation(animation)
            anchor = buf.create_child_anchor(buf.get_iter_at_mark(mark))
            buf.delete_mark(mark)
            self.add_widget_at_anchor(anchor, image)
            if at_end:
                glib.idle_add(self.scroll_to_end)

        load_media_async(url, loaded)

    def _append_preview(self, msg):
        '''tarjeta de vista previa (p. ej. un video de YouTube) debajo del
        mensaje: se inserta cuando ya se tienen el título y la miniatura'''
        preview = getattr(msg, 'link_preview', None)
        if preview is None:
            return
        from gui.base import LinkPreview
        from .GifPicker import load_media_async
        buf = self._buffer
        mark = buf.create_mark(None, buf.get_end_iter(), True)
        buf.insert(buf.get_end_iter(), '\n')
        generation = self._generation

        def insert(pixbuf):
            if generation != self._generation or mark.get_deleted():
                return
            if pixbuf is None and not preview.title:
                buf.delete_mark(mark)
                return
            at_end = self._is_at_end()
            card = _preview_card(preview, pixbuf)
            anchor = buf.create_child_anchor(buf.get_iter_at_mark(mark))
            buf.delete_mark(mark)
            self.add_widget_at_anchor(anchor, card)
            if at_end:
                glib.idle_add(self.scroll_to_end)

        def got_thumbnail(animation):
            pixbuf = None
            if animation is not None:
                width, height = preview.thumb_size
                pixbuf = _cover(animation.get_static_image(), width, height)
            insert(pixbuf)

        def got_details(_preview):
            if not preview.thumbnail or not show_thumbnail:
                insert(None)
            else:
                load_media_async(preview.thumbnail, got_thumbnail)

        show_thumbnail = self.config.get_or_set('b_link_preview_thumbnail',
                                                True)
        LinkPreview.details_async(preview, got_details)

    def _is_at_end(self):
        adj = self.get_vadjustment()
        return adj.get_value() + adj.get_page_size() >= \
            adj.get_upper() - 40

    def clear(self, *args, **kwargs):
        '''clear the content'''
        self._generation += 1
        self._last_bubble = None
        TextBox.clear(self)
        gui.base.OutputText.clear(self)

    # ------------------------------------------------------------------
    # burbujas: fondo de color por mensaje, recibidos a la izquierda y
    # enviados a la derecha. Los colores salen del tema (claro u oscuro).

    def _ensure_bubble_tags(self):
        table = self._buffer.get_tag_table()
        if table.lookup(BUBBLE_IN) is not None:
            return
        base, text, accent = self._theme_colors()
        self._buffer.create_tag(BUBBLE_IN,
            paragraph_background_rgba=_mix(base, text, 0.10),
            left_margin=BUBBLE_PAD, right_margin=BUBBLE_SIDE,
            indent=BUBBLE_INDENT)
        self._buffer.create_tag(BUBBLE_OUT,
            paragraph_background_rgba=_mix(base, accent, 0.28),
            left_margin=BUBBLE_SIDE, right_margin=BUBBLE_PAD,
            indent=BUBBLE_INDENT)
        self._buffer.create_tag(BUBBLE_GAP, size_points=2,
            pixels_above_lines=0, pixels_below_lines=0)

    def _theme_colors(self):
        '''(fondo, texto, color de selección) del tema actual'''
        from gi.repository import Gdk
        context = self._textbox.get_style_context()

        def lookup(names, fallback):
            for name in names:
                found, color = context.lookup_color(name)
                if found:
                    return color
            return Gdk.RGBA(*fallback)

        base = lookup(('theme_base_color', 'base_color'), (1, 1, 1, 1))
        text = lookup(('theme_text_color', 'text_color'), (0, 0, 0, 1))
        accent = lookup(('theme_selected_bg_color', 'selected_bg_color'),
                        (0.21, 0.52, 0.89, 1))
        return base, text, accent

    def update_p2p(self, account, _type, *what):
        ''' new p2p data has been received (custom emoticons) '''
        if _type == 'emoticon':
            # en Windows el mensaje guarda la ruta como «C:/Users/...» (sale
            # de una URL file://) y la descarga avisa con «C:\\Users\\...»:
            # se comparan normalizadas para que la imagen sí se ponga
            def same(one, other):
                norm = lambda p: os.path.normcase(os.path.normpath(p))
                return norm(one) == norm(other)

            for anchor in list(self._buffer.widgets.keys()):
                obj = self._buffer.widgets[anchor]
                if obj is not None and not isinstance(obj, gtk.Widget):
                    path, tip = obj
                    if same(path, what[2]):
                        self.add_image_at_anchor(anchor, path, tip)

def check_im_context_filter_keypress(target, event):
    ''' return True if the event is handled by Input Method '''
    if hasattr(target, 'im_context_filter_keypress') and \
       target.im_context_filter_keypress(event):
        return True
    return False
