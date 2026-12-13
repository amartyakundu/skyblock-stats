"""Get armour and equipment for a SkyBlock profile member."""

from formatting import remove_minecraft_color_codes, get_item_rarity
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
    }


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


def get_item_display_data(item, slot):
    #item display info
    empty_slot = {"slot": slot, "name": "Empty", "rarity": None, "stars": 0, "master_stars": 0}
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

    return {
        "slot": slot,
        "name": item_name,
        "rarity": get_item_rarity(raw_item_name),
        "stars": stars,
        "master_stars": master_stars,
    }
