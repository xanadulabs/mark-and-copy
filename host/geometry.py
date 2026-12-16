"""Rectangle math for the screen copy. Plain numbers in, plain numbers out.

It does not touch the screen, GTK, or any file. capture.py, wayland.py, and
x11.py call it. The tests in tests/test_geometry.py cover it.
"""

# INVARIANT: each side of the screen rectangle is at least 44 logical pixels.
# The two clicks are the targets here, and the access rule asks for 44.
MINIMUM_CSS = 44


def screen_box(x1, y1, x2, y2, minimum=MINIMUM_CSS):
    """Two corners in logical pixels -> (x, y, width, height), or None if too small."""
    css_w = abs(x2 - x1)
    css_h = abs(y2 - y1)
    if css_w < minimum or css_h < minimum:
        return None
    return (
        int(round(min(x1, x2))),
        int(round(min(y1, y2))),
        max(1, int(round(css_w))),
        max(1, int(round(css_h))),
    )


def layout_bounds(monitors):
    """Monitor rectangles (x, y, w, h) in logical pixels -> the box around all of them."""
    if not monitors:
        raise ValueError("no monitors")
    left = min(m[0] for m in monitors)
    top = min(m[1] for m in monitors)
    right = max(m[0] + m[2] for m in monitors)
    bottom = max(m[1] + m[3] for m in monitors)
    return (left, top, right - left, bottom - top)


def layout_scale(layout, shot_width, shot_height):
    """Device pixels per logical pixel in a grim picture of the whole layout.

    grim writes the whole layout at one scale (the largest output scale), so
    the picture width over the layout width is that scale.
    """
    if layout[2] <= 0 or layout[3] <= 0:
        raise ValueError("empty layout")
    return shot_width / layout[2]


def monitor_pixels(monitor, layout, scale, shot_width, shot_height):
    """One monitor's rectangle inside the grim picture, in device pixels, clipped to it."""
    x = int(round((monitor[0] - layout[0]) * scale))
    y = int(round((monitor[1] - layout[1]) * scale))
    w = int(round(monitor[2] * scale))
    h = int(round(monitor[3] * scale))
    x = max(0, min(x, shot_width - 1))
    y = max(0, min(y, shot_height - 1))
    w = max(1, min(w, shot_width - x))
    h = max(1, min(h, shot_height - y))
    return (x, y, w, h)


def window_to_pixels(box, window_size, picture_size):
    """A logical box in the full-screen window -> the same box in the picture's pixels.

    The window shows the picture stretched to fill it. Both have the monitor's
    shape, so one ratio per axis maps them.
    """
    win_w, win_h = window_size
    pic_w, pic_h = picture_size
    if win_w <= 0 or win_h <= 0:
        raise ValueError("empty window")
    sx = pic_w / win_w
    sy = pic_h / win_h
    left = int(round(box[0] * sx))
    top = int(round(box[1] * sy))
    right = int(round((box[0] + box[2]) * sx))
    bottom = int(round((box[1] + box[3]) * sy))
    left = max(0, min(left, pic_w - 1))
    top = max(0, min(top, pic_h - 1))
    right = max(left + 1, min(right, pic_w))
    bottom = max(top + 1, min(bottom, pic_h))
    return (left, top, right - left, bottom - top)


def clip_to_screen(x, y, width, height, screen_w, screen_h):
    """Cut a rectangle to the screen. Raises ValueError if nothing is left."""
    if width < 1 or height < 1:
        raise ValueError("empty rectangle")
    if x < 0:
        width += x
        x = 0
    if y < 0:
        height += y
        y = 0
    if x + width > screen_w:
        width = screen_w - x
    if y + height > screen_h:
        height = screen_h - y
    if width < 1 or height < 1:
        raise ValueError("rectangle is off the screen")
    return (x, y, width, height)
