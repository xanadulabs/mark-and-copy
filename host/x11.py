"""X11 screen copy: a transparent window over the live screen, two clicks,
then a copy of that rectangle from the root window.

It needs an X11 session with a compositing window manager, or the window
is not transparent. It does not run on Wayland; wayland.py does that.
Depends on Gtk 3, Gdk 3, geometry.py, and marquee.py.
"""

import time

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

import cairo  # noqa: E402

import geometry  # noqa: E402
import marquee  # noqa: E402


def pixbuf_png(image):
    ok, buf = image.save_to_bufferv("png", [], [])
    if not ok:
        raise RuntimeError("png failed")
    return bytes(buf)


def grab_rect(x, y, width, height):
    """PNG bytes of one rectangle of the X11 screen, in logical pixels."""
    window = Gdk.get_default_root_window()
    if window is None:
        raise RuntimeError("no screen")
    # GDK 3 root sizes are logical, and pixbuf_get_from_window takes logical
    # pixels and returns device pixels, so no scale is applied here.
    x, y, width, height = geometry.clip_to_screen(
        x, y, width, height, window.get_width(), window.get_height()
    )
    image = Gdk.pixbuf_get_from_window(window, x, y, width, height)
    if image is None:
        raise RuntimeError("screen copy failed")
    return pixbuf_png(image)


def select_png(send, stdin_fd):
    """Let the person pick a rectangle. Returns PNG bytes, or None for Esc."""
    rect = select_rect(send, stdin_fd)
    if rect is None:
        return None
    return grab_rect(*rect)


def select_rect(send, stdin_fd):
    root = Gdk.get_default_root_window()
    if root is None:
        raise RuntimeError("no screen")
    width = max(1, root.get_width())
    height = max(1, root.get_height())
    screen = Gdk.Screen.get_default()
    visual = screen.get_rgba_visual() if screen is not None else None
    if visual is None:
        raise RuntimeError("no transparent screen")

    outcome = {"rect": None, "cancel": False, "done": False}
    first = {"point": None}
    hover = {"point": None}
    frame = {"n": 0}

    win = Gtk.Window(type=Gtk.WindowType.POPUP)
    win.set_app_paintable(True)
    win.set_visual(visual)
    win.set_default_size(width, height)
    win.move(0, 0)
    win.set_can_focus(True)
    win.set_accept_focus(True)
    win.add_events(
        Gdk.EventMask.BUTTON_PRESS_MASK
        | Gdk.EventMask.POINTER_MOTION_MASK
        | Gdk.EventMask.KEY_PRESS_MASK
    )

    def paint(_widget, context):
        context.set_operator(cairo.OPERATOR_SOURCE)
        context.set_source_rgba(0, 0, 0, 0)
        context.paint()
        context.set_operator(cairo.OPERATOR_OVER)
        if first["point"] is None or hover["point"] is None:
            return False
        marquee.draw_marquee(context, first["point"], hover["point"], frame["n"] * 4)
        return False

    def on_motion(_widget, event):
        if first["point"] is None:
            return False
        hover["point"] = (event.x, event.y)
        win.queue_draw()
        return False

    def finish(cancel, rect):
        if outcome["done"]:
            return
        outcome["done"] = True
        outcome["cancel"] = cancel
        outcome["rect"] = rect
        Gtk.main_quit()

    def on_button(_widget, event):
        if event.button != 1:
            return True
        if first["point"] is None:
            first["point"] = (event.x, event.y)
            hover["point"] = (event.x, event.y)
            send({"ok": True, "event": "status", "text": "Click the other corner."})
            win.queue_draw()
            return True
        rect = geometry.screen_box(first["point"][0], first["point"][1], event.x, event.y)
        if rect is None:
            send({"ok": True, "event": "status", "text": "Click a corner farther away."})
            return True
        finish(False, rect)
        return True

    def on_key(_widget, event):
        if event.keyval == Gdk.KEY_Escape:
            finish(True, None)
            return True
        return False

    def on_stdin(_source, _condition):
        finish(True, None)
        return False

    win.connect("draw", paint)
    win.connect("motion-notify-event", on_motion)
    win.connect("button-press-event", on_button)
    win.connect("key-press-event", on_key)
    win.connect("delete-event", lambda *_args: finish(True, None) or True)
    GLib.io_add_watch(stdin_fd, GLib.IO_HUP | GLib.IO_ERR, on_stdin)

    display = Gdk.Display.get_default()
    cursors = marquee.marquee_cursors(display)

    def animate():
        if outcome["done"]:
            return True
        frame["n"] = (frame["n"] + 1) % 2
        gdk_window = win.get_window()
        if gdk_window is not None:
            gdk_window.set_cursor(cursors[frame["n"]])
        if first["point"] is not None:
            win.queue_draw()
        return True

    win.show_all()
    gdk_window = win.get_window()
    if gdk_window is not None:
        gdk_window.set_cursor(cursors[0])
        gdk_window.focus(Gdk.CURRENT_TIME)
    seat = display.get_default_seat() if display is not None else None
    if seat is not None and gdk_window is not None:
        seat.grab(
            gdk_window,
            Gdk.SeatCapabilities.POINTER | Gdk.SeatCapabilities.KEYBOARD,
            False,
            None,
            None,
            None,
            None,
        )
    send({"ok": True, "event": "status", "text": "Click one corner."})
    timer = GLib.timeout_add(180, animate)
    Gtk.main()
    GLib.source_remove(timer)
    if seat is not None:
        seat.ungrab()
    win.hide()
    while Gtk.events_pending():
        Gtk.main_iteration_do(False)
    Gdk.flush()
    if outcome["rect"] is not None:
        # Give the compositor time to take the window off the screen.
        time.sleep(0.15)
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
    win.destroy()
    if outcome["cancel"] or outcome["rect"] is None:
        return None
    return outcome["rect"]


def copy_png(_png):
    # LIMIT: on X11 the browser writes the clipboard itself (Firefox's
    # background page has navigator.clipboard). The host does not.
    raise RuntimeError("copy is not offered on X11")
