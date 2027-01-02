# Item pictures for the GUI.
#
# Where the pictures come from, best first:
#   1. Hypixel's official SkyBlock pack  - downloaded from Hypixel's API and cached.
#      Items name the exact model they use, e.g. "hypixel_skyblock:item/.../bone_necklace".
#      Used under the Hypixel SkyBlock Resource Pack License (free, Hypixel-related apps).
#   2. Player heads  - the head's skin is downloaded and drawn as a small 3D head,
#      then kept in heads/ for good (build_heads.py fills it on the first run)
#   3. Vanilla Minecraft - the item and block pictures are pulled once from Mojang's
#      official download and kept in texture_cache/ (never in git), same for everyone
#      Old item number (276) -> modern name (diamond_sword) -> model -> texture
#      Leather armour is tinted with its dye colour.
# If anything is missing we return None and the GUI just shows the name.

import base64
import hashlib
import io
import json
import math
import os
import re
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageDraw

from api import (DOWNLOAD_WORKERS, MINECRAFT_TIMEOUT, QUICK_TIMEOUT, ZIP_TIMEOUT, HTTPError, RequestError,
                 download, download_all, get_minecraft_client, get_neu_item, get_pack_list)
from paths import FROZEN, get_code_path, get_path
from rarity import get_rarity_number


# No Minecraft install? Get the same version's pictures from Mojang's own servers
MINECRAFT_VERSION = "26.2"

# Pet heads: NEU's item files hold each pet's head skin (MIT licence)
HEAD_ICON_SIZE = 50
LARGE_HEAD_SIZE = 64  # inventory, loadouts, collections and pets
LEGACY_SKIN_HEIGHT = 32         # old 64 x 32 skin format
HAT_AREA = (32, 0, 64, 16)      # hat layer's spot on a skin
OPAQUE = 255
# heads drawn wrong before the solid hat fix: a new file name draws them again
REDRAWN_HEADS = ("b78ef2e4cf2c41a2d14bfde9caff10219f5b1bf5b35a49eb51c6467882cb5f0",)   # Blaze pet
NOT_MADE = object()   # icons dict marker: no picture made yet (None is a broken one)

CACHE_FOLDER = get_path("texture_cache")   # downloaded skins + Hypixel's pack
HEADS_FOLDER = get_path("heads")            # finished 3D heads, kept for good (not in git: build_heads.py makes them)
PET_HEADS_FILE = os.path.join(HEADS_FOLDER, "pet_heads.json")
VANILLA_FILE = os.path.join(CACHE_FOLDER, f"minecraft_{MINECRAFT_VERSION}_pictures.zip")   # only the picture files

ICON_SIZE = 32
DEFAULT_LEATHER_COLOR = 0xA06540   # undyed leather brown
LEATHER_ARMOUR_IDS = (298, 299, 300, 301)

# A few items were renamed after the list in legacy_items.json was made
RENAMED_ITEMS = {
    "cactus_green": "green_dye",
    "rose_red": "red_dye",
    "dandelion_yellow": "yellow_dye",
    "sign": "oak_sign",
    "grass_path": "dirt_path",
    "zombie_pigman_spawn_egg": "zombified_piglin_spawn_egg",
    "empty_map": "map",
}

with open(get_code_path("legacy_items.json"), encoding="utf-8") as file:
    LEGACY_ITEMS = json.load(file)["items"]   # "276:0" -> "diamond_sword"


ICON_FOLDERS = ("models/", "items/", "textures/item/", "textures/block/", "textures/entity/",
                "textures/trims/")   # the only parts of a jar/pack icons ever read


def open_slim_zip(path):
    # Open a zip but only remember the files icons need.
    # The Minecraft jar has ~31,700 files (game code etc.) and Python keeps an
    # entry for each one in memory; this keeps ~7,000 of them (about 15 MB less).
    archive = zipfile.ZipFile(path)
    kept = []
    for file_info in archive.filelist:
        if file_info.filename.startswith("assets/") and file_info.filename.split("/", 2)[-1].startswith(ICON_FOLDERS):
            kept.append(file_info)
    archive.filelist = kept
    entries_by_name = {}
    for file_info in kept:
        entries_by_name[file_info.filename] = file_info
    archive.NameToInfo = entries_by_name
    return archive


def get_pack_format(v):
    return v["packFormat"]


def get_modified_time(name):
    return os.path.getmtime(os.path.join(CACHE_FOLDER, name))


def get_box_depth(box):
    return sum(box[0]) + sum(box[1])


