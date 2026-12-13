#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prueba de inicio de sesión en Escargot con papyon (sin interfaz).

Uso:
    python3 pruebas/escargot_login.py            # pide correo y contraseña
    python3 pruebas/escargot_login.py --debug    # además muestra el protocolo

La contraseña se escribe sin que se vea en pantalla y no se guarda.
Si todo sale bien, muestra tu nombre y tu lista de contactos y termina.
"""

import getpass
import logging
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "emesene", "e3", "papylib", "papyon"))

import papyon
import papyon.event
import papyon.endpoints
from papyon.util import gobject_compat as gobject

ESTADOS = {
    0: "cerrado", 1: "conectando", 2: "conectado", 3: "autenticando",
    4: "autenticado", 5: "sincronizando contactos", 6: "sincronizado",
    7: "en línea",
}
TIEMPO_LIMITE = 90  # segundos


class Eventos(papyon.event.ClientEventInterface):
    def __init__(self, client, loop):
        papyon.event.ClientEventInterface.__init__(self, client)
        self.loop = loop
        self.resultado = 1

    def on_client_state_changed(self, state):
        print("  estado:", ESTADOS.get(state, state))
        if state == papyon.event.ClientState.OPEN:
            self.mostrar_contactos()
            self.resultado = 0
            gobject.idle_add(self.terminar)
        elif state == papyon.event.ClientState.CLOSED and self.resultado:
            gobject.idle_add(self.terminar)

    def on_client_error(self, error_type, error):
        auth_fallida = (
            error_type == papyon.event.ClientErrorType.AUTHENTICATION or
            (error_type == papyon.event.ClientErrorType.PROTOCOL and
             error == papyon.event.ProtocolError.AUTHENTICATION_FAILED))
        if auth_fallida:
            print("\nERROR: Escargot rechazó el correo o la contraseña.")
        else:
            print("\nERROR:", error_type, "->", error)
        gobject.idle_add(self.terminar)

    def mostrar_contactos(self):
        perfil = self._client.profile
        print("\n¡Sesión iniciada en Escargot!")
        print("Cuenta:", perfil.account, "| Nombre:", perfil.display_name)
        ab = self._client.address_book
        contactos = [c for c in ab.contacts
                     if c.is_member(papyon.Membership.FORWARD)]
        print("\nContactos (%d):" % len(contactos))
        for c in sorted(contactos, key=lambda c: c.account.lower()):
            grupos = ", ".join(sorted(g.name for g in c.groups)) or "sin grupo"
            print("  - %s  (%s)  [%s]" % (c.account, c.display_name, grupos))

    def terminar(self):
        try:
            self._client.logout()
        except Exception:
            pass
        self.loop.quit()
        return False


def main():
    logging.basicConfig(
        level=logging.DEBUG if "--debug" in sys.argv else logging.WARNING)

    correo = input("Correo de Escargot: ").strip()
    contrasena = getpass.getpass("Contraseña (no se verá): ")

    servidor = papyon.endpoints.use_escargot()
    print("Conectando a %s:%d ..." % servidor)

    loop = gobject.MainLoop()
    client = papyon.Client(servidor, version=18)
    eventos = Eventos(client, loop)

    def sin_respuesta():
        print("\nERROR: no hubo respuesta en %d segundos." % TIEMPO_LIMITE)
        eventos.terminar()
        return False
    gobject.timeout_add_seconds(TIEMPO_LIMITE, sin_respuesta)

    client.login(correo, contrasena)
    loop.run()
    return eventos.resultado


if __name__ == "__main__":
    sys.exit(main())
