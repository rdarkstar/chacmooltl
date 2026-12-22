# -*- coding: utf-8 -*-
'''Ventana para dar formato al apodo propio con los códigos de MSN Plus
(colores, degradados, negrita, cursiva, subrayado y tachado).

Solo se ofrece en cuentas de Escargot: ahí los contactos con Chac Mool o
con Messenger + MSN Plus ven el apodo con colores.
'''

from gi.repository import Gtk, GLib

from e3.common import msnplus
from gui.base import Plus, MarkupParser

# los 16 colores clásicos de MSN Plus: [c=0] ... [c=15]
PALETTE = Plus.COLOR_MAP[:16]


def preview_markup(text):
    '''markup de Pango para mostrar text como se ve en la lista de contactos'''
    try:
        markup = Plus.msnplus_parse(GLib.markup_escape_text(text))
        return MarkupParser.replace_markup(markup)
    except Exception:
        return GLib.markup_escape_text(text)


class _Swatch(Gtk.DrawingArea):
    '''cuadrito de color'''
    def __init__(self, rgb):
        Gtk.DrawingArea.__init__(self)
        self.rgb = [int(rgb[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
        self.set_size_request(18, 14)
        self.connect('draw', self._on_draw)

    def _on_draw(self, widget, ctx):
        width = widget.get_allocated_width()
        height = widget.get_allocated_height()
        ctx.set_source_rgb(*self.rgb)
        ctx.rectangle(0.5, 0.5, width - 1, height - 1)
        ctx.fill_preserve()
        ctx.set_source_rgb(0.45, 0.45, 0.45)
        ctx.set_line_width(1)
        ctx.stroke()


class NickFormatDialog(Gtk.Dialog):
    '''on_accept(nuevo_apodo) se llama al pulsar Aceptar'''

    def __init__(self, nick, on_accept, parent=None):
        Gtk.Dialog.__init__(self, title=_('Format my nick'),
                            transient_for=parent, modal=False)
        self.set_default_size(460, -1)
        self.set_resizable(False)
        self.on_accept = on_accept
        self._gradient_start = None
        self._selection = None

        self.add_button(_('Cancel'), Gtk.ResponseType.CANCEL)
        self.add_button(_('Accept'), Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)
        self.connect('response', self._on_response)

        box = self.get_content_area()
        box.set_spacing(8)
        box.set_border_width(10)

        help_label = Gtk.Label(label=_(
            'Select part of your nick and choose a style or a color. '
            'With nothing selected, it applies to the whole nick.'))
        help_label.set_line_wrap(True)
        help_label.set_max_width_chars(52)
        help_label.set_xalign(0)
        box.pack_start(help_label, False, False, 0)

        self.entry = Gtk.Entry()
        self.entry.set_text(nick or '')
        self.entry.set_activates_default(True)
        self.entry.connect('changed', self._on_changed)
        self.entry.connect('notify::cursor-position', self._remember_selection)
        self.entry.connect('notify::selection-bound', self._remember_selection)
        box.pack_start(self.entry, False, False, 0)

        # estilos
        styles = Gtk.Box(spacing=4)
        for markup, code, tip in (
                ('<b>%s</b>' % _('Bold'), 'b', None),
                ('<i>%s</i>' % _('Italic'), 'i', None),
                ('<u>%s</u>' % _('Underline'), 'u', None),
                ('<s>%s</s>' % _('Strikethrough'), 's', None)):
            button = self._button()
            label = Gtk.Label()
            label.set_markup(markup)
            button.add(label)
            button.connect('clicked', self._on_style, code)
            styles.pack_start(button, False, False, 0)
        clear = self._button(_('Remove format'))
        clear.connect('clicked', self._on_clear)
        styles.pack_end(clear, False, False, 0)
        box.pack_start(styles, False, False, 0)

        # colores
        target = Gtk.Box(spacing=8)
        target.pack_start(Gtk.Label(label=_('Color of:')), False, False, 0)
        self.radio_text = Gtk.RadioButton.new_with_label(None, _('Text'))
        self.radio_back = Gtk.RadioButton.new_with_label_from_widget(
            self.radio_text, _('Background'))
        for radio in (self.radio_text, self.radio_back):
            radio.set_focus_on_click(False)
            target.pack_start(radio, False, False, 0)
        self.gradient = Gtk.ToggleButton(label=_('Gradient'))
        self.gradient.set_focus_on_click(False)
        self.gradient.set_tooltip_text(
            _('Choose the start color and then the end color'))
        self.gradient.connect('toggled', self._on_gradient_toggled)
        target.pack_end(self.gradient, False, False, 0)
        box.pack_start(target, False, False, 0)

        grid = Gtk.Grid(column_spacing=3, row_spacing=3)
        for index, rgb in enumerate(PALETTE):
            button = self._button()
            button.add(_Swatch(rgb))
            button.set_tooltip_text('[c=%d]' % index)
            button.connect('clicked', self._on_color, str(index))
            grid.attach(button, index % 8, index // 8, 1, 1)
        more = self._button(_('More colors...'))
        more.connect('clicked', self._on_more_colors)
        grid.attach(more, 8, 0, 1, 2)
        box.pack_start(grid, False, False, 0)

        self.hint = Gtk.Label()
        self.hint.set_xalign(0)
        box.pack_start(self.hint, False, False, 0)

        # vista previa
        frame = Gtk.Frame(label=_('Preview'))
        self.preview = Gtk.Label()
        self.preview.set_xalign(0)
        self.preview.set_line_wrap(True)
        self.preview.set_max_width_chars(52)
        self.preview.set_margin_start(8)
        self.preview.set_margin_end(8)
        self.preview.set_margin_top(6)
        self.preview.set_margin_bottom(6)
        frame.add(self.preview)
        box.pack_start(frame, False, False, 0)

        note = Gtk.Label()
        note.set_markup('<small>%s</small>' % GLib.markup_escape_text(_(
            'Your contacts with Chac Mool or with Messenger + MSN Plus see '
            'the colors; other programs show the codes as they are.')))
        note.set_line_wrap(True)
        note.set_max_width_chars(60)
        note.set_xalign(0)
        box.pack_start(note, False, False, 0)

        self._on_changed(self.entry)
        self.show_all()
        self.entry.grab_focus()
        self.entry.set_position(-1)

    def _button(self, label=None):
        button = Gtk.Button(label=label) if label else Gtk.Button()
        # que el campo de texto no pierda la selección al pulsar
        button.set_focus_on_click(False)
        return button

    # selección

    def _remember_selection(self, *args):
        bounds = self.entry.get_selection_bounds()
        self._selection = tuple(bounds) if bounds else None

    def _range(self):
        bounds = self.entry.get_selection_bounds() or self._selection
        text = self.entry.get_text()
        if bounds:
            start, end = sorted(bounds)
            end = min(end, len(text))
            if start < end:
                return start, end
        return 0, len(text)

    def _wrap(self, opening, closing):
        text = self.entry.get_text()
        start, end = self._range()
        if start == end:
            return
        new = text[:start] + opening + text[start:end] + closing + text[end:]
        self.entry.set_text(new)
        self.entry.grab_focus()
        self.entry.select_region(start, end + len(opening) + len(closing))
        self._remember_selection()

    # acciones

    def _on_style(self, button, code):
        self._wrap('[%s]' % code, '[/%s]' % code)

    def _on_color(self, button, color):
        tag = 'a' if self.radio_back.get_active() else 'c'
        if self.gradient.get_active():
            if self._gradient_start is None:
                self._gradient_start = color
                self.hint.set_text(_('Now choose the end color'))
                return
            start = self._gradient_start
            self.gradient.set_active(False)
            self._wrap('[%s=%s]' % (tag, start), '[/%s=%s]' % (tag, color))
        else:
            self._wrap('[%s=%s]' % (tag, color), '[/%s]' % tag)

    def _on_more_colors(self, button):
        chooser = Gtk.ColorChooserDialog(title=_('Choose a color'),
                                         transient_for=self)
        chooser.set_use_alpha(False)
        if chooser.run() == Gtk.ResponseType.OK:
            rgba = chooser.get_rgba()
            color = '#%02X%02X%02X' % (int(round(rgba.red * 255)),
                                      int(round(rgba.green * 255)),
                                      int(round(rgba.blue * 255)))
            chooser.destroy()
            self._on_color(button, color)
        else:
            chooser.destroy()

    def _on_gradient_toggled(self, button):
        self._gradient_start = None
        self.hint.set_text(_('Choose the start color')
                           if button.get_active() else '')

    def _on_clear(self, button):
        text = self.entry.get_text()
        start, end = self._range()
        plain = msnplus.strip(text[start:end])
        self.entry.set_text(text[:start] + plain + text[end:])
        self.entry.grab_focus()
        self.entry.select_region(start, start + len(plain))
        self._remember_selection()

    def _on_changed(self, entry):
        text = entry.get_text()
        self.preview.set_markup(preview_markup(text) if text.strip() else '')
        ok = bool(msnplus.strip(text).strip())
        self.set_response_sensitive(Gtk.ResponseType.OK, ok)

    def _on_response(self, dialog, response):
        if response == Gtk.ResponseType.OK:
            text = self.entry.get_text().strip()
            if msnplus.strip(text).strip():
                self.on_accept(text)
        self.destroy()
