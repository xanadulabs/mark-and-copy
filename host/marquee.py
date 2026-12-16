"""Drawing shared by the X11 and Wayland selection windows: the marquee,
the marquee pointer, and the instruction plate.

It only draws on a cairo context it is given. It does not open windows.
Depends on pycairo and Gdk 3.
"""

import cairo
from gi.repository import Gdk

DARK = (0x1a / 255, 0x1a / 255, 0x1a / 255)
BLUE = (0, 0x5f / 255, 0xcc / 255)


def draw_marquee(context, point, current, dash_offset):
    """Dashed box between two logical points, drawn just outside them."""
    # Draw the marquee outside the box so none of it is inside the copy.
    gap = 3
    left = min(point[0], current[0]) - gap
    top = min(point[1], current[1]) - gap
    box_w = abs(current[0] - point[0]) + gap * 2
    box_h = abs(current[1] - point[1]) + gap * 2
    context.save()
    context.set_line_width(5)
    context.set_source_rgb(*DARK)
    context.rectangle(left, top, box_w, box_h)
    context.stroke()
    context.set_line_width(3)
    context.set_source_rgb(1, 1, 1)
    context.rectangle(left, top, box_w, box_h)
    context.stroke()
    context.set_line_width(2)
    context.set_dash([8, 6], dash_offset)
    context.set_source_rgb(*BLUE)
    context.rectangle(left, top, box_w, box_h)
    context.stroke()
    context.restore()


def draw_plate(context, window_width, text):
    """Instruction text on a solid white plate, top center.

    Dark #1a1a1a on white is about 17 to 1, above the WCAG AA 4.5 to 1.
    The plate is not in the copy: the copy comes from the picture taken
    before this window opened.
    """
    context.save()
    context.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    context.set_font_size(20)
    extents = context.text_extents(text)
    pad_x = 18
    plate_w = extents.x_advance + pad_x * 2
    plate_h = 44
    left = (window_width - plate_w) / 2
    top = 16
    context.set_source_rgb(1, 1, 1)
    context.rectangle(left, top, plate_w, plate_h)
    context.fill()
    context.set_line_width(2)
    context.set_source_rgb(*DARK)
    context.rectangle(left, top, plate_w, plate_h)
    context.stroke()
    context.move_to(left + pad_x, top + (plate_h - extents.height) / 2 - extents.y_bearing)
    context.show_text(text)
    context.restore()


def marquee_cursor(dash_offset):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 32, 32)
    context = cairo.Context(surface)
    context.set_line_width(5)
    context.set_source_rgb(*DARK)
    context.rectangle(4.5, 4.5, 22, 22)
    context.stroke()
    context.set_line_width(3)
    context.set_source_rgb(1, 1, 1)
    context.rectangle(4.5, 4.5, 22, 22)
    context.stroke()
    context.set_line_width(2)
    context.set_dash([6, 4], dash_offset)
    context.set_source_rgb(*BLUE)
    context.rectangle(4.5, 4.5, 22, 22)
    context.stroke()
    return Gdk.pixbuf_get_from_surface(surface, 0, 0, 32, 32)


def marquee_cursors(display):
    """Two pointer frames, so the dashes march."""
    return [Gdk.Cursor.new_from_pixbuf(display, marquee_cursor(offset), 4, 4) for offset in (0, 6)]
