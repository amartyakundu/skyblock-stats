# Get armour and equipment for a SkyBlock profile member.

import base64
import json
import re

from formatting import remove_minecraft_color_codes, get_item_rarity, get_lore_rarity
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


def get_item_display_data(item, slot):
    #item display info
    empty_slot = {
        "slot": slot, "name": "Empty", "rarity": None, "stars": 0, "master_stars": 0,
        "item_id": None, "damage": 0, "skin_url": None, "leather_color": None, "lore": [],
        "item_model": None,
    }
    if not item:
        return empty_slot

    item_tag = item.get("tag") or {}
    display_data = item_tag.get("display") or {}
    raw_item_name = display_data.get("Name")

    if not raw_item_name:
        return empty_slot

    item_name, stars, master_stars = split_stars(
        remove_minecraft_color_codes(raw_item_name)
    )

    lore_lines = []
    for lore_line in display_data.get("Lore") or []:
        lore_lines.append(str(lore_line))
    return {
        "slot": slot,
        "name": item_name,
        # lore first (always right), name colour if the lore has no rarity line
        "rarity": get_lore_rarity(display_data.get("Lore")) or get_item_rarity(raw_item_name),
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
    }
