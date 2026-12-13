"""Item pictures for the GUI.

Where the pictures come from, best first:
  1. Hypixel's official SkyBlock pack  - downloaded from Hypixel's API and cached.
     Items name the exact model they use, e.g. "hypixel_skyblock:item/.../bone_necklace".
     Used under the Hypixel SkyBlock Resource Pack License (free, Hypixel-related apps).
  2. Player heads  - the head's skin is downloaded and we cut out the face
  3. Vanilla Minecraft - read from the user's OWN Minecraft install (never copied here)
     Old item number (276) -> modern name (diamond_sword) -> model -> texture
     Leather armour is tinted with its dye colour.
If anything is missing we return None and the GUI just shows the name.
"""

import io
import json
import os
import zipfile

import httpx
from PIL import Image


# Where Minecraft 26.2 lives on this PC (Prism Launcher). We'll move this to a
# Settings page later so other users can pick their own.
MINECRAFT_JAR = os.path.join(
    os.environ.get("APPDATA", ""),
    "PrismLauncher", "libraries", "com", "mojang", "minecraft", "26.2",
    "minecraft-26.2-client.jar",
)

HYPIXEL_PACKS_URL = "https://api.hypixel.net/v2/resources/packs"   # no API key needed

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_FOLDER = os.path.join(HERE, "texture_cache")   # downloaded skins + Hypixel's pack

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
}

with open(os.path.join(HERE, "legacy_items.json"), encoding="utf-8") as file:
    LEGACY_ITEMS = json.load(file)["items"]   # "276:0" -> "diamond_sword"


