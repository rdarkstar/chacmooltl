# -*- coding: utf-8 -*-

#    This file is part of Chac Mool Messenger (based on emesene).
#
#    Chac Mool Messenger is free software; you can redistribute it and/or
#    modify it under the terms of the GNU General Public License as published
#    by the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
#
#    See the file COPYING for details.

'''Ventanas emergentes de Chac Mool, al estilo de las del MSN Messenger.

Funcionan igual en Windows y en Linux (no dependen de las notificaciones
del sistema):

- aparecen en la esquina inferior o superior derecha, dentro del área de
  trabajo (sin tapar la barra de tareas ni los paneles);
- entran deslizándose y salen desvaneciéndose;
- si llegan varias se apilan (hasta MAX_VISIBLE; las demás esperan);
- si el mismo contacto escribe otra vez, se agrega a su ventana;
- con el ratón encima no se cierran; al hacer clic se abre la conversación.

Configuración (la pone configure() con la de la cuenta):
  s_popup_position   'bottom-right' (por omisión) o 'top-right'
  i_popup_seconds    segundos que se muestran (por omisión 7)
'''

import os
import logging

import cairo
from gi.repository import Gtk, Gdk, GdkPixbuf, GLib, Pango

from gui.base import Plus
import Info

log = logging.getLogger('gui.common.GtkNotification')

NAME = 'GtkNotification'
DESCRIPTION = 'Chac Mool pop-up notifications (MSN Messenger style)'
AUTHOR = 'arielj, Chac Mool Messenger'
WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

WIDTH = 300
AVATAR = 52
MARGIN = 12          # separación del borde de la pantalla
GAP = 8              # separación entre ventanas apiladas
RADIUS = 10
MAX_VISIBLE = 4
MAX_LINES = 4        # renglones de texto que se conservan al agregar
SLIDE = 36           # píxeles que recorre al entrar
ANIM_MS = 220
FADE_MS = 260

# colores (fijos para que se lean igual con cualquier tema)
HEADER_TOP = (0.83, 0.95, 0.90)      # jade claro
HEADER_BOTTOM = (0.68, 0.88, 0.79)
BODY_TOP = (1.00, 0.985, 0.965)       # crema
BODY_BOTTOM = (1.00, 0.925, 0.875)    # durazno claro
BORDER = (0.84, 0.58, 0.45)
HEADER_TEXT = '#2f6f5a'
TITLE_TEXT = '#4a2c1f'
BODY_TEXT = '#5b4034'
HEADER_H = 26

_config = None
_visible = []        # ventanas en pantalla, en orden de llegada
_queue = []          # (title, text, picture, callback) esperando lugar


def configure(config):
    '''usa la configuración de la cuenta (posición y duración)'''
    global _config
    _config = config


def _position():
    if _config is not None:
        value = _config.get_or_set('s_popup_position', 'bottom-right')
        if value in ('bottom-right', 'top-right'):
            return value
    return 'bottom-right'


def _seconds():
    if _config is not None:
        try:
            return max(2, int(_config.get_or_set('i_popup_seconds', 7)))
        except (TypeError, ValueError):
            pass
    return 7


def GtkNotification(title, text, picture_path=None, const=None,
                    callback=None, tooltip=None):
    '''muestra una ventana emergente (misma firma que los demás sistemas
    de notificación del programa)'''
    title = title or ''
    if const == 'message-im':
        title = Plus.msnplus_strip(title)
    text = Plus.msnplus_strip(text or '')

    # el mismo contacto otra vez: se agrega a su ventana
    for toast in _visible:
        if toast.title == title and not toast.closing:
            toast.append_text(text)
            return
    for item in _queue:
        if item[0] == title:
            item[1] = _join(item[1], text)
            return

    if len(_visible) >= MAX_VISIBLE:
        _queue.append([title, text, picture_path, callback])
        return
    log.info('pop-up: %s', title)
    try:
        Toast(title, text, picture_path, callback).appear()
    except Exception:
        log.exception('could not show the pop-up')


def _join(old, new):
    lines = (old + '\n' + new).strip('\n').split('\n')
    return '\n'.join(lines[-MAX_LINES:])


