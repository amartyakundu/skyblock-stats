# Pixel-art SkyBlock scene for the player banner: the classic SkyBlock map.
#
# The original L-shaped island floating in the void with its oak tree and chest,
# and the little sand island with a cactus. Drawn by code on a small grid
# (SCENE_HEIGHT pixels tall), then blown up with NEAREST so it stays blocky.

from functools import lru_cache
from random import Random

from PIL import Image, ImageDraw

SCENE_WIDTH, SCENE_HEIGHT = 1500, 60
ISLAND_LEFT = 985    # left edge of the main island: the banner keeps it clear of the text
BLOCK = 5            # one Minecraft block = 5x5 scene pixels

# dusk sky fading into the dark void below the islands
SKY = [(0, "#151a35"), (16, "#2c2a5e"), (28, "#6b3f7e"), (38, "#d9707a"), (44, "#f29a72"),
       (50, "#5a2f5e"), (60, "#0b0912")]

# one look per app theme: dark = dusk with stars, light = clear day fading into the light window
SCENES = {
    "dark": {
        "sky": SKY, "stars": True,
        "sun": (900, 33, ("#f6a27c", "#ffc58a", "#fff3b0")),
        "clouds": ("#eaa6bd", "#f6c4d2", "#b97d9c"),       # body, top, shadow
        "low_clouds": ("#6e4a78", "#4a3158"),
    },
    "light": {
        "sky": [(0, "#4f9df5"), (18, "#7ab8fb"), (32, "#a9d3ff"), (42, "#d4e9ff"), (48, "#e6f2ff"),
                (54, "#e9f1fb"), (60, "#eef2f8")],
        "stars": False,
        "sun": (1068, 17, ("#ffe98a", "#fff2b3", "#fffbe6")),   # high, between the islands
        "clouds": ("#f7faff", "#ffffff", "#cddcf0"),
        "low_clouds": ("#ffffff", "#dbe6f4"),
    },
}

GRASS = ("#5f9f35", "#6cb53c", "#4f8a2b", "#78c244")
DIRT = ("#866043", "#79553a", "#96704b", "#6b4a31")
LOG = ("#6b5130", "#5a4326", "#7a5c37")
LEAVES = ("#3f7a2a", "#4e9233", "#356a24", "#2b5a1d", "#5aa13a")
SAND = ("#dbd3a0", "#d1c68f", "#e5ddb0", "#c9bd84")
CACTUS = ("#13922a", "#0f7a1f", "#0b5e17")


def hex_rgb(color):
    channels = []
    for i in (1, 3, 5):
        channels.append(int(color[i:i + 2], 16))
    return tuple(channels)


def mix(a, b, amount):
    channels = []
    for x, y in zip(hex_rgb(a), hex_rgb(b)):
        channels.append(round(x + (y - x) * amount))
    return tuple(channels)


def darker(color, amount):
    channels = []
    for value in hex_rgb(color):
        channels.append(round(value * amount))
    return tuple(channels)


