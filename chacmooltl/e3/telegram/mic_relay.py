# -*- coding: utf-8 -*-
#    This file is part of Chac Mool TL.
#
#    Chac Mool TL is free software; you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation; either version 3 of the License, or
#    (at your option) any later version.
'''Puente del sonido de las llamadas (Linux), sin colas que atrasen.

Micrófono:  python3 mic_relay.py ffmpeg [opciones...]
    Corre ffmpeg y pasa su sonido (PCM) a la salida. Lee a ffmpeg todo el
    tiempo y guarda solo lo último (unos 100 ms): si NTgCalls todavía no
    lee (la llamada está sonando) o se atrasa, lo viejo se tira en lugar
    de oírse después con segundos de retraso.

Cámara:     python3 mic_relay.py --frames BYTES ffmpeg [opciones...]
    Como el micrófono, pero de cuadro en cuadro (BYTES cada uno) y
    guardando solo los dos últimos.

Bocinas:    python3 mic_relay.py --play BYTES ffmpeg [opciones...]
    Al revés: lee el sonido que llega (de NTgCalls, por la entrada) y se
    lo pasa a ffmpeg, que lo toca. Si se junta más de ~200 ms (pedazos de
    BYTES), lo viejo se tira.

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
PLAY_KEEP = 10        # para las bocinas, un poco más (200 ms): la red
                      # entrega a tirones
F_SETPIPE_SZ = 1031   # Linux: tamaño del tubo hacia NTgCalls


def main(command, play=False, chunk=CHUNK, keep=None):
    if play:
        # tocar: ntgcalls -> (entrada) -> nosotros -> ffmpeg
        process = subprocess.Popen(command, stdin=subprocess.PIPE,
                                   stdout=subprocess.DEVNULL, bufsize=0)
        source, target = 0, process.stdin.fileno()
        keep = keep or PLAY_KEEP
    else:
        # grabar: ffmpeg -> nosotros -> (salida) -> ntgcalls
        process = subprocess.Popen(command, stdout=subprocess.PIPE,
                                   stdin=subprocess.DEVNULL, bufsize=0)
        source, target = process.stdout.fileno(), 1
        keep = keep or KEEP
    try:
        import fcntl
        fcntl.fcntl(target, F_SETPIPE_SZ, 4096)  # lo menos posible en el tubo
    except Exception:
        pass
    queue = collections.deque(maxlen=keep)
    ready = threading.Condition()
    state = {'done': False}

    def read():
        pending = b''
        try:
            while True:
                data = os.read(source, 65536)
                if not data:
                    break
                pending += data
                while len(pending) >= chunk:
                    with ready:
                        queue.append(pending[:chunk])
                        ready.notify()
                    pending = pending[chunk:]
        except OSError:
            pass
        finally:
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
                piece = queue.popleft()
            view = memoryview(piece)
            while view:
                written = os.write(target, view)
                view = view[written:]
    except (OSError, KeyboardInterrupt):
        pass                  # se cerró el tubo: terminó la llamada
    finally:
        try:
            if play:
                process.stdin.close()
        except Exception:
            pass
        try:
            if play:
                process.wait(1)        # que toque lo que le queda
        except Exception:
            pass
        try:
            if process.poll() is None:
                process.send_signal(signal.SIGTERM)
                process.wait(2)
        except Exception:
            process.kill()


if __name__ == '__main__':
    args = sys.argv[1:]
    if args[:1] == ['--play'] and len(args) > 2:
        main(args[2:], play=True, chunk=int(args[1]))
    elif args[:1] == ['--frames'] and len(args) > 2:
        main(args[2:], chunk=int(args[1]), keep=2)
    elif args:
        main(args)
    else:
        sys.exit('uso: mic_relay.py [--play|--frames BYTES] ffmpeg '
                 '[opciones...]')