def _workarea():
    '''rectángulo útil de la pantalla principal (x, y, ancho, alto)'''
    display = Gdk.Display.get_default()
    try:
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        area = monitor.get_workarea()
        return area.x, area.y, area.width, area.height
    except Exception:
        screen = Gdk.Screen.get_default()
        return 0, 0, screen.get_width(), screen.get_height()


def _is_wayland():
    display = Gdk.Display.get_default()
    return display is not None and 'Wayland' in type(display).__name__


def _relayout(animate=True):
    '''recoloca las ventanas visibles, apiladas desde la esquina'''
    x0, y0, width, height = _workarea()
    bottom = _position() == 'bottom-right'
    offset = 0
    for toast in _visible:
        w, h = toast.get_size()
        x = x0 + width - w - MARGIN
        if bottom:
            y = y0 + height - MARGIN - offset - h
        else:
            y = y0 + MARGIN + offset
        toast.target = (x, y)
        if animate and toast.shown:
            toast.glide_to(x, y)
        offset += h + GAP


def _rounded(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -1.5708, 0)
    cr.arc(x + w - r, y + h - r, r, 0, 1.5708)
    cr.arc(x + r, y + h - r, r, 1.5708, 3.1416)
    cr.arc(x + r, y + r, r, 3.1416, 4.7124)
    cr.close_path()


def _load_avatar(picture_path):
    if not picture_path:
        return None
    path = picture_path
    if path.startswith('file://'):
        # el programa arma "file://" + ruta: en Windows queda
        # "file://C:/...", que no es una URI válida; se quita el prefijo
        path = path[len('file://'):]
        if not os.path.exists(path):
            try:
                path = GLib.filename_from_uri(picture_path)[0]
            except Exception:
                return None
    if not os.path.exists(path):
        return None
    try:
        return GdkPixbuf.Pixbuf.new_from_file_at_scale(path, AVATAR, AVATAR,
                                                       True)
    except Exception as ex:
        log.debug('could not load %s: %s', path, ex)
        return None


