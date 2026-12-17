# Craft vs buy: is an item cheaper to craft from its parts or to buy as it is?
#
# Recipes: craft_recipes.json + forge_recipes.json + item_sources.json (build_recipes.py makes them from NEU's repo, MIT licence).
# Prices: bazaar from Hypixel, auction house lowest BIN from SkyCofl.
# Like everything in the backend, these functions return data and never print.

import json
import os

from forge import PET_RARITIES, get_item_name, get_item_rarity, load_recipes

HERE = os.path.dirname(os.path.abspath(__file__))
CRAFT_FILE = os.path.join(HERE, "craft_recipes.json")
SOURCES_FILE = os.path.join(HERE, "item_sources.json")
MAX_DEPTH = 4            # how deep "craft parts myself" goes (Terminator -> Null Blade -> Null Edge...)
MAX_RESULTS = 8          # search suggestions

DEFAULT_SETTINGS = {
    "buy": "insta_buy",      # bazaar: "insta_buy" or "buy_order" (materials and the item itself)
    "chains": False,         # craft or forge the parts yourself when that's cheaper than buying them
    "item": None,            # last item looked up
    "owned": None,           # Kuudra armour you already have: {"id": ..., "stars": ...}
}

SKINS_FILE = os.path.join(HERE, "item_skins.json")
SKIN_URL = "http://textures.minecraft.net/texture/"

craft_recipes = None
pet_types = set()
pet_rarities = PET_RARITIES + ["DIVINE", "SPECIAL", "VERY SPECIAL"]
recipe_names = {}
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


def load_craft_recipes(items_info=None):
    # Each output can have several recipes. An empty list means it's only a drop.
    global craft_recipes, recipe_names
    if craft_recipes is not None:
        return craft_recipes
    recipes = {}
    try:
        with open(CRAFT_FILE, encoding="utf-8") as file:
            recipes = json.load(file)
        for item_id, recipe in recipes.items():
            recipe["how"] = "craft"
            recipes[item_id] = [recipe]
    except (OSError, ValueError):
        pass
    for recipe in load_recipes():
        recipes.setdefault(recipe["id"], []).append({
            "count": recipe["count"], "inputs": recipe["inputs"], "how": "forge"
        })
    try:
        with open(SOURCES_FILE, encoding="utf-8") as file:
            data = json.load(file)
        for item_id, choices in data["recipes"].items():
            recipes.setdefault(item_id, []).extend(choices)
        for item_id in data["drops"]:
            recipes.setdefault(item_id, [])
        pet_types.update(data["pets"])
        # Only keep fallback names missing from the game's item list
        recipe_names = {}
        for item_id, name in data.get("names", {}).items():
            if not items_info or get_bazaar_id(item_id) not in items_info:
                recipe_names[item_id] = name
    except (OSError, ValueError):
        pass
    craft_recipes = recipes
    return recipes


def recipe_id(item_id):
    # Hypixel's WOOL:1 is NEU's WOOL-1
    return item_id.replace(":", "-")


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
    market_id = get_bazaar_id(item_id)
    if ";" in item_id and item_id.partition(";")[0] in pet_types:
        market_id = item_id
    bazaar = prices["bazaar"].get(market_id) or prices["bazaar"].get(item_id)
    if bazaar and bazaar[settings["buy"]] > 0:
        return bazaar[settings["buy"]], "bazaar"
    lowest_bin = prices["ah"].get(item_id) or prices["ah"].get(market_id)
    if lowest_bin:
        return lowest_bin, "ah"
    return None, None


def get_rarity(item_id, items_info):
    name, _, level = item_id.partition(";")
    if name in pet_types and level.isdigit() and int(level) < len(pet_rarities):
        return pet_rarities[int(level)].title()
    return get_item_rarity(get_bazaar_id(item_id), items_info)


