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

EMESENE_NAME = "Chac Mool TL"
# Use the -dev suffix for development releases, it will enable the dummy backend
EMESENE_VERSION = "0.11.3"
EMESENE_LAST_STABLE = "2.12.9"
EMESENE_WEBSITE = "https://github.com/rdarkstar/chacmooltl/"
EMESENE_AUTHORS = "c10ud, pepeleproso, sbte, marianoguerra & rdarkstar"
EMESENE_CONTRIBUTORS = [] # Loaded in emesene.py at runtime from CONTRIBUTORS
EMESENE_LICENSE = '''
    Chac Mool TL is free software; you can redistribute it and/or
    modify it under the terms of the GNU General Public License as published
    by the Free Software Foundation; either version 3 of the License, or
    (at your option) any later version.

    Chac Mool TL is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with Chac Mool TL. If not, see
    <https://www.gnu.org/licenses/>.

    Chac Mool TL is based on Chac Mool Messenger
    (https://github.com/rdarkstar/ChacMool), which is based on emesene
    (https://github.com/emesene/emesene).
'''


def build_info():
    '''de qué commit y cuándo se armó este paquete (archivo BUILD que
    escriben los scripts de empaquetado); desde el código: "código fuente"'''
    import os
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'BUILD')
    try:
        with open(path, encoding='utf-8') as build:
            return build.read().strip()
    except OSError:
        return 'source code'
