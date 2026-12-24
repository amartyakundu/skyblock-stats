# Everything about an item that isn't its price: Hypixel's item list (downloaded in api.py), names, rarity, id spelling.
#
# Item ids come in two spellings:
# - Hypixel (item list, bazaar, SkyHelper prices): WOOL:1, ENCHANTMENT_EXPERTISE_1
# - NEU (recipes, minions, bits shop): WOOL-1, EXPERTISE;1
# Like everything in the backend, these functions return data and never print.

import re

PET_RARITIES = ["COMMON", "UNCOMMON", "RARE", "EPIC", "LEGENDARY", "MYTHIC"]

# the only parts of Hypixel's item list the app reads (the rest is ~60% of it)
ITEM_FIELDS = ("id", "name", "tier", "category", "material", "durability", "item_model",
               "origin", "rift_transferrable", "upgrade_costs", "gemstone_slots")


# ---------- Hypixel's item list ----------

def slim_item(item, skin_ids):
    slim = {}
    for field in ITEM_FIELDS:
        if field in item:
            slim[field] = item[field]
    if "skin" in item and (item.get("category") == "ACCESSORY" or item["id"] in skin_ids):
        slim["skin"] = item["skin"]      # head picture: missing accessories and forge items need it
    return slim


# ---------- id spelling ----------

def get_bazaar_id(item_id):
    # NEU writes enchanted books as "EXPERTISE;1", the bazaar as "ENCHANTMENT_EXPERTISE_1",
    # and vanilla items with a damage value as "INK_SACK-4" (Hypixel: "INK_SACK:4")
    if ";" in item_id:
        name, _, level = item_id.partition(";")
        return f"ENCHANTMENT_{name}_{level}"
    if "-" in item_id:
        name, _, damage = item_id.rpartition("-")
        if damage.isdigit():
            return f"{name}:{damage}"
    return item_id


def recipe_id(item_id):
    # Hypixel's WOOL:1 is NEU's WOOL-1
    return item_id.replace(":", "-")


# ---------- names and rarity ----------

def get_pet_parts(item_id):
    # "TYRANNOSAURUS;4" -> ("TYRANNOSAURUS", "LEGENDARY"), anything else -> None
    if ";" not in item_id:
        return None
    pet_type, _, number = item_id.partition(";")
    rarity = PET_RARITIES[int(number)] if number.isdigit() and int(number) < len(PET_RARITIES) else "COMMON"
    return pet_type, rarity


def get_item_name(item_id, items_info, recipe_names):
    pet = get_pet_parts(item_id)
    if pet:
        name = recipe_names.get(item_id, pet[0].title())
        name = re.sub(r"\[Lvl [^\]]*\]\s*", "", name)
        return f"{pet[1].title()} {name} Pet"
    if item_id in recipe_names:
        return recipe_names[item_id]
    info = (items_info or {}).get(item_id)
    if info and info.get("name"):
        return re.sub("§.", "", info["name"])
    return item_id.replace("_", " ").title()


def get_item_rarity(item_id, items_info):
    pet = get_pet_parts(item_id)
    if pet:
        return pet[1].title()
    tier = ((items_info or {}).get(item_id) or {}).get("tier")
    return tier.replace("_", " ").title() if tier else "Common"
