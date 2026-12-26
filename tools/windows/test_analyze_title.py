import io
import struct
import unittest

from analyze_title import PE, classify


class InventoryTests(unittest.TestCase):
    def test_bad_header(self):
        with self.assertRaises(ValueError):
            PE(io.BytesIO(b"XX"), 2)

    def test_minimal_pe(self):
        data = bytearray(512)
        data[:2] = b"MZ"
        struct.pack_into("<I", data, 0x3c, 64)
        data[64:68] = b"PE\0\0"
        struct.pack_into("<HHIIIHH", data, 68, 0x8664, 0, 0, 0, 0, 112, 0)
        struct.pack_into("<H", data, 88, 0x20b)
        struct.pack_into("<Q", data, 112, 0x140000000)
        result = PE(io.BytesIO(data), len(data)).inventory()
        self.assertEqual(result["architecture"], "x86-64")
        self.assertEqual(result["imports"], [])

    def test_classification(self):
        self.assertEqual(classify("KERNEL32.dll", "GetTickCount64", set()), "implemented with limitations")
        self.assertEqual(classify("xbox.dll", "GetTickCount64", set()), "missing")
        self.assertEqual(classify("a.dll", "#12", set()), "unknown")


if __name__ == "__main__":
    unittest.main()
