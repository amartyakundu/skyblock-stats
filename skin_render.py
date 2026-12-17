# Draws a Minecraft skin (the 64x64 picture) as a 3D player you can turn around.
#
# The player is 6 boxes (head, body, 2 arms, 2 legs) plus a slightly bigger "outer layer"
# box around each (hat, jacket, sleeves, trousers). Every box face gets its square of the
# skin picture. For each picture pixel we keep whichever face is nearest to us (a "depth
# buffer"), so it looks right from any angle - that's what lets you rotate it freely.

import base64
import json
import math

import httpx
import numpy
from PIL import Image

PROFILE_URL = "https://sessionserver.mojang.com/session/minecraft/profile/"   # no key needed

DEFAULT_YAW = 25       # degrees: turned a bit to the side
DEFAULT_PITCH = 10     # degrees: looking a bit down
CENTER_Y = 16          # we turn around the middle of the body (skin pixels from the feet)
RADIUS = 18.5          # furthest any part gets from that middle: the picture is this big all round


def get_skin_info(uuid):
    # uuid -> (skin url, slim arms?) from Mojang. Raises on network errors.
    response = httpx.get(PROFILE_URL + uuid.replace("-", ""), timeout=10)
    response.raise_for_status()
    for prop in response.json().get("properties") or []:
        if prop.get("name") == "textures":
            textures = json.loads(base64.b64decode(prop["value"]))["textures"]
            skin = textures.get("SKIN") or {}
            slim = (skin.get("metadata") or {}).get("model") == "slim"
            return skin.get("url"), slim
    return None, False


# ---------- the model ----------
# x = the player's left, y = up, z = forward (out of their face). Units are skin pixels.

def get_parts(slim, legacy):
    # (x, y, z, width, height, depth, base texture corner, outer texture corner or None)
    arm = 3 if slim else 4
    parts = [
        (-4, 24, -4, 8, 8, 8, (0, 0), (32, 0)),                    # head + hat
        (-4, 12, -2, 8, 12, 4, (16, 16), (16, 32)),                # body + jacket
        (-4 - arm, 12, -2, arm, 12, 4, (40, 16), (40, 32)),        # right arm + sleeve
        (4, 12, -2, arm, 12, 4, (32, 48), (48, 48)),               # left arm + sleeve
        (-4, 0, -2, 4, 12, 4, (0, 16), (0, 32)),                   # right leg + trousers
        (0, 0, -2, 4, 12, 4, (16, 48), (0, 48)),                   # left leg + trousers
    ]
    if legacy:
        # old 64x32 skins: only a hat layer, and the left arm/leg reuse the right ones
        legacy_parts = []
        for index, (x, y, z, w, h, d, base, outer) in enumerate(parts):
            legacy_parts.append((x, y, z, w, h, d, base, outer if index == 0 else None))
        parts = legacy_parts
        parts[3] = parts[3][:6] + ((40, 16), None)
        parts[5] = parts[5][:6] + ((0, 16), None)
    return parts


def get_faces(x, y, z, w, h, d, u, v, grow=0.0):
    # The 6 faces of a box: (texture box, corner, texture-right step, texture-down step, normal).
    # Skin layout for a box at (u, v): top row = [top][bottom], next row = [right][front][left][back].
    # grow: make the box bigger on every side (outer layer) while using the same texture squares.
    sx, sy, sz = (w + 2 * grow) / w, (h + 2 * grow) / h, (d + 2 * grow) / d   # stretch per axis
    x, y, z = x - grow, y - grow, z - grow
    W, H, D = w * sx, h * sy, d * sz
    return [
        ((u + d, v + d, w, h), (x, y + H, z + D), (sx, 0, 0), (0, -sy, 0), (0, 0, 1)),            # front
        ((u + 2 * d + w, v + d, w, h), (x + W, y + H, z), (-sx, 0, 0), (0, -sy, 0), (0, 0, -1)),  # back
        ((u, v + d, d, h), (x, y + H, z), (0, 0, sz), (0, -sy, 0), (-1, 0, 0)),                   # right side
        ((u + d + w, v + d, d, h), (x + W, y + H, z + D), (0, 0, -sz), (0, -sy, 0), (1, 0, 0)),   # left side
        ((u + d, v, w, d), (x, y + H, z), (sx, 0, 0), (0, 0, sz), (0, 1, 0)),                     # top
        ((u + d + w, v, w, d), (x, y, z + D), (sx, 0, 0), (0, 0, -sz), (0, -1, 0)),               # bottom
    ]


