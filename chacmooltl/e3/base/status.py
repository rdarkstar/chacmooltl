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

(ONLINE, OFFLINE, BUSY, AWAY, IDLE, DISCONNECTED) = list(range(6))

ORDERED = [ONLINE, BUSY, AWAY, IDLE, OFFLINE]
ALL = ORDERED

class _Names(dict):
    '''los nombres de los estados, traducidos al pedirlos (y no al cargar
    el módulo: entonces todavía no está puesto el idioma elegido y salían
    en el del sistema)'''

    @staticmethod
    def _translate(text):
        import builtins
        translate = getattr(builtins, '_', None)
        return translate(text) if callable(translate) else text

    def __getitem__(self, key):
        return self._translate(dict.__getitem__(self, key))

    def get(self, key, default=None):
        if key in self:
            return self[key]
        return default

    def values(self):
        return [self[key] for key in self]

    def items(self):
        return [(key, self[key]) for key in self]


def _(text):
    '''solo marca la frase para las traducciones (xgettext); se traduce
    cada vez que se usa'''
    return text


STATUS = _Names()
STATUS[ONLINE] = _("Available")
STATUS[OFFLINE] = _("Offline")
STATUS[BUSY] = _("Busy")
STATUS[AWAY] = _("Away")
STATUS[IDLE] = _("Idle")

del _
