# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Archivos cifrados para OMEMO (XEP-0454, "OMEMO Media Sharing"), como
los mandan Conversations, Gajim, Dino y Monal.

El archivo se cifra con AES-256-GCM (llave de 32 bytes y vector de 12)
y se sube cifrado (el texto cifrado seguido de la etiqueta de 16 bytes).
El enlace que se manda dentro del mensaje OMEMO es la dirección https
con el esquema cambiado a aesgcm:// y, después de '#', el vector y la
llave en hexadecimal:

    aesgcm://servidor/ruta/archivo.jpg#<vector><llave>

El servidor solo guarda datos cifrados; quien recibe el mensaje (ya
descifrado con OMEMO) tiene la llave. Algunos clientes viejos usaban un
vector de 16 bytes: también se aceptan al descifrar.
'''

import os
import urllib.parse

SCHEME = 'aesgcm://'
KEY_BYTES = 32
IV_BYTES = 12


def available():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa
        return True
    except Exception:
        return False


def is_aesgcm_url(text):
    text = (text or '').strip()
    return text.startswith(SCHEME) and '#' in text and \
        not any(c.isspace() for c in text)


def encrypt(data):
    '''cifra data; devuelve (datos para subir, vector, llave)'''
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    key = os.urandom(KEY_BYTES)
    iv = os.urandom(IV_BYTES)
    return AESGCM(key).encrypt(iv, data, None), iv, key


def decrypt(data, iv, key):
    '''descifra lo descargado (texto cifrado + etiqueta)'''
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if len(iv) == IV_BYTES:
        return AESGCM(key).decrypt(iv, data, None)
    # vector de 16 bytes (clientes viejos): GCM lo admite con la API
    # de bajo nivel
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, \
        modes
    tag, body = data[-16:], data[:-16]
    decryptor = Cipher(algorithms.AES(key), modes.GCM(iv, tag)).decryptor()
    return decryptor.update(body) + decryptor.finalize()


def make_url(https_url, iv, key):
    '''enlace aesgcm:// para mandar dentro del mensaje cifrado'''
    if not https_url.startswith('https://'):
        raise ValueError('the upload URL is not https')
    return SCHEME + https_url[len('https://'):].split('#', 1)[0] + '#' + \
        iv.hex() + key.hex()


def parse(url):
    '''(dirección https, vector, llave) de un enlace aesgcm://'''
    if not is_aesgcm_url(url):
        raise ValueError('not an aesgcm URL')
    rest, fragment = url.strip()[len(SCHEME):].split('#', 1)
    secret = bytes.fromhex(fragment)
    if len(secret) not in (IV_BYTES + KEY_BYTES, 16 + KEY_BYTES):
        raise ValueError('bad aesgcm key')
    iv, key = secret[:-KEY_BYTES], secret[-KEY_BYTES:]
    return 'https://' + rest, iv, key


def file_name(url):
    '''nombre del archivo según el enlace (sin la llave)'''
    path = url.split('#', 1)[0].split('?', 1)[0]
    name = urllib.parse.unquote(path.rstrip('/').rsplit('/', 1)[-1])
    return name or 'archivo'
