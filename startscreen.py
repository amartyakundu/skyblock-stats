# Splash screen bits the app uses: name, tagline, colours, timing and the
# spinning ring (drawn with Pillow, the app's Splash class shows it).
# The old separate tkinter start screen is gone: Qt shows the splash itself.

import math

from PIL import Image, ImageDraw


APP_NAME = "Skyglass"                          # placeholder name, swap any time
APP_TAGLINE = "SkyBlock stats on your desktop"

TITLE_COLOR = "#ffffff"
TAGLINE_COLOR = "#9a9a9a"
RING_COLOR = (124, 77, 255)                    # same purple as the menu highlight

MIN_SECONDS = 1.5       # always shown this long: never flashes, and buys time to build the other pages
FRAME_MS = 33           # ~30 fps; 60 fps (16) made the app load ~2x slower (Windows repaint cost)
SUPERSAMPLE = 4         # ring drawn 4x bigger then shrunk: smooth edges


def blend(color_a, color_b, amount):
    # mix two "#rrggbb" colours: amount 0 = a, 1 = b
    a = [int(color_a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(color_b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * amount):02x}" for x, y in zip(a, b))


def draw_ring(size, rotation, length, opacity):
    # One frame of the loading ring as a smooth (anti-aliased) picture.
    # rotation/length in degrees, opacity 0-1.
    big = size * SUPERSAMPLE
    thickness = max(2, round(size * 0.12)) * SUPERSAMPLE
    picture = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(picture)
    color = RING_COLOR + (round(255 * opacity),)

    inset = SUPERSAMPLE                    # small gap so the edge isn't cut off
    start, end = rotation, rotation + length
    draw.arc((inset, inset, big - inset, big - inset), start, end, fill=color, width=thickness)

    # round caps on both ends: Pillow draws the band INWARDS from the box edge,
    # so the caps go on the middle of the band, not on the edge
    radius = big / 2 - inset - thickness / 2
    middle = big / 2
    for angle in (start, end):
        x = middle + radius * math.cos(math.radians(angle))
        y = middle + radius * math.sin(math.radians(angle))
        r = thickness / 2
        draw.ellipse((x - r, y - r, x + r, y + r), fill=color)

    return picture.resize((size, size), Image.LANCZOS)

