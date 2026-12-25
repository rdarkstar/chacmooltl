# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''bucle principal del programa sobre Qt (sustituye a GLib/gobject).

Mismas funciones que se usaban de GLib:

  idle_add(func, *args)              llama func(*args) en cuanto se pueda
  timeout_add(ms, func, *args)       cada ms milisegundos
  timeout_add_seconds(s, func, ...)  cada s segundos
  source_remove(source_id)           cancela una de las anteriores

Como en GLib, si func devuelve True se vuelve a llamar (idle: en la
siguiente vuelta; timeout: en el siguiente intervalo) y si devuelve
cualquier otra cosa se termina. Todas se pueden llamar desde cualquier
hilo: la función siempre corre en el hilo de la interfaz. Las de idle_add
corren en el orden en que se pidieron (los eventos del núcleo dependen
de eso).
'''

import itertools
import logging
import threading

from PySide6.QtCore import QObject, Signal, Qt, QTimer, QCoreApplication

log = logging.getLogger('mainloop')


class _Invoker(QObject):
    '''ejecuta funciones en el hilo de la interfaz (la señal se encola)'''
    call = Signal(object)

    def __init__(self):
        QObject.__init__(self)
        self.call.connect(self._run, Qt.QueuedConnection)

    def _run(self, func):
        try:
            func()
        except Exception:
            log.exception('callback failed')


_invoker = None
_ids = itertools.count(1)
_sources = {}          # id -> [func, args, intervalo en ms, QTimer o None]
_lock = threading.Lock()


def _in_main_thread():
    return threading.current_thread() is threading.main_thread()


def init():
    '''crea el auxiliar desde el hilo de la interfaz (al iniciar Qt)'''
    _get_invoker()


def _get_invoker():
    global _invoker
    if _invoker is None:
        invoker = _Invoker()
        # si se creara desde otro hilo quedaría atado a él y las llamadas
        # nunca llegarían: siempre se pasa al hilo de la interfaz
        app = QCoreApplication.instance()
        if app is not None and invoker.thread() is not app.thread():
            invoker.moveToThread(app.thread())
        _invoker = invoker
    return _invoker


def call_soon(func, *args):
    '''llama func(*args) una sola vez en el hilo de la interfaz'''
    _get_invoker().call.emit(lambda: func(*args))


def _call(source_id):
    '''llama a la función de un origen; devuelve True si sigue activo'''
    with _lock:
        source = _sources.get(source_id)
    if source is None:
        return False
    try:
        again = source[0](*source[1])
    except Exception:
        log.exception('callback failed')
        again = False
    if again:  # como en GLib, cualquier valor verdadero repite
        return source_id in _sources
    source_remove(source_id)
    return False


_held = {}
_held_ids = itertools.count(1)


def hold(callback):
    '''para pasarle a otro hilo una función que toca la interfaz.

    Se llama desde el hilo de la interfaz. callback se queda guardado aquí
    y lo que se le pasa al otro hilo es una función que solo lleva un
    número: al llamarla (una vez), callback corre en el hilo de la
    interfaz con esos argumentos. Así el otro hilo nunca sostiene objetos
    de Qt: si soltara el último, PySide6 los destruiría desde ese hilo y
    el programa se puede cerrar de golpe (pasaba al cerrar una ventana
    mientras otro hilo trabajaba para ella).'''
    token = next(_held_ids)
    with _lock:
        _held[token] = callback

    def deliver(*args):
        call_soon(_deliver_held, token, args)
    return deliver


def _deliver_held(token, args):
    with _lock:
        callback = _held.pop(token, None)
    if callback is not None:
        callback(*args)


def _run_idle(source_id):
    if _call(source_id):
        call_soon(_run_idle, source_id)


def _start_timer(source_id):
    with _lock:
        source = _sources.get(source_id)
        if source is None or source[3] is not None:
            return
        timer = QTimer()
        timer.setInterval(source[2])
        source[3] = timer
    timer.timeout.connect(lambda: _call(source_id))
    timer.start()


def idle_add(func, *args, **kwargs):
    '''llama func(*args) en el hilo de la interfaz en cuanto se pueda'''
    source_id = next(_ids)
    with _lock:
        _sources[source_id] = [func, args, 0, None]
    call_soon(_run_idle, source_id)
    return source_id


def timeout_add(interval, func, *args, **kwargs):
    '''llama func(*args) cada interval milisegundos'''
    source_id = next(_ids)
    with _lock:
        _sources[source_id] = [func, args, max(0, int(interval)), None]
    if _in_main_thread() and QCoreApplication.instance() is not None:
        _start_timer(source_id)
    else:
        call_soon(_start_timer, source_id)
    return source_id


def timeout_add_seconds(seconds, func, *args, **kwargs):
    '''llama func(*args) cada seconds segundos'''
    return timeout_add(int(seconds * 1000), func, *args)


def _stop(timer):
    timer.stop()
    timer.deleteLater()


def source_remove(source_id):
    '''cancela un origen; devuelve False si ya no existía'''
    with _lock:
        source = _sources.pop(source_id, None)
    if source is None:
        return False
    timer = source[3]
    if timer is not None:
        if _in_main_thread():
            _stop(timer)
        else:
            call_soon(_stop, timer)
    return True
