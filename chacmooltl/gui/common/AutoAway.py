# -*- coding: utf-8 -*-
'''Cambia el estado a Ausente (o Inactivo) cuando el usuario lleva un rato
sin usar el teclado ni el ratón, y lo regresa al volver, como los
mensajeros clásicos.

Solo actúa si el estado es Conectado; si el usuario cambia su estado a mano
mientras tanto, ya no lo regresa.

Preferencias:
    b_auto_away          activado (por defecto sí)
    i_auto_away_minutes  minutos de inactividad (por defecto 5)
    i_auto_away_status   e3.status.AWAY (por defecto) o e3.status.IDLE'''

import logging
import time

import mainloop

import e3
from e3.common import idletime

log = logging.getLogger('gui.common.AutoAway')

CHECK_SECONDS = 5
# con menos segundos de inactividad que esto, el usuario volvió
BACK_SECONDS = 10
# tiempo para que el servidor confirme el cambio de estado
GRACE_SECONDS = 20

STATUSES = (e3.status.AWAY, e3.status.IDLE)


def auto_statuses(session):
    '''los estados que puede poner el estado automático en esta sesión'''
    return list(getattr(session, 'AUTO_AWAY_STATUSES', None) or STATUSES)


def setup_config(config):
    config.get_or_set('b_auto_away', True)
    config.get_or_set('i_auto_away_minutes', 5)
    config.get_or_set('i_auto_away_status', e3.status.AWAY)


class AutoAway(object):
    '''vigila la inactividad de una sesión'''

    def __init__(self, session):
        self.session = session
        setup_config(session.config)
        self.idle = idletime.get()
        self.previous = None    # estado que tenía antes
        self.applied = None     # estado que pusimos nosotros
        self.applied_at = 0
        self._timer = None
        if self.idle.available:
            self._timer = mainloop.timeout_add_seconds(CHECK_SECONDS, self._check)

    def stop(self):
        if self._timer is not None:
            mainloop.source_remove(self._timer)
            self._timer = None

    def _check(self):
        try:
            self._step()
        except Exception:
            log.exception('auto away failed')
        return True

    def _step(self):
        config = self.session.config
        idle = self.idle.seconds()
        if idle is None:
            return
        current = self.session.contacts.me.status

        if self.applied is not None:
            if current != self.applied and \
                    time.time() - self.applied_at > GRACE_SECONDS:
                # el usuario cambió su estado a mano: ya no lo tocamos
                log.info('auto away: status changed by the user')
                self.previous = self.applied = None
            elif idle < BACK_SECONDS:
                log.info('auto away: back, restoring %s', self.previous)
                previous, self.previous, self.applied = \
                    self.previous, None, None
                if current != e3.status.OFFLINE:
                    self.session.set_status(previous)
            return

        if not config.b_auto_away or current != e3.status.ONLINE:
            return
        minutes = max(1, int(config.i_auto_away_minutes or 5))
        if idle < minutes * 60:
            return
        target = config.i_auto_away_status
        if target not in STATUSES:
            target = e3.status.AWAY
        automatic = auto_statuses(self.session)
        if target not in automatic:
            # Telegram: solo Inactivo
            target = automatic[0]
        allowed = list(getattr(self.session, 'STATUSES', None) or
                       STATUSES) + list(automatic)
        if target not in allowed:
            return
        log.info('auto away: idle %d s, changing to %s', idle, target)
        self.previous = current
        self.applied = target
        self.applied_at = time.time()
        self.session.set_status(target)
