#!/usr/bin/env python3
'''Genera los sonidos de las llamadas (chacmooltl/data/sounds):

ring.wav      timbre de una llamada que llega (dos campanitas)
ringback.wav  tono de «está sonando» de una llamada nuestra (425 Hz)

Se hacen con matemáticas, sin grabaciones, para que sean libres (GPL como
el resto). Uso: python3 herramientas/sonidos_llamada.py
'''

import math
import os
import struct
import wave

RATE = 22050
DEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..',
                    'chacmooltl', 'data', 'sounds')


def bell(freq, length, volume):
    '''una campanita: la nota y sus armónicos, apagándose'''
    samples = []
    for i in range(int(RATE * length)):
        t = i / RATE
        attack = min(1.0, t / 0.004)
        value = (math.sin(2 * math.pi * freq * t) * math.exp(-t * 5) +
                 0.45 * math.sin(2 * math.pi * freq * 2 * t) *
                 math.exp(-t * 9) +
                 0.2 * math.sin(2 * math.pi * freq * 3.01 * t) *
                 math.exp(-t * 14))
        samples.append(value * attack * volume)
    return samples


def mix(base, other, start):
    offset = int(RATE * start)
    needed = offset + len(other)
    if len(base) < needed:
        base.extend([0.0] * (needed - len(base)))
    for i, value in enumerate(other):
        base[offset + i] += value
    return base


def tone(freq, length, volume):
    samples = []
    count = int(RATE * length)
    fade = int(RATE * 0.02)
    for i in range(count):
        edge = min(1.0, i / fade, (count - i) / fade)
        samples.append(math.sin(2 * math.pi * freq * i / RATE) * volume *
                       edge)
    return samples


def write(name, samples):
    os.makedirs(DEST, exist_ok=True)
    path = os.path.join(DEST, name)
    with wave.open(path, 'wb') as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes(b''.join(
            struct.pack('<h', int(max(-1.0, min(1.0, value)) * 32000))
            for value in samples))
    print(path)


def main():
    ring = []
    for start, freq in ((0.0, 1318.5), (0.16, 987.8), (0.5, 1318.5),
                        (0.66, 987.8)):
        mix(ring, bell(freq, 0.9, 0.32), start)
    write('ring.wav', ring)
    write('ringback.wav', tone(425, 1.0, 0.35))


if __name__ == '__main__':
    main()
