"""Tests for host/messages.py: framing and chunked PNG transfer."""

import base64
import io
import json
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "host"))

import messages  # noqa: E402


def frame(obj):
    data = json.dumps(obj).encode("utf-8")
    return struct.pack("@I", len(data)) + data


class Framing(unittest.TestCase):
    def test_round_trip(self):
        out = io.BytesIO()
        messages.write_message(out, {"cmd": "select"})
        self.assertEqual(messages.read_message(io.BytesIO(out.getvalue())), {"cmd": "select"})

    def test_end_of_stream(self):
        self.assertIsNone(messages.read_message(io.BytesIO(b"")))

    def test_short_body(self):
        self.assertIsNone(messages.read_message(io.BytesIO(frame({"a": 1})[:-2])))

    def test_too_big(self):
        raw = struct.pack("@I", messages.MAX_INCOMING + 1) + b"{}"
        self.assertIsNone(messages.read_message(io.BytesIO(raw)))


class Chunks(unittest.TestCase):
    def test_small_png_is_one_piece(self):
        pieces = messages.png_chunks(b"\x89PNG small")
        self.assertEqual(len(pieces), 1)
        self.assertEqual(pieces[0]["count"], 1)
        self.assertEqual(base64.b64decode(pieces[0]["data"]), b"\x89PNG small")

    def test_pieces_fit_the_host_limit(self):
        png = bytes(range(256)) * 4000  # about 1 MB
        pieces = messages.png_chunks(png)
        self.assertGreater(len(pieces), 1)
        for piece in pieces:
            self.assertLess(len(json.dumps(piece)), 1000000)
        joined = "".join(p["data"] for p in pieces)
        self.assertEqual(base64.b64decode(joined), png)


class Assembler(unittest.TestCase):
    def pieces(self, png, size):
        encoded = base64.b64encode(png).decode("ascii")
        parts = [encoded[i:i + size] for i in range(0, len(encoded), size)]
        return [{"cmd": "copy", "index": i, "count": len(parts), "data": p} for i, p in enumerate(parts)]

    def test_all_pieces_give_png(self):
        png = b"0123456789" * 50
        assembler = messages.Assembler()
        pieces = self.pieces(png, 64)
        for piece in pieces[:-1]:
            self.assertIsNone(assembler.add(piece))
        self.assertEqual(assembler.add(pieces[-1]), png)

    def test_out_of_order(self):
        png = b"abcdef" * 40
        assembler = messages.Assembler()
        pieces = self.pieces(png, 50)
        pieces.reverse()
        results = [assembler.add(p) for p in pieces]
        self.assertEqual(results[-1], png)

    def test_new_count_starts_over(self):
        assembler = messages.Assembler()
        first = self.pieces(b"x" * 300, 100)
        assembler.add(first[0])
        png = b"fresh"
        self.assertEqual(assembler.add(self.pieces(png, 100)[0]), png)

    def test_bad_index(self):
        with self.assertRaises(ValueError):
            messages.Assembler().add({"index": 3, "count": 2, "data": ""})

    def test_bad_base64(self):
        with self.assertRaises(ValueError):
            messages.Assembler().add({"index": 0, "count": 1, "data": "@@@"})


if __name__ == "__main__":
    unittest.main()
