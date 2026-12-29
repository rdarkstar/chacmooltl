# -*- coding: utf-8 -*-
'''pruebas del búfer de mensajes enviados (e3/common/RingBuffer.py), el que
recorre Ctrl+↑ / Ctrl+↓ en el cuadro de escribir (Conversation.cycle_history).

Así funciona hoy: el lugar 0 es un texto vacío (lo que se estaba
escribiendo), los mensajes se leen con posiciones negativas (-1 el último
que se mandó, -2 el anterior...) y, ya lleno, se olvida el más viejo.'''

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..'))

from e3.common.RingBuffer import RingBuffer  # noqa: E402


class RingBufferTestCase(unittest.TestCase):

    def test_empieza_solo_con_el_lugar_vacio(self):
        ring = RingBuffer()
        self.assertEqual(len(ring), 1)
        self.assertRaises(IndexError, ring.peak)

    def test_el_ultimo_es_menos_uno(self):
        ring = RingBuffer()
        for text in ('uno', 'dos', 'tres'):
            ring.push(text)
        self.assertEqual(ring.peak(-1), 'tres')
        self.assertEqual(ring.peak(-2), 'dos')
        self.assertEqual(ring.peak(-3), 'uno')
        self.assertEqual(ring.peak(0), '')
        self.assertEqual(len(ring), 4)

    def test_lleno_olvida_el_mas_viejo(self):
        ring = RingBuffer(max=5)       # caben 3 mensajes
        for number in range(1, 7):
            ring.push('m%d' % number)
        self.assertEqual(len(ring), 4)
        self.assertEqual([ring.peak(-i) for i in (1, 2, 3)],
                         ['m6', 'm5', 'm4'])

    def test_guarda_cualquier_texto(self):
        ring = RingBuffer()
        for text in ('', 'con\nsalto', '😀 emoji'):
            ring.push(text)
        self.assertEqual(ring.peak(-1), '😀 emoji')
        self.assertEqual(ring.peak(-2), 'con\nsalto')

    def test_pop_quita_el_mas_viejo(self):
        ring = RingBuffer()
        ring.push('a')
        ring.push('b')
        self.assertEqual(ring.pop(), 'a')
        self.assertEqual(ring.peak(-1), 'b')
        ring.pop()
        self.assertRaises(IndexError, ring.pop)


if __name__ == '__main__':
    unittest.main()
