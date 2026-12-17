# Forge profits: what each forge recipe costs, sells for and makes per hour.
#
# Recipes: forge_recipes.json (build_forge.py makes it from NEU's repo, MIT licence).
# Prices: bazaar from Hypixel, auction house lowest BIN + 7 day sales from SkyCofl.
# Like everything in the backend, these functions return data and never print.

import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
RECIPES_FILE = os.path.join(HERE, "forge_recipes.json")

# Heart of the Mountain xp needed for tiers 1 to 10
HOTM_XP = [0, 3000, 12000, 37000, 97000, 197000, 347000, 557000, 847000, 1247000]
BAZAAR_TAX = 0.0125      # 1.25% off every bazaar sale (less with the Bazaar Flipper upgrade)
PET_RARITIES = ["COMMON", "UNCOMMON", "RARE", "EPIC", "LEGENDARY", "MYTHIC"]

DEFAULT_SETTINGS = {
    "buy": "insta_buy",        # materials: "insta_buy" or "buy_order"
    "sell": "sell_offer",      # bazaar sales: "insta_sell" or "sell_offer"
    "sell_where": "both",      # "bazaar", "ah" or "both"
    "sort": "profit",          # "profit", "profit_hour", "profit_percent", "cost_up"/"cost_down", "duration_up"/"duration_down"
    "hide_drills": True,
    "hide_gemstones": True,
    "hide_unaffordable": True,
    "hide_locked": True,
    "chains": False,           # forge the parts yourself when that's cheaper than buying them
    "budget": None,            # coins the player wants to spend; asked, never guessed from their balance
    "forges": None,            # forge slots to fill; None = however many the player has
}


def get_profit(row):
    return row["profit"]


def get_hourly_profit(row):
    return row["profit_hour"]


def get_profit_percent(row):
    return row["profit_percent"]


def get_cost(row):
    return row["cost"]


def get_duration(row):
    return row["duration"]


SORTS = {
    "profit": (get_profit, True),
    "profit_hour": (get_hourly_profit, True),
    "profit_percent": (get_profit_percent, True),
    "cost_up": (get_cost, False),
    "cost_down": (get_cost, True),
    "duration_up": (get_duration, False),
    "duration_down": (get_duration, True),
}

recipes_cache = None


def load_recipes():
    global recipes_cache
    if recipes_cache is None:
        try:
            with open(RECIPES_FILE, encoding="utf-8") as file:
                recipes_cache = json.load(file)
        except (OSError, ValueError):
            recipes_cache = []
    return recipes_cache


def get_forge_item_ids():
    # every forged item and every material, so their pictures can be drawn
    ids = set()
    for recipe in load_recipes():
        ids.add(recipe["id"])
        ids.update(recipe["inputs"])
    return ids


# ---------- the player ----------

def get_hotm_tier(member):
    tree = member.get("skill_tree") or {}
    xp = (tree.get("experience") or {}).get("mining")
    if xp is None:
        xp = (member.get("mining_core") or {}).get("experience", 0)   # before the 2025 skill tree
    tier = 0
    for needed in HOTM_XP:
        if xp >= needed:
            tier += 1
    return tier


def get_quick_forge(member):
    nodes = ((member.get("skill_tree") or {}).get("nodes") or {}).get("mining") or {}
    level = nodes.get("quick_forge")
    if level is None:
        level = ((member.get("mining_core") or {}).get("nodes") or {}).get("forge_time", 0)
    return level or 0


def get_forge_speedup(level):
    # Quick Forge: 10% + 0.5% per level, and level 20 jumps to 30%
    if level <= 0:
        return 0
    if level >= 20:
        return 0.30
    return 0.10 + 0.005 * level


def get_collection_tiers(member, collections_resource):
    # collection name ("Mithril") -> (tier reached, top tier); None when the collection API is off
    counts = member.get("collection")
    if counts is None or not collections_resource:
        return None
    tiers = {}
    for category in collections_resource.get("collections", {}).values():
        for item_id, info in category.get("items", {}).items():
            amount = counts.get(item_id, 0)
            tier = 0
            for step in info.get("tiers", []):
                if amount >= step["amountRequired"]:
                    tier = step["tier"]
            # NEU asks for some tiers past the top one (Mithril X, max is IX): the top tier counts
            tiers[info["name"]] = (tier, info.get("maxTiers", tier))
    return tiers


def get_forge_slots(hotm):
    # one slot per HOTM tier from 2 (where the Forge opens) up to 7
    if hotm < 2:
        return 0
    return min(hotm, 7)


def get_forge_count(player, settings):
    # slots the budget is split across: the player's pick, else what they have (at least 1)
    if settings["forges"]:
        return settings["forges"]
    return max(player["slots"], 1)


