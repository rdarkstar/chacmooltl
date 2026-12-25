'''Imágenes y archivos que no se bajan por https sino por el protocolo
(Telegram: tgmedia://telegram/chat/mensaje/clase/nombre y
tgfile://telegram/chat/mensaje/nombre). La sesión
registra una función por esquema; gui/qt6ui/media.py la llama desde sus
hilos de descarga: func(url, limite) -> bytes (o lanza una excepción).'''

_resolvers = {}


def register(scheme, func):
    _resolvers[scheme] = func


def unregister(scheme, func=None):
    if func is None or _resolvers.get(scheme) == func:
        _resolvers.pop(scheme, None)


def resolver_for(url):
    scheme = (url or '').split('://', 1)[0]
    if scheme == url:
        return None
    return _resolvers.get(scheme)
