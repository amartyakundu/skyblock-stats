from sizes import FONT_BIG, FONT_BODY, FONT_HERO, FONT_LARGE, FONT_MEDIUM, FONT_SMALL, FONT_STAT, FONT_TINY, FONT_TITLE
from collection_tiers import get_collections
from minions import get_minions, load_minions
from inventory import get_slots
from loadouts import get_loadouts
from skill_trees import load_trees
from mining import get_mining_gear, get_picture_ids
import io
import time
import webbrowser
from PIL import Image, ImageDraw, ImageChops
from PySide6.QtWidgets import QLineEdit
from startscreen import blend
from accessories import get_resource_display
from api import (InvalidUsernameError, RequestError, get_skin_info, is_stale, load_forge_prices, load_market_prices,
                 forget_auctions, load_garden, load_museum, load_skyblock_data, search_auctions)
from bits import filter_and_sort as filter_bits, get_bits_rows, load_shop as load_bits_shop
from crafting import compare_craft_and_buy, get_skin_url, search_items, is_currency, get_lower_tiers
from forge import (filter_and_sort, format_duration, get_forge_count, get_forge_profits,
                   get_player_forge_info, load_recipes, parse_coins)
from items import get_bazaar_id, get_pet_parts
from formatting import format_money, format_level
from Main import get_selected_profile, get_profile_data, get_player_profiles, find_profile
from textures import HEAD_ICON_SIZE, LARGE_HEAD_SIZE, TextureLoader, render_head
from banner import skyblock_scene, SCENES, ISLAND_LEFT
from skin_render import SkinModel, DEFAULT_YAW, DEFAULT_PITCH
from storage import (save_last_search, load_last_search, get_saved_age_text,
                     get_profile_choice, save_profile_choice)
from settings import load_settings, get_setting, save_setting
from themes import THEMES, resolve_theme
from rarity import CODES, get_rarity_name
from units import MINUTE, MS_PER_SECOND
# Everything is drawn with the theme's colour names, copied in here by apply_theme
THEME = "dark"


def apply_theme(name):
    # copies one palette into the colour names used everywhere in this file
    global THEME
    THEME = name if name in THEMES else "dark"
    globals().update(THEMES[THEME])



apply_theme(resolve_theme(get_setting(load_settings(), "theme")))
smooth = True
TILE_PICTURES = {}
DONUT_PICTURES = {}
DONUT_STEP = 8                  # donut sizes rounded to this many px, so a resize reuses pictures
DONUT_LIMIT = 8                 # donut pictures kept before the cache starts over
BANNER_MASKS = {}               # (width, height) -> (left fade, rounded corners)
BANNER_MASK_LIMIT = 4
DATA_FILES = {}                 # data files read once a run


def load_data_once(name, load):
    # newer files from update_data only apply from the next start anyway
    if not DATA_FILES.get(name):
        DATA_FILES[name] = load()
    return DATA_FILES[name]

TOOLTIP_BACKGROUND = "#100010"   # Minecraft's tooltip colours
TOOLTIP_BORDER = "#3a1584"
TOOLTIP_BAR = "#5de5bd"         # tooltips stay dark in both themes

# Minecraft colour code for each rarity name (for tooltips), from rarity.py
RARITY_CODES = {get_rarity_name(key): code for key, code in CODES.items()}

ROMAN_TIERS = ["I", "II", "III", "IV", "V"]

# slayer boss heads: skins from NEU's repo (MIT), the *_1_BOSS items
SLAYER_HEADS = {
    "zombie": "1fc0184473fe882d2895ce7cbc8197bd40ff70bf10d3745de97b6c2a9c5fc78f",
    "spider": "cd541541daaff50896cd258bdbdd4cf80c3ba816735726078bfe393927e57f1",
    "wolf": "69d1d3113ec43ac2961dd59f28175fb4718873c6c448dfca8722317d67",
    "enderman": "7a59bb0a7a32965b3d90d8eafa899d1835f424509eadd4e6b709ada50b9cf",
    "blaze": "b78ef2e4cf2c41a2d14bfde9caff10219f5b1bf5b35a49eb51c6467882cb5f0",
    "vampire": "5aa29ea961757dc3c90bfabf302c5abe9d308fb4a7d3864e5788ad2cc9160aa2",
}

# dungeon boss heads, floor 0 (Entrance) to 7. Skins from NEU's repo (MIT): the *_BOSS items,
# the Watcher from its bestiary. Master Mode has the same bosses (floors 1-7).
DUNGEON_BOSS_HEADS = [
    ("skin", "daa8fc8de6417b48d48c80b443cf5326e3d9da4dbe9b25fcd49549d96168fc0"),   # The Watcher
    ("skin", "12716ecbf5b8da00b05f316ec6af61e8bd02805b21eb8e440151468dc656549c"),  # Bonzo
    ("skin", "7de7bbbdf22bfe17980d4e20687e386f11d59ee1db6f8b4762391b79a5ac532d"),  # Scarf
    ("skin", "9971cee8b833a62fc2a612f3503437fdf93cad692d216b8cf90bbb0538c47dd8"),  # The Professor
    ("skin", "8b6a72138d69fbbd2fea3fa251cabd87152e4f1c97e5f986bf685571db3cc0"),    # Thorn
    ("skin", "c1007c5b7114abec734206d4fc613da4f3a0e99f71ff949cedadc99079135a0b"),  # Livid
    ("skin", "fa06cb0c471c1c9bc169af270cd466ea701946776056e472ecdaeb49f0f4a4dc"),  # Sadan
    ("entity", "minecraft:entity/skeleton/wither_skeleton"),                        # Necron (wither skull)
]
BANNER_HEIGHT = 150        # player banner at the top
BANNER_SCENE_ROWS = 50     # scene rows it shows: the scene is blown up to fill the height

# slide-in offsets (pixels) per animation frame, ease-out
SLIDE_STEPS = [70, 54, 41, 30, 21, 14, 9, 5, 3, 1, 0]   # ease-out, ~180 ms

# hidden pages sit this far left: outside the window, so they cost nothing to keep
OFFSCREEN_X = -20000

# Minecraft's colour codes: "§6" means gold text, "§l" means bold, "§r" resets
MINECRAFT_COLORS = {
    "0": "#000000", "1": "#0000aa", "2": "#00aa00", "3": "#00aaaa",
    "4": "#aa0000", "5": "#aa00aa", "6": "#ffaa00", "7": "#aaaaaa",
    "8": "#555555", "9": "#5555ff", "a": "#55ff55", "b": "#55ffff",
    "c": "#ff5555", "d": "#ff55ff", "e": "#ffff55", "f": "#ffffff",
}


def card_color(code, default=None):
    # colour for a "§x" code drawn straight on a card (not inside a dark tooltip)
    if code == "f":
        return TEXT             # white = normal text colour, so theme switches round-trip
    if code in CARD_CODES:
        return CARD_CODES[code]
    return MINECRAFT_COLORS.get(code, default or TEXT)

# Forge page: option rows (label, setting, [(value, chip text)]) and on/off options
FORGE_CHOICES = [
    ("Buy materials", "buy", [("insta_buy", "Insta-buy"), ("buy_order", "Buy order")]),
    ("Bazaar sale", "sell", [("insta_sell", "Insta-sell"), ("sell_offer", "Sell offer")]),
    ("Sell on", "sell_where", [("bazaar", "Bazaar"), ("ah", "Auction house"), ("both", "Both")]),
    ("Sort by", "sort", [("profit", "Profit"), ("profit_hour", "Profit/hour"), ("profit_percent", "Profit %"),
                         ("cost_up", "Cost \u2191"), ("cost_down", "Cost \u2193"),
                         ("duration_up", "Time \u2191"), ("duration_down", "Time \u2193")]),
]
FORGE_TOGGLES = [("hide_drills", "Hide drills"), ("hide_gemstones", "Hide gemstones"),
                 ("hide_unaffordable", "Hide can't afford"), ("hide_locked", "Hide locked"),
                 ("chains", "Forge parts myself")]
FORGE_CARD_WIDTH = 250        # cards are at least this wide; as many columns as fit
FORGE_ROWS_PER_PAGE = 4       # rows of cards per page, then Next

# Bits page: the "Ignore ..." options (setting, chip text)
BITS_TOGGLES = [("ignore_enrichments", "Enrichments"), ("ignore_abicases", "Abicases"),
                ("ignore_dyes", "Dyes"), ("ignore_enchantments", "Enchantments")]

# gear bonus line: "Mining Fortune" -> "MngFrt" (anything not here shows its full name)
STAT_SHORT = {
    "Health": "HP", "Defense": "Def", "Strength": "Str", "Speed": "Spd", "Crit Chance": "CC",
    "Crit Damage": "CD", "Intelligence": "Int", "Bonus Attack Speed": "Atk Spd",
    "Ferocity": "Fero", "Ability Damage": "AD", "True Defense": "TDef", "Magic Find": "MF",
    "Pet Luck": "PL", "Sea Creature Chance": "SCC", "Fishing Speed": "FshSpd",
    "Health Regen": "HReg", "Heat Resistance": "HRes", "Cold Resistance": "CRes",
    "Vitality": "Vit", "Mending": "Mend", "Mining Speed": "MngSpd", "Mining Fortune": "MngFrt",
    "Farming Fortune": "FrmFrt", "Foraging Fortune": "FrgFrt", "Pristine": "Prs",
    "Swing Range": "Range", "Combat Wisdom": "CW", "Mining Wisdom": "MW",
}
STAT_ORDER = ["Defense", "Health", "Heat Resistance", "Cold Resistance", "True Defense", "Strength",
              "Crit Chance", "Crit Damage", "Intelligence", "Speed", "Ferocity",
              "Mining Fortune", "Mining Speed"]

# Inventory page list: section name -> SkyBlock id its picture comes from
INVENTORY_SECTIONS = [
    ("Inventory", "CHEST"), ("Backpack", "JUMBO_BACKPACK"), ("Ender Chest", "ENDER_CHEST"),
    ("Personal Vault", "IRON_CHEST"), ("Accessory Bag", "BAG_OF_GOLD"),
    ("Potion Bag", "GOD_POTION_2"), ("Quiver", "ARROW"),
    ("Sacks Bag", "LARGE_ENCHANTED_COMBAT_SACK"), ("Sacks", "LARGE_ENCHANTED_MINING_SACK"), ("Wardrobe", "ARMOR_STAND"),
    ("Rift Inventory", "RIFT_PRISM"), ("Rift Ender Chest", "ENDER_CHEST"),
]

# the player's pages are sections of one long page; the menu jumps to them
SCROLL_PAGES = ["Overview", "Loadouts", "Inventory", "Accessories", "Pets", "Dungeons", "Slayer", "Collections", "Minions"]

# The menu: (group title, [(page name, is it ready yet?)])
MENU = [
    ("PROFILE", [("Overview", True), ("Loadouts", True)]),
    ("ITEMS", [("Inventory", True), ("Accessories", True), ("Pets", True)]),
    ("COMBAT", [("Dungeons", True), ("Slayer", True)]),
    ("PROGRESS", [("Collections", True), ("Minions", True)]),
    # own pages below, the ones above are sections of the scroll page in scroll order
    ("SKILLS", [("Farming", True), ("Mining", True)]),
    ("MONEY", [("Forge", True), ("Craft", True), ("Bits", True), ("Auction House", True)]),
    ("COMPARE", [("Compare", True)]),
]


def remove_hidden_icons(text):
    # Hypixel draws some symbols with its own texture pack (characters U+E000-U+F8FF).
    # No normal font has them, so they'd show up as empty boxes.
    return "".join(char for char in text if not "\ue000" <= char <= "\uf8ff").strip()


def split_color_codes(text):
    # Turn "§6Gold §lBold" into pieces: [("Gold ", "#ffaa00", False), ("Bold", "#ffaa00", True)]
    pieces = []
    color, bold = MINECRAFT_COLORS["7"], False   # lore is grey unless it says otherwise
    scrambled = False   # §k: text that flickers randomly in game, so we hide it
    current = ""
    index = 0

    while index < len(text):
        if text[index] == "§" and index + 1 < len(text):
            if current:
                pieces.append((current, color, bold))
                current = ""
            code = text[index + 1].lower()
            if code in MINECRAFT_COLORS:
                color, bold, scrambled = MINECRAFT_COLORS[code], False, False  # a new colour resets
            elif code == "l":
                bold = True
            elif code == "k":
                scrambled = True
            elif code == "r":
                color, bold, scrambled = MINECRAFT_COLORS["7"], False, False
            index += 2   # skip the § and its code letter
        else:
            if not scrambled:
                current += text[index]
            index += 1

    if current:
        pieces.append((current, color, bold))
    return pieces


def format_stat(value):
    # 50.0 -> "50", 12.345 -> "12.3"
    return f"{value:.1f}".rstrip("0").rstrip(".")


def rounded_tile(width, height, radius, color):
    # rounded rectangle drawn 4x bigger then shrunk: smooth corners
    key = (width, height, radius, color)
    if key not in TILE_PICTURES:
        big = Image.new("RGBA", (width * 4, height * 4), (0, 0, 0, 0))
        ImageDraw.Draw(big).rounded_rectangle(
            (0, 0, width * 4 - 1, height * 4 - 1), radius * 4, fill=color)
        TILE_PICTURES[key] = big.resize((width, height), Image.LANCZOS)
    return TILE_PICTURES[key]


