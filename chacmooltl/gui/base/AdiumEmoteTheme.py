'''a module that contains a class that describes a adium emote theme'''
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

import re
import os
import plistlib

from collections import OrderedDict

from e3.common.MetaData import MetaData

plistlib._InternalDict = OrderedDict

class AdiumEmoteTheme(MetaData):
    '''a class that contains information of a adium emote theme

    Un tema puede traer miles de emojis (Noto): los atajos se buscan con un
    índice por primer carácter, no probando uno por uno. Si las entradas
    del plist traen 'Group', la ventana de emoticonos las muestra por
    categorías; las que no lo traen (tonos de piel) solo se usan para
    mostrar lo que llega.
    '''

    def __init__(self, path):
        '''constructor

        get information from the theme located in path
        '''
        MetaData.__init__(self, path)
        self.path           = None
        # if you add a smilie key twice you will have a nice stack overflow :D
        self.emotes         = OrderedDict()
        self.emote_files    = []
        self.groups         = OrderedDict()   # categoría -> [atajo]
        self.names          = {}              # archivo -> nombre (tooltip)
        self.chars          = {}              # archivo -> primer atajo
        self._readable      = {}
        self._index         = None
        self._sorted        = None
        self._regex         = None
        # tamaño con que se muestran (None: el de la imagen)
        self.display_size   = None

        self.load_information(path)

    def load_information(self, path):
        '''load the information of the theme on path
        '''
        self.path = path

        emote_config_file = os.path.join(self.path, "Emoticons.plist")

        with open(emote_config_file, 'rb') as handle:
            emote_data = plistlib.load(handle)
        self.display_size = emote_data.get('EmoteSize')
        for key, val in emote_data['Emoticons'].items():
            equivalents = [v for v in val['Equivalents'] if v != ""]
            if not equivalents:
                continue
            self.emote_files.append(key)
            self.chars[key] = equivalents[0]
            self.names[key] = val.get('Name') or equivalents[0]
            for v in equivalents:
                if v not in self.emotes:
                    self.emotes[v] = key
            group = val.get('Group')
            if group:
                self.groups.setdefault(group, []).append(equivalents[0])

    def _get_emote_regex(self):
        '''(por compatibilidad) expresión con todos los atajos'''
        if self._regex is None:
            self._regex = re.compile('(' + '|'.join(
                re.escape(key) for key in self.shortcuts_sorted()) + ')')
        return self._regex

    emote_regex = property(fget=_get_emote_regex)

    def emote_to_path(self, shortcut, remove_protocol=False):
        '''return a string representing the path to load the emote if it exist
        None otherwise'''

        if shortcut not in self.emotes:
            return None

        name = self.emotes[shortcut]
        path = os.path.abspath(os.path.join(self.path, name))
        readable = self._readable.get(name)
        if readable is None:
            readable = os.access(path, os.R_OK) and os.path.isfile(path)
            self._readable[name] = readable

        if readable:
            path = path.replace("\\", "/")

            if remove_protocol:
                return path
            else:
                if os.name == "nt":
                    path = "localhost/"+path

                return 'file://' + path

        return None

    def name_of(self, shortcut):
        '''nombre del emoticono (p. ej. el :atajo: de un emoji)'''
        name = self.emotes.get(shortcut)
        return self.names.get(name, shortcut) if name else shortcut

    def char_of(self, shortcut):
        '''el atajo principal (en Noto, el emoji) de cualquier atajo'''
        name = self.emotes.get(shortcut)
        return self.chars.get(name) if name else None

    def _get_emotes_shortcuts(self):
        '''return the list of shortcuts'''
        return list(self.emotes.keys())

    shortcuts = property(fget=_get_emotes_shortcuts, fset=None)

    def shortcuts_sorted(self):
        if self._sorted is None:
            self._sorted = sorted(self.emotes, key=len, reverse=True)
        return self._sorted

    def shortcuts_by_length(self, celist=None):
        '''return the list of shortcuts ordered from longest to shortest with
        it's corresponding path or hash '''
        l = [(x, self.emote_to_path(x, True)) for x in self.shortcuts_sorted()]
        if celist is not None:
            l += celist
        
        return sorted(l, key=lambda pair: len(pair[0]), reverse=True)

    def find(self, text, escape=None):
        '''busca los atajos en text (HTML: no busca dentro de <etiquetas>);
        devuelve [(inicio, fin, atajo)]. escape: cómo vienen escritos los
        atajos en text (p. ej. "<3" como "&lt;3")'''
        if self._index is None or self._index[0] is not escape:
            index = {}
            written = {}
            for shortcut in self.emotes:
                form = escape(shortcut) if escape else shortcut
                written[form] = shortcut
                index.setdefault(form[0], set()).add(len(form))
            index = dict((char, sorted(lengths, reverse=True))
                         for char, lengths in index.items())
            self._index = (escape, index, written)
        _escape, index, written = self._index
        found = []
        position = 0
        size = len(text)
        while position < size:
            char = text[position]
            if char == '<':
                end = text.find('>', position)
                position = size if end < 0 else end + 1
                continue
            lengths = index.get(char)
            if lengths:
                for length in lengths:
                    piece = text[position:position + length]
                    if piece in written:
                        found.append((position, position + length,
                                      written[piece]))
                        position += length
                        break
                else:
                    position += 1
            else:
                position += 1
        return found

    def _get_emotes_count(self):
        '''return the number of emoticons registered'''
        return len(set(self.emotes.values()))

    emotes_count = property(fget=_get_emotes_count, fset=None)

    def split_smilies(self, text):
        '''split text in smilies, return a list of tuples that contain
        a boolean as first item indicating if the text is an emote or not
        and the text as second item.
        example : [(False, "hi! "), (True, ":)")]
        '''
        result = []
        last = 0
        for start, end, shortcut in self.find(text):
            if start > last:
                result.append((False, text[last:start]))
            result.append((True, text[start:end]))
            last = end
        if last < len(text):
            result.append((False, text[last:]))
        return result
