# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''que solo haya un Chac Mool TL abierto por usuario.

Usa QLocalServer de Qt (un socket local en Linux, una tubería con nombre
en Windows). El primero que abre crea el servidor; los siguientes se
conectan, le piden que muestre su ventana y se cierran.'''

import getpass
import logging

from PySide6.QtNetwork import QLocalServer, QLocalSocket

log = logging.getLogger('SingleInstance')

TIMEOUT_MS = 1000


def _server_name():
    try:
        user = getpass.getuser()
    except Exception:
        user = 'user'
    return 'chacmooltl-' + (''.join(c for c in user if c.isalnum()) or 'user')


class SingleInstance(object):

    def __init__(self, on_show=None):
        self.name = _server_name()
        self.on_show = on_show   # se llama cuando otra copia pide mostrarse
        self.server = None
        self._clients = []

    def emesene_is_running(self):
        '''True si ya hay otra copia abierta; si no, esta se queda con el
        servidor para avisar a las siguientes'''
        socket = QLocalSocket()
        socket.connectToServer(self.name)
        if socket.waitForConnected(TIMEOUT_MS):
            socket.disconnectFromServer()
            return True
        # nadie contestó: si quedó un socket viejo de una copia que se cerró
        # mal, se borra antes de crear el nuestro
        QLocalServer.removeServer(self.name)
        self.server = QLocalServer()
        self.server.setSocketOptions(QLocalServer.UserAccessOption)
        if not self.server.listen(self.name):
            log.warning('could not create the single instance server: %s',
                        self.server.errorString())
            self.server = None
            return False
        self.server.newConnection.connect(self._on_connection)
        return False

    def show(self):
        '''pide a la copia que ya está abierta que muestre su ventana'''
        socket = QLocalSocket()
        socket.connectToServer(self.name)
        if not socket.waitForConnected(TIMEOUT_MS):
            return
        socket.write(b'show\n')
        socket.waitForBytesWritten(TIMEOUT_MS)
        socket.disconnectFromServer()

    def _on_connection(self):
        while self.server is not None and self.server.hasPendingConnections():
            client = self.server.nextPendingConnection()
            self._clients.append(client)
            client.readyRead.connect(lambda c=client: self._on_read(c))
            client.disconnected.connect(lambda c=client: self._forget(c))

    def _on_read(self, client):
        data = bytes(client.readAll())
        if b'show' in data and self.on_show is not None:
            try:
                self.on_show()
            except Exception:
                log.exception('could not show the window')

    def _forget(self, client):
        if client in self._clients:
            self._clients.remove(client)
        client.deleteLater()

    def close(self):
        if self.server is not None:
            self.server.close()
            self.server = None
