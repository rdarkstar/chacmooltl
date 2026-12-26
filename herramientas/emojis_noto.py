#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Arma el tema de emoticonos predeterminado con los emojis Noto de Google.

No se usa al correr el programa: sirve para regenerar el tema cuando salga
una versión nueva de Noto Emoji o de sus datos.

    git clone --depth 1 --filter=blob:none --sparse \\
        https://github.com/googlefonts/noto-emoji.git noto-emoji
    (cd noto-emoji && git sparse-checkout set --no-cone /2D/png/72 \\
        /LICENSE /third_party/region-flags/png \\
        /third_party/region-flags/LICENSE)
    git clone --depth 1 https://github.com/googlefonts/emoji-metadata.git
    python3 herramientas/emojis_noto.py noto-emoji emoji-metadata

Las imágenes de Noto Emoji son de Google, con licencia Apache 2.0; las
banderas de país vienen de region-flags (dominio público). Los datos de
orden, categorías y atajos (:nombre:) son de emoji-metadata (Apache 2.0).
'''

import glob
import json
import os
import plistlib
import re
import shutil
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
THEME = os.path.join(HERE, '..', 'chacmooltl', 'themes', 'emotes',
                     'default.AdiumEmoticonset')
SIZE = 72

# nombres de las categorías (se traducen en el programa)
GROUPS = {
    'Smileys and emotions': 'smileys',
    'People': 'people',
    'Animals and nature': 'nature',
    'Food and drink': 'food',
    'Travel and places': 'travel',
    'Activities and events': 'activities',
    'Objects': 'objects',
    'Symbols': 'symbols',
    'Flags': 'flags',
}

VS16 = 0xfe0f

# nombres de otros programas (GitHub, Slack, Discord) para los más usados,
# además de los de Google
ALIASES = {
    u'\u2764\ufe0f': [':heart:'], u'\U0001f44d': [':thumbsup:'],
    u'\U0001f44e': [':thumbsdown:', ':-1:'], u'\U0001f62d': [':sob:'],
    u'\U0001f389': [':tada:'], u'\U0001f60e': [':sunglasses:'],
    u'\U0001f914': [':thinking:'], u'\U0001f37a': [':beer:'],
    u'\U0001f44c': [':ok_hand:'], u'\U0001f642': [':slightly_smiling_face:'],
    u'\U0001f603': [':smiley:'], u'\U0001f604': [':smile:'],
    u'\U0001f601': [':grin:'], u'\U0001f605': [':sweat_smile:'],
    u'\U0001f618': [':kiss:', ':kissing_heart:'],
    u'\U0001f60d': [':heart_eyes:'], u'\U0001f4aa': [':muscle:'],
    u'\U0001f440': [':eyes:'], u'\U0001f44b': [':wave:'],
    u'\u2b50': [':star:'], u'\u2728': [':sparkles:'],
    u'\U0001f680': [':rocket:'], u'\U0001f494': [':broken_heart:'],
    u'\U0001f61c': [':stuck_out_tongue_winking_eye:'],
    u'\U0001f61b': [':stuck_out_tongue:'], u'\U0001f62e': [':open_mouth:'],
    u'\U0001f610': [':neutral_face:'], u'\U0001f620': [':angry:'],
    u'\U0001f607': [':innocent:'], u'\U0001f923': [':rofl:'],
    u'\U0001f644': [':roll_eyes:'], u'\U0001f634': [':sleeping:'],
    u'\U0001f973': [':partying_face:'], u'\U0001f970': [':smiling_face_with_hearts:'],
    u'\U0001f6a8': [':rotating_light:'], u'\u2705': [':white_check_mark:'],
    u'\u274c': [':x:'], u'\U0001f4a9': [':hankey:'],
}


def text(codepoints):
    return ''.join(chr(cp) for cp in codepoints)


def file_name(codepoints):
    '''como nombra Noto sus imágenes: sin el selector de variante FE0F'''
    return 'emoji_u%s.png' % '_'.join(
        '%04x' % cp for cp in codepoints if cp != VS16)


def without_vs16(codepoints):
    '''la misma secuencia sin FE0F, si así también se manda como emoji.
    No se quita a los caracteres que sin FE0F son texto (#, 1, ©, ™...).'''
    rest = [cp for cp in codepoints if cp != VS16]
    if rest == list(codepoints):
        return None
    if len(rest) == 1 and rest[0] < 0x1f000:
        return None
    if 0x20e3 in rest:          # 1️⃣: sin FE0F son un número y un signo
        return None
    return rest


def flag_image(codepoints, flags_dir):
    '''bandera de país (dos letras regionales, o 🏴 con etiquetas como
    Inglaterra: GB-ENG) desde region-flags'''
    if len(codepoints) == 2 and all(
            0x1f1e6 <= cp <= 0x1f1ff for cp in codepoints):
        code = ''.join(chr(cp - 0x1f1e6 + ord('A')) for cp in codepoints)
    elif codepoints[0] == 0x1f3f4 and codepoints[-1] == 0xe007f:
        tag = ''.join(chr(cp - 0xe0000) for cp in codepoints[1:-1])
        code = (tag[:2] + '-' + tag[2:]).upper()
    else:
        return None
    path = os.path.join(flags_dir, code + '.png')
    if not os.path.isfile(path):
        return None
    flag = Image.open(path).convert('RGBA')
    flag.thumbnail((SIZE - 4, SIZE - 4), Image.LANCZOS)
    square = Image.new('RGBA', (SIZE, SIZE), (0, 0, 0, 0))
    square.paste(flag, ((SIZE - flag.width) // 2,
                        (SIZE - flag.height) // 2))
    return square


def main(noto, metadata):
    png_dir = os.path.join(noto, '2D', 'png', str(SIZE))
    flags_dir = os.path.join(noto, 'third_party', 'region-flags', 'png')
    ordering = sorted(glob.glob(os.path.join(metadata,
                                             'emoji_*_ordering.json')),
                      key=lambda p: [int(n) for n in
                                     re.findall(r'\d+', os.path.basename(p))])
    with open(ordering[-1], encoding='utf-8') as handle:
        groups = json.load(handle)

    if os.path.isdir(THEME):
        shutil.rmtree(THEME)
    os.makedirs(THEME)

    emoticons = {}
    missing = []
    used_shortcuts = set()

    def add(codepoints, group, shortcuts):
        name = file_name(codepoints)
        shortcuts = list(shortcuts) + ALIASES.get(text(codepoints), [])
        if name in emoticons:
            # el mismo emoji aparece dos veces en los datos: se juntan sus
            # nombres en la primera
            entry = emoticons[name]
            for shortcut in shortcuts:
                if shortcut not in used_shortcuts:
                    used_shortcuts.add(shortcut)
                    entry['Equivalents'].append(shortcut)
            return
        source = os.path.join(png_dir, name)
        target = os.path.join(THEME, name)
        if os.path.isfile(source):
            shutil.copyfile(source, target)
        else:
            image = flag_image(codepoints, flags_dir)
            if image is None:
                missing.append(text(codepoints))
                return
            image.save(target, optimize=True)
        equivalents = [text(codepoints)]
        plain = without_vs16(codepoints)
        if plain is not None:
            equivalents.append(text(plain))
        for shortcut in shortcuts:
            if shortcut not in used_shortcuts:
                used_shortcuts.add(shortcut)
                equivalents.append(shortcut)
        entry = {'Equivalents': equivalents,
                 'Name': shortcuts[0].strip(':') if shortcuts
                 else name[:-4]}
        if group:
            entry['Group'] = group
        emoticons[name] = entry

    for group in groups:
        key = GROUPS.get(group['group'], 'symbols')
        for item in group['emoji']:
            add(item['base'], key, item['shortcodes'])
            # tonos de piel y variantes: se muestran al recibirlos, pero
            # no salen en la ventana de emoticonos
            for alternate in item['alternates']:
                if alternate != item['base'] and \
                        file_name(alternate) not in emoticons:
                    add(alternate, None, [])

    with open(os.path.join(THEME, 'Emoticons.plist'), 'wb') as handle:
        # EmoteSize: tamaño con que se muestran en el texto (las imágenes
        # son de 72 px y se reducen con suavizado)
        plistlib.dump({'AdiumSetVersion': 1, 'EmoteSize': 20,
                       'Emoticons': emoticons},
                      handle, sort_keys=False)
    shutil.copyfile(os.path.join(noto, 'LICENSE'),
                    os.path.join(THEME, 'LICENSE'))
    with open(os.path.join(THEME, 'README'), 'w', encoding='utf-8') as out:
        out.write(
            'Noto Emoji\n'
            '==========\n\n'
            'Emojis de Noto Emoji (https://github.com/googlefonts/'
            'noto-emoji),\n'
            'Copyright Google Inc., con licencia Apache 2.0 (archivo '
            'LICENSE).\n\n'
            'Las banderas de país vienen de region-flags\n'
            '(https://github.com/behdad/region-flags), en dominio '
            'público.\n\n'
            'El orden, las categorías y los atajos (:nombre:) son de\n'
            'emoji-metadata (https://github.com/googlefonts/emoji-metadata),'
            '\ncon licencia Apache 2.0.\n\n'
            'Se arma con herramientas/emojis_noto.py.\n')
    print('%d imágenes; sin imagen: %d %s' % (
        len(emoticons), len(missing), ' '.join(missing[:40])))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
