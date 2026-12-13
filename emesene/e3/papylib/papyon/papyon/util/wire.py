# -*- coding: utf-8 -*-
"""Conversión de datos del protocolo para Python 3.

papyon se escribió para Python 2, donde los datos de red eran 'str' (bytes).
Para no reescribir todo, dentro de papyon los datos del protocolo se
manejan como "cadenas de bytes": str donde cada carácter es un byte
(codificación latin-1). Así las longitudes (Content-Length, MSG ...)
siguen contando bytes.

- to_wire_str(): cualquier valor -> cadena de bytes (str latin-1)
- to_wire_bytes(): cualquier valor -> bytes para el socket
- from_wire_text(): cadena de bytes con UTF-8 -> texto real
"""


def to_wire_str(value):
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).decode('latin-1')
    value = str(value)
    try:
        value.encode('latin-1')
        return value
    except UnicodeEncodeError:
        # Texto real con caracteres fuera de latin-1: se envía en UTF-8
        return value.encode('utf-8').decode('latin-1')


def to_wire_bytes(value):
    return to_wire_str(value).encode('latin-1')


def from_wire_text(value, encoding='utf-8'):
    if isinstance(value, str):
        value = value.encode('latin-1', 'replace')
    return value.decode(encoding, 'replace')


def b64encode_str(value):
    """base64 de una cadena de bytes (o bytes) -> texto ASCII"""
    import base64
    return base64.b64encode(to_wire_bytes(value)).decode('ascii')


def b64decode_str(value):
    """base64 -> cadena de bytes (str latin-1)"""
    import base64
    if isinstance(value, str):
        value = value.encode('ascii', 'ignore')
    return base64.b64decode(value).decode('latin-1')


def sha1_str(value):
    """SHA1 de una cadena de bytes -> digest como cadena de bytes"""
    import hashlib
    return hashlib.sha1(to_wire_bytes(value)).digest().decode('latin-1')


def pack(fmt, *values):
    """struct.pack que devuelve una cadena de bytes (str latin-1)"""
    import struct
    values = [to_wire_bytes(v) if isinstance(v, str) else v for v in values]
    return struct.pack(fmt, *values).decode('latin-1')


def unpack(fmt, data):
    """struct.unpack que acepta una cadena de bytes (str latin-1) o bytes"""
    import struct
    # los campos 's' salen como bytes: se devuelven como str latin-1,
    # igual que el resto de los datos de red en papyon
    return tuple(v.decode('latin-1') if isinstance(v, bytes) else v
                 for v in struct.unpack(fmt, to_wire_bytes(data)))