class TextureLoader:

    def __init__(self, jar_path=MINECRAFT_JAR):
        self.minecraft = zipfile.ZipFile(jar_path) if os.path.exists(jar_path) else None
        self.hypixel_pack = None
        self.tried_hypixel_pack = False
        self.icons = {}   # already-made icons, so each item is only built once

    # ---------- setup ----------

    def prepare(self, on_status=None):
        """Get Hypixel's pack ready. Slow the first time (download), so call it
        from a background thread. on_status(text) is used to show progress."""
        if self.tried_hypixel_pack:
            return
        self.tried_hypixel_pack = True
        try:
            pack_file = self.get_hypixel_pack_file(on_status)
            if pack_file:
                self.hypixel_pack = zipfile.ZipFile(pack_file)
        except Exception:
            self.hypixel_pack = None    # no pack: we still have vanilla + heads

    def get_hypixel_pack_file(self, on_status):
        os.makedirs(CACHE_FOLDER, exist_ok=True)
        try:
            response = httpx.get(HYPIXEL_PACKS_URL, timeout=15)
            response.raise_for_status()
            pack = next(p for p in response.json()["packs"] if p["id"] == "SkyBlock")
            # the newest Minecraft version has the highest pack format
            version = max(pack["versions"], key=lambda v: v["packFormat"])
            file_name = f"hypixel_skyblock_{pack['deployId']}_{version['packFormat']}.zip"
            pack_file = os.path.join(CACHE_FOLDER, file_name)

            if not os.path.exists(pack_file):
                if on_status:
                    on_status("Downloading Hypixel's texture pack (first time only)...")
                download = httpx.get(version["url"], timeout=120)
                download.raise_for_status()
                with open(pack_file, "wb") as file:
                    file.write(download.content)
            return pack_file

        except (httpx.HTTPError, KeyError, StopIteration, ValueError):
            # Offline? Use the newest pack we downloaded before, if any
            saved = [name for name in os.listdir(CACHE_FOLDER) if name.startswith("hypixel_skyblock_")]
            if not saved:
                return None
            newest = max(saved, key=lambda name: os.path.getmtime(os.path.join(CACHE_FOLDER, name)))
            return os.path.join(CACHE_FOLDER, newest)

    # ---------- icons ----------

    def get_item_icon(self, item):
        """Return a 32x32 picture for an item from gear.py, or None."""
        if item.get("item_id") is None:
            return None

        key = (item["item_model"], item["item_id"], item["damage"],
               item["skin_url"], item["leather_color"])
        if key not in self.icons:
            try:
                self.icons[key] = self.make_icon(item)
            except Exception:
                self.icons[key] = None   # a broken picture should never crash the app
        return self.icons[key]

    def make_icon(self, item):
        image = None
        item_model = item["item_model"]

        # 1. Hypixel's own model for this item
        if item_model and not item_model.startswith("minecraft:"):
            image = self.make_model_icon(item_model, item)
        # 2. Player head skin
        if image is None and item["skin_url"]:
            image = self.make_head_icon(item["skin_url"])
        # 3. Vanilla Minecraft
        if image is None and item_model:
            image = self.make_model_icon(item_model, item)
        if image is None:
            name = self.get_modern_name(item["item_id"], item["damage"])
            if name:
                image = self.make_model_icon(f"minecraft:{name}", item)

        if image is None:
            return None
        # NEAREST keeps the pixel-art look instead of blurring it
        return image.resize((ICON_SIZE, ICON_SIZE), Image.NEAREST)

    def make_head_icon(self, skin_url):
        skin = self.load_skin(skin_url)
        face = skin.crop((8, 8, 16, 16))     # the face on a Minecraft skin
        hat = skin.crop((40, 8, 48, 16))     # the hat/second layer over it
        face.alpha_composite(hat)
        return face

    def make_model_icon(self, item_model, item):
        textures = self.get_model_textures(item_model)
        if not textures:
            return None

        # Normal items use layer0 (+ layer1 on top). Blocks use one of their faces.
        if "layer0" in textures:
            image = self.load_texture(textures["layer0"])
            if image is None:
                return None
            if item["item_id"] in LEATHER_ARMOUR_IDS and "leather" in item_model:
                image = tint(image, item["leather_color"] or DEFAULT_LEATHER_COLOR)
            if "layer1" in textures:
                overlay = self.load_texture(textures["layer1"])
                if overlay is not None and overlay.size == image.size:
                    image.alpha_composite(overlay)
            return image

        # 3D models: try the usual face names, then anything at all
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

    # ---------- finding the right files ----------

    def get_modern_name(self, item_id, damage):
        name = LEGACY_ITEMS.get(f"{item_id}:{damage}") or LEGACY_ITEMS.get(f"{item_id}:0")
        if name is None:
            return None
        return RENAMED_ITEMS.get(name, name)

    def get_model_textures(self, item_model):
        definition = self.read_json(item_model, "items")
        if definition is None:
            return None

        model_name = find_model_name(definition.get("model"))
        if model_name is None:
            return None

        # Models can have a "parent" model; textures from the child win
        textures = {}
        while model_name:
            model = self.read_json(model_name, "models")
            if model is None:
                break
            for slot, texture in (model.get("textures") or {}).items():
                textures.setdefault(slot, texture)
            model_name = model.get("parent")

        # "#all" means "use whatever 'all' points to"
        for slot, texture in textures.items():
            seen = 0
            while isinstance(texture, str) and texture.startswith("#") and seen < 10:
                texture = textures.get(texture[1:])
                seen += 1
            textures[slot] = texture
        return {slot: texture for slot, texture in textures.items()
                if isinstance(texture, str) and not texture.startswith("#")}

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
        data = self.read_file(namespaced_name, folder, "json")
        return json.loads(data) if data else None

    def load_texture(self, texture_name):
        data = self.read_file(texture_name, "textures", "png")
        if data is None:
            return None
        image = Image.open(io.BytesIO(data)).convert("RGBA")
        width = image.width
        return image.crop((0, 0, width, width))   # animated textures are tall strips: keep frame 1

    def load_skin(self, skin_url):
        os.makedirs(CACHE_FOLDER, exist_ok=True)
        cache_file = os.path.join(CACHE_FOLDER, skin_url.rsplit("/", 1)[-1] + ".png")

        if not os.path.exists(cache_file):
            response = httpx.get(skin_url.replace("http://", "https://"), timeout=10)
            response.raise_for_status()
            with open(cache_file, "wb") as file:
                file.write(response.content)

        return Image.open(cache_file).convert("RGBA")


def split_namespace(name):
    # "hypixel_skyblock:item/x" -> ("hypixel_skyblock", "item/x"); no namespace means minecraft
    if ":" in name:
        namespace, path = name.split(":", 1)
        return namespace, path
    return "minecraft", name


def find_model_name(node):
    """Item definitions can branch (e.g. 'is the bow being pulled?').
    We always want the plain, default look, so we follow the fallback paths."""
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
    r = r.point(lambda value: value * red // 255)
    g = g.point(lambda value: value * green // 255)
    b = b.point(lambda value: value * blue // 255)
    return Image.merge("RGBA", (r, g, b, a))
