# Get armour and equipment for a SkyBlock profile member.

import base64
import json
import re

from formatting import remove_font_symbols, remove_minecraft_color_codes
from rarity import get_code_rarity, get_lore_rarity, get_rarity_name
from inventory import get_inventory_items


def get_armor_and_equipment(player):
    #armour and equipment
    inventory = player.get("inventory") or {}

    armor_items = get_inventory_items(
        (inventory.get("inv_armor") or {}).get("data")
    )

    armor_slots = [
        "Helmet",
        "Chestplate",
        "Leggings",
        "Boots"
    ]

    armor_display_data = []
    armor_items = list(reversed(armor_items))
    for index, slot in enumerate(armor_slots):
        item = armor_items[index] if index < len(armor_items) else None
        armor_display_data.append(get_item_display_data(item, slot))

    #equipments
    equipment_items = get_inventory_items(
        (inventory.get("equipment_contents") or {}).get("data")
    )

    equipment_slots = [
        "Necklace",
        "Cloak",
        "Belt",
        "Gloves"
    ]

    equipment_display_data = []
    for index, slot in enumerate(equipment_slots):
        item = equipment_items[index] if index < len(equipment_items) else None
        equipment_display_data.append(get_item_display_data(item, slot))

    return {
        "armor": armor_display_data,
        "equipment": equipment_display_data,
        "armor_set": get_set_name(armor_display_data),
        "armor_bonus": get_stat_totals(armor_display_data),
        "equipment_bonus": get_stat_totals(equipment_display_data),
    }


# "Jaded Helmet of Divan" -> "Jaded Armor of Divan" once the slot word is swapped
SLOT_WORDS = ["Helmet", "Chestplate", "Leggings", "Boots", "Hat", "Hood", "Mask", "Crown",
              "Tunic", "Trousers", "Pants", "Shoes", "Sandals", "Slippers"]

# stat line in the lore: "§7Mining Speed: §6+290 §9(+60)" -> name, colour code, first number
STAT_LINE = re.compile(r"^§7([A-Za-z' ]+): §([0-9a-f])\+?(-?[\d,.]+)")


def get_set_name(armor):
    # all four pieces give the same name with the slot word swapped -> that's the set
    names = []
    for piece in armor:
        words = piece["name"].split()
        armor_words = []
        for word in words:
            armor_words.append("Armor" if word in SLOT_WORDS else word)
        names.append(" ".join(armor_words))
    if len(names) == 4 and "Empty" not in names and len(set(names)) == 1:
        return {"name": names[0], "rarity": armor[0]["rarity"]}
    return None


def get_stat_totals(items):
    # adds up the base stat lines of every piece: [{"name", "total", "colour"}, ...]
    totals = {}
    for item in items:
        for line in item["lore"]:
            match = STAT_LINE.match(line)
            if not match:
                if totals and line == "":
                    break  # stats are the first block of lines
                continue
            name, colour, number = match.groups()
            if name == "Gemstones":
                continue
            stat = totals.setdefault(name, {"name": name, "total": 0, "colour": colour})
            stat["total"] += float(number.replace(",", ""))
    return list(totals.values())


# Master stars come after the 5 normal stars: ➊ = 1 master star ... ➎ = 5
MASTER_STAR_SYMBOLS = {"➊": 1, "➋": 2, "➌": 3, "➍": 4, "➎": 5}


def split_stars(item_name):
    # "Ancient Reaper Mask ✪✪✪✪✪➎" -> ("Ancient Reaper Mask", 5, 5)
    stars = item_name.count("✪")
    master_stars = 0

    for symbol, number in MASTER_STAR_SYMBOLS.items():
        if symbol in item_name:
            master_stars = number
        item_name = item_name.replace(symbol, "")

    item_name = item_name.replace("✪", "")
    return item_name.strip(), stars, master_stars


def get_skin_url(item_tag):
    # Player-head items store their skin as Base64 text inside SkullOwner.
    # Decoded, it's JSON with a link like http://textures.minecraft.net/texture/...
    try:
        skull_owner = item_tag.get("SkullOwner") or {}
        encoded = skull_owner["Properties"]["textures"][0]["Value"]
        skin_data = json.loads(base64.b64decode(str(encoded)))
        return skin_data["textures"]["SKIN"]["url"]
    except (KeyError, IndexError, TypeError, ValueError):
        return None  # not a head, or no skin stored


def get_item_model(item):
    # Newer items say which model to draw them with,
    # e.g. "hypixel_skyblock:item/island_relevant/dungeons/bone_necklace"
    components = item.get("components") or {}
    model = components.get("minecraft:item_model")
    return str(model) if model is not None else None


def get_leather_color(display_data):
    color = display_data.get("color")
    return int(color) if color is not None else None