@lru_cache(2)
def skyblock_scene(theme="dark"):
    look = SCENES.get(theme, SCENES["dark"])
    scene = Image.new("RGB", (SCENE_WIDTH, SCENE_HEIGHT))
    pen = ImageDraw.Draw(scene)
    rand = Random(2026)

    def block(x, y, w, h, color):
        pen.rectangle((x, y, x + w - 1, y + h - 1), color)

    def textured(x, y, pick, shade=1.0):
        # one Minecraft block: every pixel gets its own colour from the block's palette
        for dy in range(BLOCK):
            for dx in range(BLOCK):
                color = pick(dx, dy)
                block(x + dx, y + dy, 1, 1, darker(color, shade) if shade != 1.0 else color)

    def grass_block(x, y, shade=1.0):
        def pick(dx, dy):
            if dy == 0 or (dy == 1 and rand.random() < 0.45):
                return rand.choice(GRASS)
            return rand.choice(DIRT)
        textured(x, y, pick, shade)

    def palette_block(x, y, palette, shade=1.0):
        def choose_color(dx, dy):
            return rand.choice(palette)

        textured(x, y, choose_color, shade)

    def log_block(x, y):
        def choose_log_color(dx, dy):
            return LOG[1] if dx in (0, BLOCK - 1) else rand.choice(LOG)

        textured(x, y, choose_log_color)

    def cactus_block(x, y):
        def choose_cactus_color(dx, dy):
            return CACTUS[2] if dx in (1, 3) else rand.choice(CACTUS[:2])

        textured(x, y, choose_cactus_color)

    def chest(x, y):
        block(x, y, BLOCK, BLOCK, "#a0702f")
        block(x, y, BLOCK, 1, "#7a5220")
        block(x, y + 2, BLOCK, 1, "#5e3d17")
        block(x + 2, y + 2, 1, 2, "#d0d0d0")

    # sky and void
    for (top, a), (bottom, b) in zip(look["sky"], look["sky"][1:]):
        for y in range(top, bottom):
            block(0, y, SCENE_WIDTH, 1, mix(a, b, (y - top) / (bottom - top)))

    # stars, a few bigger twinkly ones (random calls run either way: both looks get the same blocks)
    for _ in range(170):
        x, y, bright = rand.randint(0, SCENE_WIDTH - 1), rand.randint(0, 24), rand.randint(0, 3)
        if look["stars"]:
            block(x, y, 1, 1, "#c9b8ff" if bright else "#fff4d6")
    for _ in range(9):
        x, y = rand.randint(300, SCENE_WIDTH - 10), rand.randint(2, 16)
        if look["stars"]:
            block(x - 1, y, 3, 1, "#fff4d6")
            block(x, y - 1, 1, 3, "#fff4d6")

    # square Minecraft sun: low at dusk, high in the day
    sun_x, sun_y, sun_colors = look["sun"]
    for size, color in zip((17, 13, 9), sun_colors):
        block(sun_x - size // 2, sun_y - size // 2, size, size, color)

    # flat Minecraft clouds: high ones, and a low layer drifting under the islands
    for x, y, w in [(520, 12, 34), (610, 19, 22), (700, 8, 40), (790, 16, 26), (950, 10, 44),
                    (1060, 18, 30), (1140, 7, 36), (430, 20, 26), (1250, 14, 38), (1370, 9, 30),
                    (1440, 19, 26)]:
        body, cloud_top, shadow = look["clouds"]
        block(x, y, w, 3, body)
        block(x + 4, y - 2, w - 12, 2, cloud_top)
        block(x, y + 3, w, 1, shadow)
    for x, y, w in [(560, 52, 60), (760, 55, 48), (930, 51, 70), (1080, 56, 54), (1260, 53, 64), (1400, 56, 50)]:
        block(x, y, w, 2, look["low_clouds"][0])
        block(x, y + 2, w, 1, look["low_clouds"][1])

    # the classic island: L-shaped, grass on top, dirt below
    left, top = ISLAND_LEFT, 45
    for column in range(6):
        grass_block(left + column * BLOCK, top)
        palette_block(left + column * BLOCK, top + BLOCK, DIRT, 0.85)
    for column in range(3):
        palette_block(left + column * BLOCK, top + BLOCK * 2, DIRT, 0.7)

    # oak tree: 4 logs; leaves 5 wide round the top two logs, then 3 wide above
    trunk_x = left + BLOCK
    for row in range(4):
        log_block(trunk_x, top - BLOCK * (row + 1))
    for row, width in ((3, 5), (4, 5), (5, 3), (6, 3)):     # row: blocks above the grass
        for column in range(width):
            if row == 6 and column in (0, width - 1):
                continue                  # top layer is a plus shape, like real oaks
            x = trunk_x + (column - width // 2) * BLOCK
            palette_block(x, top - BLOCK * row, LEAVES)

    chest(left + BLOCK * 4, top - BLOCK)

    # the sand island with its cactus
    sand_left, sand_top = 1105, 46
    for column in range(3):
        palette_block(sand_left + column * BLOCK, sand_top, SAND)
        palette_block(sand_left + column * BLOCK, sand_top + BLOCK, SAND, 0.8)
    palette_block(sand_left + BLOCK, sand_top + BLOCK * 2, SAND, 0.65)
    for row in range(3):
        cactus_block(sand_left + BLOCK * 2, sand_top - BLOCK * (row + 1))

    return scene
