'''De dónde sale la identificación del programa ante Telegram (api_id y
api_hash, se sacan en https://my.telegram.org, sección «API development
tools»). No van en el repositorio público. Se buscan, en este orden:

1. Variables de entorno CHACMOOLTL_TELEGRAM_API_ID y
   CHACMOOLTL_TELEGRAM_API_HASH.
2. El archivo telegram.ini en la carpeta de configuración
   (~/.config/chacmooltl/telegram.ini en Linux):

       [api]
       api_id = 1234567
       api_hash = 0123456789abcdef0123456789abcdef

3. El módulo e3/telegram/_build_apikeys.py, que pueden generar los
   scripts de empaquetado (con API_ID y API_HASH); está en .gitignore.
'''

import configparser
import logging
import os
import re

log = logging.getLogger('telegram.apikeys')

FILE_NAME = 'telegram.ini'


def _valid(api_id, api_hash):
    try:
        api_id = int(str(api_id).strip())
    except (TypeError, ValueError):
        return None
    api_hash = (api_hash or '').strip()
    if api_id <= 0 or not re.match(r'^[0-9a-fA-F]{32}$', api_hash):
        return None
    return api_id, api_hash


def file_path(config_dir):
    return os.path.join(config_dir.default_base_dir, FILE_NAME)


def load(config_dir):
    '''(api_id, api_hash) o None si no hay o están mal escritos'''
    found = _valid(os.environ.get('CHACMOOLTL_TELEGRAM_API_ID'),
                   os.environ.get('CHACMOOLTL_TELEGRAM_API_HASH'))
    if found:
        return found

    path = file_path(config_dir)
    if os.path.exists(path):
        parser = configparser.ConfigParser()
        try:
            parser.read(path, encoding='utf-8')
            found = _valid(parser.get('api', 'api_id', fallback=None),
                           parser.get('api', 'api_hash', fallback=None))
        except configparser.Error as ex:
            log.warning('%s could not be read: %s', path, ex)
            found = None
        if found:
            return found
        log.warning('%s has no valid api_id/api_hash', path)

    try:
        from . import _build_apikeys
        found = _valid(getattr(_build_apikeys, 'API_ID', None),
                       getattr(_build_apikeys, 'API_HASH', None))
    except ImportError:
        found = None
    return found
