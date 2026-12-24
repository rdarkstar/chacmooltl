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


'''Capitalization: puts the first letter of every message you send in
upper case. It also works after opening signs (¿qué tal? -> ¿Qué tal?) and
leaves alone messages that start with a link (a GIF is sent as a link), a
command (/me ...) or something that is not a letter.'''

import re

import extension
from plugin_base import PluginBase

# el mensaje empieza con un enlace: https://..., www..., youtu.be/..., etc.
LINK = re.compile(r'^(?:[a-z][a-z0-9+.-]*://|www\.|[a-z]+:\S|'
                  r'\S+\.[a-z]{2,}(?:[/?#]\S*)?(?:\s|$))', re.I)
# signos que pueden ir antes de la primera letra
OPENING = '¿¡"\'«“‘([{'


def capitalize_text(text):
    '''text con la primera letra en mayúscula (si hace falta)'''
    if not text:
        return text
    start = len(text) - len(text.lstrip())
    rest = text[start:]
    if not rest or rest.startswith('/') or LINK.match(rest):
        return text
    index = start
    while index < len(text) and (text[index] in OPENING or
                                 text[index].isspace()):
        index += 1
    if index < len(text) and text[index].islower():
        return text[:index] + text[index].upper() + text[index + 1:]
    return text


class MessageProcessor:
    @classmethod
    def capitalize(cls, message):
        '''message is an e3.base.Message.Message: replace its body'''
        if message.body:
            message.body = capitalize_text(message.body)


class Plugin(PluginBase):
    def __init__(self):
        PluginBase.__init__(self)

    def start(self, session):
        send_cb_handler = extension.get_instance(
            'send message callback handler')
        # se llama con cada e3.base.Message.Message que envía la interfaz
        send_cb_handler.append(MessageProcessor.capitalize, prio=-99)
        return True

    def stop(self):
        send_cb_handler = extension.get_instance(
            'send message callback handler')
        send_cb_handler.remove(MessageProcessor.capitalize)
        return False

    def config(self, session):
        '''method to config the plugin'''
        pass
