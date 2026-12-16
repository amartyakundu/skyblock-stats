# Item pictures for the GUI.
#
# Where the pictures come from, best first:
#   1. Hypixel's official SkyBlock pack  - downloaded from Hypixel's API and cached.
#      Items name the exact model they use, e.g. "hypixel_skyblock:item/.../bone_necklace".
#      Used under the Hypixel SkyBlock Resource Pack License (free, Hypixel-related apps).
#   2. Player heads  - the head's skin is downloaded and drawn as a small 3D head,
#      then kept in heads/ for good (build_heads.py fills it on the first run)
#   3. Vanilla Minecraft - read from the user's own Minecraft install, or if there isn't one,
#      the item and block pictures are pulled once from Mojang's official download (never in git)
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

import httpx
from PIL import Image, ImageDraw


# Where Minecraft 26.2 lives (Prism Launcher). We'll move this to a
# Settings page later so other users can pick their own.
def find_minecraft_jar():
    home = os.path.expanduser("~")
    launchers = [
        os.path.join(os.environ.get("APPDATA", ""), "PrismLauncher"),                       # Windows
        os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share"),
                     "PrismLauncher"),                                                      # Linux
        os.path.join(home, ".var", "app", "org.prismlauncher.PrismLauncher", "data", "PrismLauncher"),  # Flatpak
        os.path.join(home, "Library", "Application Support", "PrismLauncher"),              # macOS
    ]
    jar = os.path.join("libraries", "com", "mojang", "minecraft", "26.2", "minecraft-26.2-client.jar")
    for launcher in launchers:
        if os.path.exists(os.path.join(launcher, jar)):
            return os.path.join(launcher, jar)
    return os.path.join(launchers[0], jar)    # not found: no vanilla pictures, names instead


MINECRAFT_JAR = find_minecraft_jar()

HYPIXEL_PACKS_URL = "https://api.hypixel.net/v2/resources/packs"   # no API key needed

# No Minecraft install? Get the same version's pictures from Mojang's own servers
MINECRAFT_VERSION = "26.2"
VERSION_MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"

# Pet heads: NEU's item files hold each pet's head skin (MIT licence)
NEU_ITEMS_URL = "https://raw.githubusercontent.com/NotEnoughUpdates/NotEnoughUpdates-REPO/master/items/"
PET_TIER_NUMBERS = {"COMMON": 0, "UNCOMMON": 1, "RARE": 2, "EPIC": 3, "LEGENDARY": 4, "MYTHIC": 5,
                    "DIVINE": 6, "SPECIAL": 7, "VERY_SPECIAL": 8, "ULTIMATE": 9}
HEAD_ICON_SIZE = 64   # 3D heads are drawn this big, the GUI shrinks them

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_FOLDER = os.path.join(HERE, "texture_cache")   # downloaded skins + Hypixel's pack
HEADS_FOLDER = os.path.join(HERE, "heads")            # finished 3D heads, kept for good (not in git: build_heads.py makes them)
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

with open(os.path.join(HERE, "legacy_items.json"), encoding="utf-8") as file:
    LEGACY_ITEMS = json.load(file)["items"]   # "276:0" -> "diamond_sword"


ICON_FOLDERS = ("models/", "items/", "textures/item/", "textures/block/", "textures/entity/",
                "textures/trims/")   # the only parts of a jar/pack icons ever read


def open_slim_zip(path):
    # Open a zip but only remember the files icons need.
    # The Minecraft jar has ~31,700 files (game code etc.) and Python keeps an
    # entry for each one in memory; this keeps ~7,000 of them (about 15 MB less).
    archive = zipfile.ZipFile(path)
    kept = [info for info in archive.filelist
            if info.filename.startswith("assets/")
            and info.filename.split("/", 2)[-1].startswith(ICON_FOLDERS)]
    archive.filelist = kept
    archive.NameToInfo = {info.filename: info for info in kept}
    return archive


