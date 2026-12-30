#!/usr/bin/env python3
'''Copia el nombre (title) y la descripción de cada complemento, que están
en chacmooltl/plugins/*/meta.json, a chacmooltl/e3/common/plugin_meta_strings.py
para que xgettext los encuentre y se puedan traducir como el resto del
programa. Lo corre traducciones.sh; el programa no usa ese archivo.

    python3 herramientas/plugin_meta_strings.py
'''

import glob
import json
import os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..',
                    'chacmooltl')


def main():
    lines = [
        '# Generado por herramientas/plugin_meta_strings.py (lo corre',
        '# traducciones.sh) a partir de plugins/*/meta.json; no editar a mano.',
        '# El programa no lo usa: solo sirve para que xgettext encuentre el',
        '# nombre y la descripcion de los complementos.',
        '',
        '',
        'def _strings():',
    ]
    for path in sorted(glob.glob(os.path.join(ROOT, 'plugins', '*',
                                              'meta.json'))):
        with open(path, encoding='utf-8') as handle:
            meta = json.load(handle)
        lines.append('    # %s' % os.path.relpath(path, ROOT))
        for key in ('title', 'description'):
            if meta.get(key):
                lines.append('    _(%s)' % json.dumps(meta[key],
                                                    ensure_ascii=False))
    target = os.path.join(ROOT, 'e3', 'common', 'plugin_meta_strings.py')
    with open(target, 'w', encoding='utf-8') as handle:
        handle.write('\n'.join(lines) + '\n')


if __name__ == '__main__':
    main()
