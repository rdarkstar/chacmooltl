import os
import sys
import unittest
sys.path.append(os.path.abspath('.'))

from e3.common import RingBuffer

class RingBufferTestCase(unittest.TestCase):

    ITEMS = [1, 2.4, False, None, "foo", [], (1,2,3)]

    def test_create(self):
        ring = RingBuffer()

        self.assertEqual(len(ring), 0)
        self.assertRaises(IndexError, ring.pop)

    def test_push(self):
        ring = RingBuffer()
        ring.push(1)

        self.assertEqual(ring.pop(), 1)

        ring.push("foo")
        ring.push(False)

        self.assertEqual(ring.pop(), False)
        self.assertEqual(ring.pop(), "foo")
        self.assertRaises(IndexError, ring.pop)

        for item in RingBufferTestCase.ITEMS:
            ring.push(item)

        for item in RingBufferTestCase.ITEMS[-5::][::-1]:
            self.assertEqual(ring.pop(), item)

        self.assertRaises(IndexError, ring.pop)

        r1 = RingBuffer(1)

        r1.push("foo")
        self.assertEqual(r1.pop(), "foo")
        self.assertRaises(IndexError, r1.pop)

        r1.push("foo")
        r1.push(False)

        self.assertEqual(r1.pop(), False)
        self.assertRaises(IndexError, r1.pop)

    def test_peak(self):
        ring = RingBuffer()
        self.assertRaises(IndexError, ring.peak)

        for i in range(5):
            ring.push(i)

        self.assertEqual(ring.peak(), 4)
        self.assertEqual(ring.peak(1), 0)
        self.assertEqual(ring.peak(2), 1)
        self.assertEqual(ring.peak(3), 2)
        self.assertEqual(ring.peak(4), 3)
        self.assertEqual(ring.peak(5), 4)
        self.assertEqual(ring.peak(6), 0)
        self.assertEqual(ring.peak(7), 1)
        self.assertEqual(ring.peak(-1), 3)
        self.assertEqual(ring.peak(-2), 2)
        self.assertEqual(ring.peak(-3), 1)
        self.assertEqual(ring.peak(-4), 0)
        self.assertEqual(ring.peak(-5), 4)
        self.assertEqual(ring.peak(-6), 3)
        self.assertEqual(ring.peak(-7), 2)

if __name__ == '__main__':
    unittest.main()
