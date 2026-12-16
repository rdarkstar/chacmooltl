#!/usr/bin/env python
'''
Provides logging/debugging feature

How to use
==========
    You just need to import this module, and you can use our easy methods::

        import debugger
        debugger.debug('Some text')

    Levels
    ------
        Not every debug text is equally important.  That's why we have logging
        levels: info, debug, warning, error, critical The functions follows the
        same name of the levels, and all behave the same way.  Thanks to
        levels, you can put lot of debug info without having your console full
        of unimportant messages.
'''

# -*- coding: utf-8 -*-

#   This file is part of emesene.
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

import logging
import re
import collections

class QueueHandler(logging.Handler):
    '''A Handler that just keeps the last messages in memory, using a queue.
    This is useful when you want to know (i.e. in case of errors) the last
    debug messages.'''

    instance = None

    def __init__(self, maxlen=500):
        logging.Handler.__init__(self)
        self.setLevel(logging.DEBUG)
        self.maxlen = maxlen
        self.queue = collections.deque()

    def emit(self, record):
        self.queue.append(record)
        if len(self.queue) > self.maxlen:
            self.queue.popleft()

    def get_all(self):
        return self.queue.__iter__()

    @classmethod
    def get(cls):
        if cls.instance is None:
            cls.instance = cls()
        return cls.instance

class HideSecrets(logging.Filter):
    '''Tapa contraseñas y credenciales antes de que una línea llegue a la
    terminal o a la ventana de depuración, para que no se compartan por
    error al copiar y pegar un registro.'''
    HIDDEN = '[oculto]'
    PATTERNS = [
        # XMPP: inicio de sesión SASL; PLAIN lleva usuario y contraseña en
        # base64, y las respuestas de otros métodos llevan datos derivados
        (re.compile(r'(<auth\b[^>]*urn:ietf:params:xml:ns:xmpp-sasl[^>]*>)'
                    r'[^<]+(</auth>)'), r'\1%s\2'),
        (re.compile(r'(<response\b[^>]*urn:ietf:params:xml:ns:xmpp-sasl'
                    r'[^>]*>)[^<]+(</response>)'), r'\1%s\2'),
        # XMPP: registro de cuenta o cambio de contraseña (XEP-0077)
        (re.compile(r'(<password\b[^>]*>)[^<]*(</password>)', re.I),
         r'\1%s\2'),
        # MSN: contraseña y tokens de seguridad en las peticiones SOAP
        (re.compile(r'(<wsse:Password>).*?(</wsse:Password>)', re.S),
         r'\1%s\2'),
        (re.compile(r'(<wsse:BinarySecurityToken\b[^>]*>).*?'
                    r'(</wsse:BinarySecurityToken>)', re.S), r'\1%s\2'),
        # MSN: boletos de sesión (t=...&p=...) en comandos y cabeceras
        (re.compile(r'(\bt=)[^&\s"\'<]+(&p=)[^\s"\'<]*'), r'\1%s\2%s'),
    ]

    def filter(self, record):
        try:
            message = record.getMessage()
        except Exception:
            return True
        cleaned = message
        for regex, replacement in self.PATTERNS:
            cleaned = regex.sub(
                replacement.replace('%s', self.HIDDEN), cleaned)
        if cleaned != message:
            record.msg = cleaned
            record.args = None
        return True


_hide_secrets = HideSecrets()

_console_handler = None

def init(debuglevel=0):
    global _console_handler
    root = logging.getLogger()

    levels = {
        0: logging.WARNING,
        1: logging.INFO,
        2: logging.DEBUG,
    }

    # init() se llama dos veces al arrancar: no duplicar la salida
    if _console_handler is not None:
        _console_handler.setLevel(levels[min(debuglevel, 2)])
        return

    import os
    if os.environ.get('EMESENE_DEBUG_P2P'):
        # registro detallado solo de transferencias P2P (avatares,
        # emoticonos, archivos); no incluye tokens de sesión
        p2p_handler = logging.StreamHandler()
        p2p_handler.setFormatter(logging.Formatter(
            '[%(asctime)s P2P %(name)s] %(message)s', '%H:%M:%S'))
        p2p_handler.setLevel(logging.DEBUG)
        p2p_handler.addFilter(lambda record: record.levelno < logging.WARNING)
        p2p_handler.addFilter(_hide_secrets)
        for name in ('papyon.msnp2p', 'papyon.p2p', 'msnp2p:transport'):
            logging.getLogger(name).addHandler(p2p_handler)

    console_handler = logging.StreamHandler()
    _console_handler = console_handler
    formatter = logging.Formatter(
            '[%(asctime)s %(levelname)s %(name)s] %(message)s', '%H:%M:%S')
    console_handler.setFormatter(formatter)

    console_handler.setLevel(levels[min(debuglevel, 2)])
    console_handler.addFilter(_hide_secrets)
    root.addHandler(console_handler)

    queue_handler = QueueHandler.get()
    queue_handler.addFilter(_hide_secrets)
    root.addHandler(queue_handler)
    root.setLevel(logging.DEBUG)