class TextureLoader:

    def __init__(self, jar_path=MINECRAFT_JAR):
        self.minecraft = None
        if os.path.exists(jar_path):
            self.minecraft = open_slim_zip(jar_path)
        elif os.path.exists(VANILLA_FILE):
            self.minecraft = open_slim_zip(VANILLA_FILE)     # downloaded on an earlier run
        self.hypixel_pack = None
        self.tried_hypixel_pack = False
        self.icons = {}   # already-made icons, so each item is only built once
        self.pet_heads = None   # NEU file name -> skin url, saved in heads/
        # defer_heads: a head that needs downloading is handed out blank, filled in later
        self.defer_heads = False
        self.late_heads = {}    # skin url -> blank picture handed out
        self.late_lock = threading.Lock()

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
        manifest = httpx.get(VERSION_MANIFEST_URL, timeout=15).json()
        version = next(v for v in manifest["versions"] if v["id"] == MINECRAFT_VERSION)
        client = httpx.get(version["url"], timeout=15).json()["downloads"]["client"]
        if on_status:
            on_status("Downloading Minecraft's item pictures (first time only)...")
        download = httpx.get(client["url"], timeout=180)
        download.raise_for_status()
        if hashlib.sha1(download.content).hexdigest() != client["sha1"]:
            return None     # broken download: try again next launch

        os.makedirs(CACHE_FOLDER, exist_ok=True)
        jar = open_slim_zip(io.BytesIO(download.content))
        temp_file = VANILLA_FILE + ".tmp"
        with zipfile.ZipFile(temp_file, "w", zipfile.ZIP_DEFLATED) as pictures:
            for info in jar.filelist:
                pictures.writestr(info.filename, jar.read(info.filename))
        os.replace(temp_file, VANILLA_FILE)     # only a finished file gets the real name
        return VANILLA_FILE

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
        # Return a 32x32 picture for an item from gear.py, or None.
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

    # ---------- pet icons ----------

    def get_pet_head_files(self, pet_type, tier, skin):
        # NEU file names to try, best first: the skin, this rarity, then other rarities
        files = [f"PET_SKIN_{skin}"] if skin else []
        wanted = PET_TIER_NUMBERS.get(tier, 5)
        order = [wanted] + list(range(wanted - 1, -1, -1)) + list(range(wanted + 1, 10))
        files += [f"{pet_type};{number}" for number in order]
        return files

    def load_pet_heads(self):
        if self.pet_heads is None:
            self.pet_heads = {}
            # the old spot in texture_cache first, so nothing found before is lost
            for path in (os.path.join(CACHE_FOLDER, "pet_heads.json"), PET_HEADS_FILE):
                try:
                    with open(path, encoding="utf-8") as file:
                        self.pet_heads.update(json.load(file))
                except (OSError, ValueError):
                    pass
        return self.pet_heads

    def save_pet_heads(self):
        os.makedirs(HEADS_FOLDER, exist_ok=True)
        save_file(PET_HEADS_FILE, json.dumps(self.pet_heads, indent=1, sort_keys=True).encode("utf-8"))

    def fetch_pet_head(self, file_name):
        # one NEU item file -> the head's skin url (None if the file doesn't exist)
        try:
            response = httpx.get(NEU_ITEMS_URL + file_name.replace(";", "%3B") + ".json", timeout=10)
        except httpx.RequestError:
            return file_name, False         # False = try again next time
        if response.status_code != 200:
            return file_name, None
        match = re.search(r'Value:"([A-Za-z0-9+/=]+)"', response.json().get("nbttag", ""))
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
        wanted = []
        for pet_type, tier, skin in pets:
            for file_name in self.get_pet_head_files(pet_type, tier, skin):
                if heads.get(file_name):
                    break                       # already know a working one
                if file_name not in heads:
                    wanted.append(file_name)
                    break                       # try the best one first
        if not wanted:
            return

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(self.fetch_pet_head, set(wanted)))
        for file_name, url in results:
            if url is not False:
                heads[file_name] = url
        self.save_pet_heads()

        # anything that wasn't found tries its next choice
        if any(url is None for _, url in results):
            self.prepare_pet_heads(pets)

    def get_pet_icon(self, pet_type, tier, skin=None):
        # Return a 3D head picture for a pet, or None.
        key = ("pet", pet_type, tier, skin)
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

    def make_icon(self, item):
        image = None
        item_model = item["item_model"]

        # 1. Hypixel's own model for this item
        if item_model and not item_model.startswith("minecraft:"):
            image = self.make_model_icon(item_model, item)
        # 2. Player head skin: drawn in 3D, already at its final size
        if image is None and item["skin_url"]:
            return self.make_head_icon(item["skin_url"])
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

    def make_head_icon(self, skin_url, wait=False):
        # drawn once ever, then read back from the heads folder
        head_file = get_head_file(skin_url)
        try:
            with Image.open(head_file) as stored:
                return stored.convert("RGBA")
        except (OSError, ValueError):
            pass
        skin_file = os.path.join(CACHE_FOLDER, skin_url.rsplit("/", 1)[-1] + ".png")
        if self.defer_heads and not wait and not os.path.exists(skin_file):
            # no waiting on Mojang: a blank now, load_late_heads paints it later
            with self.late_lock:
                if skin_url not in self.late_heads:
                    blank = Image.new("RGBA", (HEAD_ICON_SIZE, HEAD_ICON_SIZE), (0, 0, 0, 0))
                    blank.info["late"] = True
                    self.late_heads[skin_url] = blank
                return self.late_heads[skin_url]
        head = render_head(self.load_skin(skin_url))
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

        # blocks: drawn as a little 3D cube, like in the game's inventory
        block = self.make_block_icon(textures)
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

    def make_block_icon(self, textures):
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

    def load_late_heads(self):
        # Download and draw every head handed out blank so far.
        # Returns [(blank, head)]; slow, so call it from a background thread.
        with self.late_lock:
            late, self.late_heads = self.late_heads, {}
        if not late:
            return []
        self.prefetch_skins([{"skin_url": url} for url in late])
        done = []
        for url, blank in late.items():
            try:
                done.append((blank, self.make_head_icon(url, wait=True)))
            except Exception:
                pass                    # skin gone from Mojang's server: stays blank
        return done

    def prefetch_skins(self, items):
        # Download every head skin these items need, many at once (first time only).
        # One at a time, 180 accessory heads took ~80 s; in parallel it's a few seconds.
        os.makedirs(CACHE_FOLDER, exist_ok=True)
        # a stored head doesn't need its skin at all
        missing = {item["skin_url"] for item in items if item.get("skin_url")
                   and not os.path.exists(get_head_file(item["skin_url"]))
                   and not os.path.exists(os.path.join(CACHE_FOLDER, item["skin_url"].rsplit("/", 1)[-1] + ".png"))}
        if not missing:
            return

        def download(client, skin_url):
            try:
                response = client.get(skin_url.replace("http://", "https://"))
                response.raise_for_status()
                save_file(os.path.join(CACHE_FOLDER, skin_url.rsplit("/", 1)[-1] + ".png"), response.content)
            except (httpx.HTTPError, OSError):
                pass                       # load_skin tries again later; worst case no picture

        # waiting on the internet doesn't block Python, so threads help here;
        # 8 at once was fastest (16 made Mojang's server drop connections: 60 skins 7.5 s vs 2.3 s)
        workers = min(8, len(missing))
        with httpx.Client(timeout=10) as client, ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(lambda url: download(client, url), missing))

    def load_skin(self, skin_url):
        os.makedirs(CACHE_FOLDER, exist_ok=True)
        cache_file = os.path.join(CACHE_FOLDER, skin_url.rsplit("/", 1)[-1] + ".png")

        if not os.path.exists(cache_file):
            response = httpx.get(skin_url.replace("http://", "https://"), timeout=10)
            response.raise_for_status()
            save_file(cache_file, response.content)

        return Image.open(cache_file).convert("RGBA")