class TextureLoader:

    def __init__(self, jar_path=None):
        # jar_path: only for testing against a full Minecraft jar
        self.minecraft = None
        if jar_path and os.path.exists(jar_path):
            self.minecraft = open_slim_zip(jar_path)
        elif os.path.exists(VANILLA_FILE):
            self.minecraft = open_slim_zip(VANILLA_FILE)     # downloaded on an earlier run
        self.hypixel_pack = None
        self.tried_hypixel_pack = False
        self.icons = {}   # already-made icons, so each item is only built once
        self.player_keys = {}
        self.search = threading.local()
        self.pet_heads = None   # NEU file name -> skin url, saved in heads/
        # defer_heads: a head that needs downloading is handed out blank, filled in later
        self.defer_heads = False
        self.late_heads = {}    # skin url -> blank picture handed out
        self.late_lock = threading.Lock()
        self.json_cache = None  # ((hypixel pack, minecraft), {(folder, name): parsed json})

    # ---------- setup ----------

    def prepare(self, on_status=None):
        # Get Hypixel's pack ready. Slow the first time (download), so call it
        # from a background thread. on_status(text) is used to show progress.
        if self.tried_hypixel_pack:
            return
        self.tried_hypixel_pack = True
        try:
            pack_file = self.get_hypixel_pack_file(on_status)
            if pack_file:
                self.hypixel_pack = open_slim_zip(pack_file)
        except Exception:
            self.hypixel_pack = None    # no pack: we still have vanilla + heads
        if self.minecraft is None:
            try:
                vanilla_file = self.download_vanilla_pictures(on_status)
                if vanilla_file:
                    self.minecraft = open_slim_zip(vanilla_file)
            except Exception:
                self.minecraft = None   # offline: plain items show their name

    def download_vanilla_pictures(self, on_status):
        # Download the Minecraft client from Mojang once and keep only the
        # picture files (models + textures), not the game itself
        client = get_minecraft_client(MINECRAFT_VERSION)
        if client is None:
            raise StopIteration     # Mojang doesn't list our version
        if on_status:
            on_status("Downloading Minecraft's item pictures (first time only)...")
        content = download(client["url"], MINECRAFT_TIMEOUT)
        if hashlib.sha1(content).hexdigest() != client["sha1"]:
            return None     # broken download: try again next launch

        os.makedirs(CACHE_FOLDER, exist_ok=True)
        jar = open_slim_zip(io.BytesIO(content))
        temp_file = VANILLA_FILE + ".tmp"
        with zipfile.ZipFile(temp_file, "w", zipfile.ZIP_DEFLATED) as pictures:
            for info in jar.filelist:
                pictures.writestr(info.filename, jar.read(info.filename))
        os.replace(temp_file, VANILLA_FILE)     # only a finished file gets the real name
        return VANILLA_FILE

    def get_hypixel_pack_file(self, on_status):
        os.makedirs(CACHE_FOLDER, exist_ok=True)
        try:
            pack = None
            for pack_data in get_pack_list():
                if pack_data["id"] == "SkyBlock":
                    pack = pack_data
                    break
            if pack is None:
                raise StopIteration     # no SkyBlock pack listed: use a saved one below
            # the newest Minecraft version has the highest pack format
            version = max(pack["versions"], key=get_pack_format)
            file_name = f"hypixel_skyblock_{pack['deployId']}_{version['packFormat']}.zip"
            pack_file = os.path.join(CACHE_FOLDER, file_name)

            if not os.path.exists(pack_file):
                if on_status:
                    on_status("Downloading Hypixel's texture pack (first time only)...")
                content = download(version["url"], ZIP_TIMEOUT)
                with open(pack_file, "wb") as file:
                    file.write(content)
            return pack_file

        except (HTTPError, KeyError, StopIteration, ValueError):
            # Offline? Use the newest pack we downloaded before, if any
            saved = []
            for pack_name in os.listdir(CACHE_FOLDER):
                if pack_name.startswith("hypixel_skyblock_"):
                    saved.append(pack_name)
            if not saved:
                return None
            newest = max(saved, key=get_modified_time)
            return os.path.join(CACHE_FOLDER, newest)

    # ---------- icons ----------

    def begin_player(self):
        self.search.keys = set()

    def remember_icon(self, key):
        keys = getattr(self.search, "keys", None)
        if keys is not None:
            keys.add(key)

    def finish_player(self, name, success):
        keys = self.search.keys
        del self.search.keys
        if success:
            name = name.casefold()
            keys.update(self.player_keys.pop(name, set()))
            self.player_keys[name] = keys
            if len(self.player_keys) <= 2:
                return
            keys = self.player_keys.pop(next(iter(self.player_keys)))
        for kept in self.player_keys.values():
            keys.difference_update(kept)
        for key in keys:
            self.icons.pop(key, None)

    def get_item_icon(self, item, size=LARGE_HEAD_SIZE):
        # Return a 32x32 picture for an item from gear.py, or None.
        if item.get("item_id") is None:
            return None

        key = (item["item_model"], item["item_id"], item["damage"],
               item["skin_url"], item["leather_color"], size if item["skin_url"] else None)
        # Reuse a larger copy when the same head also appears in a loadout.
        if key[-1] == HEAD_ICON_SIZE:
            large = key[:-1] + (LARGE_HEAD_SIZE,)
            if large in self.icons:
                key = large
        self.remember_icon(key)
        # a local copy: finish_player can drop the key from icons meanwhile
        icon = self.icons.get(key, NOT_MADE)
        if icon is NOT_MADE:
            try:
                icon = self.make_icon(item, size)
            except Exception:
                icon = None              # a broken picture should never crash the app
            self.icons[key] = icon
        return icon

    # ---------- pet icons ----------

    def get_pet_head_files(self, pet_type, tier, skin):
        # NEU file names to try, best first: the skin, this rarity, then other rarities
        files = [f"PET_SKIN_{skin}"] if skin else []
        wanted = get_rarity_number(tier, 5)
        order = [wanted] + list(range(wanted - 1, -1, -1)) + list(range(wanted + 1, 10))
        pet_files = []
        for number in order:
            pet_files.append(f"{pet_type};{number}")
        files += pet_files
        return files

    def load_pet_heads(self):
        if self.pet_heads is None:
            self.pet_heads = {}
            # the old spot in texture_cache first, so nothing found before is lost
            # then the copy shipped with the app, then the one saved since
            shipped = get_code_path("heads", "pet_heads.json")
            for path in (os.path.join(CACHE_FOLDER, "pet_heads.json"), shipped, PET_HEADS_FILE):
                try:
                    with open(path, encoding="utf-8") as file:
                        self.pet_heads.update(json.load(file))
                except (OSError, ValueError):
                    pass
        return self.pet_heads

    def save_pet_heads(self):
        os.makedirs(HEADS_FOLDER, exist_ok=True)
        contents = json.dumps(self.pet_heads, indent=1, sort_keys=True).encode("utf-8")
        save_file(PET_HEADS_FILE, contents)
        # from source: the copy shipped with the app keeps growing too, same as before
        if not FROZEN:
            save_file(get_code_path("heads", "pet_heads.json"), contents)

    def fetch_pet_head(self, file_name):
        # one NEU item file -> the head's skin url (None if the file doesn't exist)
        try:
            item = get_neu_item(file_name)
        except RequestError:
            return file_name, False         # False = try again next time
        if item is None:
            return file_name, None
        match = re.search(r'Value:"([A-Za-z0-9+/=]+)"', item.get("nbttag", ""))
        if not match:
            return file_name, None
        try:
            textures = json.loads(base64.b64decode(match.group(1)))
            return file_name, textures["textures"]["SKIN"]["url"]
        except (ValueError, KeyError):
            return file_name, None

    def prepare_pet_heads(self, pets):
        # Look up head skins for pets [(type, tier, skin)]. Slow the first time,
        # so call it from a background thread.
        heads = self.load_pet_heads()
        changed = False
        has_missing = True
        while has_missing:
            wanted = []
            for pet_type, tier, skin in pets:
                for file_name in self.get_pet_head_files(pet_type, tier, skin):
                    if heads.get(file_name):
                        break                       # already know a working one
                    if file_name not in heads:
                        wanted.append(file_name)
                        break                       # try the best one first
            if not wanted:
                break

            with ThreadPoolExecutor(max_workers=DOWNLOAD_WORKERS) as pool:
                results = list(pool.map(self.fetch_pet_head, set(wanted)))
            for file_name, url in results:
                if url is not False:
                    heads[file_name] = url
                    changed = True

            # anything that wasn't found tries its next choice
            has_missing = False
            for _, head_url in results:
                if head_url is None:
                    has_missing = True
                    break
        if changed:
            self.save_pet_heads()           # once, after every round

    def get_pet_icon(self, pet_type, tier, skin=None):
        # Return a 3D head picture for a pet, or None.
        key = ("pet", pet_type, tier, skin)
        self.remember_icon(key)
        if key in self.icons:
            return self.icons[key]

        heads = self.load_pet_heads()
        icon = None
        for file_name in self.get_pet_head_files(pet_type, tier, skin):
            if heads.get(file_name):
                try:
                    icon = self.make_head_icon(heads[file_name])
                except Exception:
                    icon = None          # a broken picture should never crash the app
                break

        self.icons[key] = icon
        return icon

    def make_icon(self, item, size=LARGE_HEAD_SIZE):
        image = None
        item_model = item["item_model"]

        # 1. Hypixel's own model for this item
        if item_model and not item_model.startswith("minecraft:"):
            image = self.make_model_icon(item_model, item)
        # 2. Player head skin: drawn in 3D, already at its final size
        if image is None and item["skin_url"]:
            return self.make_head_icon(item["skin_url"], size=size)
        # 3. Vanilla Minecraft (Hypixel still uses some 1.8 names, e.g. empty_map)
        if image is None and item_model:
            namespace, name = split_namespace(item_model)
            if namespace == "minecraft":
                item_model = "minecraft:" + RENAMED_ITEMS.get(name, name)
            image = self.make_model_icon(item_model, item)
        if image is None:
            name = self.get_modern_name(item["item_id"], item["damage"])
            if name:
                image = self.make_model_icon(f"minecraft:{name}", item)

        if image is None:
            return None
        # NEAREST keeps the pixel-art look instead of blurring it
        return image.resize((ICON_SIZE, ICON_SIZE), Image.NEAREST)

    def make_head_icon(self, skin_url, wait=False, size=LARGE_HEAD_SIZE):
        # drawn once ever, then read back from the heads folder
        head_file = get_head_file(skin_url)
        try:
            with Image.open(head_file) as stored:
                return stored.convert("RGBA").resize((size, size), Image.LANCZOS)
        except (OSError, ValueError):
            pass
        skin_file = os.path.join(CACHE_FOLDER, skin_url.rsplit("/", 1)[-1] + ".png")
        if self.defer_heads and not wait and not os.path.exists(skin_file):
            # no waiting on Mojang: a blank now, load_late_heads paints it later
            with self.late_lock:
                key = (skin_url, size)
                if key not in self.late_heads:
                    blank = Image.new("RGBA", (size, size), (0, 0, 0, 0))
                    blank.info["late"] = True
                    self.late_heads[key] = blank
                return self.late_heads[key]
        head = render_head(self.load_skin(skin_url), size)
        if size < LARGE_HEAD_SIZE:
            return head  # leave the disk slot for a full-size picture
        try:
            os.makedirs(HEADS_FOLDER, exist_ok=True)
            picture = io.BytesIO()
            head.save(picture, "PNG", optimize=True)
            save_file(head_file, picture.getvalue())
        except OSError:
            pass                        # can't save: still shown, just drawn again next time
        return head

    def make_model_icon(self, item_model, item):
        namespace, name = split_namespace(item_model)
        if namespace == "minecraft" and name in CHEST_TEXTURES:
            return self.make_chest_icon(CHEST_TEXTURES[name])   # chests have no block model
        definition = self.read_json(item_model, "items") or {}
        node = definition.get("model") or {}
        if namespace == "minecraft":
            default = node.get("on_false", node)
            if default.get("type") == "minecraft:special":
                return self.make_special_icon(default["model"])
            if name.endswith("_bed") and node.get("type") == "minecraft:composite":
                bed = self.make_bed_icon(name)
                if bed is not None:
                    return bed

        parents = {}
        textures = self.get_model_textures(item_model, node, parents)
        if not textures:
            return None

        colors = []
        if namespace == "minecraft":
            for source in node.get("tints", []):
                if source["type"] == "minecraft:grass":
                    colors.append(0x7CBD6B)   # grass colormap at temperature .5 and rainfall 1
                else:
                    colors.append(source.get("value", source.get("default")))

        if "layer0" in textures:
            image = None
            for index in range(5):
                slot = f"layer{index}"
                if slot not in textures:
                    continue
                layer = self.load_texture(textures[slot])
                if layer is None:
                    continue
                if index == 0 and item["item_id"] in LEATHER_ARMOUR_IDS and "leather" in item_model:
                    layer = tint(layer, item["leather_color"] or DEFAULT_LEATHER_COLOR)
                elif index < len(colors) and colors[index] is not None:
                    layer = tint(layer, colors[index])
                if image is None:
                    image = layer
                else:
                    if layer.size != image.size:
                        layer = layer.resize(image.size, Image.NEAREST)
                    image.alpha_composite(layer)
            return image

        if namespace == "minecraft":
            for parent in ("slab", "stairs", "fence_inventory", "wall_inventory", "template_fence_gate"):
                if "block/" + parent in parents:
                    shape = self.make_shape_icon(parent, parents["block/" + parent], textures)
                    if shape is not None:
                        return shape

        color = colors[0] if colors else None
        block = self.make_block_icon(textures, color)
        if block is not None:
            return block

        # anything else 3D: try the usual face names, then anything at all
        for face in ("all", "side", "front", "top", "particle"):
            if face in textures:
                image = self.load_texture(textures[face])
                if image is not None:
                    return image
        for texture in textures.values():
            image = self.load_texture(texture)
            if image is not None:
                return image
        return None

    def make_block_icon(self, textures, color=None):
        # top and side pictures from the model's texture names; None if it isn't a plain block
        top = self.load_first_texture(textures, ("top", "end", "up", "all"))
        front = self.load_first_texture(textures, ("front", "north", "south", "side", "all"))
        side = self.load_first_texture(textures, ("side", "east", "west", "all"))
        if "glass" in textures and "beacon" in textures:
            # beacon: obsidian base and the glowing core inside a glass shell
            glass = self.load_texture(textures["glass"])
            core = self.load_texture(textures["beacon"])
            base = self.load_texture(textures.get("obsidian", ""))
            if glass is None or core is None:
                return None
            boxes = []
            if base is not None:
                boxes.append(((-0.75, -1, -0.75), (0.75, -0.625, 0.75), base, base, base))
            boxes.append(((-0.625, -0.625, -0.625), (0.625, 0.75, 0.625), core, core, core))
            boxes.append(((-1, -1, -1), (1, 1, 1), glass, glass, glass))
            return render_block(boxes, ICON_SIZE)
        if top is None or front is None or side is None:
            return None
        if color is not None:
            top = tint(top, color)
            overlay = self.load_texture(textures["overlay"]) if "overlay" in textures else None
            if overlay is None:
                front = tint(front, color)
                side = tint(side, color)
            else:
                overlay = tint(overlay, color)
                front.alpha_composite(overlay)
                side.alpha_composite(overlay)
        return render_block([((-1, -1, -1), (1, 1, 1), top, front, side)], ICON_SIZE)

    def make_shape_icon(self, name, model, textures):
        side = self.load_first_texture(textures, ("side", "texture", "wall"))
        top = self.load_first_texture(textures, ("top",)) or side
        if side is None:
            return None

        def cut(image, x, y, width, height):
            unit = image.width / 16
            x = max(0, min(x, 16 - width))
            bounds = []
            for coordinate in (x, y, x + width, y + height):
                bounds.append(round(coordinate * unit))
            return image.crop(tuple(bounds))

        boxes = []
        for part in model["elements"]:
            x, y, z = part["from"]
            right, up, back = part["to"]
            # Turn the stairs so both steps are visible
            if name == "stairs":
                x, right = 16 - right, 16 - x
            low = (x / 8 - 1, y / 8 - 1, z / 8 - 1)
            high = (right / 8 - 1, up / 8 - 1, back / 8 - 1)
            width, height, depth = right - x, up - y, back - z
            boxes.append((low, high, cut(top, x, max(0, z), width, depth),
                          cut(side, x, 16 - up, width, height), cut(side, z, 16 - up, depth, height)))
        boxes.sort(key=get_box_depth)
        return render_block(boxes, ICON_SIZE)

    def make_bed_icon(self, name):
        boxes = []
        for part, z in (("head", -1), ("foot", 0)):
            base = "block/" + name + "_" + part
            top = self.load_texture(base + "_up")
            side = self.load_texture(base + "_east")
            front = self.load_texture("block/bed_head_north" if part == "head" else base + "_south")
            if not top or not side or not front:
                return None
            unit = side.width // 16
            leg = side.crop((0, 13 * unit, 3 * unit, 16 * unit))
            end = -1 if part == "head" else 0.8125
            for x in (-0.5, 0.3125):
                boxes.append(((x, -0.3, end), (x + 0.1875, -0.1125, end + 0.1875), leg, leg, leg))
            strip = (0, 7 * unit, 16 * unit, 13 * unit)
            boxes.append(((-0.5, -0.1125, z), (0.5, 0.2625, z + 1), top, front.crop(strip), side.crop(strip)))
        return render_block(boxes, ICON_SIZE)

    def make_special_icon(self, model):
        kind = model["type"].removeprefix("minecraft:")
        texture = model.get("texture", "").removeprefix("minecraft:")
        if kind == "chest":
            return self.make_chest_icon("entity/chest/" + texture)
        if kind in ("head", "player_head"):
            skins = {"player": "player/wide/steve", "creeper": "creeper/creeper",
                     "skeleton": "skeleton/skeleton", "wither_skeleton": "skeleton/wither_skeleton",
                     "zombie": "zombie/zombie"}
            path = skins.get(model.get("kind", "player"))
            if path:
                skin = self.load_texture("entity/" + path)
                if skin is not None:
                    return render_head(skin.resize((64, 64), Image.NEAREST), ICON_SIZE)
            return None
        paths = {
            "shulker_box": "shulker/" + texture,
            "banner": "banner/banner_base",
            "shield": "shield/shield_base_nopattern",
            "conduit": "conduit/base",
        }
        if kind not in paths:
            return None
        sheet = self.load_texture("entity/" + paths[kind])
        if sheet is None:
            return None
        unit = sheet.width // (32 if kind == "conduit" else 64)

        def cut(x, y, width, height):
            return sheet.crop((x * unit, y * unit, (x + width) * unit, (y + height) * unit))

        if kind == "banner":
            cloth = tint(cut(1, 1, 20, 40), BANNER_COLORS[model["color"]])
            image = Image.new("RGBA", (42 * unit, 42 * unit))
            image.alpha_composite(cloth, (11 * unit, 2 * unit))
            image.alpha_composite(cut(2, 44, 20, 2), (11 * unit, 0))
            return image
        if kind == "shield":
            image = Image.new("RGBA", (24 * unit, 24 * unit))
            image.alpha_composite(cut(1, 1, 12, 22), (6 * unit, unit))
            return image
        if kind == "conduit":
            top, front, side = cut(6, 0, 6, 6), cut(6, 6, 6, 6), cut(0, 6, 6, 6)
        else:
            top = cut(16, 0, 16, 16)

            def panel(x):
                # The lid overlaps the bottom shell by four pixels
                face = Image.new("RGBA", (16 * unit, 16 * unit))
                face.paste(cut(x, 44, 16, 8), (0, 8 * unit))
                face.alpha_composite(cut(x, 16, 16, 12))
                return face

            front, side = panel(16), panel(0)
        return render_block([((-1, -1, -1), (1, 1, 1), top, front, side)], ICON_SIZE)

    def make_chest_icon(self, texture_name):
        # chests are drawn from their mob-style texture sheet: base, lid and the little lock
        data = self.read_file(texture_name, "textures", "png")
        if data is None:
            return None
        sheet = Image.open(io.BytesIO(data)).convert("RGBA")
        unit = sheet.width // 64

        def cut(left, top, right, bottom):
            # the sheet is stored upside down since 1.15
            part = sheet.crop((left * unit, top * unit, right * unit, bottom * unit))
            return part.transpose(Image.FLIP_TOP_BOTTOM)

        boxes = [
            ((-0.875, -1, -0.875), (0.875, 0.25, 0.875), cut(14, 19, 28, 33), cut(14, 33, 28, 43), cut(0, 33, 14, 43)),
            ((-0.875, 0.25, -0.875), (0.875, 0.875, 0.875), cut(28, 0, 42, 14), cut(14, 14, 28, 19), cut(0, 14, 14, 19)),
            ((-0.125, -0.125, 0.875), (0.125, 0.375, 1), cut(1, 0, 3, 1), cut(1, 1, 3, 5), cut(0, 1, 1, 5)),
        ]
        return render_block(boxes, ICON_SIZE)

    def load_first_texture(self, textures, names):
        for name in names:
            if name in textures:
                image = self.load_texture(textures[name])
                if image is not None:
                    return image
        return None

    # ---------- finding the right files ----------

    def get_modern_name(self, item_id, damage):
        name = LEGACY_ITEMS.get(f"{item_id}:{damage}") or LEGACY_ITEMS.get(f"{item_id}:0")
        if name is None:
            return None
        return RENAMED_ITEMS.get(name, name)

    def get_model_textures(self, item_model, node=None, parents=None):
        if node is None:
            definition = self.read_json(item_model, "items") or {}
            node = definition.get("model")
        model_name = find_model_name(node)
        if parents is None:
            parents = {}
        if model_name is None:
            return None

        # Models can have a "parent" model; textures from the child win
        textures = {}
        while model_name and model_name.removeprefix("minecraft:") not in parents:
            model = self.read_json(model_name, "models")
            if model is None:
                break
            parents[model_name.removeprefix("minecraft:")] = model
            for slot, texture in (model.get("textures") or {}).items():
                if isinstance(texture, dict):
                    texture = texture.get("sprite")
                textures.setdefault(slot, texture)
            model_name = model.get("parent")

        # "#all" means "use whatever 'all' points to"
        for slot, texture in textures.items():
            seen = 0
            while isinstance(texture, str) and texture.startswith("#") and seen < 10:
                texture = textures.get(texture[1:])
                seen += 1
            textures[slot] = texture
        resolved = {}
        for candidate_slot, texture_path in textures.items():
            if isinstance(texture_path, str) and not texture_path.startswith("#"):
                resolved[candidate_slot] = texture_path
        return resolved

    def read_file(self, namespaced_name, folder, extension):
        # "hypixel_skyblock:item/x" -> assets/hypixel_skyblock/<folder>/item/x.<extension>
        namespace, path = split_namespace(namespaced_name)
        file_path = f"assets/{namespace}/{folder}/{path}.{extension}"
        # Hypixel's pack first (it can also replace some vanilla files), then Minecraft
        for source in (self.hypixel_pack, self.minecraft):
            if source is None:
                continue
            try:
                return source.read(file_path)
            except KeyError:
                continue
        return None

    def read_json(self, namespaced_name, folder):
        # parsed once per pack pair; callers only read the result, so it's shared
        sources = (self.hypixel_pack, self.minecraft)
        cache = self.json_cache
        if cache is None or cache[0][0] is not sources[0] or cache[0][1] is not sources[1]:
            cache = (sources, {})
            self.json_cache = cache          # a pack loaded or closed: start over
        key = (folder, namespaced_name)
        if key in cache[1]:
            return cache[1][key]
        data = self.read_file(namespaced_name, folder, "json")
        parsed = json.loads(data) if data else None
        cache[1][key] = parsed
        return parsed

    def load_texture(self, texture_name):
        data = self.read_file(texture_name, "textures", "png")
        if data is None:
            return None
        image = Image.open(io.BytesIO(data)).convert("RGBA")
        width = image.width
        return image.crop((0, 0, width, width))   # animated textures are tall strips: keep frame 1

    def load_late_heads(self):
        # Download and draw every head handed out blank so far.
        # Returns [(blank, head)]; slow, so call it from a background thread.
        with self.late_lock:
            late, self.late_heads = self.late_heads, {}
        if not late:
            return []
        skins = []
        for head_url, head_size in late:
            skins.append({"skin_url": head_url})
        self.prefetch_skins(skins)
        done = []
        for (url, size), blank in late.items():
            try:
                done.append((blank, self.make_head_icon(url, wait=True, size=size)))
            except Exception:
                pass                    # skin gone from Mojang's server: stays blank
        return done

    def prefetch_skins(self, items):
        # Download every head skin these items need, many at once (first time only).
        # One at a time, 180 accessory heads took ~80 s; in parallel it's a few seconds.
        os.makedirs(CACHE_FOLDER, exist_ok=True)
        # a stored head doesn't need its skin at all
        missing = set()
        for current_item in items:
            if (current_item.get("skin_url")
                    and not os.path.exists(get_head_file(current_item["skin_url"]))
                    and not os.path.exists(os.path.join(CACHE_FOLDER, current_item["skin_url"].rsplit("/", 1)[-1] + ".png"))):
                missing.add(current_item["skin_url"])
        if not missing:
            return

        def save_skin(url, content):
            try:
                save_file(os.path.join(CACHE_FOLDER, url.rsplit("/", 1)[-1] + ".png"), content)
            except OSError:
                pass                       # load_skin tries again later; worst case no picture

        urls = []
        for skin_url in missing:
            urls.append(skin_url.replace("http://", "https://"))
        download_all(urls, save_skin)

    def load_skin(self, skin_url):
        os.makedirs(CACHE_FOLDER, exist_ok=True)
        cache_file = os.path.join(CACHE_FOLDER, skin_url.rsplit("/", 1)[-1] + ".png")

        if not os.path.exists(cache_file):
            save_file(cache_file, download(skin_url.replace("http://", "https://"), QUICK_TIMEOUT))

        return Image.open(cache_file).convert("RGBA")


