# Craft vs buy: is an item cheaper to craft from its parts or to buy as it is?
#
# Recipes: craft_recipes.json + forge_recipes.json (build_recipes.py makes them from NEU's repo, MIT licence).
# Prices: bazaar from Hypixel, auction house lowest BIN from SkyCofl.
# Like everything in the backend, these functions return data and never print.

import json
import os

from forge import get_item_name, get_item_rarity, load_recipes

HERE = os.path.dirname(os.path.abspath(__file__))
CRAFT_FILE = os.path.join(HERE, "craft_recipes.json")
MAX_DEPTH = 4            # how deep "craft parts myself" goes (Terminator -> Null Blade -> Null Edge...)
MAX_RESULTS = 8          # search suggestions

DEFAULT_SETTINGS = {
    "buy": "insta_buy",      # bazaar: "insta_buy" or "buy_order" (materials and the item itself)
    "chains": False,         # craft or forge the parts yourself when that's cheaper than buying them
    "item": None,            # last item looked up
}

SKINS_FILE = os.path.join(HERE, "item_skins.json")
SKIN_URL = "http://textures.minecraft.net/texture/"

craft_recipes = None
item_skins = None


def get_skin_url(item_id):
    # head skin for an item on the craft or bits page (Hypixel's slimmed item list drops most), or None
    global item_skins
    if item_skins is None:
        try:
            with open(SKINS_FILE, encoding="utf-8") as file:
                item_skins = json.load(file)
        except (OSError, ValueError):
            item_skins = {}
    if item_id in item_skins:
        return SKIN_URL + item_skins[item_id]
    return None


def load_craft_recipes():
    # {item id: {"count": made per craft, "inputs": {id: count}, "how": "craft" / "forge"}}
    global craft_recipes
    if craft_recipes is None:
        recipes = {}
        try:
            with open(CRAFT_FILE, encoding="utf-8") as file:
                for item_id, recipe in json.load(file).items():
                    recipes[item_id] = {"count": recipe["count"], "inputs": recipe["inputs"], "how": "craft"}
        except (OSError, ValueError):
            pass                             # no file: nothing is craftable
        for recipe in load_recipes():
            if recipe["id"] not in recipes:
                recipes[recipe["id"]] = {"count": recipe["count"], "inputs": recipe["inputs"], "how": "forge",
                                         "duration": recipe["duration"]}
        craft_recipes = recipes
    return craft_recipes


# ---------- prices ----------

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


def get_buy_price(item_id, prices, settings):
    # (price for one, "bazaar" / "ah" / "coins") or (None, None) when nobody sells it
    if item_id == "SKYBLOCK_COIN":
        return 1, "coins"
    bazaar = prices["bazaar"].get(get_bazaar_id(item_id)) or prices["bazaar"].get(item_id)
    if bazaar and bazaar[settings["buy"]] > 0:
        return bazaar[settings["buy"]], "bazaar"
    lowest_bin = prices["ah"].get(item_id) or prices["ah"].get(get_bazaar_id(item_id))
    if lowest_bin:
        return lowest_bin, "ah"
    return None, None


def get_display_name(item_id, items_info, prices):
    # "EXPERTISE;1" -> "Expertise 1" (a book), "TYRANNOSAURUS;4" -> "Legendary Tyrannosaurus Pet"
    if ";" in item_id:
        name, _, level = item_id.partition(";")
        if get_bazaar_id(item_id) in prices["bazaar"] or name.startswith("ATTRIBUTE_SHARD_"):
            name = name.replace("ATTRIBUTE_SHARD_", "")
            return f"{name.replace('_', ' ').title()} {level}"
    name = get_item_name(get_bazaar_id(item_id), items_info, {})
    if item_id.startswith("STARRED_"):
        name = "Starred " + name           # same name in game, different item
    return name


# ---------- the maths ----------

def get_craft_cost(item_id, prices, settings, items_info, depth=0, seen=()):
    # Cost of crafting ONE of item_id: materials priced one by one.
    # With chains on, a material that's cheaper to craft (or forge) than to buy is made instead.
    recipes = load_craft_recipes()
    recipe = recipes.get(item_id)
    if recipe is None:
        return None
    total = 0
    materials = []
    unpriced = []
    for input_id, count in recipe["inputs"].items():
        price, source = get_buy_price(input_id, prices, settings)
        parts = None
        if settings["chains"] and depth < MAX_DEPTH and input_id in recipes and input_id not in seen:
            made = get_craft_cost(input_id, prices, settings, items_info, depth + 1, seen + (item_id,))
            if made is not None and not made["unpriced"] and (price is None or made["cost"] < price):
                price, source, parts = made["cost"], made["how"], made
        material = {
            "id": input_id,
            "name": get_display_name(input_id, items_info, prices),
            "count": count,
            "price": price,
            "total": price * count if price is not None else None,
            "source": source,
            "parts": parts,
        }
        if price is None:
            unpriced.append(material["name"])
        else:
            total += price * count
        materials.append(material)
    return {
        "id": item_id,
        "cost": total / recipe["count"],          # per item: some recipes make several
        "batch": recipe["count"],
        "how": recipe["how"],
        "materials": materials,
        "unpriced": unpriced,
    }


def compare_craft_and_buy(item_id, prices, settings, items_info):
    # everything the craft page shows for one item
    buy_price, buy_source = get_buy_price(item_id, prices, settings)
    craft = get_craft_cost(item_id, prices, settings, items_info)
    verdict = None
    difference = None
    if craft is not None and buy_price is not None:
        difference = buy_price - craft["cost"]
        if difference > 0:
            verdict = "craft"
        else:
            verdict = "buy"
    elif craft is not None:
        verdict = "craft"                  # nobody sells it: crafting is the only way
    elif buy_price is not None:
        verdict = "buy"
    return {
        "id": item_id,
        "name": get_display_name(item_id, items_info, prices),
        "rarity": get_item_rarity(item_id, items_info),
        "buy_price": buy_price,
        "buy_source": buy_source,
        "craft": craft,
        "verdict": verdict,
        "difference": difference,
    }


# ---------- search ----------


def get_match_length(match):
    return len(match[1])


def search_items(text, items_info):
    # items with a recipe whose name matches the text: exact first, then starts with, then contains
    text = text.strip().lower()
    if text == "":
        return []
    exact, starts, contains = [], [], []
    for item_id in load_craft_recipes():
        name = get_item_name(get_bazaar_id(item_id), items_info, {})
        if item_id.startswith("STARRED_"):
            name = "Starred " + name
        lower = name.lower()
        if lower == text or item_id.lower() == text.replace(" ", "_"):
            exact.append((item_id, name))
        elif lower.startswith(text):
            starts.append((item_id, name))
        elif text in lower:
            contains.append((item_id, name))
    starts.sort(key=get_match_length)
    contains.sort(key=get_match_length)
    return (exact + starts + contains)[:MAX_RESULTS]

