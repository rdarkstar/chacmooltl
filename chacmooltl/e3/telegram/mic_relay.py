# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Puente del micrófono para las llamadas (Linux).

Uso: python3 mic_relay.py ffmpeg [opciones de ffmpeg...]

Corre ffmpeg y pasa su sonido (PCM) a la salida, pero sin dejar que se
haga cola: lee a ffmpeg todo el tiempo y guarda solo lo último (unos 100
ms). Así, si NTgCalls todavía no lee (la llamada está sonando) o se atrasa,
lo viejo se tira en lugar de oírse después con segundos de retraso.

No importa nada de Chac Mool TL: NTgCalls lo corre como programa aparte.
'''

import collections
import os
import signal
import subprocess
import sys
import threading

CHUNK = 1920          # 20 ms de 48 kHz, mono, 16 bits
KEEP = 5              # pedazos que se guardan (100 ms)
F_SETPIPE_SZ = 1031   # Linux: tamaño del tubo hacia NTgCalls


def main(command):
    try:
        import fcntl
        fcntl.fcntl(1, F_SETPIPE_SZ, 4096)    # lo menos posible en el tubo
    except Exception:
        pass
    process = subprocess.Popen(command, stdout=subprocess.PIPE,
                               stdin=subprocess.DEVNULL, bufsize=0)
    queue = collections.deque(maxlen=KEEP)
    ready = threading.Condition()
    state = {'done': False}

    def read():
        pending = b''
        try:
            while True:
                data = os.read(process.stdout.fileno(), 65536)
                if not data:
                    break
                pending += data
                while len(pending) >= CHUNK:
                    with ready:
                        queue.append(pending[:CHUNK])
                        ready.notify()
                    pending = pending[CHUNK:]
        except OSError:
            pass
        with ready:
            state['done'] = True
            ready.notify()

    thread = threading.Thread(target=read, daemon=True)
    thread.start()
    try:
        while True:
            with ready:
                while not queue and not state['done']:
                    ready.wait()
                if not queue:
                    break
                chunk = queue.popleft()
            view = memoryview(chunk)
            while view:
                written = os.write(1, view)
                view = view[written:]
    except (OSError, KeyboardInterrupt):
        pass                  # NTgCalls cerró el tubo: terminó la llamada
    finally:
        try:
            process.send_signal(signal.SIGTERM)
            process.wait(2)
        except Exception:
            process.kill()


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit('uso: mic_relay.py ffmpeg [opciones...]')
    main(sys.argv[1:])