class SkinModel:
    # Build once per skin, then render() at any angle.

    def __init__(self, skin, slim=False):
        skin = skin.convert("RGBA")
        if skin.height == 32:                     # old skins: make room for the new half
            full = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            full.paste(skin, (0, 0))
            skin, legacy = full, True
        else:
            legacy = False
        self.texture = numpy.asarray(skin, dtype=numpy.float32)
        self.faces = []
        for x, y, z, w, h, d, base, outer in get_parts(slim, legacy):
            for face in get_faces(x, y, z, w, h, d, *base):
                self.faces.append(face + (True,))           # base layer: always solid
            if outer:
                grow = 0.5 if base == (0, 0) else 0.25       # the outer layer sits a little outside
                for face in get_faces(x, y, z, w, h, d, *outer, grow=grow):
                    self.faces.append(face + (False,))

    def render(self, yaw=DEFAULT_YAW, pitch=DEFAULT_PITCH, height=330, supersample=2):
        # RGBA picture of the player, height x height pixels.
        size = height * supersample
        scale = size / (2 * RADIUS)
        yaw_r, pitch_r = math.radians(yaw), math.radians(pitch)
        # turn around the up axis, then tip towards us
        turn = numpy.array([[math.cos(yaw_r), 0, math.sin(yaw_r)],
                            [0, 1, 0],
                            [-math.sin(yaw_r), 0, math.cos(yaw_r)]])
        tip = numpy.array([[1, 0, 0],
                           [0, math.cos(pitch_r), -math.sin(pitch_r)],
                           [0, math.sin(pitch_r), math.cos(pitch_r)]])
        rotation = tip @ turn

        colour = numpy.zeros((size, size, 4), dtype=numpy.float32)
        depth = numpy.full((size, size), -1e9, dtype=numpy.float32)

        for box, corner, along_u, along_v, normal, solid in self.faces:
            facing = rotation @ numpy.array(normal, dtype=float)
            if facing[2] <= 1e-4:
                continue                                    # faces away from us
            # where the face's corner and its two edges land on the picture
            origin = rotation @ (numpy.array(corner, dtype=float) - (0, CENTER_Y, 0))
            step_u = rotation @ numpy.array(along_u, dtype=float)
            step_v = rotation @ numpy.array(along_v, dtype=float)
            to_screen = numpy.array([[step_u[0], step_v[0]], [-step_u[1], -step_v[1]]]) * scale
            screen_origin = numpy.array([origin[0] * scale + size / 2, -origin[1] * scale + size / 2])
            width, height_t = box[2], box[3]
            corners = []
            for a in (0, width):
                for b in (0, height_t):
                    corners.append(screen_origin + to_screen @ (a, b))
            x_coords = []
            y_coords = []
            for corner_point in corners:
                x_coords.append(corner_point[0])
                y_coords.append(corner_point[1])
            left = max(0, int(min(x_coords)))
            right = min(size, int(math.ceil(max(x_coords))) + 1)
            top = max(0, int(min(y_coords)))
            bottom = min(size, int(math.ceil(max(y_coords))) + 1)
            if right <= left or bottom <= top:
                continue

            # every picture pixel in that area -> which texture pixel it shows (u, v)
            inverse = numpy.linalg.inv(to_screen)
            xs, ys = numpy.meshgrid(numpy.arange(left, right) + 0.5, numpy.arange(top, bottom) + 0.5)
            dx, dy = xs - screen_origin[0], ys - screen_origin[1]
            u = inverse[0, 0] * dx + inverse[0, 1] * dy
            v = inverse[1, 0] * dx + inverse[1, 1] * dy
            inside = (u >= 0) & (u < width) & (v >= 0) & (v < height_t)
            if not inside.any():
                continue
            texel_x = numpy.clip(u.astype(int), 0, width - 1) + box[0]
            texel_y = numpy.clip(v.astype(int), 0, height_t - 1) + box[1]
            pixels = self.texture[texel_y, texel_x]
            if solid:
                visible = inside                            # base layer ignores see-through pixels
            else:
                visible = inside & (pixels[..., 3] > 0)     # outer layer: only where it's drawn
            z = origin[2] + u * step_u[2] + v * step_v[2]
            area_depth = depth[top:bottom, left:right]
            nearer = visible & (z > area_depth)
            if not nearer.any():
                continue

            # light from the front and above: faces turned away get darker
            light = min(1.1, 0.55 + 0.35 * max(0.0, facing[2]) + 0.2 * max(0.0, facing[1]))
            shaded = pixels.copy()
            shaded[..., :3] = numpy.minimum(255, shaded[..., :3] * light)
            shaded[..., 3] = 255
            area = colour[top:bottom, left:right]
            area[nearer] = shaded[nearer]
            area_depth[nearer] = z[nearer]

        picture = Image.fromarray(colour.astype(numpy.uint8), "RGBA")
        if supersample > 1:
            picture = picture.resize((height, height), Image.LANCZOS)   # smooth edges
        return picture
