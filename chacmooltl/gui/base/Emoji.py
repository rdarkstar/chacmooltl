# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Antes de enviar, los atajos se vuelven emojis de verdad (Unicode), que
es lo que entienden Telegram y los programas de XMPP de hoy:

* las caritas de texto de siempre (:) ;) :D :P :( <3 ...), solo si van
  sueltas (entre espacios), para no tocar direcciones ni texto pegado;
* los nombres entre dos puntos (:smile:, :heart:, :thumbs-up:...) del tema
  de emoticonos (Noto).

Los códigos entre paréntesis de MSN, como (a) o (l), ya no se usan: chocan
con los incisos de una lista.'''

import re

import gui

# caritas de texto -> emoji
ASCII = {
    ':)': u'\U0001f642', ':-)': u'\U0001f642',
    ';)': u'\U0001f609', ';-)': u'\U0001f609',
    ':D': u'\U0001f603', ':-D': u'\U0001f603',
    'xD': u'\U0001f606', 'XD': u'\U0001f606',
    ':P': u'\U0001f61b', ':p': u'\U0001f61b', ':-P': u'\U0001f61b',
    ':-p': u'\U0001f61b',
    ';P': u'\U0001f61c', ';p': u'\U0001f61c',
    ':(': u'\U0001f641', ':-(': u'\U0001f641',
    ":'(": u'\U0001f622',
    ':O': u'\U0001f62e', ':o': u'\U0001f62e', ':-O': u'\U0001f62e',
    ':-o': u'\U0001f62e',
    ':|': u'\U0001f610', ':-|': u'\U0001f610',
    ':*': u'\U0001f618', ':-*': u'\U0001f618',
    ':S': u'\U0001f61f', ':s': u'\U0001f61f', ':-S': u'\U0001f61f',
    ':-s': u'\U0001f61f',
    ':$': u'\U0001f633',
    ':@': u'\U0001f621',
    '>:(': u'\U0001f620',
    'O:)': u'\U0001f607', 'o:)': u'\U0001f607',
    'B-)': u'\U0001f60e', '8-)': u'\U0001f60e',
    '^_^': u'\U0001f604',
    '-_-': u'\U0001f611',
    '<3': u'\u2764\ufe0f',
    '</3': u'\U0001f494',
}

_ASCII_RE = re.compile(
    r'(?<!\S)(' + '|'.join(re.escape(key) for key in
                           sorted(ASCII, key=len, reverse=True)) +
    r')(?=$|[\s.,!?;])')
_SHORTCODE_RE = re.compile(r'(?<![\w:/]):[a-z0-9][a-z0-9_+\-]*:(?![\w:])')


def ascii_to_emoji(shortcut):
    '''el emoji de una carita de texto (o None)'''
    return ASCII.get(shortcut)


def to_unicode(text):
    '''el texto con los atajos cambiados por emojis'''
    if not text:
        return text
    theme = getattr(gui.theme, 'emote_theme', None)

    def shortcode(match):
        if theme is None:
            return match.group(0)
        code = match.group(0)
        char = theme.char_of(code) or theme.char_of(code.replace('_', '-'))
        if char and char != code and not char.isascii():
            return char
        return match.group(0)

    text = _SHORTCODE_RE.sub(shortcode, text)
    return _ASCII_RE.sub(lambda match: ASCII[match.group(1)], text)