def get_player_forge_info(member, collections_resource, purse, bank):
    quick_forge = get_quick_forge(member)
    hotm = get_hotm_tier(member)
    return {
        "hotm": hotm,
        "slots": get_forge_slots(hotm),
        "quick_forge": quick_forge,
        "speedup": get_forge_speedup(quick_forge),
        "collections": get_collection_tiers(member, collections_resource),
        "balance": (purse or 0) + (bank or 0),
    }


# ---------- prices ----------

def get_bazaar_prices(bazaar):
    # Hypixel's names are backwards: sell_summary holds the BUY orders (what you insta-sell into)
    products = {}
    for item_id, product in (bazaar or {}).get("products", {}).items():
        buy_orders = product.get("sell_summary") or []
        sell_offers = product.get("buy_summary") or []
        quick = product.get("quick_status") or {}
        top_order = buy_orders[0]["pricePerUnit"] if buy_orders else quick.get("sellPrice", 0)
        top_offer = sell_offers[0]["pricePerUnit"] if sell_offers else quick.get("buyPrice", 0)
        products[item_id] = {
            "insta_buy": top_offer,
            "buy_order": top_order,
            "insta_sell": top_order,
            "sell_offer": top_offer,
            "sales_week": quick.get("buyMovingWeek", 0),
        }
    return products


def get_ah_tax(price):
    # listing fee (1% / 2% / 2.5% by price) + 1% when collecting anything over 1M
    if price < 10_000_000:
        listing = 0.01
    elif price < 100_000_000:
        listing = 0.02
    else:
        listing = 0.025
    claim = 0.01 if price > 1_000_000 else 0
    return price * (listing + claim)


def get_buy_price(item_id, prices, settings):
    # (price for one, where it's bought) or (None, None) when nobody sells it
    if item_id == "SKYBLOCK_COIN":
        return 1, "coins"
    bazaar = prices["bazaar"].get(item_id)
    if bazaar and bazaar[settings["buy"]] > 0:
        return bazaar[settings["buy"]], "bazaar"
    lowest_bin = prices["ah"].get(item_id)
    if lowest_bin:
        return lowest_bin, "ah"
    return None, None


# ---------- names and kinds ----------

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


def is_drill(item_id):
    return re.search(r"DRILL_\d$", item_id) is not None


def is_gemstone(item_id):
    return item_id.endswith("_GEM") or item_id == "GEMSTONE_MIXTURE"


def get_requirement_problems(recipe, player):
    # what the player still needs for this recipe (empty list = unlocked)
    problems = []
    if recipe["hotm"] > player["hotm"]:
        problems.append(f"HOTM {recipe['hotm']}")
    tiers = player["collections"]
    if tiers is not None:
        for name, tier in recipe["collections"]:
            reached, top = tiers.get(name, (0, tier))
            if reached < min(tier, top):
                problems.append(f"{name} collection {tier}")
    return problems


# ---------- the maths ----------

def get_recipe_cost(recipe, prices, settings, by_id, seen=()):
    # Cost of one craft: (coins, material rows, longest part forge in seconds, unpriced names).
    # With chains on, a material that's cheaper to forge than to buy is forged (recursively).
    total, materials, part_time, unpriced = 0, [], 0, []
    for item_id, count in recipe["inputs"].items():
        price, source = get_buy_price(item_id, prices, settings)
        part = by_id.get(item_id)
        if settings["chains"] and part and item_id not in seen:
            part_cost, _, part_part_time, part_unpriced = get_recipe_cost(
                part, prices, settings, by_id, seen + (recipe["id"],))
            each = part_cost / max(part["count"], 1)
            if not part_unpriced and (price is None or each < price):
                price, source = each, "forged"
                # parts forge side by side in other slots: only the slowest one adds time
                part_time = max(part_time, part["duration"] + part_part_time)
        if price is None:
            unpriced.append(item_id)
            price = 0
        materials.append({"id": item_id, "count": count, "price": price, "total": price * count,
                          "source": source})
        total += price * count
    return total, materials, part_time, unpriced


def get_sell_price(item_id, prices, settings):
    # (price for one, "Bazaar"/"AH", tax for one, every option) or Nones when it can't be sold there
    bazaar = prices["bazaar"].get(item_id)
    lowest_bin = prices["ah"].get(item_id)
    options = {
        "insta_sell": bazaar["insta_sell"] if bazaar else None,
        "sell_offer": bazaar["sell_offer"] if bazaar else None,
        "lowest_bin": lowest_bin,
    }
    where = settings["sell_where"]
    if bazaar and options[settings["sell"]] and where in ("bazaar", "both"):
        price = options[settings["sell"]]
        return price, "Bazaar", price * BAZAAR_TAX, options
    if lowest_bin and where in ("ah", "both"):
        return lowest_bin, "AH", get_ah_tax(lowest_bin), options
    return None, None, 0, options