# gem slots whose gem type is saved separately as "<slot>_gem" (same list as networth.py)
GEM_TYPE_SLOTS = ("COMBAT", "OFFENSIVE", "DEFENSIVE", "MINING", "UNIVERSAL", "CHISEL")


def get_gems(extra):
    # {"AMBER_0": "PERFECT", "COMBAT_0": "FINE", "COMBAT_0_gem": "SAPPHIRE"} -> {"AMBER_0": "PERFECT AMBER", ...}
    saved = extra.get("gems") or {}
    gems = {}
    for key, value in saved.items():
        key = str(key)
        if key == "unlocked_slots" or key.endswith("_gem"):
            continue
        quality = value.get("quality") if isinstance(value, dict) else value
        slot_type = key.rsplit("_", 1)[0]
        gem_type = saved.get(key + "_gem") if slot_type in GEM_TYPE_SLOTS else slot_type
        gems[key] = f"{quality} {gem_type}"
    return gems


# item-only upgrades: ExtraAttributes key -> name shown on Compare
PART_FIELDS = [
    ("drill_part_engine", "Drill engine"), ("drill_part_fuel_tank", "Fuel tank"),
    ("drill_part_upgrade_module", "Upgrade module"), ("polarvoid", "Polarvoid books"),
    ("divan_powder_coating", "Divan powder coating"), ("power_ability_scroll", "Power scroll"),
    ("ability_scroll", "Ability scrolls"), ("art_of_war_count", "Art of War"),
    ("wood_singularity_count", "Wood Singularity"), ("runes", "Rune"), ("hook", "Hook"),
    ("line", "Line"), ("sinker", "Sinker"), ("wet_book_count", "Wet books"), ("boosters", "Boosters"),
]


def get_part_text(value):
    # NBT value -> short text: list joined, {"WAKE": 3} -> "WAKE 3", rod part -> its part name
    if isinstance(value, dict):
        if "part" in value:
            return str(value["part"])
        words = []
        for name, level in value.items():
            words.append(f"{name} {get_part_text(level)}")
        return ", ".join(words)
    if isinstance(value, list):
        words = []
        for entry in value:
            words.append(str(entry))
        words.sort()
        return ", ".join(words)
    if isinstance(value, int):
        return str(int(value))           # NBT ints print as "Int(1)" otherwise
    return str(value)


def get_parts(extra):
    parts = {}
    for key, name in PART_FIELDS:
        if key in extra:
            parts[name] = get_part_text(extra[key])
    return parts


def get_item_extra(item_tag):
    # the hidden SkyBlock data Compare needs: id, reforge, enchants, gems, recomb, potato books
    extra = item_tag.get("ExtraAttributes") or {}
    enchants = {}
    for name, level in (extra.get("enchantments") or {}).items():
        enchants[str(name)] = int(level)
    return {
        "id": str(extra.get("id") or ""),
        "reforge": str(extra.get("modifier") or ""),
        "enchants": enchants,
        "gems": get_gems(extra),
        "recomb": int(extra.get("rarity_upgrades") or 0) > 0,
        "potato": int(extra.get("hot_potato_count") or 0),
        "parts": get_parts(extra),
        "museum": bool(extra.get("donated_museum")),       # museum made it soulbound: still buyable
    }


def get_item_display_data(item, slot):
    #item display info
    empty_slot = {
        "slot": slot, "name": "Empty", "rarity": None, "stars": 0, "master_stars": 0,
        "item_id": None, "damage": 0, "skin_url": None, "leather_color": None, "lore": [],
        "item_model": None, "extra": None,
    }
    if not item:
        return empty_slot

    item_tag = item.get("tag") or {}
    display_data = item_tag.get("display") or {}
    raw_item_name = display_data.get("Name")

    if not raw_item_name:
        return empty_slot

    item_name, stars, master_stars = split_stars(
        remove_font_symbols(remove_minecraft_color_codes(raw_item_name))
    )

    # lore first (always right), name colour if the lore has no rarity line
    rarity_key = get_lore_rarity(display_data.get("Lore")) or get_code_rarity(raw_item_name)

    lore_lines = []
    for lore_line in display_data.get("Lore") or []:
        lore_lines.append(str(lore_line))
    return {
        "slot": slot,
        "name": item_name,
        "rarity": get_rarity_name(rarity_key) if rarity_key else "Unknown",
        "stars": stars,
        "master_stars": master_stars,
        # what the item looks like (the GUI uses these to find its picture)
        "item_id": int(item.get("id", 0)),          # old Minecraft item number, e.g. 276
        "damage": int(item.get("Damage", 0)),       # variant, e.g. which colour of wool
        "skin_url": get_skin_url(item_tag),         # only for player heads
        "leather_color": get_leather_color(display_data),  # only for dyed leather armour
        "item_model": get_item_model(item),                 # Hypixel's model name for newer items
        # the item's description lines, still with their § colour codes
        "lore": lore_lines,
        "extra": get_item_extra(item_tag),
    }
