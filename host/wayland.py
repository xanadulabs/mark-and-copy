"""Wayland screen copy: grim takes the screen first, a full-screen window
shows that frozen picture, two clicks pick the rectangle, and the copy is
cut from the frozen picture. wl-copy puts a PNG on the clipboard.

Why a frozen picture: Wayland does not let a program read the live screen
or place a see-through window over it, as the X11 path does. grim uses the
compositor's screencopy protocol (Hyprland and sway offer it).

It does not run on X11; x11.py does that. Depends on grim, wl-copy, Gtk 3
on its Wayland backend, geometry.py, and marquee.py.
"""

import subprocess

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib  # noqa: E402

# GTK must not fall back to XWayland: the window has to be on the same
# compositor grim photographed. This is GDK's own setting, read before init.
Gdk.set_allowed_backends("wayland")

from gi.repository import Gtk  # noqa: E402

import geometry  # noqa: E402
import marquee  # noqa: E402

PROMPT_FIRST = "Click one corner. Esc stops."
PROMPT_SECOND = "Click the other corner. Esc stops."
PROMPT_FARTHER = "Click a corner farther away. Esc stops."


def take_screen():
    """PNG bytes of the whole output layout, from grim."""
    result = subprocess.run(["grim", "-"], capture_output=True, check=False)
    if result.returncode != 0 or not result.stdout:
        raise RuntimeError("grim did not take the screen: " + result.stderr.decode("utf-8", "replace").strip())
    return result.stdout


def grab_rect(x, y, width, height):
    """PNG bytes of one rectangle in logical layout pixels. No window opens."""
    if width < 1 or height < 1:
        raise ValueError("empty rectangle")
    spec = "%d,%d %dx%d" % (x, y, width, height)
    result = subprocess.run(["grim", "-g", spec, "-"], capture_output=True, check=False)
    if result.returncode != 0 or not result.stdout:
        raise RuntimeError("grim did not copy the rectangle: " + result.stderr.decode("utf-8", "replace").strip())
    return result.stdout


def png_pixbuf(png):
    loader = GdkPixbuf.PixbufLoader.new_with_type("png")
    loader.write(png)
    loader.close()
    return loader.get_pixbuf()


def pixbuf_png(image):
    ok, buf = image.save_to_bufferv("png", [], [])
    if not ok:
        raise RuntimeError("png failed")
    return bytes(buf)


def monitor_rects(display):
    rects = []
    for index in range(display.get_n_monitors()):
        g = display.get_monitor(index).get_geometry()
        rects.append((g.x, g.y, g.width, g.height))
    return rects


