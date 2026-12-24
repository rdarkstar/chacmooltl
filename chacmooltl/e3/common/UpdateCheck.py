'''Aviso de versión nueva: consulta el último lanzamiento (Release) de
Chac Mool TL en GitHub y avisa si es más nuevo que el que está corriendo.

No se usa donde las actualizaciones ya llegan solas: la versión de la
Microsoft Store y la de Flatpak.
'''
#   This file is part of Chac Mool Messenger (fork of emesene).
#
#   This program is free software; you can redistribute it and/or modify
#   it under the terms of the GNU General Public License as published by
#   the Free Software Foundation; either version 3 of the License, or
#   (at your option) any later version.

import os
import re
import sys
import threading
import logging

import mainloop

log = logging.getLogger('e3.common.UpdateCheck')

LATEST_RELEASE_API = \
    'https://api.github.com/repos/rdarkstar/chacmooltl/releases/latest'
DOWNLOAD_PAGE = 'https://github.com/rdarkstar/chacmooltl/releases/latest'

# una sola consulta por ejecución del programa, aunque se inicie sesión
# varias veces
_checked = False


def updates_managed_elsewhere():
    '''True si otro sistema ya se encarga de actualizar este Chac Mool TL'''
    if os.environ.get('FLATPAK_ID'):
        return True
    if os.name == 'nt':
        # paquete MSIX de la Microsoft Store: se instala en WindowsApps
        here = os.path.abspath(__file__).lower()
        exe = (sys.executable or '').lower()
        if '\\windowsapps\\' in here or '\\windowsapps\\' in exe:
            return True
    return False


def parse_version(text):
    '''"v3.0.5" -> (3, 0, 5); None si no parece un número de versión'''
    match = re.match(r'^\s*v?(\d+(?:\.\d+)*)', text or '')
    if match is None:
        return None
    return tuple(int(part) for part in match.group(1).split('.'))


def is_newer(candidate, current):
    '''True si la versión candidate es posterior a current'''
    new = parse_version(candidate)
    old = parse_version(current)
    if new is None or old is None:
        return False
    length = max(len(new), len(old))
    new += (0,) * (length - len(new))
    old += (0,) * (length - len(old))
    return new > old


def _fetch_latest():
    '''(versión, dirección de la página) del último lanzamiento publicado'''
    import requests
    response = requests.get(LATEST_RELEASE_API, timeout=15, headers={
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'ChacMoolTL-update-check',
    })
    response.raise_for_status()
    data = response.json()
    if data.get('draft') or data.get('prerelease'):
        return None, None
    version = (data.get('tag_name') or '').lstrip('vV')
    return version, data.get('html_url') or DOWNLOAD_PAGE


def check(current_version, callback):
    '''consulta en segundo plano; si hay una versión más nueva llama a
    callback(versión, dirección) desde el hilo principal'''
    global _checked
    if _checked:
        return
    _checked = True

    def worker():
        try:
            version, url = _fetch_latest()
        except Exception as error:
            # sin red, GitHub caído, límite de consultas...: no es grave
            log.debug('update check failed: %s', error)
            return
        if version and is_newer(version, current_version):
            log.info('new version available: %s', version)
            mainloop.idle_add(callback, version, url)
        else:
            log.debug('up to date (%s, latest %s)', current_version, version)

    thread = threading.Thread(target=worker, name='UpdateCheck')
    thread.daemon = True
    thread.start()