def save_file(path, data):
    # temp name first, then swapped in: the head builder and the app never read half a file
    temp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(temp, "wb") as file:
        file.write(data)
    try:
        os.replace(temp, path)
    except OSError:
        os.remove(temp)                 # the other process is reading it: its copy is the same
        if not os.path.exists(path):
            raise


def get_head_file(skin_url):
    # skin url -> heads/<texture hash>.png
    texture = skin_url.rsplit("/", 1)[-1]
    if texture in REDRAWN_HEADS:
        texture += "_2"
    return os.path.join(HEADS_FOLDER, texture + ".png")


def split_namespace(name):
    # "hypixel_skyblock:item/x" -> ("hypixel_skyblock", "item/x"); no namespace means minecraft
    if ":" in name:
        namespace, path = name.split(":", 1)
        return namespace, path
    return "minecraft", name


def find_model_name(node):
    # Item definitions can branch (e.g. 'is the bow being pulled?').
    # We always want the plain, default look, so we follow the fallback paths.
    if not isinstance(node, dict):
        return None
    node_type = str(node.get("type", "")).replace("minecraft:", "")
    if node_type == "model":
        return node.get("model")
    if node_type == "special":
        return None   # drawn by code in the game (like player heads), not from a picture

    for key in ("fallback", "on_false", "on_true"):
        if isinstance(node.get(key), dict):
            found = find_model_name(node[key])
            if found:
                return found

    # "composite" lists models directly; "select"/"range_dispatch" wrap them in {"model": ...}
    for case in node.get("models") or node.get("cases") or node.get("entries") or []:
        if not isinstance(case, dict):
            continue
        found = find_model_name(case if "type" in case else case.get("model"))
        if found:
            return found
    return None


