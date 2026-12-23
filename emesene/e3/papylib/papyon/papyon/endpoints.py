# -*- coding: utf-8 -*-
"""Direcciones de los servidores que usa papyon.

Por defecto son las de Microsoft (ya cerradas). Para usar un servidor
compatible, como Escargot, llama a use_service_host() antes de conectar:

    import papyon.endpoints
    papyon.endpoints.use_service_host("m1.escargot.chat")
    server = papyon.endpoints.notification_server()
"""

from urllib.parse import urlsplit, urlunsplit

# Servidor de notificación (inicio de sesión MSNP) y pasarela HTTP
NOTIFICATION_SERVER = ("messenger.hotmail.com", 1863)
HTTP_GATEWAY = ("gateway.messenger.hotmail.com", 80)
# Host para los servicios web (SOAP): tokens, lista de contactos, etc.
SERVICE_HOST = None

ESCARGOT = {
    "notification": ("ds.escargot.nina.chat", 1863),
    "services": "m1.escargot.chat",
    # descarga de mensajes sin conexión (rsi.asmx): WLM 2009 la pide aquí
    # (capturado con Fiddler); también es el PreferredHostName del servidor
    "rsi": "ds.escargot.nina.chat",
}

_SERVICE_MODULES = ("SingleSignOn", "AB", "Sharing", "SchematizedStore",
                    "OIM", "RSI", "Spaces")


def _replace_host(url, host):
    scheme, _netloc, path, query, fragment = urlsplit(url)
    return urlunsplit((scheme, host, path, query, fragment))


def service_url(url):
    """Devuelve url con el host cambiado si se configuró SERVICE_HOST."""
    if SERVICE_HOST:
        return _replace_host(url, SERVICE_HOST)
    return url


def use_service_host(host):
    """Hace que todos los servicios web apunten a 'host'."""
    global SERVICE_HOST
    import importlib
    SERVICE_HOST = host
    for name in _SERVICE_MODULES:
        module = importlib.import_module("papyon.service.description." + name)
        module.url = _replace_host(module.url, host)


def use_escargot():
    """Configura papyon para el servidor Escargot (escargot.chat)."""
    global NOTIFICATION_SERVER, HTTP_GATEWAY
    NOTIFICATION_SERVER = ESCARGOT["notification"]
    HTTP_GATEWAY = (ESCARGOT["services"], 80)
    use_service_host(ESCARGOT["services"])
    import importlib
    rsi = importlib.import_module("papyon.service.description.RSI")
    rsi.url = _replace_host(rsi.url, ESCARGOT["rsi"])
    return NOTIFICATION_SERVER


def notification_server():
    return NOTIFICATION_SERVER
