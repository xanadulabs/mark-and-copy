"""Native messaging framing and chunked PNG transfer.

Frames are a 4-byte native-order length, then UTF-8 JSON (Chrome and Firefox
native messaging docs). It does not choose what a message means; capture.py
does. It reads and writes the streams it is given and nothing else.
"""

import base64
import json
import struct

# Chrome: one message from the host is at most 1 MB (native messaging docs,
# checked 2026-12-16). Base64 pieces of 400,000 characters stay well under it.
CHUNK = 400000

# The extension sends copies in the same 400,000-character pieces, so the
# host never has to accept a frame bigger than this.
MAX_INCOMING = 1000000


def read_message(stream):
    """Next message from the browser, or None when the stream ends or is bad."""
    raw = stream.read(4)
    if len(raw) < 4:
        return None
    length = struct.unpack("@I", raw)[0]
    if length < 2 or length > MAX_INCOMING:
        return None
    body = stream.read(length)
    if len(body) < length:
        return None
    return json.loads(body.decode("utf-8"))


def write_message(stream, obj):
    data = json.dumps(obj).encode("utf-8")
    stream.write(struct.pack("@I", len(data)))
    stream.write(data)
    stream.flush()


def png_chunks(png_bytes):
    """PNG bytes -> the list of messages that carry it to the browser."""
    encoded = base64.b64encode(png_bytes).decode("ascii")
    parts = [encoded[i:i + CHUNK] for i in range(0, len(encoded), CHUNK)] or [""]
    count = len(parts)
    return [{"ok": True, "index": i, "count": count, "data": part} for i, part in enumerate(parts)]


class Assembler:
    """Collects the pieces of one copy message: {cmd, index, count, data}.

    add() returns the PNG bytes once every piece is in, else None. A piece
    that does not fit the count started earlier starts over.
    """

    def __init__(self):
        self.parts = {}
        self.count = None

    def add(self, message):
        count = int(message["count"])
        index = int(message["index"])
        data = message["data"]
        if count < 1 or not 0 <= index < count or not isinstance(data, str):
            raise ValueError("bad piece")
        if self.count != count:
            self.parts = {}
            self.count = count
        self.parts[index] = data
        if len(self.parts) < count:
            return None
        joined = "".join(self.parts[i] for i in range(count))
        self.parts = {}
        self.count = None
        return base64.b64decode(joined, validate=True)
