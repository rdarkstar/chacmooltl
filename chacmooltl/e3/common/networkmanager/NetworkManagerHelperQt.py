# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''avisa cuando se cae la red, con QNetworkInformation de Qt (Linux:
NetworkManager o GLib; Windows: el sistema)'''

import logging

from e3.base.Event import Event
import extension

log = logging.getLogger('e3.common.NetworkManagerHelper')


class QtNetworkChecker(object):
    '''si la red se cae, desconecta la sesión para que intente volver'''
    NAME = 'Qt network checker'
    DESCRIPTION = 'Disconnects when the network goes down'
    AUTHOR = 'Chac Mool TL'
    WEBSITE = 'https://github.com/rdarkstar/chacmooltl/'

    def __init__(self):
        self.session = None
        self.info = None
        try:
            from PySide6.QtNetwork import QNetworkInformation
            if QNetworkInformation.loadDefaultBackend():
                self.info = QNetworkInformation.instance()
        except Exception as ex:
            log.info('network information not available: %s', ex)
        if self.info is None:
            log.info('network information not available')
            return
        self.Reachability = QNetworkInformation.Reachability
        self.info.reachabilityChanged.connect(self._on_changed)
        log.info('watching the network with %s', self.info.backendName())

    def set_new_session(self, session):
        self.session = session

    def stop(self):
        self.session = None

    def _on_changed(self, reachability):
        log.info('network reachability: %s', reachability)
        if reachability != self.Reachability.Disconnected:
            return
        session = self.session
        if session is None or not getattr(session, 'logged_in', True):
            return
        # 1: que intente reconectar
        session.add_event(Event.EVENT_DISCONNECTED, 'Network error', 1)


extension.register('network checker', QtNetworkChecker)
extension.set_default('network checker', QtNetworkChecker)
