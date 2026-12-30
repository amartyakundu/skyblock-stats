import json
import re

from items import get_bazaar_id, get_item_name
from neu_data import get_data_path


# every player starts with 5 minion slots, +1 at each unique-minion count below
BASE_MINION_SLOTS = 5
SLOT_THRESHOLDS = [5, 15, 30, 50, 75, 100, 125, 150, 175, 200, 225, 250, 275, 300,
                   350, 400, 450, 500, 550, 600, 650, 700]
ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]
# a few planks and sticks: not worth a price
CHEAP_TOOLS = ("WOOD_HOE", "WOOD_AXE", "WOOD_PICKAXE", "WOOD_SPADE", "WOOD_SWORD", "FISHING_ROD")
# can't be made since 0.28 split Fishing into Cod, Sponge, Pufferfish, Squid, Salmon and Tropical Fish
# shown only when crafted, never in the suggestions
LEGACY_MINIONS = ["FISHING"]


def load_minions():
    try:
        with open(get_data_path("minions.json"), encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return {}


def get_part_name(item_id, items_info):
    if item_id == "SKYBLOCK_COIN":
        return "Coins"
    if item_id.startswith("SKYBLOCK_"):
        return item_id[9:].replace("_", " ").title()          # pelts, north stars
    return get_item_name(get_bazaar_id(item_id), items_info, {})


def get_part_price(item_id, prices, minions_data, depth):
    # coins for one, None if it has no coin price
    if item_id == "SKYBLOCK_COIN":
        return 1
    if item_id in CHEAP_TOOLS:
        return 0
    match = re.fullmatch(r"(.+)_GENERATOR_([0-9]+)", item_id)
    if match and match.group(1) in minions_data:
        # special minions eat other minions (Revenant needs Zombie ones): price = crafting it
        if depth >= 2:
            return None
        return get_minion_cost(match.group(1), int(match.group(2)), prices, minions_data, depth + 1)
    return prices.get(get_bazaar_id(item_id))      # NEU's LOG-1 is LOG:1 in the prices


def get_minion_cost(key, tier, prices, minions_data, depth):
    # making a minion from nothing: tier 1 up to this tier
    total = 0
    for step in range(1, tier + 1):
        inputs = minions_data[key].get("upgrades", {}).get(str(step))
        if inputs is None:
            return None
        for item_id, count in inputs.items():
            price = get_part_price(item_id, prices, minions_data, depth)
            if price is None:
                return None
            total += price * count
    return total


def get_open_tiers(minion):
    # tiers not crafted yet that sit right above one you have (or tier I), so skipped tiers count too
    tiers = []
    if minion["id"] in LEGACY_MINIONS:
        return tiers
    for tier in range(1, minion["max_tier"] + 1):
        if tier in minion["crafted"]:
            continue
        if tier == 1 or tier - 1 in minion["crafted"]:
            tiers.append(tier)
    return tiers


def price_upgrade(minion, tier, prices, minions_data, items_info):
    # what crafting this tier costs when you already have the one below
    inputs = minion.get("upgrades", {}).get(str(tier))
    if inputs is None:
        return None
    cost = 0
    parts = []
    unpriced = []
    for item_id, count in inputs.items():
        part = {"id": item_id, "name": get_part_name(item_id, items_info), "count": count}
        price = get_part_price(item_id, prices, minions_data, 0)
        if price is None:
            unpriced.append(part)
            continue
        part["total"] = price * count
        cost += part["total"]
        parts.append(part)
    return {"key": minion["id"], "tier": tier, "name": f"{minion['name']} {ROMAN[tier]}",
            "cost": cost, "parts": parts, "unpriced": unpriced, "minion": minion}


def get_upgrade_rank(upgrade):
    # fully priced ones first, then cheapest
    return len(upgrade["unpriced"]) > 0, upgrade["cost"]


def get_upgrades(categories, prices, minions_data, items_info):
    # every minion's next tier + skipped ones, cheapest first
    upgrades = []
    for entries in categories.values():
        for minion in entries:
            for tier in get_open_tiers(minion):
                upgrade = price_upgrade(minion, tier, prices, minions_data, items_info)
                if upgrade is not None:
                    upgrades.append(upgrade)
    upgrades.sort(key=get_upgrade_rank)
    return upgrades


def get_slot_plan(categories, needed, prices, minions_data, items_info):
    # cheapest crafts to reach the next slot; one minion can go up more than one tier
    if not needed:
        return None
    waiting = {}        # (minion id, tier) -> upgrade
    for entries in categories.values():
        for minion in entries:
            for tier in get_open_tiers(minion):
                upgrade = price_upgrade(minion, tier, prices, minions_data, items_info)
                if upgrade is not None and not upgrade["unpriced"]:
                    waiting[(minion["id"], tier)] = upgrade
    crafts = []
    total = 0
    while len(crafts) < needed and waiting:
        best = None
        for key, upgrade in waiting.items():
            if best is None or upgrade["cost"] < waiting[best]["cost"]:
                best = key
        upgrade = waiting.pop(best)
        crafts.append(upgrade)
        total += upgrade["cost"]
        # the tier above opens up, unless it's already crafted or waiting
        minion = upgrade["minion"]
        tier = upgrade["tier"] + 1
        if tier <= minion["max_tier"] and tier not in minion["crafted"] and (minion["id"], tier) not in waiting:
            following = price_upgrade(minion, tier, prices, minions_data, items_info)
            if following is not None and not following["unpriced"]:
                waiting[(minion["id"], tier)] = following
    if len(crafts) < needed:
        return None            # not enough priced crafts left to get there
    return {"crafts": crafts, "cost": total}


def get_minions(profile, minions_data, prices=None, items_info=None):
    crafted = {}
    for member in (profile.get("members") or {}).values():
        player = member.get("player_data") or {}
        for value in player.get("crafted_generators") or []:
            key, _, tier = value.rpartition("_")
            if key and tier.isdigit() and int(tier) > 0:
                crafted.setdefault(key, set()).add(int(tier))

    categories = {}
    possible = 0
    for key, data in (minions_data or {}).items():
        if key in LEGACY_MINIONS and key not in crafted:
            continue
        item = dict(data, id=key, crafted=crafted.get(key, set()))
        categories.setdefault(data["category"], []).append(item)
        if key not in LEGACY_MINIONS:
            possible += data["max_tier"]

    tier_counts = []
    for tiers in crafted.values():
        tier_counts.append(len(tiers))
    unique = sum(tier_counts)
    states = (profile.get("community_upgrades") or {}).get("upgrade_states") or []
    bonuses = []
    for state in states:
        if state.get("upgrade") == "minion_slots" and state.get("tier"):
            bonuses.append(state["tier"])
    bonus = max(bonuses, default=0)
    slot_flags = []
    for slot_threshold in SLOT_THRESHOLDS:
        slot_flags.append(unique >= slot_threshold)
    slots = BASE_MINION_SLOTS + sum(slot_flags)
    needed = None
    for slot_threshold in SLOT_THRESHOLDS:
        if slot_threshold > unique:
            needed = slot_threshold - unique
            break
    prices = prices or {}
    items_info = items_info or {}
    upgrades = get_upgrades(categories, prices, minions_data, items_info)
    plan = get_slot_plan(categories, needed, prices, minions_data, items_info)
    return {"categories": categories, "unique": unique, "possible": possible,
            "slots": slots + bonus, "bonus": bonus, "needed": needed,
            "upgrades": upgrades, "slot_plan": plan}
