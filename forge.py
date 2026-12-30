# Forge profits: what each forge recipe costs, sells for and makes per hour.
#
# Recipes: forge_recipes.json (build_forge.py makes it from NEU's repo, MIT licence).
# Prices: bazaar from Hypixel, auction house lowest BIN + 7 day sales from SkyCofl.
# Like everything in the backend, these functions return data and never print.

import json
import re

from collection_tiers import get_coop_collections
from items import get_item_name, get_item_rarity
from neu_data import get_data_path
from prices import BAZAAR_TAX, get_ah_tax, get_buy_price
from units import BILLION, DAY, HOUR, MILLION, MINUTE, THOUSAND

RECIPES_FILE = get_data_path("forge_recipes.json")

# Heart of the Mountain xp needed for tiers 1 to 10
HOTM_XP = [0, 3000, 12000, 37000, 97000, 197000, 347000, 557000, 847000, 1247000]
# forge opens at HOTM 2, one more slot per tier up to 7
FORGE_OPENS_AT = 2
MAX_FORGE_SLOTS = 7
# Quick Forge perk: 10% off forge time + 0.5% per level, maxed at level 20 = 30%
QUICK_FORGE_BASE = 0.10
QUICK_FORGE_PER_LEVEL = 0.005
QUICK_FORGE_MAX_LEVEL = 20
QUICK_FORGE_MAX = 0.30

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
    if level >= QUICK_FORGE_MAX_LEVEL:
        return QUICK_FORGE_MAX
    return QUICK_FORGE_BASE + QUICK_FORGE_PER_LEVEL * level


def get_collection_tiers(profile, collections_resource):
    # collection name ("Mithril") -> (tier reached, top tier) for the whole coop
    # None when there's nothing to go on: no counts (collection API off for everyone) and no unlocked tiers
    shared = False
    for member in (profile.get("members") or {}).values():
        if member.get("collection") is not None or (member.get("player_data") or {}).get("unlocked_coll_tiers"):
            shared = True
    if not shared or not collections_resource:
        return None
    coop = get_coop_collections(profile)
    counts = coop["amounts"]
    tiers = {}
    for category in collections_resource.get("collections", {}).values():
        for item_id, info in category.get("items", {}).items():
            amount = counts.get(item_id, 0)
            tier = coop["unlocked"].get(item_id, 0)       # a tier the coop already unlocked stays unlocked
            for step in info.get("tiers", []):
                if amount >= step["amountRequired"]:
                    tier = max(tier, step["tier"])
            # Hypixel keeps old unlocks past today's top tier (Redstone 16, max is 9): capped like the collections page
            top = info.get("maxTiers", tier)
            # NEU asks for some tiers past the top one (Mithril X, max is IX): the top tier counts
            tiers[info["name"]] = (min(tier, top), top)
    return tiers


def get_forge_slots(hotm):
    # one slot per HOTM tier from 2 (where the Forge opens) up to 7
    if hotm < FORGE_OPENS_AT:
        return 0
    return min(hotm, MAX_FORGE_SLOTS)


def get_forge_count(player, settings):
    # slots the budget is split across: the player's pick, else what they have (at least 1)
    if settings["forges"]:
        return settings["forges"]
    return max(player["slots"], 1)


def get_player_forge_info(member, collections_resource, purse, bank, profile=None):
    # profile: the whole coop, for collections (only this member's counts without it)
    if profile is None:
        profile = {"members": {"me": member}}
    quick_forge = get_quick_forge(member)
    hotm = get_hotm_tier(member)
    return {
        "hotm": hotm,
        "slots": get_forge_slots(hotm),
        "quick_forge": quick_forge,
        "speedup": get_forge_speedup(quick_forge),
        "collections": get_collection_tiers(profile, collections_resource),
        "balance": (purse or 0) + (bank or 0),
    }


# ---------- kinds ----------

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
        hours = max(duration / HOUR, 1 / HOUR)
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
    for suffix, value in (("k", THOUSAND), ("m", MILLION), ("b", BILLION)):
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
    days, seconds = divmod(seconds, DAY)
    hours, seconds = divmod(seconds, HOUR)
    minutes, seconds = divmod(seconds, MINUTE)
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