def tint(image, color):
    # Multiply each pixel by the dye colour, like Minecraft does for leather
    red, green, blue = (color >> 16) & 255, (color >> 8) & 255, color & 255
    r, g, b, a = image.split()

    def tint_red(value):
        return value * red // 255

    r = r.point(tint_red)

    def tint_green(value):
        return value * green // 255

    g = g.point(tint_green)

    def tint_blue(value):
        return value * blue // 255

    b = b.point(tint_blue)
    return Image.merge("RGBA", (r, g, b, a))

# ---------- 3D heads ----------
# A head is an 8x8x8 cube. We see its top, its face and its left side (on our right),
# turned 45 degrees and tipped forward, like SkyCrypt's heads.

HEAD_YAW = -45     # degrees around the up axis: the face turns to our left
HEAD_PITCH = 30    # degrees forward: shows the top
HEAD_SHADE = {"top": 1.0, "front": 0.86, "side": 0.68}   # light from above

# each face: (name, base layer spot on the skin, corner, u edge, v edge) in a cube of size 1
# per face: brightness lookup for Image.point (red, green, blue darkened, alpha kept)
SHADE_TABLES = {}
for name, shade in HEAD_SHADE.items():
    shades = []
    for value in range(256):
        shades.append(round(value * shade))
    SHADE_TABLES[name] = shades * 3 + list(range(256))

