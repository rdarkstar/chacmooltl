# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''el visor de los mensajes de la conversación y el cuadro para escribir'''

import logging
import os
import re

from PySide6.QtCore import Qt, QTimer, QUrl, QByteArray, QBuffer, \
    QIODevice, QSize
from PySide6.QtGui import (QTextDocument, QPalette, QColor, QFont, QMovie,
                           QTextCursor, QImage, QTextTable, QPainter,
                           QPainterPath, QIcon, QTextCharFormat,
                           QTextFormat)
from PySide6.QtWidgets import QTextBrowser, QTextEdit, QFrame

import e3
import gui
from e3.common import MessageFormatter

from . import utils
from . import media

log = logging.getLogger('qt6ui.TextBox')

BUBBLE_SIDE = 56    # espacio libre mínimo del lado contrario, en píxeles
BUBBLE_RADIUS = 12
# colores de los nombres en los grupos (como Telegram)
NAME_COLORS = ('#d9534f', '#e8873a', '#8e6fd8', '#4fa83d', '#2f9fa3',
               '#3d86c6', '#d6538c')
TIME_RE = re.compile(r'\s*\[(\d{1,2}:\d{2}(?::\d{2})?)\]\s*')
NAME_RE = re.compile(r'^(<div[^>]*>)\s*<b>(.*?)</b>:<br\s*/?>')
MEDIA_MAX = 300     # tamaño máximo de GIF e imágenes en la conversación
PREVIEW_TEXT_W = 240


SPOILER = '#9aa0a6'     # el color del bloque que tapa un spoiler
VOICE_RE = re.compile(r'<a href="(tgfile://[^"]+)"')
SPOILER_RE = re.compile(r'<a href="(tgspoiler:[^"]+)"[^>]*>(.*?)</a>', re.S)


def _bubble_theme():
    '''colores de burbujas de la apariencia (Luna M), o None'''
    try:
        from . import Appearance
        return Appearance.bubble_theme()
    except Exception:
        return None


_COLOR_RE = re.compile(r'(?<![-\w])color\s*:\s*[^;"\']+;?', re.I)
_FONT_COLOR_RE = re.compile(r'(<font\b[^>]*?)\scolor\s*=\s*("[^"]*"|\'[^\']*\'|'
                            r'[^\s>]+)', re.I)
_HREF_RE = re.compile(r'<a\s+(?![^>]*tgreact:)([^>]*href=[^>]*)>', re.I)


_STYLE_OPEN_RE = re.compile(
    r'((?:<[bius]>)+)(<span style="color: #[0-9a-fA-F]{6}; '
    r'(?:font-family: [^;"]*; )?">)')


def _unstyle(html):
    '''sin la negrita, cursiva, subrayado y tachado de la letra que se
    eligió para todos los mensajes (botón A): en la burbuja oscura de Luna
    M el texto va normal, así se nota la negrita que sí trae el mensaje
    (formato de Telegram, que va por dentro)'''
    match = _STYLE_OPEN_RE.search(html)
    if match is None:
        return html
    tags = re.findall(r'<([bius])>', match.group(1))
    closers = ''.join('</%s>' % tag for tag in reversed(tags))
    end = html.find('</span>' + closers, match.end())
    if end < 0:
        return html
    return html[:match.start()] + match.group(2) + \
        html[match.end():end + 7] + html[end + 7 + len(closers):]


def _recolor(html, link_color):
    '''quita los colores del texto de un mensaje (para la burbuja oscura)
    y pone los enlaces en azul claro; las reacciones conservan el suyo'''
    keep = []

    def hold(match):
        keep.append(match.group(0))
        return '\x00%d\x00' % (len(keep) - 1)
    html = re.sub(r'<a\s[^>]*tgreact:[^>]*>', hold, html)
    html = re.sub(r'style="([^"]*)"',
                  lambda m: 'style="%s"' % _COLOR_RE.sub('', m.group(1)),
                  html)
    html = _FONT_COLOR_RE.sub(r'\1', html)
    def link(match):
        attrs = match.group(1)
        color = 'color: %s; ' % link_color
        if 'style="' in attrs:
            return '<a %s>' % attrs.replace('style="', 'style="' + color, 1)
        return '<a %s style="%s">' % (attrs, color)
    html = _HREF_RE.sub(link, html)
    return re.sub('\x00(\\d+)\x00', lambda m: keep[int(m.group(1))], html)


def _resource_ident(name):
    '''el número de mensaje de una imagen de la conversación
    («media-12», «preview-12»), o None'''
    match = re.search(r'-(\d+)$', name)
    return int(match.group(1)) if match else None


def _luma(color):
    '''qué tan claro es un color (0 negro, 1 blanco)'''
    return (0.299 * color.red() + 0.587 * color.green() +
            0.114 * color.blue()) / 255.0


def _mix(color_a, color_b, amount):
    '''color entre a y b (amount=0 → a, 1 → b)'''
    return QColor(
        int(color_a.red() + (color_b.red() - color_a.red()) * amount),
        int(color_a.green() + (color_b.green() - color_a.green()) * amount),
        int(color_a.blue() + (color_b.blue() - color_a.blue()) * amount))


def _fit(width, height, size):
    if width <= size and height <= size:
        return width, height
    scale = min(float(size) / width, float(size) / height)
    return max(1, int(width * scale)), max(1, int(height * scale))


def _cover(image, width, height):
    '''recorta y escala la imagen para llenar width x height'''
    scaled = image.scaled(width, height, Qt.KeepAspectRatioByExpanding,
                          Qt.SmoothTransformation)
    x = (scaled.width() - width) // 2
    y = (scaled.height() - height) // 2
    return scaled.copy(x, y, width, height)


# lo que se abre directo al bajarlo (imágenes, audio y video)
OPENABLE = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.ogg', '.oga',
            '.opus', '.mp3', '.m4a', '.wav', '.mp4', '.webm', '.mkv',
            '.mov')

class _Entry(object):
    '''un mensaje mostrado'''

    def __init__(self, ident, kind, html):
        self.ident = ident
        self.kind = kind          # 'in', 'out' o 'info'
        self.html = html
        self.first = True
        self.extra = []           # imagen, tarjeta de vista previa
        self.receipt_key = None   # palomitas (Telegram)
        self.ref = None           # el mensaje en el protocolo (responder)
        self.who = ''
        self.plain = ''
        self.own = False          # lo mandamos nosotros
        self.reactions = None     # [(emoji, cuántos, nuestra)] (Telegram)


