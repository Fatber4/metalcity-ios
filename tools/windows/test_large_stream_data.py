import unittest

from large_stream_data import DEFAULT_SIZE, PATTERNS, expected


class LargeStreamDataTests(unittest.TestCase):
    def test_writer_blocks_match_independent_offset_formula(self):
        for offset in (0, 4096, (1 << 31) - 4096, 1 << 31, (1 << 32) - 4096, 1 << 32, DEFAULT_SIZE - 4096):
            phase = ((offset >> 12) * 29 + (offset >> 32) * 71) & 255
            self.assertEqual(PATTERNS[phase], expected(offset, 4096))
        tail, head = expected((1 << 32) - 4, 4), expected(1 << 32, 4)
        self.assertEqual(expected((1 << 32) - 4, 8), tail + head)
        self.assertNotEqual(head, expected(0, 4))