def select_png(send, stdin_fd):
    """Let the person pick a rectangle. Returns PNG bytes, or None for Esc."""
    # INVARIANT: the screen is taken before the window opens, so neither the
    # window nor its instruction plate is in the copy.
    shot = png_pixbuf(take_screen())
    display = Gdk.Display.get_default()
    if display is None:
        raise RuntimeError("no Wayland display")
    monitors = monitor_rects(display)
    layout = geometry.layout_bounds(monitors)
    scale = geometry.layout_scale(layout, shot.get_width(), shot.get_height())

    state = {
        "first": None,
        "hover": None,
        "prompt": PROMPT_FIRST,
        "frame": 0,
        "picture": None,
        "monitor": None,
        "result": None,
        "done": False,
    }

    win = Gtk.Window(title="Mark and Copy")
    win.set_decorated(False)
    win.set_app_paintable(True)
    win.add_events(
        Gdk.EventMask.BUTTON_PRESS_MASK
        | Gdk.EventMask.POINTER_MOTION_MASK
        | Gdk.EventMask.KEY_PRESS_MASK
    )

    def picture():
        """The part of the grim picture under this window's monitor."""
        gdk_window = win.get_window()
        if gdk_window is None:
            return None
        g = display.get_monitor_at_window(gdk_window).get_geometry()
        rect = (g.x, g.y, g.width, g.height)
        if state["monitor"] != rect:
            box = geometry.monitor_pixels(rect, layout, scale, shot.get_width(), shot.get_height())
            state["picture"] = shot.new_subpixbuf(*box)
            state["monitor"] = rect
        return state["picture"]

    def paint(widget, context):
        image = picture()
        width = widget.get_allocated_width()
        height = widget.get_allocated_height()
        if image is not None:
            context.save()
            context.scale(width / image.get_width(), height / image.get_height())
            Gdk.cairo_set_source_pixbuf(context, image, 0, 0)
            context.paint()
            context.restore()
        if state["first"] is not None and state["hover"] is not None:
            marquee.draw_marquee(context, state["first"], state["hover"], state["frame"] * 4)
        marquee.draw_plate(context, width, state["prompt"])
        return False

    def finish(result):
        if state["done"]:
            return
        state["done"] = True
        state["result"] = result
        Gtk.main_quit()

    def set_prompt(text):
        state["prompt"] = text
        send({"ok": True, "event": "status", "text": text})
        win.queue_draw()

    def on_motion(_widget, event):
        if state["first"] is None:
            return False
        state["hover"] = (event.x, event.y)
        win.queue_draw()
        return False

    def on_button(widget, event):
        # Only a single left click counts. A double click also sends this
        # event twice, which the size check below absorbs.
        if event.button != 1 or event.type != Gdk.EventType.BUTTON_PRESS:
            return True
        if state["first"] is None:
            state["first"] = (event.x, event.y)
            state["hover"] = (event.x, event.y)
            set_prompt(PROMPT_SECOND)
            return True
        box = geometry.screen_box(state["first"][0], state["first"][1], event.x, event.y)
        if box is None:
            set_prompt(PROMPT_FARTHER)
            return True
        image = picture()
        if image is None:
            return True
        pixels = geometry.window_to_pixels(
            box,
            (widget.get_allocated_width(), widget.get_allocated_height()),
            (image.get_width(), image.get_height()),
        )
        finish(pixbuf_png(image.new_subpixbuf(*pixels)))
        return True

    def on_key(_widget, event):
        if event.keyval == Gdk.KEY_Escape:
            finish(None)
            return True
        return False

    def on_stdin(_source, _condition):
        # The browser closed the connection. Nobody is waiting for a picture.
        finish(None)
        return False

    def animate():
        if state["done"]:
            return True
        state["frame"] = (state["frame"] + 1) % 2
        gdk_window = win.get_window()
        if gdk_window is not None:
            gdk_window.set_cursor(cursors[state["frame"]])
        if state["first"] is not None:
            win.queue_draw()
        return True

    win.connect("draw", paint)
    win.connect("motion-notify-event", on_motion)
    win.connect("button-press-event", on_button)
    win.connect("key-press-event", on_key)
    win.connect("delete-event", lambda *_args: finish(None) or True)
    GLib.io_add_watch(stdin_fd, GLib.IO_HUP | GLib.IO_ERR, on_stdin)

    cursors = marquee.marquee_cursors(display)
    win.fullscreen()
    win.show_all()
    gdk_window = win.get_window()
    if gdk_window is not None:
        gdk_window.set_cursor(cursors[0])
    send({"ok": True, "event": "status", "text": PROMPT_FIRST})
    timer = GLib.timeout_add(180, animate)
    Gtk.main()
    GLib.source_remove(timer)
    win.destroy()
    while Gtk.events_pending():
        Gtk.main_iteration_do(False)
    return state["result"]


def copy_png(png):
    """Put PNG bytes on the Wayland clipboard with wl-copy."""
    # wl-copy stays running in the background to serve the clipboard. Its
    # stdout and stderr must not be this host's stdout, or the browser's
    # message pipe stays open after the host is done.
    result = subprocess.run(
        ["wl-copy", "--type", "image/png"],
        input=png,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError("wl-copy did not copy")
