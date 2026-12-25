'''Sesión de Telegram'''
# -*- coding: utf-8 -*-
#
# Chac Mool TL - conexión con Telegram
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.

import re

import e3

import logging
log = logging.getLogger('telegram.Session')

try:
    import telethon  # noqa: F401
    AVAILABLE = True
except ImportError:
    AVAILABLE = False


def normalize_phone(text):
    '''"+52 (55) 1234-5678" -> "+525512345678"; None si no parece número'''
    text = (text or '').strip()
    digits = re.sub(r'[\s().-]', '', text)
    if not re.match(r'^\+?\d{6,15}$', digits):
        return None
    if not digits.startswith('+'):
        digits = '+' + digits
    return digits


class Session(e3.Session):
    '''a specialization of e3.Session'''
    NAME = 'Telegram Session'
    DESCRIPTION = 'Session to connect to Telegram'
    AUTHOR = 'rdarkstar'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    # La cuenta es el teléfono con lada; la contraseña es la de la
    # verificación en dos pasos y se puede dejar vacía si no se usa.
    SERVICES = {
        "telegram": {
            "label": "Telegram",
            "host": "telegram",
            "port": "443",
            "password_optional": True,
        },
    }

    @staticmethod
    def login_hints(service):
        '''textos de ayuda de los campos Cuenta y Contraseña en la ventana
        de inicio de sesión: (cuenta, contraseña, explicación de la
        contraseña al pasar el ratón)'''
        return (_('Phone number (+52...)'),
                _('Password (optional)'),
                _('Two-step verification password (if any)'))

    CAPABILITIES = [e3.Session.SERVICE_STATUS,
                    # el mensaje personal es la biografía de Telegram
                    e3.Session.SERVICE_CONTACT_PM]

    def __init__(self, id_=None, account=None):
        e3.Session.__init__(self, id_, account)
        self.__worker = None

    def login(self, account, password, status, proxy, host, port,
              use_http=False, use_ipv6=False):
        '''start the login process'''
        self.account = e3.Account(account, password, status, host)
        from .Worker import Worker
        self.__worker = Worker(self, proxy, use_ipv6)
        self.__worker.start()
        self.add_action(e3.Action.ACTION_LOGIN, (account, password, status,
                                                 host, port))

    def send_message(self, cid, text, style=None, cedict=None, celist=None):
        '''send a common message'''
        account = self.account.account
        message = e3.Message(e3.Message.TYPE_MESSAGE, text, account, style)
        self.add_action(e3.Action.ACTION_SEND_MESSAGE, (cid, message))

    def send_typing_notification(self, cid):
        '''«escribiendo...»'''
        account = self.account.account
        message = e3.Message(e3.Message.TYPE_TYPING, None, account)
        self.add_action(e3.Action.ACTION_SEND_MESSAGE, (cid, message))

    def request_attention(self, cid):
        '''Telegram no tiene zumbidos'''
        pass

    def request_conversation_history(self, account, cid):
        '''la interfaz creó la ventana de una conversación: traer de
        Telegram sus últimos mensajes'''
        self.add_action(e3.Action.ACTION_CONVERSATION_HISTORY,
                        (account, cid))

    def display_account(self, account):
        '''cómo mostrar la cuenta de un contacto (su número de usuario no
        le dice nada a nadie): @usuario, o el teléfono si lo comparte'''
        worker = self.__worker
        user = worker._users.get(account) if worker is not None else None
        if user is None:
            return ''
        if getattr(user, 'username', None):
            return '@' + user.username
        if getattr(user, 'phone', None):
            return '+' + user.phone
        return ''

    def valid_contact_account(self, account):
        return normalize_phone(account) is not None