HEAD_FACES = [
    ("top",   (8, 0),  (-1, 1, -1), (2, 0, 0),  (0, 0, 2)),
    ("front", (8, 8),  (-1, 1, 1),  (2, 0, 0),  (0, -2, 0)),
    ("side",  (16, 8), (1, 1, 1),   (0, 0, -2), (0, -2, 0)),
]


def project(point):
    # 3D point -> 2D screen spot (x right, y down)
    x, y, z = point
    yaw, pitch = math.radians(HEAD_YAW), math.radians(HEAD_PITCH)
    x2 = x * math.cos(yaw) + z * math.sin(yaw)
    z2 = -x * math.sin(yaw) + z * math.cos(yaw)
    y2 = y * math.cos(pitch) - z2 * math.sin(pitch)
    return x2, -y2


def paste_face(picture, face, origin, u_end, v_end):
    # one square texture stretched onto a flat 3D face (origin = its top-left corner on screen)
    big = picture.width
    texels = face.width
    ax, ay = (u_end[0] - origin[0]) / texels, (u_end[1] - origin[1]) / texels
    bx, by = (v_end[0] - origin[0]) / face.height, (v_end[1] - origin[1]) / face.height
    det = ax * by - bx * ay
    if abs(det) < 1e-9:
        return
    # Pillow wants the reverse: screen pixel -> texel
    ia, ib, id_, ie = by / det, -bx / det, -ay / det, ax / det
    # only the face's own box, not the whole picture
    xs = [origin[0], u_end[0], v_end[0], u_end[0] + v_end[0] - origin[0]]
    ys = [origin[1], u_end[1], v_end[1], u_end[1] + v_end[1] - origin[1]]
    box_x, box_y = max(0, math.floor(min(xs))), max(0, math.floor(min(ys)))
    box_w, box_h = min(big, math.ceil(max(xs))) - box_x, min(big, math.ceil(max(ys))) - box_y
    if box_w <= 0 or box_h <= 0:
        return
    ox, oy = origin[0] - box_x, origin[1] - box_y
    data = (ia, ib, -(ia * ox + ib * oy), id_, ie, -(id_ * ox + ie * oy))
    layer = face.transform((box_w, box_h), Image.AFFINE, data, resample=Image.NEAREST)
    picture.alpha_composite(layer, (box_x, box_y))