def get_display_name(item_id, items_info):
    # "EXPERTISE;1" -> "Expertise 1" (a book), "TYRANNOSAURUS;4" -> "Legendary Tyrannosaurus Pet"
    if ";" in item_id:
        name, _, level = item_id.partition(";")
        if name in pet_types:
            return f"{get_rarity(item_id, items_info)} {name.replace('_', ' ').title()} Pet"
        name = name.removeprefix("ATTRIBUTE_SHARD_")
        return f"{name.replace('_', ' ').title()} {level}"
    if item_id == "SKYBLOCK_COIN":
        return "Coins"
    if get_bazaar_id(item_id) not in items_info and item_id in recipe_names:
        return recipe_names[item_id]
    if item_id.startswith("ESSENCE_") and item_id not in items_info:
        return item_id[8:].replace("_", " ").title() + " Essence"
    if item_id.startswith("SKYBLOCK_") and item_id not in items_info:
        return item_id[9:].replace("_", " ").title()
    name = get_item_name(get_bazaar_id(item_id), items_info, {})
    if item_id.startswith("STARRED_"):
        name = "Starred " + name.removeprefix("Starred ")
    return name


# ---------- the maths ----------

def is_currency(item_id):
    return item_id.startswith("SKYBLOCK_") or item_id.endswith(("_TOKEN", "_COUPON"))


def get_previous_piece(item_id):
    # FIERY_CRIMSON_CHESTPLATE -> BURNING_CRIMSON_CHESTPLATE (None if it isn't prestiged from anything)
    for recipe in load_craft_recipes().get(recipe_id(item_id), []):
        if recipe["how"] == "prestige":
            for input_id in recipe["inputs"]:
                return input_id
    return None


def get_lower_tiers(item_id):
    # every piece below this one, lowest first: [CRIMSON_CHESTPLATE, HOT_CRIMSON_CHESTPLATE, ...]
    tiers = []
    piece = get_previous_piece(item_id)
    while piece is not None:
        tiers.insert(0, piece)
        piece = get_previous_piece(piece)
    return tiers


def add_star_costs(stars, first):
    # adds up the cost of stars first..10
    total = {}
    for star in stars[first - 1:]:
        for key, amount in star.items():
            total[key] = total.get(key, 0) + amount
    return total


def get_material(input_id, count, prices, settings, items_info, depth, seen):
    owned = settings.get("owned")
    if owned and input_id == owned["id"]:
        # the piece you already have: free, the stars you have count too
        return {
            "id": input_id,
            "name": f"Your {get_display_name(input_id, items_info)} ({owned['stars']}★)",
            "count": count, "price": 0, "total": 0, "source": "owned", "parts": None,
        }
    price, source = get_buy_price(input_id, prices, settings)
    parts = None
    recipes = load_craft_recipes()
    # a tier between yours and the one you want has to be made from yours
    upgrading = owned is not None and owned["id"] in get_lower_tiers(input_id)
    allowed = upgrading or (settings["chains"] and depth < MAX_DEPTH)
    if allowed and recipes.get(input_id) and input_id not in seen:
        made = get_craft_cost(input_id, prices, settings, items_info, depth + 1, seen)
        # Don't swap one unpriced currency for another, e.g. gold and silver medals
        exchange = is_currency(input_id) and made["unpriced"]
        cheaper = price is None or made["cost"] < price
        if not exchange and not made.get("missing") and (cheaper or upgrading):
            price, source, parts = made["cost"], made["how"], made
    if price is None and recipes.get(input_id) == []:
        source = "drop"
    return {
        "id": input_id,
        "name": get_display_name(input_id, items_info),
        "count": count,
        "price": price,
        "total": price * count if price is not None else None,
        "source": source,
        "parts": parts,
    }