class OutputText(gui.base.OutputText, QTextBrowser):
    '''muestra los mensajes en burbujas: los recibidos a la izquierda y los
    enviados a la derecha, con los colores del tema'''
    NAME = 'Output Text'
    DESCRIPTION = _('A widget to display the conversation messages')
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, config, handler):
        QTextBrowser.__init__(self)
        gui.base.OutputText.__init__(self, config)
        self.handler = handler
        self.formatter = MessageFormatter()
        # candado junto a la hora de los mensajes cifrados (OMEMO)
        self.formatter.encrypted_mark = \
            ' <img src="omemo-lock" width="11" height="11">'
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.anchorClicked.connect(self._on_anchor_clicked)
        self.setFrameShape(QFrame.StyledPanel)
        self.setContextMenuPolicy(Qt.DefaultContextMenu)

        self._entries = []
        self._extra_kept = 0      # mensajes anteriores pedidos (ver _trim)
        self._next_id = 0
        self._images = {}         # nombre -> QImage (cuadro actual)
        self._movies = {}         # nombre -> (QMovie, QBuffer)
        self._boundary = None
        self._receipts = {}       # clave -> estado (enviado, leído...)
        self._generation = 0
        self._scroll_end = False
        self._keep_anchor = None
        self._selected = set()    # mensajes elegidos para borrar (ident)
        self._revealed = set()    # spoilers destapados (su tgspoiler:)
        self._bubbles = []        # cómo pintar cada tabla de la conversación
        self._side = BUBBLE_SIDE

        self._has_audio = False   # hay audios que se tocan aquí
        from . import voice
        voice.player().changed.connect(self._on_voice_changed)

        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(20)
        self._render_timer.timeout.connect(self._render)

    # --- formato ---

    def _colors(self):
        palette = self.palette()
        base = palette.color(QPalette.Base)
        text = palette.color(QPalette.Text)
        accent = palette.color(QPalette.Highlight)
        return (_mix(base, text, 0.10).name(), _mix(base, accent, 0.28).name(),
                _mix(base, text, 0.55).name())

    def _make_entry(self, msg):
        ident = self._next_id
        self._next_id += 1
        if msg.type == 'status':
            html = self.formatter.format_information(msg.message)
            entry = _Entry(ident, 'info', html)
        else:
            if isinstance(msg.display_name, list):
                msg.display_name = str(msg.display_name[0]) \
                    if msg.display_name else ''
            html = self.formatter.format(msg)
            kind = 'in' if msg.incoming else 'out'
            if not self.config.get_or_set('b_conversation_bubbles', True):
                kind = 'plain'
            entry = _Entry(ident, kind, html)
            entry.first = bool(msg.first)
        # sin el salto de línea del final (deja una línea vacía)
        entry.html = re.sub(r'(<br\s*/?>\s*)+(</div>)?\s*$', r'\2',
                            entry.html.strip())
        if '<tgquote>' in entry.html:
            entry.html = self._quote_blocks(entry.html)
        if entry.kind != 'info':
            entry.ref = getattr(msg, 'ref', None)
            entry.who = msg.display_name or ''
            entry.plain = getattr(msg, 'plain_text', '') or ''
            entry.own = not msg.incoming
            entry.reactions = list(getattr(msg, 'reactions', None) or ()) \
                or None
            entry.html = self._with_reply_header(entry.html, msg)
        key = getattr(msg, 'receipt_key', None)
        if key is not None and entry.kind != 'info':
            entry.receipt_key = key
            self._receipts.setdefault(key, getattr(msg, 'receipt', None))
        self._attach_media(entry, msg)
        self._attach_preview(entry, msg)
        return entry

    def _quote_blocks(self, html):
        '''las citas de un mensaje (<tgquote>, de Telegram) con una raya
        a la izquierda, como la del mensaje al que se responde'''
        accent = self.palette().color(QPalette.Highlight).name()
        html = html.replace(
            '<tgquote>', '<table cellspacing="0" cellpadding="0" '
            'style="margin: 3px 0px"><tr><td width="3" bgcolor="%s"></td>'
            '<td width="6"></td><td>' % accent)
        return html.replace('</tgquote>', '</td></tr></table>')

    def _spoilers(self, html):
        '''los spoilers tapados (un bloque gris; al darle clic se ven) o,
        si ya se destaparon, como texto normal'''
        if 'tgspoiler:' not in html:
            return html

        def replace(match):
            href, inner = match.group(1), match.group(2)
            if href in self._revealed:
                return inner
            # tapado: tampoco se ven sus emojis (son imágenes)
            inner = re.sub(r'<img\b[^>]*>', '&nbsp;&nbsp;&nbsp;', inner)
            return '<a href="%s" style="text-decoration: none; color: %s; ' \
                'background-color: %s">%s</a>' % (href, SPOILER, SPOILER,
                                                  inner)
        return SPOILER_RE.sub(replace, html)

    def _voice(self, html):
        '''antes del enlace para bajar un mensaje de voz (o audio), el
        botón para oírlo aquí mismo: «▶ Reproducir», o «■ Detener» si es
        el que suena'''
        if 'tgfile://' not in html:
            return html
        from . import voice
        player = voice.player()

        def replace(match):
            url = match.group(1)
            if not voice.is_audio_link(url):
                return match.group(0)
            self._has_audio = True
            if not player.is_current(url):
                label = '&#9654; ' + utils.escape(_('Play'))
            elif player.loading:
                label = '&#8987; ' + utils.escape(_('Loading...'))
            else:
                label = '&#9632; ' + utils.escape(_('Stop'))
            return '<a href="%s%s" style="text-decoration: none"><b>%s</b>' \
                '</a>&nbsp;&nbsp;%s' % (voice.PREFIX, url, label,
                                         match.group(0))
        return VOICE_RE.sub(replace, html)

    def _on_voice_changed(self, _url):
        if self._has_audio:
            self._schedule_render(False)

    def _with_reply_header(self, html, msg):
        '''el mensaje al que responde (o «Reenviado de ...»), dentro de la
        burbuja, antes de la hora y el texto'''
        quote = getattr(msg, 'quote', None)
        forwarded = getattr(msg, 'forwarded', None)
        if not quote and not forwarded:
            return html
        dim = self._colors()[2]
        accent = self.palette().color(QPalette.Highlight).name()
        parts = []
        if forwarded:
            parts.append('<div style="color: %s"><i>%s</i></div>' % (
                dim, utils.escape(_('Forwarded from %s') % forwarded)))
        if quote:
            who, text = quote
            parts.append(
                '<table cellspacing="0" cellpadding="0" '
                'style="margin: 2px 0px"><tr>'
                '<td width="3" bgcolor="%s"></td><td width="6"></td>'
                '<td><span style="color: %s"><b>%s</b><br>%s</span></td>'
                '</tr></table>' % (accent, dim, utils.escape(who or ''),
                                   utils.escape(text or '')))
        header = ''.join(parts)
        # antes de la hora ([12:34]); si no hay hora, antes del texto
        match = re.search(r'\s*\[\d{1,2}:\d{2}(?::\d{2})?\]', html)
        if match is None:
            match = re.search(r'<span style=', html)
        if match is None:
            return header + html
        return html[:match.start()] + header + html[match.start():]

    def _entry_at(self, pos):
        '''el mensaje que está bajo el ratón (por su ancla eN)'''
        cursor = self.cursorForPosition(pos)
        point = cursor.position()
        block = cursor.block()
        while block.isValid():
            names = []
            it = block.begin()
            while not it.atEnd():
                fragment = it.fragment()
                if fragment.isValid() and fragment.position() <= point:
                    names.extend(fragment.charFormat().anchorNames())
                it += 1
            names = [name for name in names if re.match(r'^e\d+$', name)]
            if names:
                ident = int(names[-1][1:])
                for entry in self._entries:
                    if entry.ident == ident:
                        return entry
                return None
            block = block.previous()
        return None

    def set_receipt(self, key, state, ref=None):
        '''cambia las palomitas de un mensaje nuestro'''
        if ref is not None:
            for entry in self._entries:
                if entry.receipt_key == key:
                    entry.ref = ref
        if self._receipts.get(key) == state:
            return
        # «leído» no regresa a «enviado» aunque los avisos lleguen
        # desordenados
        if self._receipts.get(key) == 'read' and state == 'sent':
            return
        self._receipts[key] = state
        if any(entry.receipt_key == key for entry in self._entries):
            self._schedule_render(False)

    def _receipt_html(self, entry):
        state = self._receipts.get(entry.receipt_key)
        if not state:
            return ''
        dim = self._colors()[2]
        accent = self.palette().color(QPalette.Highlight).name()
        forced = self._forced_text('out')
        if forced:
            dim, accent = forced['dim'], forced['read']
        # reloj: saliendo; una palomita: llegó a Telegram; dos: leído
        marks = {
            'pending': (u'\u25f7', dim),
            'sent': (u'\u2713', dim),
            'read': (u'\u2713\u2713', accent),
            'failed': ('!', '#c62828'),
        }
        if state not in marks:
            return ''
        text, color = marks[state]
        return '&nbsp;<span style="color: %s; font-weight: bold">%s</span>' \
            % (color, text)

    def add_message(self, msg, scroll):
        entry = self._make_entry(msg)
        self._entries.append(entry)
        self._trim()
        self._schedule_render(scroll)

    def _trim(self):
        '''suelta los mensajes más viejos y sus imágenes, para que una
        conversación abierta mucho tiempo no crezca sin fin (ver
        gui.base.OutputText.MESSAGES_SHOWN)'''
        from gui.base.OutputText import MESSAGES_SHOWN
        limit = MESSAGES_SHOWN + self._extra_kept
        if len(self._entries) <= limit:
            return
        dropped = self._entries[:len(self._entries) - limit]
        self._entries = self._entries[len(self._entries) - limit:]
        idents = set()
        for entry in dropped:
            entry.dropped = True      # lo que llegue tarde para él, se tira
            idents.add(entry.ident)
        for name in list(self._movies):
            if _resource_ident(name) in idents:
                movie, buffer = self._movies.pop(name)
                movie.stop()
                movie.deleteLater()
                buffer.deleteLater()
        for name in list(self._images):
            if _resource_ident(name) in idents:
                del self._images[name]
        self._selected -= idents
        keep = {entry.receipt_key for entry in self._entries}
        for entry in dropped:
            if entry.receipt_key is not None and \
                    entry.receipt_key not in keep:
                self._receipts.pop(entry.receipt_key, None)

    def prepend_messages(self, msgs):
        '''pone mensajes más antiguos arriba sin perder lo que se leía'''
        if not msgs:
            return
        old_first = self._entries[0].ident if self._entries else None
        new = [self._make_entry(msg) for msg in msgs]
        self._entries = new + self._entries
        self._extra_kept += len(new)     # los pidió: no soltarlos luego
        self._keep_anchor = old_first
        self._schedule_render(False)

    # --- reacciones (Telegram) ---

    def set_reactions(self, ref, reactions):
        changed = False
        for entry in self._entries:
            if entry.ref == ref:
                entry.reactions = list(reactions or ()) or None
                changed = True
        if changed:
            self._schedule_render(False)

    @staticmethod
    def emoji_path(emoji):
        '''imagen del tema para un emoji (con o sin el selector FE0F)'''
        theme = gui.theme.emote_theme
        for form in (emoji, emoji + u'\ufe0f', emoji.replace(u'\ufe0f', '')):
            path = theme.emote_to_path(form, True)
            if path:
                return path
        return None

    def _reactions_html(self, entry):
        '''las reacciones debajo del mensaje; al darles clic se pone o se
        quita la nuestra'''
        if not entry.reactions:
            return ''
        from urllib.parse import quote
        palette = self.palette()
        pills = []
        for index, (emoji, count, mine) in enumerate(entry.reactions):
            path = self.emoji_path(emoji)
            face = '<img src="file://%s" width="16" height="16" ' \
                'style="vertical-align: middle">' % quote(path) if path \
                else utils.escape(emoji)
            # el fondo redondeado lo pinta _paint_pills
            color = palette.color(QPalette.HighlightedText).name() if mine \
                else palette.color(QPalette.Text).name()
            forced = self._forced_text(entry.kind)
            if forced and not mine:
                color = forced['text']
            pills.append(
                '<a href="tgreact:%d:%d" style="text-decoration: none; '
                'color: %s">&nbsp;%s&nbsp;%d&nbsp;</a>' % (
                    entry.ident, index, color, face, count))
        return '<div style="margin-top: 4px">%s</div>' % \
            '&nbsp;&nbsp;'.join(pills)

    def _entry_by_ident(self, ident):
        for entry in self._entries:
            if entry.ident == ident:
                return entry
        return None

    def _on_reaction_clicked(self, link):
        try:
            _scheme, ident, index = link.split(':')
            entry = self._entry_by_ident(int(ident))
            emoji = entry.reactions[int(index)][0]
        except (ValueError, AttributeError, IndexError, TypeError):
            return
        self.react(entry, emoji)

    def _my_reaction(self, entry):
        for emoji, _count, mine in entry.reactions or ():
            if mine:
                return emoji
        return None

    def react(self, entry, emoji):
        conversation = getattr(self.handler, 'conversation', None)
        if conversation is not None and entry.ref and \
                hasattr(conversation, 'react'):
            conversation.react(entry.ref, emoji, self._my_reaction(entry))

    def _can_react(self):
        conversation = getattr(self.handler, 'conversation', None)
        return conversation is not None and getattr(
            conversation.session, 'supports_reactions', False)

    def _add_react_actions(self, menu, entry):
        '''submenú «Reaccionar» con los más usados y «Más...»'''
        session = self.handler.conversation.session
        available = session.available_reactions()
        if not available:
            return
        submenu = menu.addMenu(_('React'))
        mine = self._my_reaction(entry)
        for emoji in available[:8]:
            path = self.emoji_path(emoji)
            action = submenu.addAction(utils.icon(path) if path else
                                       QIcon(), '' if path else emoji)
            action.setToolTip(emoji)
            if emoji == mine:
                action.setCheckable(True)
                action.setChecked(True)
            action.triggered.connect(
                lambda checked=False, emoji=emoji: self.react(entry, emoji))
        if mine:
            submenu.addAction(_('Remove my reaction')).triggered.connect(
                lambda: self.react(entry, mine))
        submenu.addSeparator()
        submenu.addAction(_('More reactions...')).triggered.connect(
            lambda: self._more_reactions(entry, available))

    def _more_reactions(self, entry, available):
        from .EmotesWindow import EmojiWindow
        from . import Dialog
        forms = {}
        for emoji in available:
            path = self.emoji_path(emoji)
            if path:
                theme = gui.theme.emote_theme
                for form in (emoji, emoji + u'\ufe0f'):
                    if theme.emote_to_path(form, True):
                        forms[form] = emoji
                        break

        def chosen(form):
            self.react(entry, forms.get(form, form))

        window = EmojiWindow(self.handler.conversation.session, chosen,
                             only=list(forms))
        Dialog.dialogs.append(window)
        window.popup_at_cursor()

    def remove_refs(self, refs):
        '''quita los mensajes que ya no existen (se borraron)'''
        refs = set(refs)
        gone = [entry for entry in self._entries if entry.ref in refs]
        if not gone:
            return
        for entry in gone:
            self._selected.discard(entry.ident)
        self._entries = [entry for entry in self._entries
                         if entry.ref not in refs]
        self._schedule_render(False)

    # --- elegir varios mensajes (para borrarlos) ---

    def _can_delete(self):
        conversation = getattr(self.handler, 'conversation', None)
        session = getattr(conversation, 'session', None)
        return conversation is not None and \
            hasattr(conversation, 'delete_messages') and \
            getattr(session, 'supports_delete', False)

    def toggle_selected(self, entry):
        if entry.ident in self._selected:
            self._selected.discard(entry.ident)
        elif entry.ref:
            self._selected.add(entry.ident)
        self._schedule_render(False)

    def clear_selection(self):
        if self._selected:
            self._selected = set()
            self._schedule_render(False)

    def selected_entries(self):
        return [entry for entry in self._entries
                if entry.ident in self._selected]

    def _delete(self, entries):
        items = [(entry.ref, entry.own) for entry in entries if entry.ref]
        if items:
            self.handler.conversation.delete_messages(
                items, self.clear_selection)

    def mouseReleaseEvent(self, event):
        QTextBrowser.mouseReleaseEvent(self, event)
        # eligiendo mensajes, un clic elige o quita otro (como Telegram)
        if self._selected and event.button() == Qt.LeftButton and \
                not self.textCursor().hasSelection() and \
                not self.anchorAt(event.pos()):
            entry = self._entry_at(event.pos())
            if entry is not None and entry.kind != 'info':
                self.toggle_selected(entry)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self._selected:
            self.clear_selection()
            return
        if event.key() == Qt.Key_Delete and self._selected:
            self._delete(self.selected_entries())
            return
        QTextBrowser.keyPressEvent(self, event)

    def clear(self, *args, **kwargs):
        self._generation += 1
        self._selected = set()
        self._entries = []
        self._extra_kept = 0
        self._boundary = None
        for movie, buffer in self._movies.values():
            movie.stop()
        self._movies = {}
        self._images = {}
        gui.base.OutputText.clear(self)
        QTextBrowser.clear(self)

    def mark_boundary(self):
        self._boundary = self._entries[-1].ident if self._entries else None

    def scroll_to_end(self):
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum())
        return False

    def update_p2p(self, account, _type, *what):
        '''llegó un emoticono personalizado: redibujar'''
        if _type == 'emoticon':
            self._schedule_render(False)

    # --- imágenes (GIF) y vistas previas de enlaces ---

    def _attach_media(self, entry, msg):
        url = getattr(msg, 'media_url', None)
        if not url:
            return
        generation = self._generation
        name = 'media-%d' % entry.ident

        def loaded(data):
            if generation != self._generation or \
                    getattr(entry, 'dropped', False):
                return
            image = media.image_from_bytes(data)
            if image is None:
                return
            width, height = _fit(image.width(), image.height(), MEDIA_MAX)
            if media.is_animated(data):
                self._start_movie(name, data, QSize(width, height))
            else:
                self._images[name] = image.scaled(
                    width, height, Qt.KeepAspectRatio,
                    Qt.SmoothTransformation)
            entry.extra.append(
                '<br><a href="%s"><img src="%s" width="%d" height="%d">'
                '</a>' % (utils.escape(url), name, width, height))
            self._schedule_render(self._at_end())

        media.load_async(url, loaded)

    def _start_movie(self, name, data, size):
        buffer = QBuffer(self)
        buffer.setData(QByteArray(data))
        buffer.open(QIODevice.ReadOnly)
        movie = QMovie(buffer, QByteArray(), self)
        movie.setScaledSize(size)
        movie.setCacheMode(QMovie.CacheAll)

        def frame(*args):
            image = movie.currentImage()
            self._images[name] = image
            self.document().addResource(QTextDocument.ImageResource,
                                        QUrl(name), image)
            self.viewport().update()

        movie.frameChanged.connect(frame)
        self._movies[name] = (movie, buffer)
        movie.start()
        frame()

    def _attach_preview(self, entry, msg):
        preview = getattr(msg, 'link_preview', None)
        if preview is None:
            return
        from gui.base import LinkPreview
        generation = self._generation
        name = 'preview-%d' % entry.ident
        show_thumbnail = self.config.get_or_set('b_link_preview_thumbnail',
                                                True)

        def insert(image):
            if generation != self._generation or \
                    getattr(entry, 'dropped', False):
                return
            if image is None and not preview.title:
                return
            entry.extra.append(self._preview_card(preview, name, image))
            self._schedule_render(self._at_end())

        def got_thumbnail(data):
            if getattr(entry, 'dropped', False):
                return
            image = media.image_from_bytes(data)
            if image is not None:
                width, height = preview.thumb_size
                image = _cover(image, width, height)
                self._images[name] = image
            insert(image)

        def got_details(_preview):
            if not preview.thumbnail or not show_thumbnail:
                insert(None)
            else:
                media.load_async(preview.thumbnail, got_thumbnail)

        LinkPreview.details_async(preview, got_details)

    def _preview_card(self, preview, name, image):
        url = utils.escape(preview.url)
        dim = self._colors()[2]
        cells = []
        if image is not None:
            cells.append('<td valign="middle"><a href="%s"><img src="%s" '
                         'width="%d" height="%d"></a></td>' % (
                             url, name, image.width(), image.height()))
        texts = []
        if preview.title:
            texts.append('<a href="%s" style="text-decoration: none">'
                         '<b>%s</b></a>' % (url, utils.escape(preview.title)))
        if preview.author:
            texts.append('<span style="color: %s"><small>%s</small></span>' %
                         (dim, utils.escape(preview.author)))
        texts.append('<span style="color: %s"><small>\u25b6 %s</small>'
                     '</span>' % (dim, utils.escape(preview.site)))
        cells.append('<td valign="middle" width="%d">%s</td>' %
                     (PREVIEW_TEXT_W, '<br>'.join(texts)))
        return '<table cellspacing="0" cellpadding="4" style="border: 1px ' \
               'solid %s; margin-top: 4px"><tr>%s</tr></table>' % (
                   dim, ''.join(cells))

    def loadResource(self, kind, url):
        name = url.toString()
        if name in self._images:
            return self._images[name]
        if name == 'omemo-lock':
            self._images[name] = utils.lock_image(22)
            return self._images[name]
        if url.scheme() == 'file':
            path = url.toLocalFile()
            size = getattr(gui.theme.emote_theme, 'display_size', None)
            theme_dir = os.path.normcase(os.path.abspath(
                gui.theme.emote_theme.path))
            if size and os.path.normcase(os.path.abspath(path)).startswith(
                    theme_dir):
                # emojis del tema (72 px): reducidos con suavizado al
                # tamaño en que se ven
                image = utils.scaled_image(path, size,
                                           self.devicePixelRatioF())
            else:
                image = QImage(path)
            if not image.isNull():
                return image
        return QTextBrowser.loadResource(self, kind, url)

    # --- dibujo ---

    def _at_end(self):
        bar = self.verticalScrollBar()
        return bar.value() >= bar.maximum() - 40

    def appearance_changed(self):
        '''cambió la apariencia (p. ej. a Luna M): los colores de las
        burbujas van en el HTML, hay que volver a armarlo'''
        self._schedule_render(False)
        self.viewport().update()

    def _schedule_render(self, scroll):
        if scroll:
            self._scroll_end = True
        self._render_timer.start()

    def _bubbles_on(self):
        return self.config.get_or_set('b_conversation_bubbles', True)

    def _bubble_colors(self):
        '''fondo, burbuja recibida, burbuja enviada, elegida, sombra'''
        palette = self.palette()
        base = palette.color(QPalette.Base)
        accent = palette.color(QPalette.Highlight)
        text = palette.color(QPalette.Text)
        dark = base.lightness() < 128
        background = _mix(base, accent, 0.10 if not dark else 0.06)
        incoming = base if not dark else _mix(base, text, 0.08)
        outgoing = _mix(base, accent, 0.22 if not dark else 0.30)
        theme = _bubble_theme()
        if theme:
            background = QColor(theme.get('background', background.name()))
            incoming = QColor(theme['incoming'])
            outgoing = QColor(theme['outgoing'])
        # los colores que se eligieron en Preferencias → Tema y apariencia
        for key, side in (('bubble_in_color', 'in'),
                          ('bubble_out_color', 'out')):
            value = self.config.get_or_set(key, '')
            if value and QColor(value).isValid():
                if side == 'in':
                    incoming = QColor(value)
                else:
                    outgoing = QColor(value)
        chosen = _mix(base, accent, 0.55)
        shadow = QColor(0, 0, 0, 40 if not dark else 90)
        return background, incoming, outgoing, chosen, shadow

    def _forced_text(self, kind):
        '''si el texto normal casi no se leería sobre la burbuja (p. ej.
        negro sobre azul marino), los colores con que sí: {text, dim, link,
        read}; si se lee bien, None'''
        if kind not in ('in', 'out') or not self._bubbles_on():
            return None
        _background, incoming, outgoing, _chosen, _shadow = \
            self._bubble_colors()
        bubble = outgoing if kind == 'out' else incoming
        text = self.palette().color(QPalette.Text)
        if abs(_luma(bubble) - _luma(text)) >= 0.45:
            return None
        if _luma(bubble) < 0.5:
            white = QColor('#ffffff')
            return {'text': '#ffffff', 'dim': _mix(bubble, white, 0.62).name(),
                    'link': '#a9cbff', 'read': '#7fd0ff'}
        black = QColor('#1a1a1a')
        return {'text': '#1a1a1a', 'dim': _mix(bubble, black, 0.55).name(),
                'link': '#0645ad', 'read': '#1565c0'}

    def _is_group(self):
        conversation = getattr(self.handler, 'conversation', None)
        return bool(getattr(conversation, '_is_muc', False) or
                    len(getattr(conversation, 'members', ()) or ()) > 1)

    def _bubble_html(self, entry, html, dim, group):
        '''el mensaje como en Telegram: el nombre solo en grupos (en color)
        y la hora con las palomitas al final, chica'''
        match = NAME_RE.match(html)
        if match:
            name = match.group(2)
            if entry.kind == 'in' and group:
                import zlib
                color = NAME_COLORS[zlib.crc32(name.encode('utf-8')) %
                                    len(NAME_COLORS)]
                html = '%s<b style="color: %s">%s</b><br>' % (
                    match.group(1), color, name) + html[match.end():]
            else:
                html = match.group(1) + html[match.end():]
        stamp = ''
        found = TIME_RE.search(html)
        if found:
            stamp = found.group(1)
            html = html[:found.start()] + html[found.end():]
        tail = ''
        if entry.ident in self._selected:
            tail += u' <b>\u2714</b>'
        if stamp:
            tail += '&nbsp;&nbsp;<span style="color: %s; font-size: small">' \
                    '%s</span>' % (dim, stamp)
        if entry.receipt_key is not None:
            tail += self._receipt_html(entry)
        head, sep, rest = html.rpartition('</div>')
        return head + tail + sep + rest if sep else html + tail

    def _render(self):
        bar = self.verticalScrollBar()
        to_end = self._scroll_end or self._at_end()
        self._scroll_end = False
        old_value = bar.value()
        incoming, outgoing, dim = self._colors()
        chosen = _mix(self.palette().color(QPalette.Base),
                      self.palette().color(QPalette.Highlight), 0.6).name()

        parts = []
        last_kind = None
        bubbles = self._bubbles_on()
        self._bubbles = []
        if bubbles:
            group = self._is_group()
            self._side = max(BUBBLE_SIDE, self.viewport().width() // 4)
            for index, entry in enumerate(self._entries):
                parts.append(self._bubble_entry(index, entry, dim, group))
        for entry in self._entries if not bubbles else ():
            html = self._voice(self._spoilers(entry.html))
            if entry.receipt_key is not None:
                mark = self._receipt_html(entry)
                if mark:
                    # al final del texto del mensaje, antes de las imágenes
                    head, sep, tail = html.rpartition('</div>')
                    html = head + mark + sep + tail if sep else html + mark
            selected = entry.ident in self._selected
            if selected:
                # palomita de «elegido» antes de la hora
                match = re.search(r'\[\d{1,2}:\d{2}(?::\d{2})?\]', html)
                where = match.start() if match else 0
                html = html[:where] + u'<b>\u2714</b> ' + html[where:]
            content = html + ''.join(entry.extra) + \
                self._reactions_html(entry)
            anchor = '<a name="e%d"></a>' % entry.ident
            if entry.kind == 'info':
                parts.append('<p style="margin: 4px 8px; color: %s">%s%s'
                             '</p>' % (dim, anchor, content))
                last_kind = None
                continue
            if entry.kind == 'plain':
                if selected:
                    parts.append('<table width="100%%" cellspacing="0" '
                                 'cellpadding="2"><tr><td bgcolor="%s">%s%s'
                                 '</td></tr></table>' % (chosen, anchor,
                                                        content))
                else:
                    parts.append('<div dir="%s" style="margin: 2px 6px">'
                                 '%s%s</div>' % (self._entry_direction(entry),
                                                 anchor, content))
                last_kind = None
                continue
            gap = 6 if (entry.first or entry.kind != last_kind) else 0
            color = incoming if entry.kind == 'in' else outgoing
            if selected:
                color = chosen
            bubble = '<td bgcolor="%s">%s%s</td>' % (color, anchor, content)
            spacer = '<td width="%d"></td>' % BUBBLE_SIDE
            cells = bubble + spacer if entry.kind == 'in' else spacer + bubble
            parts.append('<table width="100%%" cellspacing="0" '
                         'cellpadding="6" style="margin-top: %dpx">'
                         '<tr>%s</tr></table>' % (gap, cells))
            last_kind = entry.kind

        self.setHtml('<html><body>%s</body></html>' % ''.join(parts))
        # con burbujas, lugar a los lados para el piquito
        self.document().setDocumentMargin(10 if bubbles else 4)
        self._paint_background(bubbles)
        for name, image in self._images.items():
            self.document().addResource(QTextDocument.ImageResource,
                                        QUrl(name), image)

        keep = self._keep_anchor
        self._keep_anchor = None

        def restore():
            if keep is not None:
                self.scrollToAnchor('e%d' % keep)
            elif to_end:
                self.scroll_to_end()
            else:
                bar.setValue(old_value)
        restore()
        QTimer.singleShot(0, restore)

    def _bubble_entry(self, index, entry, dim, group):
        anchor = '<a name="e%d"></a>' % entry.ident
        if entry.kind == 'info':
            self._bubbles.append(('info', False, entry.ident, False))
            return ('<div style="font-size: 3px">&nbsp;</div>'
                    '<table align="center" cellspacing="0" cellpadding="5">'
                    '<tr><td><span style="color: %s">%s%s</span></td></tr>'
                    '</table>' % (dim, anchor, entry.html +
                                  ''.join(entry.extra)))
        previous = self._entries[index - 1] if index else None
        following = self._entries[index + 1] \
            if index + 1 < len(self._entries) else None
        starts = entry.first or previous is None or \
            previous.kind != entry.kind
        ends = following is None or following.kind != entry.kind or \
            following.first
        forced = self._forced_text(entry.kind)
        if forced:
            # burbuja donde el texto normal no se leería (p. ej. oscura): el
            # texto en un color que sí, sin los colores del mensaje (ni la
            # negrita de la letra elegida, en las tuyas)
            dim = forced['dim']
            source = self._voice(entry.html)
            if entry.kind == 'out':
                source = _unstyle(source)
            source = _recolor(source, forced['link'])
        else:
            source = self._voice(entry.html)
        source = self._spoilers(source)
        html = self._bubble_html(entry, source, dim, group)
        content = anchor + html + ''.join(entry.extra) + \
            self._reactions_html(entry)
        if forced:
            content = '<div style="color: %s">%s</div>' % (forced['text'],
                                                           content)
        # cada mensaje en la dirección de su texto: uno en hebreo se lee
        # de derecha a izquierda aunque el programa esté en español, y uno
        # en español de izquierda a derecha aunque esté en hebreo
        cell = '<td><div dir="%s">%s</div></td>' % (
            self._entry_direction(entry), content)
        spacer = '<td width="%d"></td>' % self._side
        # las tuyas del lado del final del renglón: a la derecha, o a la
        # izquierda en los idiomas que se escriben de derecha a izquierda
        # (como en Telegram)
        right = (entry.kind == 'out') != self._rtl()
        self._bubbles.append((entry.kind, ends, entry.ident, right))
        gap = '<div style="font-size: %dpx">&nbsp;</div>' % (5 if starts
                                                              else 1)
        # Qt no respeta el margen del documento en las tablas alineadas a
        # la derecha: se les da uno propio (y lugar para el piquito)
        if right:
            return gap + '<table align="right" cellspacing="0" ' \
                'cellpadding="8" style="margin-right: 20px"><tr>%s%s' \
                '</tr></table>' % (spacer, cell)
        return gap + '<table align="left" cellspacing="0" cellpadding="8">' \
            '<tr>%s%s</tr></table>' % (cell, spacer)

    def _rtl(self):
        return self.layoutDirection() == Qt.RightToLeft

    def _entry_direction(self, entry):
        default = 'rtl' if self._rtl() else 'ltr'
        if entry.plain:
            return utils.text_direction(entry.plain, default)
        return utils.html_direction(entry.html, default)

    def _paint_background(self, bubbles):
        '''con burbujas, el fondo lo pinta paintEvent'''
        viewport = self.viewport()
        palette = viewport.palette()
        if bubbles:
            palette.setColor(QPalette.Base, QColor(0, 0, 0, 0))
        else:
            palette.setColor(QPalette.Base, self.palette().color(QPalette.Base))
        viewport.setPalette(palette)

    def _cell_rect(self, table, column):
        '''lo que ocupa el contenido de una celda (con su relleno)'''
        from PySide6.QtCore import QRectF
        layout = self.document().documentLayout()
        cell = table.cellAt(0, column)
        if not cell.isValid():
            return None
        block = cell.firstCursorPosition().block()
        last = cell.lastCursorPosition().block()
        rect = QRectF()
        while block.isValid():
            rect = rect.united(layout.blockBoundingRect(block))
            if block == last:
                break
            block = block.next()
        return rect if not rect.isEmpty() else None

    def paintEvent(self, event):
        if self._bubbles and self._bubbles_on():
            self._paint_bubbles(event)
        QTextBrowser.paintEvent(self, event)

    def _paint_bubbles(self, event):
        background, incoming, outgoing, chosen, shadow = \
            self._bubble_colors()
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.viewport().rect(), background)
        dx = self.horizontalScrollBar().value()
        dy = self.verticalScrollBar().value()
        painter.translate(-dx, -dy)
        visible = event.rect().translated(dx, dy)
        layout = self.document().documentLayout()
        tables = [frame for frame in self.document().rootFrame().childFrames()
                  if isinstance(frame, QTextTable)]
        if len(tables) != len(self._bubbles):
            painter.end()
            return
        painter.setPen(Qt.NoPen)
        for table, (kind, tail, ident, right) in zip(tables, self._bubbles):
            frame = layout.frameBoundingRect(table)
            if frame.bottom() < visible.top() - 20 or \
                    frame.top() > visible.bottom() + 20:
                continue
            column = 1 if right else 0
            rect = self._cell_rect(table, column)
            if rect is None:
                continue
            if kind == 'info':
                rect = rect.adjusted(-8, -2, 8, 2)
                pill = QPainterPath()
                pill.addRoundedRect(rect, rect.height() / 2,
                                    rect.height() / 2)
                color = QColor(incoming)
                color.setAlpha(200)
                painter.setBrush(color)
                painter.drawPath(pill)
                continue
            rect = rect.adjusted(-6, -3, 6, 3)
            path = QPainterPath()
            path.addRoundedRect(rect, BUBBLE_RADIUS, BUBBLE_RADIUS)
            if tail:
                # el piquito abajo, del lado de quien escribe
                hook = QPainterPath()
                bottom = rect.bottom()
                if right:
                    x = rect.right()
                    hook.moveTo(x - BUBBLE_RADIUS, bottom)
                    hook.lineTo(x + 7, bottom)
                    hook.quadTo(x + 1, bottom - 3, x, bottom - 13)
                else:
                    x = rect.left()
                    hook.moveTo(x + BUBBLE_RADIUS, bottom)
                    hook.lineTo(x - 7, bottom)
                    hook.quadTo(x - 1, bottom - 3, x, bottom - 13)
                hook.closeSubpath()
                path = path.united(hook)
            if ident in self._selected:
                color = chosen
            else:
                color = outgoing if kind == 'out' else incoming
            painter.setBrush(shadow)
            painter.drawPath(path.translated(0, 1))
            painter.setBrush(color)
            painter.drawPath(path)
            self._paint_pills(painter, table, column, color)
        painter.end()

    def _paint_pills(self, painter, table, column, bubble):
        '''fondo redondeado de las reacciones (los enlaces tgreact:)'''
        from PySide6.QtCore import QRectF
        cell = table.cellAt(0, column)
        if not cell.isValid():
            return
        layout = self.document().documentLayout()
        palette = self.palette()
        accent = palette.color(QPalette.Highlight)
        block = cell.firstCursorPosition().block()
        last = cell.lastCursorPosition().block()
        while block.isValid():
            it = block.begin()
            spans = {}
            while not it.atEnd():
                fragment = it.fragment()
                href = fragment.charFormat().anchorHref() \
                    if fragment.isValid() else ''
                if href.startswith('tgreact:'):
                    start, end = spans.get(href, (fragment.position(),
                                                  fragment.position()))
                    spans[href] = (start, fragment.position() +
                                   fragment.length())
                it += 1
            if spans:
                origin = layout.blockBoundingRect(block).topLeft()
                text_layout = block.layout()
                for href, (start, end) in spans.items():
                    line = text_layout.lineForTextPosition(
                        start - block.position())
                    if not line.isValid():
                        continue
                    x1 = line.cursorToX(start - block.position())[0]
                    x2 = line.cursorToX(end - block.position())[0]
                    rect = QRectF(origin.x() + x1, origin.y() + line.y(),
                                  x2 - x1, line.height()).adjusted(0, 0, 0, 1)
                    entry = self._entry_by_ident(int(href.split(':')[1]))
                    try:
                        mine = entry.reactions[int(href.split(':')[2])][2]
                    except (AttributeError, IndexError, TypeError,
                            ValueError):
                        mine = False
                    painter.setBrush(accent if mine else
                                     _mix(bubble, accent, 0.3))
                    painter.drawRoundedRect(rect, rect.height() / 2,
                                            rect.height() / 2)
            if block == last:
                break
            block = block.next()

    def resizeEvent(self, event):
        QTextBrowser.resizeEvent(self, event)
        # el ancho máximo de las burbujas sigue al de la ventana
        if self._bubbles and abs(max(BUBBLE_SIDE, self.viewport().width() //
                                     4) - self._side) > 24:
            self._schedule_render(False)

    def _on_anchor_clicked(self, url):
        import gui.base.Desktop
        link = url.toString()
        if link.startswith('aesgcm://'):
            self._save_encrypted(link)
            return
        if link.startswith('tgreact:'):
            self._on_reaction_clicked(link)
            return
        if link.startswith('tgplay:'):
            self._play_voice(link[len('tgplay:'):])
            return
        if link.startswith('tgspoiler:'):
            # destapar (como en Telegram: un clic y queda visible)
            self._revealed.add(link)
            self._schedule_render(False)
            return
        if link.startswith(('tgmedia://', 'tgfile://')):
            self._save_protocol_file(link)
            return
        gui.base.Desktop.open(link)

    def _play_voice(self, url):
        '''toca (o detiene) un mensaje de voz aquí mismo'''
        from . import voice
        player = voice.player()
        if not getattr(player, '_error_hooked', False):
            import extension
            player.failed.connect(lambda error: extension.get_default(
                'dialog').error(_('Could not play the audio: %s') % error))
            player._error_hooked = True
        player.toggle(url)

    def _save_protocol_file(self, link):
        '''imagen o archivo de Telegram: se baja completo a la carpeta de
        descargas. Imágenes, audio y video se abren; de lo demás se abre la
        carpeta (no se ejecuta nada que haya llegado).'''
        import extension
        import gui.base.Desktop
        from gui.base.MarkupParser import file_link_name
        # tgmedia://telegram/chat/mensaje/clase/nombre -> el archivo
        # completo (tgfile://telegram/chat/mensaje/nombre)
        parts = link.split('://', 1)[1].split('/')
        if len(parts) < 3:
            return
        name = file_link_name(link)
        url = 'tgfile://%s/%s/%s/%s' % (parts[0], parts[1], parts[2],
                                        link.rsplit('/', 1)[-1])

        def done(path, error):
            dialog = extension.get_default('dialog')
            if path is None:
                dialog.error(_('Could not save the file: %s') % error)
                return
            if path.lower().endswith(OPENABLE):
                gui.base.Desktop.open(path)
            else:
                gui.base.Desktop.open(os.path.dirname(path))
                dialog.information(_('Saved in %s') % path)

        media.save_file(url, name, done)

    def _save_encrypted(self, link):
        '''archivo cifrado (OMEMO): se baja, se descifra y se guarda en la
        carpeta de descargas; las imágenes se abren, de lo demás se abre la
        carpeta (no se ejecuta nada que haya llegado)'''
        import extension
        import gui.base.Desktop
        from e3.common import aesgcm

        def done(path, error):
            dialog = extension.get_default('dialog')
            if path is None:
                dialog.error(_('Could not save the encrypted file: %s') %
                             error)
                return
            lower = path.lower()
            if lower.endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp')):
                gui.base.Desktop.open(path)
            else:
                gui.base.Desktop.open(os.path.dirname(path))
            dialog.information(_('Saved in %s') % path)

        if not aesgcm.available():
            extension.get_default('dialog').error(
                _('Could not save the encrypted file: the encryption '
                  'library is missing'))
            return
        media.save_encrypted_file(link, done)

    def _image_at(self, pos):
        '''ruta de la imagen (emoticono) bajo el ratón, o None'''
        cursor = self.cursorForPosition(pos)
        for step in (0, 1):
            probe = QTextCursor(cursor)
            if step:
                probe.movePosition(QTextCursor.NextCharacter)
            fmt = probe.charFormat()
            if fmt.isImageFormat():
                name = fmt.toImageFormat().name()
                if name.startswith('file://'):
                    return utils.strip_file_uri(name)
        return None

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu(event.pos())
        if self.handler is not None:
            image = self._image_at(event.pos())
            theme_path = os.path.abspath(gui.theme.emote_theme.path)
            conversation = getattr(self.handler, 'conversation', None)
            session = getattr(conversation, 'session', None)
            custom_ok = session is not None and session.session_has_service(
                e3.Session.SERVICE_CUSTOM_EMOTICONS)
            if custom_ok and image and \
                    not os.path.abspath(image).startswith(theme_path):
                menu.addSeparator()
                steal = menu.addAction(_('Add to my emoticons'))
                steal.triggered.connect(
                    lambda: self.handler.add_emoticon_selected(image))
            entry = self._entry_at(event.pos())
            conversation = getattr(self.handler, 'conversation', None)
            if entry is not None and entry.ref and conversation is not None \
                    and hasattr(conversation, 'start_reply') and getattr(
                        conversation.session, 'supports_replies', False):
                menu.addSeparator()
                menu.addAction(_('Reply')).triggered.connect(
                    lambda: conversation.start_reply(entry.ref, entry.who,
                                                     entry.plain))
                menu.addAction(_('Forward...')).triggered.connect(
                    lambda: conversation.forward_message(entry.ref))
            if entry is not None and entry.ref and entry.kind != 'info' \
                    and self._can_react():
                self._add_react_actions(menu, entry)
            if self._can_delete():
                self._add_delete_actions(menu, entry)
            else:
                menu.addSeparator()
                clean = menu.addAction(_('Clean the conversation'))
                clean.triggered.connect(
                    lambda: self.handler.on_clean_selected())
        menu.exec(event.globalPos())

    def _add_delete_actions(self, menu, entry):
        '''Seleccionar / Eliminar (Telegram)'''
        selected = self.selected_entries()
        usable = entry is not None and entry.kind != 'info' and entry.ref
        if not usable and not selected:
            return
        menu.addSeparator()
        if usable:
            if entry.ident in self._selected:
                menu.addAction(_('Unselect')).triggered.connect(
                    lambda: self.toggle_selected(entry))
            else:
                menu.addAction(_('Select')).triggered.connect(
                    lambda: self.toggle_selected(entry))
        if selected:
            menu.addAction(_('Delete %d selected...') % len(selected)) \
                .triggered.connect(lambda: self._delete(selected))
            menu.addAction(_('Clear selection')).triggered.connect(
                self.clear_selection)
        elif usable:
            menu.addAction(_('Delete...')).triggered.connect(
                lambda: self._delete([entry]))

    def createMimeDataFromSelection(self):
        '''al copiar, los emoticonos se vuelven su texto (":)")'''
        data = QTextBrowser.createMimeDataFromSelection(self)
        cursor = self.textCursor()
        html = cursor.selection().toHtml()
        html = re.sub(r'<img[^>]*?alt="([^"]*)"[^>]*>', r'\1', html)
        doc = QTextDocument()
        doc.setHtml(html)
        data.setText(doc.toPlainText())
        return data

    def lock(self):
        gui.base.OutputText.lock(self)

    def unlock(self):
        gui.base.OutputText.unlock(self)