# item name -> its texture sheet
BANNER_COLORS = {
    "white": 0xF9FFFE, "orange": 0xF9801D, "magenta": 0xC74EBD, "light_blue": 0x3AB3DA,
    "yellow": 0xFED83D, "lime": 0x80C71F, "pink": 0xF38BAA, "gray": 0x474F52,
    "light_gray": 0x9D9D97, "cyan": 0x169C9C, "purple": 0x8932B8, "blue": 0x3C44AA,
    "brown": 0x835432, "green": 0x5E7C16, "red": 0xB02E26, "black": 0x1D1D21,
}

CHEST_TEXTURES = {
    "chest": "minecraft:entity/chest/normal",
    "trapped_chest": "minecraft:entity/chest/trapped",
    "ender_chest": "minecraft:entity/chest/ender",
}


def render_block(boxes, size, supersample=4):
    # Blocks as an inventory-style cube. boxes: (low corner, high corner, top, front, side pictures),
    # drawn in order, in a cube from -1 to 1
    big = size * supersample
    corners = []
    for cube_x in (-1, 1):
        for cube_y in (-1, 1):
            for z in (-1, 1):
                corners.append(project((cube_x, cube_y, z)))
    x_coords = []
    for corner_point in corners:
        x_coords.append(corner_point[0])
    left, right = min(x_coords), max(x_coords)
    y_coords = []
    for corner_point in corners:
        y_coords.append(corner_point[1])
    top, bottom = min(y_coords), max(y_coords)
    scale = big * 0.94 / max(right - left, bottom - top)
    middle_x, middle_y = (left + right) / 2, (top + bottom) / 2

    def to_screen(point):
        x, y = project(point)
        return ((x - middle_x) * scale + big / 2, (y - middle_y) * scale + big / 2)

    picture = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    for (x0, y0, z0), (x1, y1, z1), top_face, front_face, side_face in boxes:
        faces = [
            ("top", top_face, (x0, y1, z0), (x1, y1, z0), (x0, y1, z1)),
            ("front", front_face, (x0, y1, z1), (x1, y1, z1), (x0, y0, z1)),
            ("side", side_face, (x1, y1, z1), (x1, y1, z0), (x1, y0, z1)),
        ]
        for name, face, corner, u_corner, v_corner in faces:
            face = face.convert("RGBA").point(SHADE_TABLES[name])
            paste_face(picture, face, to_screen(corner), to_screen(u_corner), to_screen(v_corner))
    return picture.resize((size, size), Image.LANCZOS)