def save_file(path, data):
    # temp name first, then swapped in: the head builder and the app never read half a file
    temp = f"{path}.{os.getpid()}.tmp"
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
    return os.path.join(HEADS_FOLDER, skin_url.rsplit("/", 1)[-1] + ".png")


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
    r = r.point(lambda value: value * red // 255)
    g = g.point(lambda value: value * green // 255)
    b = b.point(lambda value: value * blue // 255)
    return Image.merge("RGBA", (r, g, b, a))

# ---------- 3D heads ----------
# A head is an 8x8x8 cube. We see its top, its face and its left side (on our right),
# turned 45 degrees and tipped forward, like SkyCrypt's heads.

HEAD_YAW = -45     # degrees around the up axis: the face turns to our left
HEAD_PITCH = 30    # degrees forward: shows the top
HEAD_SHADE = {"top": 1.0, "front": 0.86, "side": 0.68}   # light from above

# each face: (name, base layer spot on the skin, corner, u edge, v edge) in a cube of size 1
# per face: brightness lookup for Image.point (red, green, blue darkened, alpha kept)
SHADE_TABLES = {name: [round(value * shade) for value in range(256)] * 3 + list(range(256))
                for name, shade in HEAD_SHADE.items()}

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
CHEST_TEXTURES = {
    "chest": "minecraft:entity/chest/normal",
    "trapped_chest": "minecraft:entity/chest/trapped",
    "ender_chest": "minecraft:entity/chest/ender",
}


def render_block(boxes, size, supersample=4):
    # Blocks as an inventory-style cube. boxes: (low corner, high corner, top, front, side pictures),
    # drawn in order, in a cube from -1 to 1
    big = size * supersample
    corners = [project((x, y, z)) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    left, right = min(c[0] for c in corners), max(c[0] for c in corners)
    top, bottom = min(c[1] for c in corners), max(c[1] for c in corners)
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
    # the hat layer sits a little outside the head (9/8 as big), so it sets the picture's size
    corners = [project((x * 1.125, y * 1.125, z * 1.125)) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    left, right = min(c[0] for c in corners), max(c[0] for c in corners)
    top, bottom = min(c[1] for c in corners), max(c[1] for c in corners)
    scale = big * 0.94 / max(right - left, bottom - top)
    middle_x, middle_y = (left + right) / 2, (top + bottom) / 2

    def to_screen(point):
        x, y = project(point)
        return ((x - middle_x) * scale + big / 2, (y - middle_y) * scale + big / 2)

    picture = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    for grow, skin_offset in ((1.0, 0), (1.125, 32)):     # head, then the hat over it
        for name, (u0, v0), corner, u_edge, v_edge in HEAD_FACES:
            face = skin.crop((u0 + skin_offset, v0, u0 + skin_offset + 8, v0 + 8))
            if not face.getbbox():
                continue                                    # empty hat face
            shade = HEAD_SHADE[name]
            face = face.point(SHADE_TABLES[name])
            # screen spot of texel (u, v) = origin + u * across + v * down
            origin = to_screen(tuple(corner[i] * grow for i in range(3)))
            u_end = to_screen(tuple((corner[i] + u_edge[i]) * grow for i in range(3)))
            v_end = to_screen(tuple((corner[i] + v_edge[i]) * grow for i in range(3)))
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