FORMAT_PROPERTY = QTextFormat.UserProperty + 7

# los formatos que se pueden mandar (Telegram), con su atajo
FORMATS = (
    ('bold', 'Ctrl+B'), ('italic', 'Ctrl+I'), ('underline', 'Ctrl+U'),
    ('strike', 'Ctrl+Shift+X'), ('code', 'Ctrl+Shift+M'),
    ('spoiler', 'Ctrl+Shift+P'), ('quote', 'Ctrl+Shift+.'),
)
CLEAR_FORMAT_KEY = 'Ctrl+Shift+N'


def format_labels():
    return {'bold': _('Bold'), 'italic': _('Italic'),
            'underline': _('Underline'), 'strike': _('Strikethrough'),
            'code': _('Monospace'), 'spoiler': _('Spoiler'),
            'quote': _('Quote')}


def format_for_key(event):
    '''el formato de un atajo (None: quitar todos), o False si no es uno'''
    from PySide6.QtGui import QKeySequence
    combo = QKeySequence(event.keyCombination())
    for name, key in FORMATS:
        if combo.matches(QKeySequence(key)) == QKeySequence.ExactMatch:
            return name
    if combo.matches(QKeySequence(CLEAR_FORMAT_KEY)) == \
            QKeySequence.ExactMatch:
        return None
    # Ctrl+Shift+. llega como Ctrl+> en algunos teclados
    if event.key() in (Qt.Key_Greater, Qt.Key_Period) and \
            event.modifiers() & Qt.ShiftModifier:
        return 'quote'
    return False