def get_forge_profits(player, prices, settings, items_info=None):
    # One row per recipe with everything the forge page shows.
    recipes = load_recipes()
    by_id = {}
    for forge_recipe in recipes:
        by_id[forge_recipe["id"]] = forge_recipe
    names = {}
    for forge_recipe in recipes:
        names[forge_recipe["id"]] = forge_recipe["name"]
    forges = get_forge_count(player, settings)
    rows = []
    for recipe in recipes:
        cost, materials, part_time, unpriced = get_recipe_cost(recipe, prices, settings, by_id)
        price, sold_on, tax, options = get_sell_price(recipe["id"], prices, settings)
        count = recipe["count"]
        duration = (recipe["duration"] + part_time) * (1 - player["speedup"])
        profit = (price - tax) * count - cost if price is not None else None
        hours = max(duration / 3600, 1 / 3600)
        if sold_on == "Bazaar":
            sales = (prices["bazaar"].get(recipe["id"]) or {}).get("sales_week")
        else:
            sales = prices["sales"].get(recipe["id"])
        for material in materials:
            material["name"] = get_item_name(material["id"], items_info, names)
        unpriced_names = []
        for item_id in unpriced:
            unpriced_names.append(get_item_name(item_id, items_info, names))
        rows.append({
            "id": recipe["id"],
            "name": get_item_name(recipe["id"], items_info, names),
            "rarity": get_item_rarity(recipe["id"], items_info),
            "count": count,
            "materials": materials,
            "unpriced": unpriced_names,
            "cost": cost,
            "price": price,
            "sold_on": sold_on,
            "options": options,
            "tax": tax * count,
            "profit": profit,
            "profit_hour": profit / hours if profit is not None else None,
            "profit_percent": profit / cost * 100 if profit is not None and cost > 0 else None,
            "duration": duration,
            "sales": sales,
            "hotm": recipe["hotm"],
            "requires": recipe["requires"].replace("Requires: ", ""),
            "problems": get_requirement_problems(recipe, player),
            "affordable": settings["budget"] is None or cost <= settings["budget"] / forges,
            "drill": is_drill(recipe["id"]),
            "gemstone": is_gemstone(recipe["id"]),
        })
    return rows


def filter_and_sort(rows, settings):
    # (rows to show, notes on what's hidden): unsellable rows always go.
    shown = []
    for forge_row in rows:
        if forge_row["profit"] is not None:
            shown.append(forge_row)
    notes = []
    if settings["hide_drills"]:
        filtered = []
        for forge_row in shown:
            if not forge_row["drill"]:
                filtered.append(forge_row)
        shown = filtered
        notes.append(("Drills", "Hidden"))
    if settings["hide_gemstones"]:
        filtered = []
        for forge_row in shown:
            if not forge_row["gemstone"]:
                filtered.append(forge_row)
        shown = filtered
        notes.append(("Gemstones", "Hidden"))
    if settings["hide_unaffordable"] and settings["budget"] is not None:
        filtered = []
        for forge_row in shown:
            if forge_row["affordable"]:
                filtered.append(forge_row)
        shown = filtered
        notes.append(("Coins", "Filtering to keep cost below your budget per forge"))
    elif settings["hide_unaffordable"]:
        notes.append(("Coins", "Not filtered yet: type your budget below"))
    if settings["hide_locked"]:
        filtered = []
        for forge_row in shown:
            if not forge_row["problems"]:
                filtered.append(forge_row)
        shown = filtered
        notes.append(("Requirements", "Filtering by the requirements you meet"))
    key, reverse = SORTS.get(settings["sort"], SORTS["profit"])

    def get_sort_value(row):
        return key(row) if key(row) is not None else float("-inf")

    shown.sort(key=get_sort_value, reverse=reverse)
    return shown, notes


def parse_coins(text):
    # "350m" -> 350000000, also "1.2b", "300k", "350,000,000"; None if it isn't an amount
    text = text.strip().lower().replace(",", "").replace(" ", "")
    multiplier = 1
    for suffix, value in (("k", 1_000), ("m", 1_000_000), ("b", 1_000_000_000)):
        if text.endswith(suffix):
            multiplier = value
            text = text[:-1]
            break
    try:
        amount = float(text) * multiplier
    except ValueError:
        return None
    if amount < 0:
        return None
    return amount


def format_duration(seconds):
    # 180000 -> "2d 2h", 30 -> "30s"
    seconds = round(seconds)
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if not parts:
        parts.append(f"{seconds}s")
    return " ".join(parts[:2])      # two parts is plenty: "2d 2h"