def price_recipe(item_id, recipe, prices, settings, items_info, depth, seen):
    materials = []
    for input_id, count in recipe["inputs"].items():
        materials.append(get_material(input_id, count, prices, settings, items_info, depth, seen))
    if "stars" in recipe:
        # The piece needs 10 stars before it can be prestiged, even with "Craft parts myself" off.
        # Stars on the piece you already have don't need paying for again.
        first = 1
        owned = settings.get("owned")
        if owned and owned["id"] == get_previous_piece(item_id):
            first = owned["stars"] + 1
        if first <= 10:
            stars = {"how": "stars", "inputs": add_star_costs(recipe["stars"], first)}
            parts = price_recipe(item_id, stars, prices, settings, items_info, depth, seen)
            name = "Star 10" if first == 10 else f"Stars {first}–10"
            materials.insert(1, {
                "id": "STARS", "name": name, "count": 1, "price": parts["cost"],
                "total": parts["cost"], "source": "stars", "parts": parts,
            })

    total = 0
    batch = recipe.get("count", 1)
    unpriced = {}
    missing = False
    for material in materials:
        if material["total"] is None:
            key = material["id"]
            unpriced[key] = unpriced.get(key, 0) + material["count"] / batch
            if not is_currency(key):
                missing = True
        else:
            total += material["total"]
        parts = material["parts"]
        if parts:
            for key, amount in parts.get("extras", {}).items():
                unpriced[key] = unpriced.get(key, 0) + amount * material["count"] / batch
            if parts.get("missing"):
                missing = True
    result = {
        "id": item_id, "cost": total / batch, "batch": batch, "how": recipe["how"],
        "materials": materials, "unpriced": [],
    }
    if unpriced:
        result["extras"] = unpriced
        for key, amount in unpriced.items():
            name = get_display_name(key, items_info)
            if amount != 1 and is_currency(key) and name not in ("Copper", "Silverfish") and not name.endswith("s"):
                name = "Flies" if name == "Fly" else name + "s"
            quantity = f"{amount:,.3f}".rstrip("0").rstrip(".")
            result["unpriced"].append(f"{quantity} {name}")
    if missing:
        result["missing"] = True
    return result


def get_craft_cost(item_id, prices, settings, items_info, depth=0, seen=()):
    # Missing market quotes aren't free materials. Prefer a route we can price.
    item_id = recipe_id(item_id)
    best = None
    best_key = None
    for recipe in load_craft_recipes(items_info).get(item_id, ()):
        made = price_recipe(item_id, recipe, prices, settings, items_info, depth, seen + (item_id,))
        key = (bool(made.get("missing")), made["cost"], bool(made["unpriced"]))
        if best is None or key < best_key:
            best, best_key = made, key
    return best


def compare_craft_and_buy(item_id, prices, settings, items_info):
    # everything the craft page shows for one item
    item_id = recipe_id(item_id)
    craft = get_craft_cost(item_id, prices, settings, items_info)
    buy_price, buy_source = get_buy_price(item_id, prices, settings)
    verdict = None
    difference = None
    if craft is not None and not craft.get("missing"):
        verdict = "craft"
        if buy_price is not None:
            difference = buy_price - craft["cost"]
            if difference <= 0:
                verdict = "buy"
    elif buy_price is not None:
        verdict = "buy"
    result = {
        "id": item_id,
        "name": get_display_name(item_id, items_info),
        "rarity": get_rarity(item_id, items_info),
        "buy_price": buy_price,
        "buy_source": buy_source,
        "craft": craft,
        "verdict": verdict,
        "difference": difference,
    }
    owned = settings.get("owned")
    if owned and owned["id"] in get_lower_tiers(item_id):
        result["upgrade"] = True        # the cost starts from a piece you already have
    if craft is None and load_craft_recipes().get(item_id) == []:
        result["drop"] = True
    return result


# ---------- search ----------


def get_match_length(match):
    return len(match[1])


def search_items(text, items_info):
    # Exact matches first, then starts with, then contains
    text = text.strip().lower()
    if not text:
        return []
    query_id = recipe_id(text.replace(" ", "_"))
    recipes = load_craft_recipes(items_info)
    exact, starts, contains = [], [], []
    for group in (recipes, items_info):
        for item_id in group:
            if group is items_info and recipe_id(item_id) in recipes:
                continue
            name = get_display_name(item_id, items_info)
            lower = name.lower()
            matches_id = recipe_id(item_id.lower()) == query_id
            if matches_id and " " not in text:
                exact.insert(0, (item_id, name))
            elif lower == text or matches_id:
                exact.append((item_id, name))
            elif lower.startswith(text):
                starts.append((item_id, name))
            elif text in lower:
                contains.append((item_id, name))
    starts.sort(key=get_match_length)
    contains.sort(key=get_match_length)
    return (exact + starts + contains)[:MAX_RESULTS]