class InputText(QTextEdit):
    '''el cuadro para escribir mensajes'''
    NAME = 'Input Text'
    DESCRIPTION = 'A widget to enter messages on the conversation'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self, session, on_send_message, on_cycle_history,
                 on_files_dropped, send_typing_notification):
        QTextEdit.__init__(self)
        self.session = session
        self.config = session.config
        self.on_send_message = on_send_message
        self.on_cycle_history = on_cycle_history
        self.on_files_dropped = on_files_dropped
        self.send_typing_notification = send_typing_notification
        self.enter_sends = True
        self.setAcceptRichText(False)
        self.setTabChangesFocus(True)
        self.setFrameShape(QFrame.NoFrame)
        self._typing_timer = QTimer(self)
        self._typing_timer.setSingleShot(True)
        self._typing_timer.setInterval(3000)

    def _get_text(self):
        return self.toPlainText()

    def _set_text(self, text):
        self.setPlainText(text or '')
        self.moveCursor(QTextCursor.End)
        self.setCurrentCharFormat(self._plain_format())

    # --- formato (Telegram): negrita, cursiva... en partes del texto ---

    def _plain_format(self):
        fmt = QTextCharFormat()
        return fmt

    @staticmethod
    def _names(fmt):
        value = fmt.property(FORMAT_PROPERTY)
        return set(value.split(',')) - {''} if value else set()

    @staticmethod
    def _with_names(fmt, names):
        '''el formato fmt con los formatos names, y cómo se ven'''
        fmt = QTextCharFormat(fmt)
        fmt.setProperty(FORMAT_PROPERTY, ','.join(sorted(names)))
        if 'bold' in names:
            fmt.setFontWeight(QFont.Bold)
        else:
            fmt.clearProperty(QTextFormat.FontWeight)
        if 'italic' in names:
            fmt.setFontItalic(True)
        else:
            fmt.clearProperty(QTextFormat.FontItalic)
        if 'underline' in names:
            fmt.setFontUnderline(True)
        else:
            fmt.clearProperty(QTextFormat.TextUnderlineStyle)
            fmt.clearProperty(QTextFormat.FontUnderline)
        if 'strike' in names:
            fmt.setFontStrikeOut(True)
        else:
            fmt.clearProperty(QTextFormat.FontStrikeOut)
        if 'code' in names:
            fmt.setFontFamilies(['monospace'])
            fmt.setFontFixedPitch(True)
        else:
            fmt.clearProperty(QTextFormat.FontFamilies)
            fmt.clearProperty(QTextFormat.FontFixedPitch)
        if 'spoiler' in names:
            fmt.setBackground(QColor('#c3c7cc'))
        elif 'quote' in names:
            fmt.setBackground(QColor('#dbe6fb'))
        else:
            fmt.clearBackground()
        return fmt

    def _char_format(self, position):
        cursor = QTextCursor(self.document())
        cursor.setPosition(position + 1)
        return cursor.charFormat()

    def toggle_format(self, name):
        '''pone o quita un formato a lo elegido (o a lo que se escriba
        después, si no hay nada elegido); name None quita todos'''
        cursor = self.textCursor()
        if not cursor.hasSelection():
            fmt = self.currentCharFormat()
            names = self._names(fmt)
            if name is None:
                names = set()
            elif name in names:
                names.discard(name)
            else:
                names.add(name)
            self.setCurrentCharFormat(self._with_names(fmt, names))
            return
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        doc = self.document()
        positions = [p for p in range(start, end)
                     if doc.characterAt(p) not in ('\u2029', '\u2028')]
        everywhere = bool(positions) and name is not None and all(
            name in self._names(self._char_format(p)) for p in positions)
        work = QTextCursor(doc)
        work.beginEditBlock()
        for position in positions:
            work.setPosition(position)
            work.setPosition(position + 1, QTextCursor.KeepAnchor)
            fmt = work.charFormat()
            names = self._names(fmt)
            if name is None:
                names = set()
            elif everywhere:
                names.discard(name)
            else:
                names.add(name)
            work.setCharFormat(self._with_names(fmt, names))
        work.endEditBlock()

    def formatted(self):
        '''(texto, [(formato, inicio, fin)]) del cuadro: las posiciones en
        caracteres del texto'''
        text = self.toPlainText()
        ranges = []
        open_at = {}
        doc = self.document()
        for position in range(len(text) + 1):
            if position < len(text) and text[position] != '\n':
                names = self._names(self._char_format(position))
            elif position < len(text):
                # un salto de línea sigue dentro de una cita si lo que hay
                # antes y después es cita
                before = self._names(self._char_format(position - 1)) \
                    if position else set()
                after = self._names(self._char_format(position + 1)) \
                    if position + 1 < len(text) else set()
                names = before & after & {'quote'}
            else:
                names = set()
            for name in list(open_at):
                if name not in names:
                    ranges.append((name, open_at.pop(name), position))
            for name in names:
                open_at.setdefault(name, position)
        return text, sorted(ranges, key=lambda item: (item[1], item[0]))

    text = property(_get_text, _set_text)

    def append(self, text):
        '''agrega texto donde está el cursor'''
        self.insertPlainText(text)

    def set_enter_sends(self, enter_sends):
        self.enter_sends = enter_sends

    def send(self):
        text, ranges = self.formatted()
        if text.strip() == '':
            return
        # el formato lo toma la conversación al mandar (solo Telegram)
        self.last_ranges = ranges or None
        try:
            self.on_send_message(text)
        finally:
            self.last_ranges = None
        self.text = ''

    def set_sensitive(self, value):
        self.setEnabled(bool(value))

    def update_style(self, style):
        '''la fuente y el color con que se escribe'''
        if style is None:
            return
        font = QFont(style.font or self.font().family())
        if style.size:
            font.setPointSize(int(style.size))
        font.setBold(bool(style.bold))
        font.setItalic(bool(style.italic))
        font.setUnderline(bool(style.underline))
        font.setStrikeOut(bool(style.strike))
        self.setFont(font)
        self._style = style
        self._apply_color()
        self._watch_theme()

    def _apply_color(self):
        '''el color elegido, o el del tema si con ese no se leería (p. ej.
        negro en un tema oscuro); se vuelve a revisar si cambia el tema'''
        style = getattr(self, '_style', None)
        if style is None:
            return
        try:
            color = '#' + utils.readable_color(style.color).to_hex()
        except Exception:
            return
        sheet = 'QTextEdit { color: %s; }' % color
        if self.styleSheet() != sheet:
            self.setStyleSheet(sheet)

    def _watch_theme(self):
        '''volver a elegir el color si cambia el tema (claro u oscuro). Se
        escucha a la aplicación: a un widget con hoja de estilo propia no
        le llega el aviso de cambio de paleta.'''
        if getattr(self, '_watching_theme', False):
            return
        self._watching_theme = True
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        signals = [getattr(app, 'paletteChanged', None)]
        hints = app.styleHints() if hasattr(app, 'styleHints') else None
        signals.append(getattr(hints, 'colorSchemeChanged', None))
        for signal in signals:
            if signal is not None:
                try:
                    signal.connect(self._on_theme_changed)
                except Exception:
                    pass

    def _on_theme_changed(self, *args):
        try:
            self._apply_color()
        except RuntimeError:
            pass   # el cuadro ya se cerró

    def keyPressEvent(self, event):
        key = event.key()
        control = bool(event.modifiers() & Qt.ControlModifier)
        if key in (Qt.Key_Return, Qt.Key_Enter):
            if self.enter_sends:
                send = not event.modifiers() & Qt.ShiftModifier
            else:
                send = control
            if send:
                self.send()
                return
            self.insertPlainText('\n')
            return
        if control and getattr(self.session, 'supports_formatting', False):
            name = format_for_key(event)
            if name is not False:
                self.toggle_format(name)
                return
        if control and key in (Qt.Key_Up, Qt.Key_P):
            self.on_cycle_history()
            return
        if control and key in (Qt.Key_Down, Qt.Key_N):
            self.on_cycle_history(1)
            return
        QTextEdit.keyPressEvent(self, event)
        if event.text() and not self._typing_timer.isActive():
            self.send_typing_notification()
            self._typing_timer.start()

    # --- arrastrar archivos para enviarlos ---

    def _files(self, mime):
        if not mime.hasUrls():
            return []
        return [url.toLocalFile() for url in mime.urls()
                if url.isLocalFile() and os.path.isfile(url.toLocalFile())]

    def canInsertFromMimeData(self, source):
        if self._files(source):
            return True
        return QTextEdit.canInsertFromMimeData(self, source)

    def insertFromMimeData(self, source):
        files = self._files(source)
        if files and self.on_files_dropped is not None:
            self.on_files_dropped(files)
            return
        QTextEdit.insertFromMimeData(self, source)