def render_head(skin, size=HEAD_ICON_SIZE, supersample=4):
    # A skin's head as a small 3D cube picture (size x size), hat layer included.
    # Each face is one affine stretch of its 8x8 square, not 64 little polygons.
    skin = skin.convert("RGBA")
    big = size * supersample
    # old 64 x 32 skins with a hat layer solid all over: Minecraft leaves that hat off (Blaze pet)
    layers = [(1.0, 0), (1.125, 32)]                      # head, then the hat over it
    if skin.height == LEGACY_SKIN_HEIGHT and skin.crop(HAT_AREA).getextrema()[3][0] == OPAQUE:
        layers = [(1.0, 0)]
    # the hat layer sits a little outside the head (9/8 as big), so it sets the picture's size
    corners = []
    for cube_x in (-1, 1):
        for cube_y in (-1, 1):
            for z in (-1, 1):
                corners.append(project((cube_x * 1.125, cube_y * 1.125, z * 1.125)))
    x_coords = []
    for corner_point in corners:
        x_coords.append(corner_point[0])
    left, right = min(x_coords), max(x_coords)
    y_coords = []
    for corner_point in corners:
        y_coords.append(corner_point[1])
    top, bottom = min(y_coords), max(y_coords)
    scale = big * 0.94 / max(right - left, bottom - top)
    middle_x, middle_y = (left + right) / 2, (top + bottom) / 2

    def to_screen(point):
        x, y = project(point)
        return ((x - middle_x) * scale + big / 2, (y - middle_y) * scale + big / 2)

    picture = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    for grow, skin_offset in layers:
        for name, (u0, v0), corner, u_edge, v_edge in HEAD_FACES:
            face = skin.crop((u0 + skin_offset, v0, u0 + skin_offset + 8, v0 + 8))
            if not face.getbbox():
                continue                                    # empty hat face
            shade = HEAD_SHADE[name]
            face = face.point(SHADE_TABLES[name])
            # screen spot of texel (u, v) = origin + u * across + v * down
            origin_coords = []
            for axis_index in range(3):
                origin_coords.append(corner[axis_index] * grow)
            origin = to_screen(tuple(origin_coords))
            u_coords = []
            for axis_index in range(3):
                u_coords.append((corner[axis_index] + u_edge[axis_index]) * grow)
            u_end = to_screen(tuple(u_coords))
            v_coords = []
            for axis_index in range(3):
                v_coords.append((corner[axis_index] + v_edge[axis_index]) * grow)
            v_end = to_screen(tuple(v_coords))
            ax, ay = (u_end[0] - origin[0]) / 8, (u_end[1] - origin[1]) / 8
            bx, by = (v_end[0] - origin[0]) / 8, (v_end[1] - origin[1]) / 8
            det = ax * by - bx * ay
            # Pillow wants the reverse: screen pixel -> texel
            ia, ib, id_, ie = by / det, -bx / det, -ay / det, ax / det
            # only the face's own box, not the whole picture
            xs = [origin[0], u_end[0], v_end[0], u_end[0] + v_end[0] - origin[0]]
            ys = [origin[1], u_end[1], v_end[1], u_end[1] + v_end[1] - origin[1]]
            box_x, box_y = max(0, math.floor(min(xs))), max(0, math.floor(min(ys)))
            box_w, box_h = min(big, math.ceil(max(xs))) - box_x, min(big, math.ceil(max(ys))) - box_y
            ox, oy = origin[0] - box_x, origin[1] - box_y
            data = (ia, ib, -(ia * ox + ib * oy), id_, ie, -(id_ * ox + ie * oy))
            layer = face.transform((box_w, box_h), Image.AFFINE, data, resample=Image.NEAREST)
            picture.alpha_composite(layer, (box_x, box_y))
    return picture.resize((size, size), Image.LANCZOS)
