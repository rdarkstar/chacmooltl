#!/usr/bin/env python3
'''Escribe e3/telegram/_build_apikeys.py dentro de un paquete, con el
api_id y el api_hash de Chac Mool TL ante Telegram.

    python3 packaging/write_apikeys.py CARPETA_DEL_PROGRAMA

Los toma de las variables de entorno TELEGRAM_API_ID y TELEGRAM_API_HASH
(en GitHub Actions, los secretos del repositorio con esos nombres). No van
en el repositorio. Si no están, avisa y no escribe nada: el paquete
funciona igual, pero cada quien tendrá que poner los suyos en
~/.config/chacmooltl/telegram.ini.
'''

import os
import re
import sys


def main():
    if len(sys.argv) != 2:
        sys.exit('uso: write_apikeys.py CARPETA_DEL_PROGRAMA')
    app = sys.argv[1]
    api_id = (os.environ.get('TELEGRAM_API_ID') or '').strip()
    api_hash = (os.environ.get('TELEGRAM_API_HASH') or '').strip()
    if not api_id or not api_hash:
        print('AVISO: sin TELEGRAM_API_ID/TELEGRAM_API_HASH; el paquete no '
              'trae llaves de Telegram (cada quien pondrá las suyas en '
              'telegram.ini)')
        return
    if not api_id.isdigit() or not re.match(r'^[0-9a-fA-F]{32}$', api_hash):
        sys.exit('TELEGRAM_API_ID o TELEGRAM_API_HASH no tienen el formato '
                 'correcto')
    path = os.path.join(app, 'e3', 'telegram', '_build_apikeys.py')
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write('# generado al empaquetar; no va en el repositorio\n')
        handle.write('API_ID = %d\n' % int(api_id))
        handle.write('API_HASH = %r\n' % api_hash)
    print('llaves de Telegram incluidas en el paquete')


if __name__ == '__main__':
    main()
