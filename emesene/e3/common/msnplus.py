# -*- coding: utf-8 -*-
'''Códigos de formato de MSN Plus en apodos.

Solo las cuentas de Escargot (MSN) muestran esos códigos como colores y
estilos; en las demás (XMPP) los contactos verían los corchetes tal cual,
así que ahí se quitan antes de guardar el apodo.

Este módulo no depende de la interfaz: se puede usar desde e3.
'''

import re

_COLOR = r'(?:#?[0-9A-Fa-f]{6}|#?[0-9A-Fa-f]{3}|\d{1,2}|[A-Za-z]{3,10})'

# [b] [/b] [i] [u] [s], [c=4] [/c] [/c=9], [a=4] [/a]
_BRACKET_RE = re.compile(
    r'\[/?[bius]\]'
    r'|\[[ca]=' + _COLOR + r'\]'
    r'|\[/[ca](?:=' + _COLOR + r')?\]',
    re.IGNORECASE)

# códigos con punto medio del MSN Plus antiguo: ·$4 ·$4,9 ·# ·@ ·& ·' ·0
_DOT_RE = re.compile(
    '\u00b7\\$(?:' + r'#[0-9A-Fa-f]{6}|\d{1,2}' + ')?'
    '(?:,(?:' + r'#[0-9A-Fa-f]{6}|\d{1,2}' + '))?'
    "|\u00b7[#@&'0]")


def strip(text):
    '''devuelve text sin códigos de MSN Plus'''
    if not text:
        return text
    return _DOT_RE.sub('', _BRACKET_RE.sub('', text))


def has_codes(text):
    '''True si text tiene algún código de MSN Plus'''
    return bool(text) and strip(text) != text
