# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Los formatos de los mensajes de Telegram (negrita, cursiva, subrayado,
tachado, monoespaciado, spoiler, cita, enlaces con texto) en HTML para la
conversación.

Telegram manda el texto plano y aparte las «entidades»: desde qué posición
y cuántos caracteres lleva cada formato, contados en UTF-16 (un emoji
cuenta como dos). Aquí se arma el HTML por tramos: cada tramo entre dos
bordes de entidades lleva todos los formatos que lo cubren, así nunca
quedan etiquetas cruzadas.

Dos cosas las termina la ventana de la conversación (TextBox), porque
dependen de sus colores:
- el spoiler sale como <a href="tgspoiler:ID">...</a>; la ventana lo pinta
  tapado y lo destapa al darle clic;
- la cita sale entre <tgquote> y </tgquote>; la ventana le pone su raya.
'''

import xml.sax.saxutils

try:
    from telethon.helpers import add_surrogate, del_surrogate
except Exception:          # sin Telethon (pruebas): sin pares sustitutos
    def add_surrogate(text):
        return ''.join(
            chr(0xd800 + ((ord(c) - 0x10000) >> 10)) +
            chr(0xdc00 + ((ord(c) - 0x10000) & 0x3ff))
            if ord(c) > 0xffff else c for c in text)

    def del_surrogate(text):
        return text.encode('utf-16', 'surrogatepass').decode('utf-16')

# las entidades que cambian cómo se ve el texto (con solo enlaces sueltos
# o menciones no hace falta: eso ya se ve igual)
STYLED = ('MessageEntityBold', 'MessageEntityItalic',
          'MessageEntityUnderline', 'MessageEntityStrike',
          'MessageEntityCode', 'MessageEntityPre', 'MessageEntitySpoiler',
          'MessageEntityBlockquote', 'MessageEntityTextUrl')

# orden en que se anidan (de afuera hacia adentro)
INLINE = (
    ('MessageEntityTextUrl', None, '</a>'),
    ('MessageEntityUrl', None, '</a>'),
    ('MessageEntitySpoiler', None, '</a>'),
    ('MessageEntityBold', '<b>', '</b>'),
    ('MessageEntityItalic', '<i>', '</i>'),
    ('MessageEntityUnderline', '<u>', '</u>'),
    ('MessageEntityStrike', '<s>', '</s>'),
    ('MessageEntityCode', '<code>', '</code>'),
    ('MessageEntityPre', '<code>', '</code>'),
)

DIC = {'"': '&quot;', "'": '&apos;', '>': '&gt;', '<': '&lt;'}


def escape(text):
    return xml.sax.saxutils.escape(text, DIC)


def has_style(entities):
    return any(type(entity).__name__ in STYLED for entity in entities or ())


def to_html(text, entities, spoiler_id='s'):
    '''el texto con sus entidades, en HTML (ya escapado)'''
    entities = [entity for entity in entities or ()
                if getattr(entity, 'length', 0) > 0]
    if not entities:
        return escape(text)
    wide = add_surrogate(text)
    size = len(wide)
    quotes = []
    inline = []
    for index, entity in enumerate(entities):
        start = max(0, min(size, entity.offset))
        end = max(start, min(size, entity.offset + entity.length))
        if start == end:
            continue
        name = type(entity).__name__
        if name == 'MessageEntityBlockquote':
            quotes.append((start, end))
        else:
            inline.append((start, end, name, entity, index))
    # partes: fuera o dentro de una cita
    blocks = []
    position = 0
    for start, end in sorted(quotes):
        if start < position:
            start = position
        if start >= end:
            continue
        if start > position:
            blocks.append((False, position, start))
        blocks.append((True, start, end))
        position = end
    if position < size:
        blocks.append((False, position, size))
    html = []
    for quoted, start, end in blocks:
        inner = _inline(wide, start, end, inline, spoiler_id)
        if quoted:
            # sin el salto de línea con que termina la cita (la tabla ya
            # hace el corte)
            if inner.endswith('\n'):
                inner = inner[:-1]
            html.append('<tgquote>%s</tgquote>' % inner)
        else:
            if html and html[-1].endswith('</tgquote>') and \
                    inner.startswith('\n'):
                inner = inner[1:]
            html.append(inner)
    return ''.join(html)


def _inline(wide, start, end, entities, spoiler_id):
    '''el tramo [start, end) con los formatos de cada pedazo'''
    edges = {start, end}
    for e_start, e_end, _name, _entity, _index in entities:
        if e_end > start and e_start < end:
            edges.add(max(start, e_start))
            edges.add(min(end, e_end))
    edges = sorted(edges)
    html = []
    for left, right in zip(edges, edges[1:]):
        piece = escape(del_surrogate(wide[left:right]))
        active = [(name, entity, index) for e_start, e_end, name, entity,
                  index in entities if e_start <= left and e_end >= right]
        names = {}
        for name, entity, index in active:
            names.setdefault(name, (entity, index))
        opening, closing = [], []
        link_done = False
        for name, open_tag, close_tag in INLINE:
            if name not in names:
                continue
            entity, index = names[name]
            if name == 'MessageEntitySpoiler':
                if link_done:
                    continue    # un enlace dentro de un spoiler: el spoiler
                opening.append('<a href="tgspoiler:%s:%d">' % (spoiler_id,
                                                               index))
                link_done = True
            elif name in ('MessageEntityTextUrl', 'MessageEntityUrl'):
                if link_done or 'MessageEntitySpoiler' in names:
                    continue    # el spoiler manda: tapado no es enlace
                url = getattr(entity, 'url', None) or \
                    del_surrogate(wide[left:right])
                if name == 'MessageEntityUrl' and '://' not in url:
                    url = 'http://' + url
                opening.append('<a href="%s">' % escape(url))
                link_done = True
            else:
                opening.append(open_tag)
            closing.insert(0, close_tag)
        html.append(''.join(opening) + piece + ''.join(closing))
    return ''.join(html)


def message_html(msg, text, chat):
    '''el HTML del texto de un mensaje (text, el que se muestra: puede traer
    antes «[Foto]» y otras etiquetas), o None si no tiene formato y basta
    con el texto plano'''
    entities = getattr(msg, 'entities', None) or ()
    if not has_style(entities):
        return None
    raw = getattr(msg, 'message', None) or ''
    at = text.find(raw) if raw else -1
    if at < 0:
        return None
    spoiler_id = '%s:%s' % (chat, getattr(msg, 'id', 0))
    return escape(text[:at]) + to_html(raw, entities, spoiler_id) + \
        escape(text[at + len(raw):])


# los formatos del cuadro de escribir → entidades de Telegram
RANGE_ENTITIES = {
    'bold': 'MessageEntityBold', 'italic': 'MessageEntityItalic',
    'underline': 'MessageEntityUnderline', 'strike': 'MessageEntityStrike',
    'code': 'MessageEntityCode', 'spoiler': 'MessageEntitySpoiler',
    'quote': 'MessageEntityBlockquote',
}
_CLASSES = {}


def _entity_class(name):
    '''una clase sencilla con el nombre de la entidad (para to_html sin
    Telethon)'''
    if name not in _CLASSES:
        _CLASSES[name] = type(name, (object,), {
            '__init__': lambda self, offset, length:
                self.__dict__.update(offset=offset, length=length)})
    return _CLASSES[name]


def from_ranges(text, ranges):
    '''[(formato, inicio, fin)] en caracteres → entidades en UTF-16'''
    result = []
    for name, start, end in ranges or ():
        entity_name = RANGE_ENTITIES.get(name)
        if entity_name is None or end <= start:
            continue
        offset = len(add_surrogate(text[:start]))
        length = len(add_surrogate(text[start:end]))
        result.append(_entity_class(entity_name)(offset, length))
    return result


def telethon_entities(text, ranges):
    '''las entidades de Telethon para mandar text con esos formatos'''
    if not ranges:
        return []
    from telethon.tl import types
    return [getattr(types, type(entity).__name__)(
        offset=entity.offset, length=entity.length)
        for entity in from_ranges(text, ranges)]