class Toast(Gtk.Window):
    '''una ventana emergente'''

    def __init__(self, title, text, picture_path, callback):
        wayland = _is_wayland()
        Gtk.Window.__init__(
            self, type=Gtk.WindowType.TOPLEVEL if wayland
            else Gtk.WindowType.POPUP)
        if wayland:
            # en Wayland las ventanas emergentes necesitan padre; ésta se
            # muestra como notificación normal (la ubica el compositor)
            self.set_decorated(False)
            self.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
            self.set_skip_taskbar_hint(True)
            self.set_skip_pager_hint(True)
            self.set_keep_above(True)
            self.set_accept_focus(False)

        self.title = title
        self.text = text
        self.callback = callback
        self.closing = False
        self.shown = False
        self.target = (0, 0)
        self._timer = None
        self._anim = None
        self._hover = False

        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        self.composited = visual is not None and screen.is_composited()
        if self.composited:
            self.set_visual(visual)
        self.set_app_paintable(True)
        self.set_default_size(WIDTH, -1)
        self.set_size_request(WIDTH, -1)
        self.connect('draw', self._on_draw)

        self.add_events(Gdk.EventMask.BUTTON_RELEASE_MASK |
                        Gdk.EventMask.ENTER_NOTIFY_MASK |
                        Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect('button-release-event', self._on_click)
        self.connect('enter-notify-event', self._on_enter)
        self.connect('leave-notify-event', self._on_leave)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(outer)

        # encabezado: nombre del programa y botón cerrar
        header = Gtk.Box(spacing=6)
        header.set_size_request(-1, HEADER_H)
        header.set_margin_start(10)
        header.set_margin_end(4)
        app = Gtk.Label()
        app.set_markup('<span size="small" weight="bold" foreground="%s">'
                       '%s</span>' % (HEADER_TEXT,
                                      GLib.markup_escape_text(Info.EMESENE_NAME)))
        app.set_xalign(0.0)
        close = Gtk.Button()
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.set_can_focus(False)
        close_label = Gtk.Label()
        close_label.set_markup('<span foreground="%s" weight="bold">×</span>'
                               % HEADER_TEXT)
        close.add(close_label)
        close.set_tooltip_text(_('Close'))
        close.connect('clicked', lambda *a: self.dismiss())
        header.pack_start(app, True, True, 0)
        header.pack_end(close, False, False, 0)
        outer.pack_start(header, False, False, 0)

        # cuerpo: avatar y texto
        body = Gtk.Box(spacing=10)
        body.set_margin_start(12)
        body.set_margin_end(12)
        body.set_margin_top(10)
        body.set_margin_bottom(12)
        try:
            self.avatar = _load_avatar(picture_path)
        except Exception as ex:
            # sin avatar, pero la ventana se muestra igual
            log.debug('avatar not loaded: %s', ex)
            self.avatar = None
        if self.avatar is not None:
            area = Gtk.DrawingArea()
            area.set_size_request(AVATAR, AVATAR)
            area.set_valign(Gtk.Align.START)
            area.connect('draw', self._on_draw_avatar)
            body.pack_start(area, False, False, 0)

        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.title_label = Gtk.Label()
        self.title_label.set_markup(
            '<span weight="bold" foreground="%s">%s</span>'
            % (TITLE_TEXT, GLib.markup_escape_text(title)))
        self.title_label.set_xalign(0.0)
        self.title_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.text_label = Gtk.Label()
        self.text_label.set_xalign(0.0)
        self.text_label.set_yalign(0.0)
        self.text_label.set_line_wrap(True)
        self.text_label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.text_label.set_max_width_chars(30)
        self.text_label.set_lines(MAX_LINES)
        self.text_label.set_ellipsize(Pango.EllipsizeMode.END)
        self._set_text()
        texts.pack_start(self.title_label, False, False, 0)
        texts.pack_start(self.text_label, False, False, 0)
        body.pack_start(texts, True, True, 0)
        outer.pack_start(body, False, False, 0)

        outer.show_all()

    # ------------------------------------------------------------------
    # dibujo

    def _on_draw(self, widget, cr):
        width = self.get_allocated_width()
        height = self.get_allocated_height()
        radius = RADIUS if self.composited else 0

        if self.composited:
            cr.set_operator(cairo.OPERATOR_SOURCE)
            cr.set_source_rgba(0, 0, 0, 0)
            cr.paint()
            cr.set_operator(cairo.OPERATOR_OVER)

        # cuerpo
        _rounded(cr, 0.5, 0.5, width - 1, height - 1, radius)
        gradient = cairo.LinearGradient(0, 0, 0, height)
        gradient.add_color_stop_rgb(0, *BODY_TOP)
        gradient.add_color_stop_rgb(1, *BODY_BOTTOM)
        cr.set_source(gradient)
        cr.fill_preserve()
        cr.save()
        cr.clip()
        # encabezado
        header = cairo.LinearGradient(0, 0, 0, HEADER_H)
        header.add_color_stop_rgb(0, *HEADER_TOP)
        header.add_color_stop_rgb(1, *HEADER_BOTTOM)
        cr.rectangle(0, 0, width, HEADER_H)
        cr.set_source(header)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.55)
        cr.rectangle(0, 0, width, 1)
        cr.fill()
        cr.restore()
        # borde
        _rounded(cr, 0.5, 0.5, width - 1, height - 1, radius)
        cr.set_source_rgb(*BORDER)
        cr.set_line_width(1.2)
        cr.stroke()
        return False

    def _on_draw_avatar(self, widget, cr):
        pixbuf = self.avatar
        x = (AVATAR - pixbuf.get_width()) / 2.0
        y = (AVATAR - pixbuf.get_height()) / 2.0
        _rounded(cr, 0.5, 0.5, AVATAR - 1, AVATAR - 1, 7)
        cr.set_source_rgb(1, 1, 1)
        cr.fill_preserve()
        cr.save()
        cr.clip()
        Gdk.cairo_set_source_pixbuf(cr, pixbuf, x, y)
        cr.paint()
        cr.restore()
        _rounded(cr, 0.5, 0.5, AVATAR - 1, AVATAR - 1, 7)
        cr.set_source_rgb(*BORDER)
        cr.set_line_width(1)
        cr.stroke()
        return False

    def _set_text(self):
        self.text_label.set_markup('<span foreground="%s">%s</span>' % (
            BODY_TEXT, GLib.markup_escape_text(self.text)))
        self.text_label.set_visible(bool(self.text))

    # ------------------------------------------------------------------
    # aparecer / desaparecer

    def appear(self):
        _visible.append(self)
        self.realize()
        _relayout(animate=False)
        x, y = self.target
        start = y + SLIDE if _position() == 'bottom-right' else y - SLIDE
        self.move(x, start)
        if self.composited:
            self.set_opacity(0.0)
        self.show()
        self.shown = True
        log.info('pop-up at %s,%s size %sx%s (work area %s, composited %s)',
                 x, y, self.get_size()[0], self.get_size()[1], _workarea(),
                 self.composited)
        self._animate((x, start), (x, y), 0.0, 1.0, ANIM_MS)
        self._start_timer()
        # por si el sistema no completa la animación: visible y en su lugar
        GLib.timeout_add(ANIM_MS + 400, self._ensure_visible)

    def _ensure_visible(self):
        if not self.closing and self.get_mapped():
            if self.composited and self.get_opacity() < 0.99:
                log.info('pop-up: fade-in did not finish, forcing it')
                self.set_opacity(1.0)
            if self._anim is None:
                self.move(*self.target)
        return False

    def append_text(self, text):
        self.text = _join(self.text, text)
        self._set_text()
        self._start_timer()
        GLib.idle_add(lambda: _relayout() and False)

    def glide_to(self, x, y):
        self._animate(self.get_position(), (x, y), None, None, ANIM_MS)

    def dismiss(self):
        '''cerrar (con desvanecimiento si se puede)'''
        if self.closing:
            return
        self.closing = True
        self._stop_timer()
        if self.composited:
            self._animate(None, None, self.get_opacity(), 0.0, FADE_MS,
                          self._destroyed)
        else:
            self._destroyed()

    def _destroyed(self):
        if self in _visible:
            _visible.remove(self)
        self._stop_anim()
        self.destroy()
        while _queue and len(_visible) < MAX_VISIBLE:
            title, text, picture, callback = _queue.pop(0)
            Toast(title, text, picture, callback).appear()
        _relayout()

    # ------------------------------------------------------------------
    # animación (posición y/o opacidad, con salida suave)

    def _animate(self, pos_from, pos_to, op_from, op_to, duration,
                 done=None):
        self._stop_anim()
        start = GLib.get_monotonic_time()

        def step():
            t = min(1.0, (GLib.get_monotonic_time() - start) /
                    (duration * 1000.0))
            ease = 1 - (1 - t) ** 3
            if pos_from is not None:
                x = pos_from[0] + (pos_to[0] - pos_from[0]) * ease
                y = pos_from[1] + (pos_to[1] - pos_from[1]) * ease
                self.move(int(round(x)), int(round(y)))
            if op_from is not None and self.composited:
                self.set_opacity(op_from + (op_to - op_from) * ease)
            if t >= 1.0:
                self._anim = None
                if done is not None:
                    done()
                return False
            return True

        self._anim = GLib.timeout_add(16, step)

    def _stop_anim(self):
        if self._anim is not None:
            GLib.source_remove(self._anim)
            self._anim = None

    # ------------------------------------------------------------------
    # tiempo, ratón y clic

    def _start_timer(self):
        self._stop_timer()
        if not self._hover:
            self._timer = GLib.timeout_add_seconds(_seconds(),
                                                   self._on_timeout)

    def _stop_timer(self):
        if self._timer is not None:
            GLib.source_remove(self._timer)
            self._timer = None

    def _on_timeout(self):
        self._timer = None
        self.dismiss()
        return False

    def _on_enter(self, widget, event):
        self._hover = True
        self._stop_timer()
        return False

    def _on_leave(self, widget, event):
        # salir hacia un hijo (p. ej. el botón cerrar) no cuenta
        if event.detail == Gdk.NotifyType.INFERIOR:
            return False
        self._hover = False
        self._start_timer()
        return False

    def _on_click(self, widget, event):
        if event.button != 1:
            return False
        callback = self.callback
        self.dismiss()
        if callback is not None:
            try:
                callback()
            except Exception:
                log.exception('notification callback failed')
        return True


GtkNotification.configure = configure