def make_gear_tile(size, radius, color, flag=None):
    key = ("gear_tile", size, radius, color, flag)
    if key not in TILE_PICTURES:
        tile = rounded_tile(size, size, radius, color).copy()
        if flag:
            corner = Image.new("RGBA", tile.size, (0, 0, 0, 0))
            ImageDraw.Draw(corner).polygon([(size - size // 4, 0), (size, 0), (size, size // 4)], fill=flag)
            corner.putalpha(ImageChops.multiply(corner.getchannel("A"), tile.getchannel("A")))
            tile.alpha_composite(corner)
        TILE_PICTURES[key] = tile
    return TILE_PICTURES[key]
def slot_color(item):
    # an item slot gets a soft tint of its rarity colour; empty slots stay plain
    colour = RARITY_COLORS.get(item.get("rarity")) if item["name"] != "Empty" else None
    return blend(colour, EMPTY_SLOT, SLOT_TINT) if colour else EMPTY_SLOT


# dungeon score needed for each end-of-run grade, below 100 is D
SCORE_GRADES = ((300, "§6S+"), (270, "§eS"), (230, "§aA"), (160, "§9B"), (100, "§5C"))
# networth donut: the biggest 5 parts + "Other"
DONUT_SLICES = 6


def get_score_grade(score):
    # dungeon score -> coloured grade, like the end-of-run screen
    for minimum, grade in SCORE_GRADES:
        if score >= minimum:
            return grade
    return "§cD"


def format_run_time(milliseconds):
    # 185836 -> "3m 05.8s"
    seconds = milliseconds / MS_PER_SECOND
    return f"{int(seconds // MINUTE)}m {seconds % MINUTE:04.1f}s"


def make_donut(values, colors, size, thickness):
    # ring split into coloured parts, drawn 4x bigger then shrunk: smooth edges
    size = max(DONUT_STEP, round(size / DONUT_STEP) * DONUT_STEP)
    key = (tuple(values), tuple(colors), size, thickness)
    if key not in DONUT_PICTURES:
        if len(DONUT_PICTURES) >= DONUT_LIMIT:
            DONUT_PICTURES.clear()
        big = size * 4
        picture = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        draw = ImageDraw.Draw(picture)
        total = sum(values) or 1
        gap = 2.2 if len([value for value in values if value > 0]) > 1 else 0   # degrees between parts
        start = -90
        for value, color in zip(values, colors):
            sweep = value / total * 360
            if sweep - gap > 0.4:
                draw.pieslice((0, 0, big - 1, big - 1), start + gap / 2, start + sweep - gap / 2, fill=color)
            start += sweep
        hole = thickness * 4
        draw.ellipse((hole, hole, big - 1 - hole, big - 1 - hole), fill=(0, 0, 0, 0))
        DONUT_PICTURES[key] = picture.resize((size, size), Image.LANCZOS)
    return DONUT_PICTURES[key]


SKILL_ITEMS = {      # vanilla item drawn next to each skill
    "Farming": "wheat", "Mining": "diamond_pickaxe", "Combat": "diamond_sword",
    "Foraging": "oak_sapling", "Fishing": "fishing_rod", "Enchanting": "enchanting_table",
    "Alchemy": "brewing_stand", "Carpentry": "crafting_table", "Runecrafting": "magma_cream",
    "Social": "emerald", "Taming": "bone", "Hunting": "bow",
}
CLASS_ITEMS = {      # vanilla item drawn on each dungeon class tile
    "Healer": "golden_apple", "Mage": "blaze_rod", "Berserk": "iron_sword", "Archer": "bow", "Tank": "iron_chestplate",
}
RING_SIZE = 150      # px, Catacombs level ring
CLASS_COLOUR_NAMES = {"Healer": "PINK", "Mage": "BLUE", "Berserk": "RED", "Archer": "GOLD", "Tank": "LILAC"}


def get_class_colour(name):
    # theme colour for a dungeon class, read now so a theme switch follows
    return globals().get(CLASS_COLOUR_NAMES.get(name, "TEXT")) or globals()["TEXT"]


RING_THICKNESS = 14
NAV_ITEMS = {        # picture next to each sidebar page: vanilla item name, or a SkyBlock id (UPPER CASE) for a head
    "Overview": "player_head", "Loadouts": "diamond_chestplate", "Inventory": "chest",
    "Accessories": "totem_of_undying", "Pets": "bone", "Dungeons": "skeleton_skull",
    "Slayer": "golden_sword", "Collections": "item_frame", "Minions": "COBBLESTONE_GENERATOR_1", "Farming": "golden_hoe",
    "Mining": "diamond_pickaxe",
    "Forge": "lava_bucket", "Craft": "crafting_table", "Bits": "cookie", "Auction House": "gold_ingot",
    "Compare": "comparator",
}
STAT_ITEMS = {"networth": "gold_ingot", "purse": "gold_nugget", "bank": "chest",
              "magical_power": "amethyst_shard"}


def wardrobe(member, storage, equipped):
    armor = (member.get("loadout") or {}).get("armor") or {}
    numbers = [int(key) for key in armor if str(key).isdigit()]
    sets = []
    if numbers:
        active = armor.get("equipped_set")
        for number in range(1, max(numbers) + 1):
            saved = armor.get(str(number)) or {}
            pieces = []
            for key in ("HELMET", "CHESTPLATE", "LEGGINGS", "BOOTS"):
                data = (saved.get(key) or {}).get("data")
                pieces.append(get_slots(data, 1)[0])
            sets.append(pieces)
    else:
        active = (member.get("inventory") or {}).get("wardrobe_equipped_slot")
        slots = storage["wardrobe"] or []
        for start in range(0, len(slots), 36):
            page = slots[start:start + 36]
            sets.extend(page[i::9] for i in range(min(9, len(page))))
    if active and 1 <= active <= len(sets):
        sets[active - 1] = equipped
    storage["equipped"] = active
    storage["wardrobe"] = sets


# Legacy material numbers for collection items without a modern model.
COLLECTION_MATERIALS = {
    "INK_SACK": 351, "RED_ROSE": 38, "DOUBLE_PLANT": 175, "CARROT_ITEM": 391,
    "RAW_CHICKEN": 365, "SEEDS": 295, "NETHER_STALK": 372, "POTATO_ITEM": 392,
    "PORK": 319, "MYCEL": 110, "ENDER_STONE": 121, "SULPHUR": 289, "LOG": 17,
    "LOG_2": 162, "WATER_LILY": 111, "RAW_FISH": 349,
}


def get_banner_masks(width, height):
    # same for every theme, so made once per banner size
    key = (width, height)
    if key not in BANNER_MASKS:
        if len(BANNER_MASKS) >= BANNER_MASK_LIMIT:
            BANNER_MASKS.clear()
        # fade on the left so the text is easy to read
        fade = Image.new("L", (width, 1))
        for x in range(width):
            fade.putpixel((x, 0), round(225 * max(0.0, 1 - x / (width * 0.55)) ** 1.4))
        # rounded corners
        mask = Image.new("L", (width * 4, height * 4), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, width * 4 - 1, height * 4 - 1), round(16) * 4, fill=255)
        BANNER_MASKS[key] = (fade.resize((width, height)), mask.resize((width, height), Image.LANCZOS))
    return BANNER_MASKS[key]


class Pages:
    def make_background(self, width, height):
        # scene blown up with NEAREST (crisp pixels)
        scene = skyblock_scene(THEME)
        factor = max(1, round(height / BANNER_SCENE_ROWS))
        base_width, base_height = -(-width // factor), -(-height // factor)
        # the island sits towards the right on wide banners, just past the text on narrow ones
        text_end = round(24 + 100 + 22 + 380)
        island_x = max(text_end + round(60), width - round(700))
        left = max(0, min(scene.width - base_width, ISLAND_LEFT - island_x // factor))
        top = max(0, scene.height - base_height)
        part = Image.new("RGB", (base_width, base_height), SCENES[THEME]["sky"][0][1])
        part.paste(scene.crop((left, top, left + base_width, scene.height)), (0, base_height - (scene.height - top)))
        picture = part.resize((base_width * factor, base_height * factor), Image.NEAREST)
        picture = picture.crop((picture.width - width, picture.height - height, picture.width, picture.height))

        fade, corners = get_banner_masks(width, height)
        picture.paste(BANNER_FADE, (0, 0, width, height), fade)
        rgb = BACKGROUND
        framed = Image.new("RGB", (width, height), rgb)
        framed.paste(picture, (0, 0), corners)
        return framed
    def build_result(self, skyblock_data, profile_id=None):
        # raw API data -> ("ok", (profile_data, icons, skyblock_data, profile id)) or ("error", text)
        try:
            def head(texture, size=HEAD_ICON_SIZE):
                return self.textures.get_item_icon({
                    "item_model": None, "item_id": 397, "damage": 3, "leather_color": None,
                    "skin_url": f"http://textures.minecraft.net/texture/{texture}",
                }, size=size)

            def boss_head(kind, value, size=HEAD_ICON_SIZE):
                if kind == "entity":
                    # a mob texture: its head sits where a player skin's head is
                    data = self.textures.read_file(value, "textures", "png")
                    if data is None:
                        return None
                    return render_head(Image.open(io.BytesIO(data)), size)
                return head(value, size)

            if profile_id:  # a profile picked in the menu
                selected_profile = find_profile(skyblock_data["profiles"], profile_id)
            else:
                selected_profile = get_selected_profile(skyblock_data["profiles"])

            if selected_profile is None:
                return ("error", "No selected SkyBlock profile found.")
            else:
                profile_data = get_profile_data(
                    selected_profile,
                    skyblock_data["uuid"],
                    skyblock_data["skills_resource"],
                    skyblock_data["prices"],
                    skyblock_data["items_info"],
                    skyblock_data["museum"],
                    skyblock_data["pet_numbers"],
                    skyblock_data.get("accessory_constants"),  # .get: old saves lack it
                    skyblock_data.get("collections_resource"),
                )
                # Make the item pictures here too. Heads not in heads/ come back blank
                # and fill in after the page is up (fill_late_heads)
                self.textures.prepare(on_status=self.show_status_later)
                icons = {}
                gear = profile_data["armor_and_equipment"]
                for section in ("armor", "equipment"):
                    icons[section] = [self.textures.get_item_icon(item, size=HEAD_ICON_SIZE) for item in gear[section]]

                # pet heads (first time downloads them from NEU, then they're cached)
                pets = profile_data["pets"]
                all_pets = pets["pets"] + pets["more_pets"] + pets["missing_pets"]
                if pets["active"]:
                    all_pets.append(pets["active"])
                pet_keys = {(pet["type"], pet["rarity"], pet.get("skin")) for pet in all_pets}
                self.show_status_later("Loading pet pictures...")
                self.textures.prepare_pet_heads(pet_keys)
                icons["pets"] = {key: self.textures.get_pet_icon(*key) for key in pet_keys}

                # inventory pictures, for normal and rift
                icons["inventory"] = {}
                for mode, grid in profile_data["inventory"].items():
                    if grid:
                        icons["inventory"][mode] = {
                            part: [self.textures.get_item_icon(item) for item in grid[part]]
                            for part in ("main", "hotbar")
                        }

                # storage pictures: ender chest, backpacks, vault, bags
                storage = profile_data["storage"]
                member = selected_profile["members"][skyblock_data["uuid"]]
                wardrobe(member, storage, gear["armor"])
                profile_data["loadouts"] = get_loadouts(member, skyblock_data["pet_numbers"],
                                                        skyblock_data["items_info"],
                                                        load_data_once("skill_trees", load_trees), gear)
                stored = []
                small = [slot for page in storage["ender_chest"] for slot in page]
                for loadout in profile_data["loadouts"]:
                    stored.extend(loadout["armor"])
                    stored.extend(loadout["equipment"])
                for backpack in storage["backpacks"]:
                    small += backpack["slots"] + [backpack["icon"]]
                for bag in storage["bags"]:
                    if bag["name"] in ("Accessory Bag", "Sacks Bag"):
                        small += bag["slots"]
                    else:
                        stored += bag["slots"]
                stored += storage["personal_vault"] or []
                small += [item for column in storage["wardrobe"] for item in column]
                small += [slot for page in storage["rift_ender_chest"] for slot in page]
                icons["storage"] = {}
                for slots, size in ((stored, LARGE_HEAD_SIZE), (small, HEAD_ICON_SIZE)):
                    for slot in slots:
                        if slot["name"] != "Empty" and id(slot) not in icons["storage"]:
                            icons["storage"][id(slot)] = self.textures.get_item_icon(slot, size=size)

                # accessory pictures (owned ones from the item, missing ones from Hypixel's list)
                icons["accessories"] = {}
                accessories = profile_data["accessories"]
                if accessories:
                    for part in ("active", "inactive", "missing", "missing_upgrades"):
                        for entry in accessories[part]:
                            icons["accessories"][id(entry)] = self.textures.get_item_icon(entry, size=HEAD_ICON_SIZE)
                    # Cheapest MP rows: the top tier's picture (storage rows reuse the owned one)
                    for entry in accessories.get("cheapest") or []:
                        display = entry.get("display")
                        if display and id(display) not in icons["accessories"]:
                            icons["accessories"][id(display)] = self.textures.get_item_icon(display, size=HEAD_ICON_SIZE)

                # sack items and the Inventory page's list come from Hypixel's item list
                items_info = skyblock_data["items_info"] or {}
                collections = get_collections(selected_profile, skyblock_data["uuid"],
                                              skyblock_data.get("collections_resource"))
                minions = get_minions(selected_profile, load_minions(), skyblock_data["prices"], items_info)
                profile_data["collections"] = collections
                profile_data["minions"] = minions
                icons["progress"] = {}
                for group in collections["categories"]:
                    for item in group["items"]:
                        if "texture" in item:
                            if item["name"] == "Necron":
                                # SkyCrypt's Necron texture is a plain blue block: use the
                                # wither skull the Dungeons section shows instead
                                icon = boss_head(*DUNGEON_BOSS_HEADS[-1], size=LARGE_HEAD_SIZE)
                            else:
                                icon = head(item["texture"], LARGE_HEAD_SIZE)
                            icons["progress"][id(item)] = icon
                            continue
                        display = self.get_id_display(item["id"], items_info)
                        if display:
                            material = items_info.get(item["id"], {}).get("material")
                            display["item_id"] = COLLECTION_MATERIALS.get(material, 0)
                        icons["progress"][id(item)] = self.get_id_icon(display)
                for entries in minions["categories"].values():
                    for item in entries:
                        display = {"item_id": 0, "damage": 0, "skin_url": item.get("skin_url"),
                                   "item_model": None, "leather_color": None}
                        icons["progress"][id(item)] = self.textures.get_item_icon(display, size=HEAD_ICON_SIZE)

                icons["sack_items"] = {sack["id"]: self.get_id_display(sack["id"], items_info)
                                       for sack in storage["sacks"]}
                icons["sacks"] = {item_id: self.get_id_icon(display, HEAD_ICON_SIZE)
                                  for item_id, display in icons["sack_items"].items()}
                icons["inventory_menu"] = {
                    item_id: self.get_id_icon(self.get_id_display(item_id, items_info), HEAD_ICON_SIZE)
                    for _, item_id in INVENTORY_SECTIONS
                }

                # Mining page: best mining gear + pictures for crystals, fossils, corpses, forge items
                profile_data["mining_gear"] = get_mining_gear(profile_data, items_info)
                icons["mining"] = {}
                for group in profile_data["mining_gear"].values():
                    for item in group:
                        if item is not None and id(item) not in icons["mining"]:
                            icons["mining"][id(item)] = self.get_id_icon(item, LARGE_HEAD_SIZE)
                for item_id in get_picture_ids(member):
                    if item_id not in icons["mining"]:
                        icons["mining"][item_id] = self.get_id_icon(self.get_id_display(item_id, items_info),
                                                                    HEAD_ICON_SIZE)

            icons["slayer"] = {boss: head(texture) for boss, texture in SLAYER_HEADS.items()}
            bosses = [boss_head(*entry) for entry in DUNGEON_BOSS_HEADS]
            icons["dungeons"] = {"normal_floors": bosses, "master_floors": bosses[1:]}  # boss heads

            # vanilla item pictures for the skills and the overview's stat cards
            def model(name):
                try:
                    return self.textures.make_model_icon("minecraft:" + name, {"item_id": 0})
                except Exception:
                    return None             # pack missing: the card just has no picture
            icons["skills"] = {skill: model(name) for skill, name in SKILL_ITEMS.items()}
            icons["classes"] = {name: model(item) for name, item in CLASS_ITEMS.items()}
            icons["stats"] = {stat: model(name) for stat, name in STAT_ITEMS.items()}

            result = ("ok", (profile_data, icons, skyblock_data, selected_profile.get("profile_id")))

        except Exception as error:
            result = ("error", f"Something went wrong: {error}")
        return result

    def make_forge_icons(self):  # background thread
        items_info = (self.skyblock_data or {}).get("items_info") or {}
        icons, pets = {}, {}
        for recipe in load_recipes():
            pet = get_pet_parts(recipe["id"])
            if pet:
                pets[recipe["id"]] = (pet[0], pet[1], None)
        self.textures.prepare_pet_heads(set(pets.values()))
        for recipe in load_recipes():
            item_id = recipe["id"]
            try:
                if item_id in pets:
                    icons[item_id] = self.textures.get_pet_icon(*pets[item_id])
                elif item_id in items_info:
                    icons[item_id] = self.textures.get_item_icon(get_resource_display(items_info[item_id]))
            except Exception:
                icons[item_id] = None        # a broken picture should never stop the page
        return icons

    def set_forge_setting(self, key, value):
        self.forge_settings[key] = value
        self.forge_page_index = 0
        save_setting("forge", self.forge_settings)
        self.redraw_forge()

    def turn_forge_page(self, step):
        self.forge_page_index += step
        self.redraw_forge()

    def get_forge_rows(self):
        profile = find_profile(self.skyblock_data["profiles"], self.profile_id)
        member = (profile or {}).get("members", {}).get(self.skyblock_data["uuid"], {})
        overview = self.profile_data["overview"]
        player = get_player_forge_info(member, self.forge_prices["collections"],
                                       overview["purse"], overview["bank"], profile)
        rows = get_forge_profits(player, self.forge_prices, self.forge_settings,
                                 self.skyblock_data.get("items_info"))
        return player, rows

    def draw_forge(self, panel, width):
        px = panel.px
        left, right = px(8), width - px(8)
        if self.forge_prices is None:
            # first visit: prices still on their way (or they failed)
            panel.outlined_box(left, 0, right, px(90), CARD, CARD_OUTLINE, radius=14, thickness=1)
            if self.forge_error and not self.forge_loading:
                panel.text(left + px(22), px(32), "Couldn't load prices: " + self.forge_error, RED)
                link_width = panel.text(left + px(22), px(62), "Try again  \u203a", ACCENT, bold=True)
                panel.link(left + px(16), px(48), left + px(28) + link_width, px(76), self.load_forge_prices)
            else:
                panel.text(left + px(22), px(45), "Loading prices...", MUTED)
            return px(98)

        player, rows = self.get_forge_rows()
        shown, notes = filter_and_sort(rows, self.forge_settings)
        top = self.draw_forge_header(panel, left, right, player, rows, shown, notes)
        top = self.draw_forge_controls(panel, left, right, top, player)
        top = self.draw_forge_cards(panel, left, right, top, shown)
        return top + px(8)

    def draw_forge_header(self, panel, left, right, player, rows, shown, notes):
        px = panel.px
        forges = get_forge_count(player, self.forge_settings)
        overview = self.profile_data["overview"]
        sellable = len([row for row in rows if row["profit"] is not None])
        lines = [("Showing ", MUTED), (f"{len(shown)}", TEXT), (" out of ", MUTED), (f"{sellable}", TEXT),
                 (" items:", MUTED)]
        extra = px(58) if right - left < px(680) else 0
        height = extra + px(132) + len(notes) * px(22)
        panel.outlined_box(left, 0, right, height, CARD, CARD_OUTLINE, radius=14, thickness=1)
        x = left + px(22)
        panel.text(x, px(30), f"{self.username}'s Forge Profits on {overview['profile_name']}", ACCENT,
                   size=FONT_TITLE, bold=True)
        speed = round(player["speedup"] * 100)
        info = (f"Quick Forge: {player['quick_forge']} (-{speed}% Forge Time)    "
                f"HOTM: {player['hotm']}    Balance: {format_money(player['balance'])}")
        panel.text(x, px(60), info, TEXT, size=FONT_MEDIUM)
        for text, colour in lines:
            x += panel.text(x, px(92), text, colour, size=FONT_MEDIUM, bold=colour == TEXT)
        for index, (label, text) in enumerate(notes):
            if label == "Coins" and self.forge_settings["budget"] is not None:
                budget = self.forge_settings["budget"]
                plural = "forge" if forges == 1 else "forges"
                text += f" ({format_money(budget)} over {forges} {plural} = {format_money(budget / forges)} each)"
            y = px(118) + index * px(22)
            label_width = panel.text(left + px(26), y, f"\u2022 {label}: ", TEXT, size=FONT_BODY, bold=True)
            panel.text(left + px(26) + label_width, y, text, MUTED, size=FONT_BODY)

        # prices age + refresh, top right
        shift = height - px(76) if extra else 0
        fetched = time.strftime("%H:%M", time.localtime(self.forge_prices["fetched"]))
        refresh, colour = self.refresh_label("forge")
        link_width = panel.text(right - px(22), shift + px(30), refresh, colour, size=FONT_BODY, bold=True, anchor="e")
        if not self.forge_loading:
            panel.link(right - px(30) - link_width, shift + px(16), right - px(14), shift + px(44), self.load_forge_prices)
        panel.text(right - px(22), shift + px(56), f"Prices from {fetched}", MUTED, size=FONT_SMALL, anchor="e")
        return height + px(16)

    def draw_forge_controls(self, panel, left, right, top, player):
        # every option as a row of chips: click one to switch
        px = panel.px
        settings = self.forge_settings
        forge_chips = [(f"Mine ({player['slots']})", settings["forges"] is None,
                        lambda: self.set_forge_setting("forges", None))]
        for count in range(1, 8):
            forge_chips.append((str(count), settings["forges"] == count,
                                lambda count=count: self.set_forge_setting("forges", count)))
        rows = [("Forges", forge_chips)] + [(label, [(text, settings[key] == value, lambda key=key, value=value: self.set_forge_setting(key, value))
                         for value, text in choices])
                for label, key, choices in FORGE_CHOICES]
        rows.append(("Options", [(text, settings[key], lambda key=key: self.set_forge_setting(key, not settings[key]))
                                 for key, text in FORGE_TOGGLES]))
        chip_height, gap = px(28), px(8)
        label_width = px(130)

        # lay the chips out first (they wrap on narrow windows), then draw the card round them;
        # the budget row goes first, drawn after the card
        placed = []
        budget_y = top + px(18)
        compact = right - left < px(740)
        y = budget_y + chip_height + gap + px(4 if not compact else 30)
        for label, chips in rows:
            x = left + px(22) + label_width
            placed.append(("label", left + px(22), y, label, None, None))
            for text, chosen, command in chips:
                chip_width = panel.measure(text, 13, True) + px(24)
                if x + chip_width > right - px(22) and x > left + px(22) + label_width:
                    x = left + px(22) + label_width
                    y += chip_height + gap
                placed.append(("chip", x, y, text, chosen, command))
                x += chip_width + gap
            y += chip_height + gap + px(4)
        bottom = y + px(10)

        panel.outlined_box(left, top, right, bottom, CARD, CARD_OUTLINE, radius=14, thickness=1)
        self.draw_forge_budget(panel, left + px(22), left + px(22) + label_width, budget_y, chip_height, compact)
        for kind, x, y, text, chosen, command in placed:
            if kind == "label":
                panel.text(x, y + chip_height / 2, text, MUTED, size=FONT_BODY, bold=True)
                continue
            chip_width = panel.measure(text, 13, True) + px(24)
            panel.box(x, y, x + chip_width, y + chip_height, SELECTED if chosen else BUTTON, radius=8)
            panel.text(x + chip_width / 2, y + chip_height / 2, text, ACCENT if chosen else MUTED,
                       size=FONT_BODY, bold=True, anchor="center")
            panel.link(x, y, x + chip_width, y + chip_height, command)
        return bottom + px(16)

    def draw_forge_budget(self, panel, label_x, x, y, height, compact):
        # how much the player wants to put in: typed in, never guessed from their purse + bank
        px = panel.px
        panel.text(label_x, y + height / 2, "Budget", MUTED, size=FONT_BODY, bold=True)
        entry = getattr(panel, "budget_entry", None)
        if entry is None:          # made once per panel; every redraw just places it again
            entry = QLineEdit(panel)
            budget = self.forge_settings["budget"]
            if budget is not None:
                entry.setText(format_money(budget))
            entry.returnPressed.connect(lambda: self.set_forge_budget(entry.text()))
            panel.budget_entry = entry
        entry_width = px(150)
        panel.place(x, y, anchor="nw", window=entry, width=entry_width, height=height)
        x += entry_width + px(8)
        for text, command in (("Set", lambda: self.set_forge_budget(entry.text())),
                              ("Clear", lambda: self.set_forge_budget(""))):
            chip_width = panel.measure(text, 13, True) + px(24)
            panel.box(x, y, x + chip_width, y + height, BUTTON, radius=8)
            panel.text(x + chip_width / 2, y + height / 2, text, ACCENT if text == "Set" else MUTED,
                       size=FONT_BODY, bold=True, anchor="center")
            panel.link(x, y, x + chip_width, y + height, command)
            x += chip_width + px(8)
        if getattr(self, "forge_budget_error", False):
            hint, colour = "Type an amount like 350m or 1.2b", RED
        else:
            balance = self.profile_data["overview"]
            total = (balance["purse"] or 0) + (balance["bank"] or 0)
            hint, colour = f"e.g. 350m or 1.2b  \u00b7  purse + bank: {format_money(total)}", MUTED
        if compact:
            x, y = label_x, y + height
        panel.text(x + px(4), y + height / 2, hint, colour, size=FONT_SMALL)

    def set_forge_budget(self, text):
        # empty = no budget (nothing hidden for cost)
        self.forge_budget_error = False
        entry = getattr(self.forge_panel, "budget_entry", None)
        if text.strip() == "":
            if entry is not None:
                entry.clear()
            self.set_forge_setting("budget", None)
            return
        amount = parse_coins(text)
        if amount is None:
            self.forge_budget_error = True
            self.redraw_forge()
            return
        if entry is not None:
            entry.clear()
            entry.setText(format_money(amount))       # "350m" shown back as "350M"
        self.set_forge_setting("budget", amount)

    def draw_forge_cards(self, panel, left, right, top, shown):
        px = panel.px
        top, empty = self.draw_card_pages(panel, left, right, top, shown, px(214), "forge_page_index",
                                          self.turn_forge_page, self.draw_forge_card)
        if empty:
            return top + px(70)

        # credits: SkyCofl asks for a link wherever their prices are shown
        middle = (left + right) / 2
        top += px(48)
        width = panel.text(middle, top, "AH prices and sales provided by SkyCofl", MUTED, size=FONT_SMALL, anchor="center")
        panel.link(middle - width / 2, top - px(10), middle + width / 2, top + px(10),
                   lambda: webbrowser.open("https://sky.coflnet.com/data"))
        panel.text(middle, top + px(20), "Bazaar prices from Hypixel  ·  Recipes from NotEnoughUpdates",
                   MUTED, size=FONT_SMALL, anchor="center")
        return top + px(32)

    def draw_forge_card(self, panel, x, y, width, height, row, place):
        name = row["name"] + (f" x{row['count']:g}" if row["count"] > 1 else "")

        def money(value):
            return format_money(value) if value is not None else "?"

        sales = f"{row['sales']:,}" if row["sales"] is not None else "?"
        lines = [
            ("Profit", money(row["profit"]), GREEN if row["profit"] >= 0 else RED),
            ("Cost", money(row["cost"]), TEXT),
            (f"Price ({row['sold_on']})", money(row["price"]), TEXT),
            ("Sales (7d)", sales, TEXT),
            ("Profit/Hour", money(row["profit_hour"]) if row["profit_hour"] >= 0 else "-" + money(-row["profit_hour"]),
             GREEN if row["profit_hour"] >= 0 else RED),
            ("Duration", format_duration(row["duration"]), TEXT),
        ]
        if row["hotm"]:
            lines.append(("HOTM", str(row["hotm"]), RED if row["problems"] else TEXT))
        if row["profit"] < 0:
            lines[0] = ("Loss", "-" + money(-row["profit"]), RED)
        self.draw_item_card(panel, x, y, width, height, self.forge_icons.get(row["id"]), name, row["rarity"], lines,
                            self.get_forge_tooltip(row))

    def get_forge_tooltip(self, row):
        # Minecraft-style tooltip: materials, every sell option, tax, time, requirements
        def money(value):
            return format_money(value) if value is not None else "?"
        code = RARITY_CODES.get(row["rarity"], "§f")
        lore = ["§7Materials:"]
        for material in row["materials"]:
            where = {"bazaar": "Bazaar", "ah": "AH", "forged": "forge it", "coins": ""}.get(material["source"], "no price")
            colour = "§c" if material["source"] is None else "§6"
            lore.append(f" §f{material['count']:g}x {material['name']} §8- {colour}{money(material['total'])}"
                        + (f" §8({where})" if where else ""))
        if row["unpriced"]:
            lore.append("§cNo price for: " + ", ".join(row["unpriced"]) + " (counted as free)")
        lore += ["", f"§7Cost: §6{money(row['cost'])}", "§7Sell for:"]
        options = row["options"]
        for key, label in (("insta_sell", "Insta-sell"), ("sell_offer", "Sell offer"), ("lowest_bin", "Lowest BIN")):
            if options[key]:
                lore.append(f" §7{label}: §6{money(options[key])}")
        lore.append(f"§7Tax: §c-{money(row['tax'])}")
        sign = "§a" if row["profit"] >= 0 else "§c"
        lore.append(f"§7Profit: {sign}{money(row['profit'])}"
                    + (f" §8({row['profit_percent']:.1f}%)" if row["profit_percent"] is not None else ""))
        lore += ["", f"§7Duration: §f{format_duration(row['duration'])}"]
        if row["requires"]:
            lore.append(f"§7Requires: §f{row['requires']}")
        if row["problems"]:
            lore.append("§cYou still need: " + ", ".join(row["problems"]))
        return {"name": code + row["name"], "rarity": row["rarity"], "lore": lore}

    # ================= craft vs buy + bits (shared prices) =================

    def make_market_icons(self, item_ids):
        # pictures for shop items and materials; books share the enchanted book picture
        items_info = (self.skyblock_data or {}).get("items_info") or {}
        icons = {}
        for item_id in item_ids:
            if item_id in self.market_icons:
                continue
            picture_id = get_bazaar_id(item_id)
            if ";" in item_id:
                picture_id = "ENCHANTED_BOOK"
            skin_url = get_skin_url(item_id)
            try:
                if picture_id in items_info:
                    display = get_resource_display(items_info[picture_id])
                    if skin_url and not display["skin_url"]:
                        display["skin_url"] = skin_url
                        display["item_model"] = None
                    icons[item_id] = self.textures.get_item_icon(display)
                elif skin_url:
                    # not in Hypixel's list (dyes, abicases): a head from NEU's skin
                    display = {"slot": "", "name": item_id, "rarity": "Common", "stars": 0, "master_stars": 0,
                               "item_id": 0, "damage": 0, "skin_url": skin_url, "leather_color": None,
                               "item_model": None, "lore": []}
                    icons[item_id] = self.textures.get_item_icon(display)
                else:
                    icons[item_id] = None
            except Exception:
                icons[item_id] = None        # a broken picture should never stop the page
        return icons

    def market_prices_old(self):
        return is_stale(self.market_prices)

    def draw_market_waiting(self, panel, left, right):
        # first visit: prices still on their way (or they failed)
        px = panel.px
        panel.outlined_box(left, 0, right, px(90), CARD, CARD_OUTLINE, radius=14, thickness=1)
        if self.market_error and not self.market_loading:
            panel.text(left + px(22), px(32), "Couldn't load prices: " + self.market_error, RED)
            link_width = panel.text(left + px(22), px(62), "Try again  ›", ACCENT, bold=True)
            panel.link(left + px(16), px(48), left + px(28) + link_width, px(76), self.load_market_prices)
        else:
            panel.text(left + px(22), px(45), "Loading prices...", MUTED)
        return px(98)

    def refresh_label(self, key):
        # text + colour for the refresh link: shows how the last refresh went for a few seconds
        if getattr(self, key + "_loading"):
            return "Refreshing...", MUTED
        result = getattr(self, key + "_result", None)
        if result == "done":
            return "Prices updated  \u2713", GREEN
        if result == "failed":
            return "Refresh failed, try again  \u203a", RED
        return "Refresh prices  \u203a", ACCENT

    def draw_market_refresh(self, panel, right, top):
        # prices age + refresh link, top right of a header card
        px = panel.px
        fetched = time.strftime("%H:%M", time.localtime(self.market_prices["fetched"]))
        refresh, colour = self.refresh_label("market")
        link_width = panel.text(right - px(22), top + px(30), refresh, colour, size=FONT_BODY, bold=True, anchor="e")
        if not self.market_loading:
            panel.link(right - px(30) - link_width, top + px(16), right - px(14), top + px(44),
                       self.load_market_prices)
        panel.text(right - px(22), top + px(56), f"Prices from {fetched}", MUTED, size=FONT_SMALL, anchor="e")

    def draw_chip_rows(self, panel, left, right, top, rows, first_row_height=0):
        # option rows as chips inside one card: [(label, [(text, chosen, command)])]
        # first_row_height leaves room at the top for something drawn by the caller
        px = panel.px
        chip_height, gap = px(28), px(8)
        label_width = px(130)
        placed = []
        y = top + px(18) + first_row_height
        for label, chips in rows:
            x = left + px(22) + label_width
            placed.append(("label", left + px(22), y, label, None, None))
            for text, chosen, command in chips:
                chip_width = panel.measure(text, 13, True) + px(24)
                if x + chip_width > right - px(22) and x > left + px(22) + label_width:
                    x = left + px(22) + label_width
                    y += chip_height + gap
                placed.append(("chip", x, y, text, chosen, command))
                x += chip_width + gap
            y += chip_height + gap + px(4)
        bottom = y + px(10)
        panel.outlined_box(left, top, right, bottom, CARD, CARD_OUTLINE, radius=14, thickness=1)
        for kind, x, y, text, chosen, command in placed:
            if kind == "label":
                panel.text(x, y + chip_height / 2, text, MUTED, size=FONT_BODY, bold=True)
                continue
            chip_width = panel.measure(text, 13, True) + px(24)
            panel.box(x, y, x + chip_width, y + chip_height, SELECTED if chosen else BUTTON, radius=8)
            panel.text(x + chip_width / 2, y + chip_height / 2, text, ACCENT if chosen else MUTED,
                       size=FONT_BODY, bold=True, anchor="center")
            panel.link(x, y, x + chip_width, y + chip_height, command)
        return bottom

    def draw_market_credits(self, panel, left, right, top, recipes):
        px = panel.px
        middle = (left + right) / 2
        width = panel.text(middle, top, "AH prices provided by SkyCofl", MUTED, size=FONT_SMALL, anchor="center")
        panel.link(middle - width / 2, top - px(10), middle + width / 2, top + px(10),
                   lambda: webbrowser.open("https://sky.coflnet.com/data"))
        source = "Bazaar prices from Hypixel"
        if recipes:
            source += "  ·  Recipes from NotEnoughUpdates"
        panel.text(middle, top + px(20), source, MUTED, size=FONT_SMALL, anchor="center")
        return top + px(32)

    # ----- craft vs buy -----

    def set_craft_setting(self, key, value):
        self.craft_settings[key] = value
        save_setting("craft", self.craft_settings)
        self.redraw_market()

    def find_item(self, text):
        # search box text -> (item id to open, choices to show, message); Craft and the AH share it
        items_info = (self.skyblock_data or {}).get("items_info") or {}
        matches = search_items(text, items_info)
        typed = text.strip().lower()
        if not typed:
            return None, [], "Type an item name, like Terminator."
        if not matches:
            return None, [], f"No item called \"{text.strip()}\"."
        if len(matches) == 1 or matches[0][0].lower() == typed:
            return matches[0][0], [], None
        if matches[0][1].lower() == typed and matches[1][1].lower() != typed:
            return matches[0][0], [], None
        names = [name for item_id, name in matches]
        choices = []
        for item_id, name in matches:
            if names.count(name) > 1:
                name += f" ({item_id})"
            choices.append((item_id, name))
        return None, choices, None

    def craft_lookup(self, text):
        # Enter / Look up: one clear match opens it, several show as choices
        item_id, self.craft_matches, self.craft_message = self.find_item(text)
        if item_id:
            self.pick_craft_item(item_id)
            return
        self.redraw_market()

    def owned_piece_rows(self, settings):
        # Kuudra armour: which lower tier you already have and its stars, so the cost starts from there
        if settings["item"] is None:
            return []
        lower = get_lower_tiers(settings["item"])
        if not lower:
            return []
        owned = settings.get("owned")
        if owned is not None and owned["id"] not in lower:
            owned = None
        chips = [("Nothing", owned is None, lambda: self.set_craft_setting("owned", None))]
        for piece in lower:
            tier = piece.split("_")[0].title()
            if tier not in ("Hot", "Burning", "Fiery", "Infernal"):
                tier = "Basic"
            chosen = owned is not None and owned["id"] == piece
            chips.append((tier, chosen, lambda piece=piece: self.set_craft_setting("owned", {"id": piece, "stars": 0})))
        rows = [("I have", chips)]
        if owned is not None:
            stars = []
            for count in range(11):
                stars.append((f"{count}★", owned["stars"] == count,
                              lambda count=count: self.set_craft_setting("owned", {"id": owned["id"], "stars": count})))
            rows.append(("Its stars", stars))
        return rows

    def pick_craft_item(self, item_id):
        self.craft_matches = []
        self.craft_message = None
        entry = getattr(self.craft_panel, "craft_entry", None)
        if entry is not None:
            entry.clear()
        self.craft_settings["owned"] = None       # the owned piece belongs to the last item
        self.set_craft_setting("item", item_id)

    def draw_craft(self, panel, width):
        px = panel.px
        left, right = px(8), width - px(8)
        if self.market_prices is None:
            return self.draw_market_waiting(panel, left, right)

        top = self.draw_craft_search(panel, left, right)
        settings = self.craft_settings
        rows = [
            ("Buy with", [(text, settings["buy"] == value, lambda value=value: self.set_craft_setting("buy", value))
                          for value, text in (("insta_buy", "Insta-buy"), ("buy_order", "Buy order"))]),
            ("Options", [("Craft parts myself", settings["chains"],
                          lambda: self.set_craft_setting("chains", not settings["chains"]))]),
        ]
        rows += self.owned_piece_rows(settings)
        top = self.draw_chip_rows(panel, left, right, top, rows) + px(16)
        if settings["item"] is not None:
            items_info = (self.skyblock_data or {}).get("items_info") or {}
            result = compare_craft_and_buy(settings["item"], self.market_prices, settings, items_info)
            top = self.draw_craft_result(panel, left, right, top, result)
        return self.draw_market_credits(panel, left, right, top + px(24), True) + px(8)

    def draw_craft_search(self, panel, left, right):
        # search box + matches to pick from
        px = panel.px
        height = px(28)
        bottom = px(110)
        matches = []
        if self.craft_message or self.craft_matches:
            bottom += px(44)
        x = left + px(32) + panel.measure("Did you mean:")
        for item_id, name in self.craft_matches:
            chip_width = panel.measure(name, 13, True) + px(24)
            if x + chip_width > right - px(22):
                x = left + px(22)
                bottom += px(36)
            matches.append((item_id, name, x, bottom - px(48), chip_width))
            x += chip_width + px(8)
        panel.outlined_box(left, 0, right, bottom, CARD, CARD_OUTLINE, radius=14, thickness=1)
        title_width = panel.text(left + px(22), px(30), "Is it cheaper to craft or to buy?", ACCENT, size=FONT_TITLE, bold=True)
        note = "Craft flips: coming soon"
        note_x = left + px(22) + title_width + px(16)
        if note_x + panel.measure(note, 13) < right - px(220):     # only when it fits next to Refresh
            panel.text(note_x, px(31), note, MUTED, size=FONT_BODY)
        self.draw_market_refresh(panel, right, 0)

        entry = getattr(panel, "craft_entry", None)
        if entry is None:          # made once per panel; every redraw just places it again
            entry = QLineEdit(panel)
            entry.returnPressed.connect(lambda: self.craft_lookup(entry.text()))
            panel.craft_entry = entry
        y = px(62)
        entry_width = px(280)
        panel.place(left + px(22), y, anchor="nw", window=entry, width=entry_width, height=height)
        x = left + px(22) + entry_width + px(8)
        chip_width = panel.measure("Look up", 13, True) + px(24)
        panel.box(x, y, x + chip_width, y + height, BUTTON, radius=8)
        panel.text(x + chip_width / 2, y + height / 2, "Look up", ACCENT, size=FONT_BODY, bold=True, anchor="center")
        panel.link(x, y, x + chip_width, y + height, lambda: self.craft_lookup(entry.text()))
        if right - x - chip_width > px(240):
            panel.text(x + chip_width + px(12), y + height / 2, "e.g. Terminator, Fiery Crimson", MUTED, size=FONT_SMALL)

        y += height + px(16)
        if self.craft_message:
            panel.text(left + px(22), y + height / 2, self.craft_message, RED, size=FONT_BODY)
        elif self.craft_matches:
            panel.text(left + px(22), y + height / 2, "Did you mean:", MUTED, size=FONT_BODY)
            for item_id, name, x, y, chip_width in matches:
                panel.box(x, y, x + chip_width, y + height, BUTTON, radius=8)
                panel.text(x + chip_width / 2, y + height / 2, name, ACCENT, size=FONT_BODY, bold=True, anchor="center")
                panel.link(x, y, x + chip_width, y + height, lambda item_id=item_id: self.pick_craft_item(item_id))
        return bottom + px(16)

    def draw_craft_result(self, panel, left, right, top, result):
        px = panel.px
        craft = result["craft"]

        def money(value):
            return format_money(value) if value is not None else "—"

        # the materials as rows (parts made yourself are indented under what they're for)
        rows = []
        if craft is not None:
            self.add_craft_rows(rows, craft["materials"], 0)
        missing = []
        for row in rows:
            if row["id"] not in self.market_icons:
                missing.append(row["id"])
        if result["id"] not in self.market_icons:
            missing.append(result["id"])
        if missing:
            self.market_icons.update(self.make_market_icons(missing))
            if not self.offline and self.textures.late_heads:
                self.late_heads()

        compact = right - left < px(800)
        row_height = px(56 if compact else 30)
        height = px(150) + len(rows) * row_height + (px(40) if rows else px(10))
        extras = []
        if craft and craft["unpriced"]:
            line = "Excluded from coin cost"
            for amount in craft["unpriced"]:
                if panel.measure(line + " + " + amount, 13, True) > right - left - px(44):
                    extras.append(line)
                    line = ""
                line += " + " + amount
            extras.append(line)
            height += px(22) * len(extras)
        bottom = top + height
        panel.outlined_box(left, top, right, bottom, CARD, CARD_OUTLINE, radius=14, thickness=1)

        # name + verdict
        x = left + px(22)
        icon = self.market_icons.get(result["id"])
        if icon is not None:
            panel.picture(x, top + px(32), icon, px(34), anchor="w")
            x += px(46)
        panel.text(x, top + px(32), result["name"], RARITY_COLORS.get(result["rarity"], TEXT), size=FONT_TITLE, bold=True)
        if craft and craft["unpriced"] and not craft["cost"]:
            # only paid in bits / tokens / copper...: nothing to compare in coins
            verdict, colour = "Costs " + ", ".join(craft["unpriced"]) + " instead of coins", GOLD
            extras = []
        elif result["difference"] is not None:
            if result["verdict"] == "craft":
                action = "Upgrade yours" if result.get("upgrade") else "Craft it"
                verdict, colour = f"{action}: saves {format_money(result['difference'])}", GREEN
            else:
                verdict, colour = f"Buy it: saves {format_money(-result['difference'])}", BLUE
        elif result["verdict"] == "craft":
            verdict, colour = "Craft it: nobody is selling one right now", GREEN
        elif result["buy_price"] is None:
            verdict, colour = "Not on bazaar or AH", RED
        elif craft:
            verdict, colour = "Buy it: some material prices are missing", BLUE
        elif result.get("drop"):
            verdict, colour = "It's a drop: buy it", BLUE
        else:
            verdict, colour = "No recipe: buy it", BLUE
        panel.text(left + px(22), top + px(72), verdict, colour, size=FONT_LARGE, bold=True)
        for line in extras:
            top += px(22)
            panel.text(left + px(22), top + px(72), line, GOLD, size=FONT_BODY, bold=True)

        sources = {"bazaar": "Bazaar", "ah": "Lowest BIN", "craft": "Craft it", "forge": "Forge",
                   "npc_shop": "NPC shop", "trade": "Trade", "kat": "Kat", "prestige": "Prestige",
                   "stars": "Stars", "coins": "Coins", "drop": "Drop",
                   "owned": "You have it"}
        where = sources.get(result["buy_source"])
        buy_text = money(result["buy_price"]) + (f"  ({where})" if where else "")
        if result["buy_price"] is None:
            buy_text = "Not on bazaar or AH"
        craft_text = "Drop" if result.get("drop") else "no recipe"
        if craft:
            cost = "Incomplete price" if craft.get("missing") else money(craft["cost"])
            if craft["unpriced"] and not craft["cost"]:
                cost = ", ".join(craft["unpriced"])
            craft_text = f"{cost}  ({sources[craft['how']]})"
            if craft["batch"] > 1:
                craft_text += f"  (recipe makes {craft['batch']:g}, this is per item)"
        label_width = px(110)
        panel.text(left + px(22), top + px(104), "Buy price", MUTED, size=FONT_BODY)
        panel.text(left + px(22) + label_width, top + px(104), buy_text, TEXT, size=FONT_BODY, bold=True)
        panel.text(left + px(22), top + px(128), "Craft cost", MUTED, size=FONT_BODY)
        panel.text(left + px(22) + label_width, top + px(128), craft_text, TEXT, size=FONT_BODY, bold=True)

        # materials table
        y = top + px(150)
        if rows:
            panel.text(left + px(22), y + px(14), "Materials", MUTED, size=FONT_BODY, bold=True)
            panel.text(right - px(22), y + px(14), "Total", MUTED, size=FONT_BODY, bold=True, anchor="e")
            panel.text(right - px(160), y + px(14), "Each", MUTED, size=FONT_BODY, bold=True, anchor="e")
            panel.text(right - px(300), y + px(14), "From", MUTED, size=FONT_BODY, bold=True, anchor="e")
            y += px(34)
        for row in rows:
            x = left + px(22) + row["depth"] * px(28)
            if row["depth"]:
                panel.text(x - px(16), y + px(15), "└", FAINT, size=FONT_BODY)
            icon = self.market_icons.get(row["id"])
            if icon is not None:
                panel.picture(x, y + px(15), icon, px(24), anchor="w")
            x += px(32)
            count = f"{row['count']:,.3f}".rstrip("0").rstrip(".")
            label = f"{count}x {row['name']}"
            if row["source"] == "coins":
                label = "1 Coin" if row["count"] == 1 else f"{count} Coins"
            if row["parts"] and row["parts"]["batch"] > 1:
                label += f"  (makes {row['parts']['batch']:g})"
            panel.text(x, y + px(15), label, TEXT, size=FONT_BODY, bold=row["depth"] == 0)
            source = sources.get(row["source"], "—")
            if row["source"] is None and row["price"] is None and is_currency(row["id"]):
                source = "Not sold for coins"
            panel.text(right - px(300), y + row_height - px(15), source, RED if row["source"] is None else MUTED,
                       size=FONT_BODY, anchor="e")
            panel.text(right - px(160), y + row_height - px(15), money(row["price"]), TEXT, size=FONT_BODY, anchor="e")
            panel.text(right - px(22), y + row_height - px(15), money(row["total"]), GOLD, size=FONT_BODY, bold=True, anchor="e")
            y += row_height
        return bottom

    def add_craft_rows(self, rows, materials, depth):
        # flattens the material tree: each part made yourself is followed by its own parts
        for material in materials:
            rows.append({**material, "depth": depth})
            if material["parts"] is not None:
                self.add_craft_rows(rows, material["parts"]["materials"], depth + 1)

    # ----- bits -----

    def set_bits_setting(self, key, value):
        self.bits_settings[key] = value
        self.bits_page_index = 0
        save_setting("bits", self.bits_settings)
        self.redraw_market()

    def turn_bits_page(self, step):
        self.bits_page_index += step
        self.redraw_market()

    def draw_bits(self, panel, width):
        px = panel.px
        left, right = px(8), width - px(8)
        if self.market_prices is None:
            return self.draw_market_waiting(panel, left, right)

        items_info = (self.skyblock_data or {}).get("items_info") or {}
        rows = get_bits_rows(self.market_prices, self.bits_settings, items_info)
        shown, notes = filter_bits(rows, self.bits_settings)

        # header
        priced = len([row for row in rows if row["coins"] is not None])
        height = px(100) + len(notes) * px(22)
        panel.outlined_box(left, 0, right, height, CARD, CARD_OUTLINE, radius=14, thickness=1)
        panel.text(left + px(22), px(30), "Best things to buy with bits", ACCENT, size=FONT_TITLE, bold=True)
        x = left + px(22)
        for text, colour in (("Showing ", MUTED), (str(len(shown)), TEXT), (" out of ", MUTED),
                             (str(priced), TEXT), (" items, sorted by what you get after tax", MUTED)):
            x += panel.text(x, px(64), text, colour, size=FONT_MEDIUM, bold=colour == TEXT)
        for index, (label, text) in enumerate(notes):
            y = px(92) + index * px(22)
            label_width = panel.text(left + px(26), y, f"• {label}: ", TEXT, size=FONT_BODY, bold=True)
            panel.text(left + px(26) + label_width, y, text, MUTED, size=FONT_BODY)
        self.draw_market_refresh(panel, right, 0)
        top = height + px(16)

        # options
        settings = self.bits_settings
        choices = [
            ("Bazaar sale", "sell", (("insta_sell", "Insta-sell"), ("sell_offer", "Sell offer"))),
            ("Sort by", "sort", (("coins_per_bit", "Coins/bit"), ("profit", "Coins"),
                                 ("bits_up", "Bits ↑"), ("bits_down", "Bits ↓"))),
        ]
        option_rows = []
        for label, key, values in choices:
            chips = []
            for value, text in values:
                chips.append((text, settings[key] == value, lambda key=key, value=value: self.set_bits_setting(key, value)))
            option_rows.append((label, chips))
        ignore_chips = []
        for key, text in BITS_TOGGLES:
            ignore_chips.append((text, settings[key], lambda key=key: self.set_bits_setting(key, not settings[key])))
        option_rows.append(("Ignore", ignore_chips))
        top = self.draw_chip_rows(panel, left, right, top, option_rows) + px(16)

        # cards
        top, empty = self.draw_card_pages(panel, left, right, top, shown, px(150), "bits_page_index",
                                          self.turn_bits_page, self.draw_bits_card)
        if empty:
            return self.draw_market_credits(panel, left, right, top + px(100), False) + px(8)
        return self.draw_market_credits(panel, left, right, top + px(48), True) + px(8)

    def draw_bits_card(self, panel, x, y, width, height, row, place):
        lines = [
            ("Coins/bit", f"{row['coins_per_bit']:,.1f}", GREEN),
            ("Bits", f"{row['bits']:,}", TEXT),
            (f"Price ({row['sold_on']})", format_money(row["price"]), TEXT),
            ("After tax", format_money(row["coins"]), TEXT),
        ]
        self.draw_item_card(panel, x, y, width, height, self.market_icons.get(row["id"]), f"{place}. {row['name']}",
                            row["rarity"], lines, self.get_bits_tooltip(row))

    def get_bits_tooltip(self, row):
        code = RARITY_CODES.get(row["rarity"], "§f")
        lore = [
            f"§7Costs: §b{row['bits']:,} Bits",
            f"§7Sells for: §6{format_money(row['price'])} §8({row['sold_on']})",
            f"§7Tax: §c-{format_money(row['tax'])}",
        ]
        if row["extra_names"]:
            lore.append(f"§7Also needs: §f{', '.join(row['extra_names'])} §8(-{format_money(row['extra_cost'])})")
        lore += ["", f"§7You get: §6{format_money(row['coins'])}", f"§7Per bit: §a{row['coins_per_bit']:,.1f} coins"]
        return {"name": code + row["name"], "rarity": row["rarity"], "lore": lore}

    # ---------- item cards (forge + bits share these) ----------

    def draw_card_pages(self, panel, left, right, top, rows, card_height, page_key, turn, draw_card):
        # as many columns as fit, FORGE_ROWS_PER_PAGE rows a page, then Previous / Page x of y / Next
        # page_key: the window attribute holding the page number. Gives (top under the cards, nothing to show?)
        px = panel.px
        gap = px(16)
        inner = right - left
        columns = max(1, int((inner + gap) // (px(FORGE_CARD_WIDTH) + gap)))
        card_width = (inner - gap * (columns - 1)) / columns
        per_page = columns * FORGE_ROWS_PER_PAGE
        pages = max(1, -(-len(rows) // per_page))
        page = max(0, min(getattr(self, page_key), pages - 1))
        setattr(self, page_key, page)
        start = page * per_page
        if not rows:
            panel.outlined_box(left, top, right, top + px(70), CARD, CARD_OUTLINE, radius=14, thickness=1)
            panel.text(left + px(22), top + px(35), "Nothing matches these options.", MUTED)
            return top, True

        page_rows = rows[start:start + per_page]
        for index, row in enumerate(page_rows):
            x = left + (index % columns) * (card_width + gap)
            y = top + (index // columns) * (card_height + gap)
            draw_card(panel, x, y, card_width, card_height, row, start + index + 1)
        top += -(-len(page_rows) // columns) * (card_height + gap)

        middle = (left + right) / 2
        panel.text(middle, top + px(16), f"Page {page + 1} / {pages}", TEXT, size=FONT_MEDIUM, bold=True, anchor="center")
        if page > 0:
            width = panel.text(left + px(8), top + px(16), "‹  Previous", ACCENT, size=FONT_MEDIUM, bold=True)
            panel.link(left, top, left + px(16) + width, top + px(32), lambda: turn(-1))
        if page < pages - 1:
            width = panel.text(right - px(8), top + px(16), "Next  ›", ACCENT, size=FONT_MEDIUM, bold=True, anchor="e")
            panel.link(right - px(16) - width, top, right, top + px(32), lambda: turn(1))
        return top, False

    def draw_item_card(self, panel, x, y, width, height, icon, name, rarity, lines, tooltip):
        # rounded card: picture + name in its rarity colour (cut short to fit), then label ... value rows
        px = panel.px
        panel.outlined_box(x, y, x + width, y + height, CARD, CARD_OUTLINE, radius=14, thickness=1)
        name_x = x + px(16)
        if icon is not None:
            panel.picture(x + px(16), y + px(28), icon, px(30), anchor="w")
            name_x += px(40)
        room = x + width - px(16) - name_x
        while len(name) > 4 and panel.measure(name, 14, True) > room:
            name = name[:-2].rstrip() + "…"
            name = name.replace("……", "…")
        panel.text(name_x, y + px(28), name, RARITY_COLORS.get(rarity, TEXT), size=FONT_MEDIUM, bold=True)
        for index, (label, value, value_colour) in enumerate(lines):
            line_y = y + px(62) + index * px(21)
            panel.text(x + px(16), line_y, label, MUTED, size=FONT_BODY)
            panel.text(x + width - px(16), line_y, value, value_colour, size=FONT_BODY, bold=True, anchor="e")
        panel.hover_box(x, y, x + width, y + height, tooltip)

    def show_overview_page(self):
        data = self.profile_data
        overview, networth, skills = data["overview"], data["networth"], data["skills"]
        accessories, dungeons, pets = data["accessories"], data["dungeons"], data["pets"]
        stat_icons = self.item_icons.get("stats", {})
        skill_icons = self.item_icons.get("skills", {})
        gear = data["armor_and_equipment"]
        self.section_heading.hide()       # the banner already says who this is

        def money(value):
            return format_money(value) if value is not None else "Unavailable"

        stats = [      # label, value, icon key, page it opens (None: no page for it)
            ("Networth", money(networth["total"]) if networth else "Unavailable", "networth", None),
            ("Purse", money(overview["purse"]), "purse", None),
            ("Bank", money(overview["bank"]), "bank", None),
            ("Magical Power", f"{accessories['magical_power']:,}" if accessories else "Unavailable",
             "magical_power", "Accessories" if accessories else None),
        ]
        slayer_xp = sum(boss["xp"] for boss in data["slayer"])
        extras = [     # label, value, colour, page it opens (None: no page for it)
            ("Fairy Souls", overview["fairy_souls"] if overview["fairy_souls"] is not None else "?", PINK, None),
            ("Catacombs", dungeons["catacombs"]["level"] if dungeons else "?", LILAC, "Dungeons"),
            ("Slayer XP", format_money(slayer_xp), GOLD, "Slayer"),
        ]

        def draw(panel, width):
            px = panel.px
            gap = px(16)
            left, right = px(8), width - px(8)
            inner = right - left

            # --- row 1: four stat cards (two per row when narrow) ---
            per_row = 4 if inner >= px(800) else 2 if inner >= px(540) else 1
            box_width = (inner - gap * (per_row - 1)) / per_row
            box_height = px(96)
            for index, (label, value, key, page) in enumerate(stats):
                x = left + (index % per_row) * (box_width + gap)
                y = (index // per_row) * (box_height + gap)
                panel.outlined_box(x, y, x + box_width, y + box_height, CARD, CARD_OUTLINE, radius=14, thickness=1)
                label_width = panel.text(x + px(20), y + px(28), label, MUTED, size=FONT_BODY)
                panel.text(x + px(20), y + px(62), str(value), size=FONT_HERO, bold=True)
                if page:            # the whole card opens its page
                    panel.text(x + px(26) + label_width, y + px(28), "\u203a", ACCENT, size=FONT_MEDIUM, bold=True)
                    panel.link(x, y, x + box_width, y + box_height, lambda page=page: self.show_page(page))
                icon = stat_icons.get(key)
                if icon is not None and box_width > px(240):
                    panel.box(x + box_width - px(76), y + px(20), x + box_width - px(20), y + px(76),
                              blend(ACCENT, CARD, 0.88), radius=28)
                    panel.picture(x + box_width - px(48), y + px(48), icon, px(32), anchor="center")
                if key == "networth" and networth:
                    panel.hover_box(x, y, x + box_width, y + box_height, networth,
                                    None)
            top = ((len(stats) + per_row - 1) // per_row) * (box_height + gap)

            # --- row 2: networth donut | skill progress (stacked when narrow) ---
            two = inner > px(980)
            half = (inner - gap) / 2 if two else inner
            skill_height = max(px(330), self.get_skill_card_height(panel, skills))
            height = skill_height if two else px(330)       # side by side: same height
            self.draw_networth_card(panel, left, top, half, height, networth)
            skill_left, skill_top = (left + half + gap, top) if two else (left, top + height + gap)
            self.draw_skill_card(panel, skill_left, skill_top, half, skill_height, skills, skill_icons)
            top = skill_top + skill_height + gap

            # --- row 3: active pet | fairy souls, catacombs, slayer ---
            small = px(96)
            self.draw_active_pet_card(panel, left, top, half, small, pets["active"])
            extra_left, extra_top = (left + half + gap, top) if two else (left, top + small + gap)
            panel.outlined_box(extra_left, extra_top, extra_left + half, extra_top + small,
                               CARD, CARD_OUTLINE, radius=14, thickness=1)
            column = half / len(extras)
            for index, (label, value, colour, page) in enumerate(extras):
                x = extra_left + index * column
                if index:
                    panel.line(x, extra_top + px(22), x, extra_top + small - px(22), fill=CARD_OUTLINE)
                label_width = panel.text(x + px(20), extra_top + px(32), label, MUTED, size=FONT_BODY)
                panel.text(x + px(20), extra_top + px(64), str(value), colour, size=FONT_BIG, bold=True)
                if page:            # the whole column opens its page
                    panel.text(x + px(26) + label_width, extra_top + px(32), "\u203a", ACCENT, size=FONT_MEDIUM, bold=True)
                    panel.link(x + px(4), extra_top + px(8), x + column - px(4), extra_top + small - px(8),
                               lambda page=page: self.show_page(page))
            top = extra_top + small + gap

            # --- row 4: armour | equipment ---
            cards = [("Armour", "armor", gear.get("armor_set")), ("Equipment", "equipment", None)]
            gear_height = max(self.get_gear_card_height(panel, half, gear, key, armor_set)
                              for _, key, armor_set in cards)
            for index, (title, key, armor_set) in enumerate(cards):
                x, y = (left + index * (half + gap), top) if two else (left, top + index * (gear_height + gap))
                self.draw_gear_card(panel, x, y, half, gear_height, title, gear, key, armor_set)
            bottom = top + gear_height if two else top + 2 * gear_height + gap
            return bottom + px(8)

        self.add_panel(self.page_frame, draw)

    def draw_card_title(self, panel, left, top, width, title, link=None, command=None):
        px = panel.px
        panel.text(left + px(22), top + px(32), title, size=FONT_TITLE, bold=True)
        if link:
            link_width = panel.text(left + width - px(22), top + px(32), link + "  \u203a", ACCENT,
                                    size=FONT_BODY, bold=True, anchor="e")
            panel.link(left + width - px(30) - link_width, top + px(18), left + width - px(14),
                       top + px(46), command)

    def draw_networth_card(self, panel, left, top, width, height, networth):
        px = panel.px
        panel.outlined_box(left, top, left + width, top + height, CARD, CARD_OUTLINE, radius=14, thickness=1)
        self.draw_card_title(panel, left, top, width, "Networth breakdown")
        if not networth:
            panel.text(left + px(22), top + px(80), "Networth unavailable", MUTED)
            return
        parts = [("Purse", networth["purse"]), ("Bank", networth["bank"])]
        parts += [(name.replace("_", " ").title(), value) for name, value in networth["containers"].items()]
        parts = sorted((part for part in parts if part[1] > 0), key=lambda part: part[1], reverse=True)
        if len(parts) > DONUT_SLICES:          # biggest five, the rest as "Other"
            biggest = DONUT_SLICES - 1
            parts = parts[:biggest] + [("Other", sum(value for _, value in parts[biggest:]))]
        colors = DONUT_COLORS[:len(parts)]

        size = min(px(220), height - px(90), round(width * 0.45))
        donut_x, donut_y = left + px(24), top + px(66) + (height - px(66) - size) // 2 - px(8)
        # made at the screen's real pixel size (125% scaling = 1.25x): Qt never stretches it, edges stay smooth
        scale = panel.devicePixelRatioF()
        donut = make_donut([value for _, value in parts], colors, round(size * scale), round(px(22) * scale))
        panel.picture(donut_x, donut_y, donut, size)
        middle_x, middle_y = donut_x + size / 2, donut_y + size / 2
        panel.text(middle_x, middle_y - px(10), format_money(networth["total"]), size=FONT_BIG, bold=True, anchor="center")
        panel.text(middle_x, middle_y + px(16), "Total coins", MUTED, size=FONT_SMALL, anchor="center")
        panel.hover_box(donut_x, donut_y, donut_x + size, donut_y + size, networth,
                        None)

        legend_left = donut_x + size + px(28)
        legend_right = left + width - px(22)
        row = px(34)
        legend_top = middle_y - row * len(parts) / 2 + row / 2
        for index, ((name, value), colour) in enumerate(zip(parts, colors)):
            y = legend_top + index * row
            dot = px(10)
            panel.box(legend_left, y - dot / 2, legend_left + dot, y + dot / 2, colour, radius=5)
            panel.text(legend_left + px(20), y, name, MUTED, size=FONT_BODY)
            panel.text(legend_right, y, format_money(value), size=FONT_BODY, bold=True, anchor="e")

    def get_skill_card_height(self, panel, skills):
        px = panel.px
        rows = (len(skills) + 1) // 2
        return px(66) + rows * px(60) + px(10)

    def draw_skill_card(self, panel, left, top, width, height, skills, icons):
        px = panel.px
        panel.outlined_box(left, top, left + width, top + height, CARD, CARD_OUTLINE, radius=14, thickness=1)
        self.draw_card_title(panel, left, top, width, "Skills")
        if not skills:
            panel.text(left + px(22), top + px(80), "Skills unavailable (Skills API may be disabled)", MUTED)
            return
        maxed = sum(skill["level"] >= skill["max_level"] for skill in skills)
        panel.text(left + width - px(22), top + px(32), f"{maxed} of {len(skills)} maxed", MUTED,
                   size=FONT_BODY, bold=True, anchor="e")
        column = (width - px(44) - px(28)) / 2
        for index, skill in enumerate(skills):
            x = left + px(22) + (index % 2) * (column + px(28))
            y = top + px(66) + (index // 2) * px(60)
            self.draw_thick_bar(panel, x, y, column, skill, icons.get(skill["name"]))
            panel.hover_box(x - px(8), y - px(6), x + column + px(8), y + px(44), self.get_skill_tooltip(skill))

    def get_skill_tooltip(self, skill):
        lore = [f"§7Level: §a{skill['level']}§7/§a{skill['max_level']}", ""]
        if skill.get("capped"):
            lore += [f"§cStuck at the level cap ({skill['cap']})", "§7You have the XP for more levels, but the",
                     "§7cap has to be raised first. " + skill["cap_hint"] + ".",
                     f"§7XP past the cap: §e{format_money(skill['overflow_xp'])}", ""]
        elif skill.get("cap", skill["max_level"]) < skill["max_level"]:
            lore += [f"§7Level cap: §a{skill['cap']}§7. " + skill["cap_hint"] + ".", ""]
        if skill["level"] >= skill["max_level"]:
            lore += ["§b§lMAX LEVEL", f"§7Overflow XP: §e{format_money(skill['overflow_xp'])}"]
        else:
            needed = skill["xp_needed"]
            lore.append(f"§7Progress: §e{format_money(skill['current_xp'])}§7/§e{format_money(needed)} XP")
            if needed:
                lore.append(f"§7To Level {skill['level'] + 1}: §e{skill['current_xp'] / needed * 100:.1f}%")
        return {"name": skill["name"], "rarity": None, "lore": lore}

    def draw_skill_tree(self, panel, width, tree, changed=(), origin=(0, 0)):
        # HotM / HotF grid like in-game: one square per perk, lines join neighbours
        # origin: top-left corner on the panel (the Mining page draws it inside a card)
        px = panel.px
        cell, gap = px(40), px(10)
        step = cell + gap
        left = origin[0] + (width - (tree["width"] * step - gap)) / 2
        top = origin[1] + px(6)
        spots = {}
        for perk in tree["perks"]:
            spots[perk["x"], perk["y"]] = perk
        for x, y in spots:
            middle_x, middle_y = left + x * step + cell / 2, top + y * step + cell / 2
            if (x + 1, y) in spots:
                panel.box(middle_x, middle_y - px(2), middle_x + step, middle_y + px(2), BAR_BACKGROUND, px(2))
            if (x, y + 1) in spots:
                panel.box(middle_x - px(2), middle_y, middle_x + px(2), middle_y + step, BAR_BACKGROUND, px(2))
        for (x, y), perk in spots.items():
            colour = GREEN if perk["level"] >= perk["max"] else GOLD if perk["level"] else FAINT
            if not perk["enabled"]:
                colour = blend(CARD, colour, 0.45)        # switched off in-game
            x0, y0 = left + x * step, top + y * step
            fill = blend(CARD, colour, 0.22 if perk["level"] else 0.08)
            outline = PINK if perk["id"] in changed else GOLD if perk["selected"] else colour
            panel.outlined_box(x0, y0, x0 + cell, y0 + cell, fill, outline, radius=px(8),
                               thickness=px(3) if perk["selected"] or perk["id"] in changed else 1.5)
            if perk["max"] > 1 and perk["level"]:
                panel.text(x0 + cell / 2, y0 + cell / 2, perk["level"], colour, size=px(13), bold=True, anchor="center")
            panel.hover_box(x0, y0, x0 + cell, y0 + cell, self.get_perk_tooltip(perk))
        return top + tree["height"] * step - gap + px(8)

    def get_perk_tooltip(self, perk):
        if perk["level"] >= perk["max"]:
            lore = [f"§7Level §a{perk['level']}§7/§a{perk['max']}  §a§lMAXED"]
        elif perk["level"]:
            lore = [f"§7Level §e{perk['level']}§7/§e{perk['max']}"]
        else:
            lore = [f"§8Not unlocked §7(max {perk['max']})"]
        if perk["powder"]:
            lore.append(f"§7Uses §b{perk['powder']}")
        if perk["selected"]:
            lore.append("§6Selected ability")
        if not perk["enabled"]:
            lore.append("§cSwitched off")
        return {"name": perk["name"], "rarity": None, "lore": lore}

    # ---------- gear (on the overview) ----------

    def get_bonus_lines(self, panel, width, bonus):
        # "Bonus: 580 Def // 660 HP // ..." split into lines that fit the card
        stats = sorted(bonus, key=lambda stat: STAT_ORDER.index(stat["name"])
                       if stat["name"] in STAT_ORDER else len(STAT_ORDER))
        parts = [(f"{stat['total']:,.0f} {STAT_SHORT.get(stat['name'], stat['name'])}",
                  card_color(stat["colour"])) for stat in stats]
        lines, line, used = [], [], panel.measure("Bonus: ", 13, True)
        for text, colour in parts:
            needed = panel.measure(" // " + text, 13, True)
            if line and used + needed > width:
                lines.append(line)
                line, used = [], 0
            line.append((text, colour))
            used += needed
        if line:
            lines.append(line)
        return lines

    def get_gear_card_height(self, panel, width, gear, key, armor_set):
        px = panel.px
        lines = len(self.get_bonus_lines(panel, width - px(44), gear.get(key + "_bonus") or []))
        text_lines = (1 if armor_set else 0) + lines
        return px(52) + text_lines * px(24) + px(12) + px(64) + px(20)

    def draw_gear_card(self, panel, left, top, width, height, title, gear, key, armor_set):
        px = panel.px
        panel.outlined_box(left, top, left + width, top + height, CARD, CARD_OUTLINE, radius=14, thickness=1)
        self.draw_card_title(panel, left, top, width, title)
        x, y = left + px(22), top + px(64)
        if armor_set:
            label = panel.text(x, y, "Set: ", MUTED, size=FONT_BODY, bold=True)
            panel.text(x + label, y, armor_set["name"], RARITY_COLORS.get(armor_set["rarity"], TEXT),
                       size=FONT_BODY, bold=True)
            y += px(24)
        for index, line in enumerate(self.get_bonus_lines(panel, width - px(44), gear.get(key + "_bonus") or [])):
            line_x = x + (panel.text(x, y, "Bonus: ", MUTED, size=FONT_BODY, bold=True) if index == 0 else 0)
            for number, (text, colour) in enumerate(line):
                if number or index:
                    line_x += panel.text(line_x, y, " // " if number else "// ", FAINT, size=FONT_BODY, bold=True)
                line_x += panel.text(line_x, y, text, colour, size=FONT_BODY, bold=True)
            y += px(24)

        # one rarity-coloured tile per slot; hover for the lore
        tile, tile_gap = px(64), px(12)
        tile_top = top + height - px(20) - tile
        icons = self.item_icons.get(key) or [None] * len(gear[key])
        for index, (item, icon) in enumerate(zip(gear[key], icons)):
            tile_left = x + index * (tile + tile_gap)
            if item["name"] == "Empty":
                picture = make_gear_tile(tile, px(12), blend(MUTED, CARD, 0.85))
            else:
                recombobulated = any("§k" in line for line in item["lore"][-2:])
                picture = make_gear_tile(tile, px(12), RARITY_COLORS.get(item["rarity"], MUTED),
                                         GOLD if recombobulated else None)
            panel.image(tile_left, tile_top, anchor="nw",
                               image=picture)
            if icon is not None:
                panel.picture(tile_left + tile / 2, tile_top + tile / 2, icon, px(44), anchor="center")
            if item["lore"]:
                panel.hover_box(tile_left, tile_top, tile_left + tile, tile_top + tile, item)

    def draw_thick_bar(self, panel, x, y, width, level_data, icon=None, level_text=None):
        # icon, "Farming .... 60", thick bar under it; mint when maxed, blue while levelling
        px = panel.px
        text_x = x
        if icon is not None:
            panel.picture(x + px(14), y + px(18), icon, px(28), anchor="center")
            text_x = x + px(40)
        maxed = level_data["level"] >= level_data["max_level"]
        needed = level_data["xp_needed"]
        fill = 1 if maxed else (level_data["current_xp"] / needed if needed else 0)
        colour = ACCENT if maxed else BLUE
        panel.text(text_x, y + px(10), level_data["name"], size=FONT_MEDIUM, bold=True)
        panel.text(x + width, y + px(10), level_text or str(level_data["level"]), colour,
                   size=FONT_MEDIUM, bold=True, anchor="e")
        panel.bar(text_x, y + px(26), x + width - text_x, px(10), fill, colour)

    def draw_active_pet_card(self, panel, left, top, width, height, pet):
        px = panel.px
        panel.outlined_box(left, top, left + width, top + height, CARD, CARD_OUTLINE, radius=14, thickness=1)
        if not pet:
            panel.text(left + px(22), top + height / 2, "No active pet", MUTED, size=FONT_MEDIUM)
            self.draw_pets_link(panel, left, top, width, height)
            return
        icon = self.item_icons.get("pets", {}).get((pet["type"], pet["rarity"], pet.get("skin")))
        colour = RARITY_COLORS.get(pet["rarity_name"], MUTED)
        tile = px(60)
        tile_top = top + (height - tile) / 2
        panel.box(left + px(18), tile_top, left + px(18) + tile, tile_top + tile, blend(colour, CARD, 0.78), radius=12)
        if icon is not None:
            panel.picture(left + px(18) + tile / 2, tile_top + tile / 2, icon, px(46), anchor="center")
        text_x = left + px(18) + tile + px(16)
        panel.text(text_x, top + px(32), "Active pet", MUTED, size=FONT_BODY)
        self.draw_pets_link(panel, left, top, width, height)
        panel.text(text_x, top + px(62), pet["name"], colour, size=FONT_TITLE, bold=True)
        level_x = text_x + panel.measure(pet["name"], 18, True) + px(12)
        panel.text(level_x, top + px(63), f"Lvl {pet['level']}", MUTED, size=FONT_MEDIUM, bold=True)
        panel.hover_box(left, top, left + width, top + height, self.get_pet_tooltip(pet))

    def draw_pets_link(self, panel, left, top, width, height):
        px = panel.px
        right, middle = left + width - px(22), top + height / 2
        link_width = panel.text(right, middle, "All pets  \u203a", ACCENT, size=FONT_BODY, bold=True, anchor="e")
        panel.link(right - link_width - px(8), middle - px(16), right + px(8), middle + px(16),
                   lambda: self.show_page("Pets"))

    def show_dungeons_page(self):
        dungeons = self.profile_data["dungeons"]
        if not dungeons:
            self.show_message("No dungeon data available.")
            return

        self.add_panel(self.add_card("Catacombs", outline=True),
                       lambda panel, width: self.draw_catacombs_card(panel, width, dungeons))
        self.add_panel(self.add_card("Classes", outline=True),
                       lambda panel, width: self.draw_class_tiles(panel, width, dungeons))

        for title, key in (("Floor Completions", "normal_floors"),
                           ("Master Mode Completions", "master_floors")):
            stats = [(floor["name"], f"{int(floor['completions']):,}") for floor in dungeons[key]]
            # hover a floor for its run stats
            tooltips = [self.get_floor_tooltip(floor, key == "master_floors") for floor in dungeons[key]]
            heads = self.item_icons.get("dungeons", {}).get(key)
            self.add_panel(self.add_card(title, outline=FLOOR_OUTLINES[key]),   # green / red
                           # values passed in now (key=key...): a lambda reads loop variables late
                           lambda panel, width, stats=stats, tooltips=tooltips, heads=heads, key=key:
                           self.draw_stat_row(panel, panel.px(16), 0, width - panel.px(32), stats,
                                              tooltips, heads, boxes=FLOOR_OUTLINES[key]) + panel.px(8))

    def get_fraction_level(self, level_data):
        # 39 + 7.86M / 12M -> 39.66
        if level_data["level"] >= level_data["max_level"] or not level_data["xp_needed"]:
            return float(level_data["level"])
        return level_data["level"] + level_data["current_xp"] / level_data["xp_needed"]

    def draw_level_ring(self, panel, x, y, size, level_data, colour, caption):
        # progress ring with the level in the middle, XP to go under it
        px = panel.px
        maxed = level_data["level"] >= level_data["max_level"]
        fill = 1 if maxed else self.get_fraction_level(level_data) - level_data["level"]
        scale = panel.devicePixelRatioF()
        ring = make_donut([fill, 1 - fill], [ACCENT if maxed else colour, BAR_BACKGROUND],
                          round(size * scale), round(px(RING_THICKNESS) * scale))
        panel.picture(x, y, ring, size)
        middle_x, middle_y = x + size / 2, y + size / 2
        panel.text(middle_x, middle_y - px(8), str(level_data["level"]), ACCENT if maxed else TEXT, size=FONT_HERO,
                   bold=True, anchor="center")
        panel.text(middle_x, middle_y + px(22), caption, MUTED, size=FONT_SMALL, anchor="center")
        if maxed:
            xp_text = f"MAX  ·  {format_money(level_data['overflow_xp'])} overflow"
        else:
            xp_text = f"{format_money(level_data['current_xp'])} / {format_money(level_data['xp_needed'])} XP"
        panel.text(middle_x, y + size + px(16), xp_text, MUTED, size=FONT_SMALL, anchor="center")
        panel.hover_box(x, y, x + size, y + size + px(26), self.get_skill_tooltip(level_data))
        return y + size + px(30)

    def draw_catacombs_card(self, panel, width, dungeons):
        # ring for the Catacombs level, coloured stat tiles beside it (under it when narrow)
        px = panel.px
        left, right = px(16), width - px(16)
        size = px(RING_SIZE)
        selected = dungeons.get("selected_class")
        secrets = dungeons.get("secrets")
        runs = 0
        for key in ("normal_floors", "master_floors"):
            for floor in dungeons[key]:
                runs += int(floor["completions"])
        classes = dungeons["class_levels"]
        average = sum(self.get_fraction_level(level) for level in classes) / len(classes) if classes else 0
        best = []
        for prefix, key in (("F", "highest_floor_normal"), ("M", "highest_floor_master")):
            if dungeons.get(key) is not None:
                best.append("Entrance" if prefix == "F" and dungeons[key] == 0 else f"{prefix}{dungeons[key]}")
        class_colour = get_class_colour((selected or "").title())
        tiles = [
            ("Selected Class", selected.title() if selected else "None", class_colour,
             ["§7The class you play dungeons as right now."]),
            ("Secrets Found", f"{secrets:,}" if secrets is not None else "?", GOLD,
             ["§7Hidden chests, items, bats and levers found", "§7in dungeon rooms, all floors."]),
            ("Secrets / Run", f"{secrets / runs:.1f}" if secrets and runs else "-", GOLD,
             ["§7Secrets found for each run completed.", "§8Counts every floor and Master Mode."]),
            ("Runs Completed", f"{runs:,}", BLUE, ["§7Every floor completion, normal and Master Mode."]),
            ("Best Floors", "  ·  ".join(best) or "None", RED,
             ["§7Highest floor beaten in normal and Master Mode."]),
            ("Class Average", f"{average:.2f}", GREEN,
             ["§7All five class levels averaged,", "§7progress to the next level counted."]),
        ]
        stacked = right - left - size - px(28) < px(420)
        tiles_left = left if stacked else left + size + px(28)
        tiles_top = size + px(40) if stacked else px(4)
        room = right - tiles_left
        columns = 3 if room >= px(480) else 2
        gap = px(12)
        tile_width = (room - gap * (columns - 1)) / columns
        tile_height = px(68)
        ring_x = (left + right - size) / 2 if stacked else left
        ring_bottom = self.draw_level_ring(panel, ring_x, px(4), size, dungeons["catacombs"], BLUE, "Catacombs")
        for index, (title, value, colour, lore) in enumerate(tiles):
            x = tiles_left + (index % columns) * (tile_width + gap)
            y = tiles_top + (index // columns) * (tile_height + gap)
            panel.outlined_box(x, y, x + tile_width, y + tile_height, blend(colour, CARD, 0.9),
                               blend(colour, CARD, 0.45), radius=12, thickness=1.5)
            panel.text(x + px(14), y + px(20), title, MUTED, size=FONT_SMALL)
            panel.text(x + px(14), y + px(46), value, colour, size=FONT_STAT, bold=True)
            panel.hover_box(x, y, x + tile_width, y + tile_height, {"name": title, "rarity": None, "lore": lore})
        rows = (len(tiles) + columns - 1) // columns
        tiles_bottom = tiles_top + rows * (tile_height + gap) - gap
        return max(ring_bottom, tiles_bottom) + px(8)

    def draw_class_tiles(self, panel, width, dungeons):
        # one tile per class in its own colour; the selected class is lit up
        px = panel.px
        left, inner = px(16), width - px(32)
        classes = dungeons["class_levels"]
        selected = (dungeons.get("selected_class") or "").title()
        columns = 5 if inner >= px(900) else 3 if inner >= px(540) else 2
        gap = px(12)
        tile_width = (inner - gap * (columns - 1)) / columns
        tile_height = px(124)
        icons = self.item_icons.get("classes", {})
        for index, level_data in enumerate(classes):
            name = level_data["name"]
            colour = get_class_colour(name)
            chosen = name == selected
            maxed = level_data["level"] >= level_data["max_level"]
            x = left + (index % columns) * (tile_width + gap)
            y = (index // columns) * (tile_height + gap)
            panel.outlined_box(x, y, x + tile_width, y + tile_height, blend(colour, CARD, 0.82 if chosen else 0.92),
                               colour if chosen else blend(colour, CARD, 0.55), radius=14,
                               thickness=px(2.5) if chosen else 1.5)
            name_x = x + px(14)
            icon = icons.get(name)
            if icon is not None:
                panel.picture(x + px(14), y + px(24), icon, px(26), anchor="w")
                name_x += px(34)
            panel.text(name_x, y + px(24), name, TEXT, size=FONT_MEDIUM, bold=True)
            if chosen:
                panel.text(x + tile_width - px(12), y + px(24), "SELECTED", colour, size=FONT_TINY, bold=True,
                           anchor="e")
            panel.text(x + px(14), y + px(64), str(level_data["level"]), ACCENT if maxed else colour,
                       size=FONT_HERO, bold=True)
            fill = 1 if maxed else self.get_fraction_level(level_data) - level_data["level"]
            panel.bar(x + px(14), y + px(90), tile_width - px(28), px(8), fill, ACCENT if maxed else colour)
            if maxed:
                xp_text = "MAX"
            else:
                xp_text = f"{format_money(level_data['current_xp'])} / {format_money(level_data['xp_needed'])} XP"
            panel.text(x + px(14), y + px(110), xp_text, MUTED, size=FONT_TINY)
            panel.hover_box(x, y, x + tile_width, y + tile_height, self.get_skill_tooltip(level_data))
        rows = (len(classes) + columns - 1) // columns
        return rows * (tile_height + gap) - gap + px(8)

    def show_slayer_page(self):  # all boss cards on one drawn panel
        bosses = [boss for boss in self.profile_data["slayer"] if boss["xp"] > 0]
        if not bosses:
            self.show_message("This player hasn't done any slayer yet.")
            return

        total_xp = sum(boss["xp"] for boss in bosses)
        self.section_heading.setText(f"Slayer  \u00b7  {total_xp:,} XP")

        def draw(panel, width):
            # two boss cards per row, drawn as rounded boxes
            px = panel.px
            gap = px(16)
            columns = 2 if width >= px(940) else 1
            card_width = (width - px(16) - gap * (columns - 1)) / columns
            card_height = px(178)
            for index, boss in enumerate(bosses):
                left = px(8) + (index % columns) * (card_width + gap)
                top = px(8) + (index // columns) * (card_height + gap)
                panel.outlined_box(left, top, left + card_width, top + card_height, CARD, CARD_OUTLINE,
                                   radius=14, thickness=1)
                self.draw_slayer_card(panel, left, top, card_width, boss)
            rows = -(-len(bosses) // columns)
            return px(8) + rows * (card_height + gap) - gap + px(8)

        self.add_panel(self.page_frame, draw)

    def draw_slayer_card(self, panel, left, top, width, boss):
        px = panel.px
        middle = left + width / 2

        # boss head + name, centred
        name = boss["display_name"].upper()
        icon = self.item_icons.get("slayer", {}).get(boss["name"])
        name_width = panel.measure(name, 16, True) + (px(36) if icon is not None else 0)
        x = middle - name_width / 2
        if icon is not None:
            panel.picture(x, top + px(26), icon, px(28), anchor="w")
            x += px(36)
        panel.text(x, top + px(26), name, size=FONT_LARGE, bold=True)

        # TIER I ... TIER V, TOTAL
        columns = [(f"TIER {ROMAN_TIERS[i]}", kills) for i, kills in enumerate(boss["tier_kills"])]
        columns.append(("TOTAL", boss["total_kills"]))
        column_width = (width - px(24)) / len(columns)
        for index, (label, kills) in enumerate(columns):
            x = left + px(12) + column_width * (index + 0.5)
            panel.text(x, top + px(58), label, MUTED, size=FONT_TINY, bold=True, anchor="center")
            panel.text(x, top + px(78), f"{kills:,}", size=FONT_MEDIUM, bold=True, anchor="center")

        panel.text(middle, top + px(108), f"{boss['name'].title()} Level {boss['level']}", MUTED, anchor="center")
        next_xp = boss["next_level_total_xp"]
        if next_xp is None:
            fill, color, xp_text = 1, ACCENT, f"{format_money(boss['xp'])} XP  \u00b7  MAX"
        else:
            fill, color = boss["xp"] / next_xp, BLUE
            xp_text = f"{format_money(boss['xp'])} / {format_money(next_xp)} XP"
        panel.bar(left + px(12), top + px(122), width - px(24), px(12), fill, color)
        panel.text(middle, top + px(152), xp_text, MUTED, anchor="center")

    # ---------- accessories ----------

    def get_owned_tooltip(self, entry):
        # real lore, plus where it is and why it doesn't count (like SkyCrypt)
        if not entry.get("inactive_reason"):
            return entry
        lore = entry["lore"] + ["", f"§7Inactive: §c{entry['inactive_reason']}"]
        if entry.get("missing_too") or entry.get("stored_in"):
            lore.append(f"§6Not active anywhere: put it in your bag for §a+{entry['magical_power']} MP")
        return dict(entry, lore=lore)

    def get_accessory_tooltip(self, entry):
        # lore for accessories the player doesn't own
        code = RARITY_CODES.get(entry["rarity"], "§f")
        lore = []
        if entry.get("upgrade_from"):
            lore.append(f"§7Upgrade from: §f{entry['upgrade_from']}")
        lore.append(f"§7Magical Power: §a+{entry['magical_power']}")
        if entry.get("price"):
            lore.append(f"§7Price: §6{format_money(entry['price'])}")
        if entry.get("crafted"):
            lore.append(f"§7Craft from yours: §a{format_money(entry['craft']['cost'])}")
            if entry.get("buy_cost") is not None:
                lore.append(f"§7Sell yours + buy: §6{format_money(entry['buy_cost'])}")
            if entry["craft"]["unknown"]:
                lore.append("§8Check: " + ", ".join(entry["craft"]["unknown"]))
        hint = entry.get("craft_hint")
        if hint:
            lore.append(f"§7Craft from yours: §e{format_money(hint['cost'])} §8(needs " + ", ".join(hint["needs"]) + ")")
        note = entry.get("recomb_note")
        if note:
            lore.append(f"§7Yours is recombobulated: §e{note['now']:+d} MP §7swapping it as is")
            if note["recombed"] is not None:
                lore.append(f"§7Recomb the new one too: §a{note['recombed']:+d} MP")
        if entry.get("per_power"):
            lore.append(f"§7Per MP: §6{format_money(entry['per_power'])}")
        elif not entry.get("price"):
            lore.append("§8No price (can't be bought or sold)")
        lore += ["", f"{code}§l{entry['rarity'].upper()} ACCESSORY"]
        return {"name": entry["name"], "rarity": entry["rarity"], "lore": lore}

    CHEAPEST_PER_PAGE = 15

    def get_id_display(self, item_id, items_info):
        # SkyBlock id -> display data like gear.py makes (None: nothing to draw it from)
        info = items_info.get(item_id)
        skin_id = item_id
        if item_id.startswith("RUNE_"):
            kind, level = item_id[5:].rsplit("_", 1)
            skin_id = f"{kind}_RUNE;{level}"          # NEU's name: "RUNE_LAVA_1" -> "LAVA_RUNE;1"
        skin_url = get_skin_url(skin_id)            # NEU's skin: some heads lack one in Hypixel's list
        if info:
            display = get_resource_display(info)
            if skin_url and not display["skin_url"]:
                display["skin_url"], display["item_model"] = skin_url, None
            return display
        if skin_url:
            return {"slot": "", "name": item_id, "rarity": None, "stars": 0, "master_stars": 0,
                    "item_id": 0, "damage": 0, "skin_url": skin_url, "leather_color": None,
                    "item_model": None, "lore": []}
        return None

    def get_sack_name(self, item_id, display):
        # "RUNE_BLOOD_2_1" -> "Blood 2 Rune I"; anything else: its name, or the id tidied up
        if item_id.startswith("RUNE_"):
            kind, level = item_id[5:].rsplit("_", 1)
            roman = ROMAN_TIERS[int(level) - 1] if level.isdigit() and 0 < int(level) <= 5 else level
            return f"{kind.replace('_', ' ').title()} Rune {roman}"
        if display and display["name"] != item_id:
            return display["name"]
        return item_id.replace("_", " ").title()

    def get_id_icon(self, display, size=LARGE_HEAD_SIZE):
        if display is None:
            return None
        try:
            return self.textures.get_item_icon(display, size=size)
        except Exception:
            return None                    # a broken picture should never stop the page

    def get_section_note(self, name):
        # small grey text next to a section's name
        storage = self.profile_data["storage"]
        bags = {bag["name"]: bag for bag in storage["bags"]}
        if name == "Backpack":
            return f"{len(storage['backpacks'])} backpacks"
        if name in ("Ender Chest", "Rift Ender Chest"):
            pages = storage["rift_ender_chest" if name.startswith("Rift") else "ender_chest"]
            return f"{len(pages)} pages"
        if name == "Sacks":
            return f"{len(storage['sacks'])} items"
        if name in bags:
            return f"{bags[name]['used']} / {len(bags[name]['slots'])}"
        return None

    def get_pet_tooltip(self, pet, missing=False):
        # in-game style lore for the hover box (same tooltip as gear)
        rarity_code = RARITY_CODES.get(pet["rarity_name"], "§f")
        if missing:
            return {"name": pet["name"], "rarity": pet["rarity_name"],
                    "lore": [f"{rarity_code}§l{pet['rarity_name'].upper()} PET", "", "§cNot collected yet"]}

        lore = [f"§8{pet['rarity_name']} Pet"]
        if pet["stats"]:
            lore.append("")
            for stat, value in pet["stats"].items():
                lore.append(f"§7{stat.replace('_', ' ').title()}: §a+{format_stat(value)}")

        lore.append("")
        if pet["held_item_name"]:
            lore.append(f"§7Held Item: §6{pet['held_item_name']}")
        if pet["skin_name"]:
            lore.append(f"§7Skin: §d{pet['skin_name']}")
        if pet["candy_used"]:
            lore.append(f"§7Pet Candy Used: §e{pet['candy_used']}§7/§e10")

        if pet["xp_needed"] is None:
            lore.append("§b§lMAX LEVEL")
        else:
            percent = pet["current_xp"] / pet["xp_needed"] * 100
            lore.append(f"§7Progress to Level {pet['level'] + 1}: §e{percent:.1f}%")
            lore.append(f"§e{format_money(pet['current_xp'])}§6/§e{format_money(pet['xp_needed'])}")
        lore.append(f"§7Total XP: §e{format_money(pet['exp'])}")

        return {"name": f"[Lvl {pet['level']}] {pet['name']}", "rarity": pet["rarity_name"], "lore": lore}

    # ================= building blocks =================
    def draw_stat_row(self, panel, left, top, width, stats, tooltips=None, icons=None, boxes=None):
        # a row of "small grey label / big value" pairs, spread evenly
        # tooltips: one hover box per pair (e.g. dungeon floors); icons: a picture before each pair
        # boxes: an outline colour -> each pair sits in its own outlined box
        px = panel.px
        columns = max(1, min(len(stats), int(width // px(150))))
        column = width / columns
        first = top
        inset = px(10) if boxes else 0          # content starts this far inside its box
        for index, (label, value) in enumerate(stats):
            start = left + index % columns * column
            top = first + index // columns * px(72 if boxes else 56)
            if boxes:
                panel.outlined_box(start, top + px(2), start + column - px(10), top + px(66), None, boxes)
            x, y = start + inset, top + (px(6) if boxes else 0)
            if icons and index < len(icons) and icons[index] is not None:
                panel.picture(x, y + px(26), icons[index], px(36), anchor="w")   # boss head
                x += px(44)
            panel.text(x, y + px(10), label, MUTED)
            panel.text(x, y + px(34), str(value), size=FONT_STAT, bold=True)
            if tooltips and tooltips[index]:
                if boxes:
                    panel.hover_box(start, top + px(2), start + column - px(10), top + px(66), tooltips[index])
                else:
                    panel.hover_box(start - px(8), top, start + column - px(12), top + px(52), tooltips[index])
        return top + (px(72) if boxes else px(56))

    def get_floor_tooltip(self, floor, master):
        # in-game style lore for one dungeon floor's run stats
        stats = floor["stats"]
        lore = [f"§7Completions: §a{int(floor['completions']):,}"]
        if "times_played" in stats:
            lore.append(f"§7Times Played: §f{int(stats['times_played']):,}")
        if "best_score" in stats:
            score = int(stats["best_score"])
            lore.append(f"§7Best Score: {get_score_grade(score)} §8({score})")
        lore.append("")
        for key, label in (("fastest_time", "Fastest Run"), ("fastest_time_s", "Fastest S"),
                           ("fastest_time_s_plus", "Fastest S+")):
            if key in stats:
                lore.append(f"§7{label}: §e{format_run_time(stats[key])}")
        lore.append("")
        for key, label in (("mobs_killed", "Mobs Killed"), ("most_mobs_killed", "Most Mobs in a Run"),
                           ("watcher_kills", "Watcher Kills")):
            if key in stats:
                lore.append(f"§7{label}: §f{int(stats[key]):,}")
        damage = {key[len("most_damage_"):]: value for key, value in stats.items() if key.startswith("most_damage_")}
        if damage:
            best_class = max(damage, key=damage.get)
            lore.append(f"§7Most Damage: §c{format_money(damage[best_class])} §8({best_class.title()})")
        if "most_healing" in stats:
            lore.append(f"§7Most Healing: §a{format_money(stats['most_healing'])}")
        while lore and lore[-1] == "":
            lore.pop()
        if len(lore) == 1 and not floor["completions"]:
            lore = ["§8No runs on this floor yet."]
        name = (f"{'Master Mode' if master else 'Catacombs'} Floor {floor['floor']}"
                if floor["floor"] else "The Entrance")
        return {"name": name, "rarity": "Epic" if master else "Rare", "lore": lore}

    def draw_level_grid(self, panel, width, levels):
        # skills and dungeon classes: two progress bars per row
        px = panel.px
        left, inner = px(16), width - px(32)
        columns = 2 if inner >= px(760) else 1
        column = (inner - px(24)) / 2 if columns == 2 else inner
        y = 0
        for index, level_data in enumerate(levels):
            x = left + (index % columns) * (column + px(24))
            y = self.draw_level_bar(panel, x, (index // columns) * px(66), column, level_data)
        return y + px(10)

    def draw_level_bar(self, panel, x, y, width, level_data):
        # anything with name/level/max_level/current_xp/xp_needed/overflow_xp
        px = panel.px
        panel.text(x, y + px(10), level_data["name"], size=FONT_MEDIUM, bold=True)
        if level_data["level"] >= level_data["max_level"]:
            fill, color = 1, ACCENT
            xp_text = f"MAX  \u00b7  Overflow {format_money(level_data['overflow_xp'])} XP"
        else:
            needed = level_data["xp_needed"]
            fill, color = (level_data["current_xp"] / needed if needed else 0), BLUE
            xp_text = f"{format_money(level_data['current_xp'])} / {format_money(needed)} XP"
        panel.text(x + width, y + px(10), str(level_data["level"]), color, size=FONT_MEDIUM, bold=True, anchor="e")
        panel.bar(x, y + px(24), width, px(12), fill, color)
        panel.text(x, y + px(48), xp_text, MUTED, size=FONT_SMALL)
        return y + px(58)

