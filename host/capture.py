#!/usr/bin/env python3
"""Native messaging host for Mark and Copy. The browser starts it.

Commands, one JSON message each:
  {"cmd": "select"}   the person picks a rectangle; the reply is the PNG
  {"cmd": "grab", x, y, width, height}   copy that rectangle, no window
  {"cmd": "copy", index, count, data}    base64 PNG pieces; once all are in,
                                         the PNG goes on the clipboard (Wayland)

It picks the Wayland backend (wayland.py) when WAYLAND_DISPLAY is set, else
X11 (x11.py). It saves no file. Framing is in messages.py.
"""

import os
import sys

# The browser starts this file by path; its folder holds the other modules.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import messages  # noqa: E402


def send(obj):
    messages.write_message(sys.stdout.buffer, obj)


def send_png(png):
    for piece in messages.png_chunks(png):
        send(piece)


def backend():
    if os.environ.get("WAYLAND_DISPLAY"):
        import wayland

        return wayland
    import x11

    return x11


def handle(message, screen, assembler):
    cmd = message.get("cmd")
    if cmd == "select":
        png = screen.select_png(send, sys.stdin.fileno())
        if png is None:
            send({"ok": False, "error": "cancel"})
            return
        send_png(png)
        return
    if cmd == "copy":
        png = assembler.add(message)
        if png is None:
            send({"ok": True, "event": "piece"})
            return
        screen.copy_png(png)
        send({"ok": True, "event": "copied"})
        return
    if cmd == "grab":
        send_png(
            screen.grab_rect(
                int(message["x"]),
                int(message["y"]),
                int(message["width"]),
                int(message["height"]),
            )
        )
        return
    send({"ok": False, "error": "unknown command"})


def main():
    screen = backend()
    assembler = messages.Assembler()
    while True:
        message = messages.read_message(sys.stdin.buffer)
        if message is None:
            return
        if not isinstance(message, dict):
            send({"ok": False, "error": "bad message"})
            continue
        try:
            handle(message, screen, assembler)
        except Exception as error:
            send({"ok": False, "error": str(error)})


if __name__ == "__main__":
    main()
