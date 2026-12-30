# Compare two players' setups: what's different, and what it'd cost you to match them.
#
# "mine" = the player you looked up, "theirs" = the one you compare with.
# Prices are SkyHelper's (the same ones networth uses), all in coins.
# Rules (owner):
# - pets: only in context (loadout pet, pets you both have), never "you're missing these pets"
# - soulbound by nature (quest / reward items): shown, never priced
# - soulbound only because it went through the museum: still buyable, so priced
# - items with a requirement say what unlocks them

import json

from formatting import remove_minecraft_color_codes
from gear import get_stat_totals
from neu_data import get_data_path
from networth import MASTER_STARS, REFORGES
from rarity import get_rarity_number
from skill_trees import get_tree


ARMOR_SLOTS = ["Helmet", "Chestplate", "Leggings", "Boots"]
EQUIPMENT_SLOTS = ["Necklace", "Cloak", "Belt", "Gloves"]
# item list category -> the group it's compared in (best one each side)
WEAPON_GROUPS = {
    "SWORD": "Sword", "LONGSWORD": "Sword", "BOW": "Bow", "WAND": "Wand",
    "PICKAXE": "Pickaxe", "DRILL": "Drill", "GAUNTLET": "Pickaxe", "AXE": "Axe",
    "FARMING_TOOL": "Farming tool", "FISHING_ROD": "Fishing rod", "FISHING_WEAPON": "Fishing rod",
    "SPADE": "Shovel",
}
# the first 10 potato books are Hot Potato Books, books 11-15 are Fuming
HOT_POTATO_BOOKS = 10
RECOMB_ID = "RECOMBOBULATOR_3000"
# skills that give stats, compared in this order
SKILL_KEYS = ["FARMING", "MINING", "COMBAT", "FORAGING", "FISHING", "ENCHANTING", "ALCHEMY",
              "CARPENTRY", "RUNECRAFTING", "SOCIAL", "TAMING", "HUNTING"]
TREES = (("hotm", "mining", "HotM"), ("hotf", "foraging", "HotF"))
# lore lines that look like stats but aren't one (dungeon item score)
NOT_STATS = ("Gear Score",)


# ---------- names and prices ----------

def get_nice_name(text):
    # "ultimate_wise" -> "Ultimate Wise", "PERFECT AMBER" -> "Perfect Amber"
    return str(text).replace("_", " ").title()


def get_requirement_text(requirement):
    # one Hypixel requirement -> "Spider Slayer 7", "Mining 20", "Catacombs 23"...
    kind = requirement.get("type")
    if kind == "SKILL":
        return f"{get_nice_name(requirement.get('skill'))} {requirement.get('level')}"
    if kind == "SLAYER":
        return f"{get_nice_name(requirement.get('slayer_boss_type'))} Slayer {requirement.get('level')}"
    if kind == "DUNGEON_SKILL":
        return f"Catacombs {requirement.get('level')}"
    if kind == "DUNGEON_TIER":
        return f"Catacombs floor {requirement.get('tier')}"
    if kind == "HEART_OF_THE_MOUNTAIN":
        return f"HotM {requirement.get('tier')}"
    if kind == "GARDEN_LEVEL":
        return f"Garden {requirement.get('level')}"
    if kind == "COLLECTION":
        return f"{get_nice_name(requirement.get('collection'))} collection {requirement.get('tier')}"
    if kind == "CRIMSON_ISLE_REPUTATION":
        return f"{get_nice_name(requirement.get('faction'))} {requirement.get('reputation'):,} rep"
    if kind in ("ANY_OF", "ONE_OF"):
        parts = []
        for option in requirement.get("requirements") or []:
            parts.append(get_requirement_text(option))
        return " or ".join(parts)
    return get_nice_name(kind)


def get_buy_info(item_id, items_info, prices):
    # can you buy it, and for how much: {"price": coins or None, "note": why there's no price / what it needs}
    info = (items_info or {}).get(item_id) or {}
    needs = []
    for requirement in info.get("requirements") or []:
        needs.append(get_requirement_text(requirement))
    note = ("Needs " + ", ".join(needs)) if needs else ""
    if info.get("soulbound"):
        return {"price": None, "note": ("Reward item, can't be bought. " + note).strip()}
    price = (prices or {}).get(item_id)
    if not price:
        return {"price": None, "note": ("No price. " + note).strip()}
    return {"price": price, "note": note}


def make_step(text, item_id, items_info, prices, amount=1):
    # one thing to do or buy to catch up
    info = get_buy_info(item_id, items_info, prices) if item_id else {"price": None, "note": ""}
    cost = info["price"] * amount if info["price"] else None
    return {"text": text, "cost": cost, "note": info["note"]}


def add_costs(steps):
    total = 0
    for step in steps:
        if step["cost"]:
            total += step["cost"]
    return total


# ---------- one item against another ----------

def is_empty(item):
    return not item or item.get("name") == "Empty" or not item.get("extra")


def get_star_level(item):
    return item.get("stars", 0) + item.get("master_stars", 0)


def get_star_steps(item_id, mine_level, their_level, items_info, prices):
    # essence (and items) for each star you're missing, then master stars
    steps = []
    upgrade_costs = ((items_info or {}).get(item_id) or {}).get("upgrade_costs") or []
    for star in range(mine_level, their_level):
        if star < len(upgrade_costs):
            cost = 0
            missing = False
            for part in upgrade_costs[star]:
                if part.get("type") == "ESSENCE":
                    price = (prices or {}).get(f"ESSENCE_{part.get('essence_type')}")
                    amount = part.get("amount", 0)
                else:
                    price = (prices or {}).get(str(part.get("item_id")).upper())
                    amount = part.get("amount", 1)
                if price:
                    cost += price * amount
                else:
                    missing = True
            steps.append({"text": f"Star {star + 1}", "cost": cost or None,
                          "note": "Some parts have no price" if missing else ""})
        else:
            master = star - len(upgrade_costs)
            if master < len(MASTER_STARS):
                steps.append(make_step(f"Master star {master + 1}", MASTER_STARS[master], items_info, prices))
    return steps


def get_upgrade_diff(mine, theirs, items_info, prices):
    # same item on both sides: every upgrade that differs, plus the steps to get theirs
    differences = []
    steps = []
    item_id = theirs["extra"]["id"]
    a = mine["extra"] if mine else {"reforge": "", "enchants": {}, "gems": {}, "recomb": False, "potato": 0,
                                    "parts": {}}
    b = theirs["extra"]

    if a["reforge"] != b["reforge"]:
        differences.append(["Reforge", get_nice_name(a["reforge"]) or "none", get_nice_name(b["reforge"]) or "none"])
        stone = REFORGES.get(b["reforge"])
        if stone:
            steps.append(make_step(f"{get_nice_name(b['reforge'])} reforge ({get_nice_name(stone)})", stone, items_info, prices))
        elif b["reforge"]:
            steps.append({"text": f"{get_nice_name(b['reforge'])} reforge (blacksmith)", "cost": None, "note": ""})

    mine_stars = get_star_level(mine) if mine else 0
    their_stars = get_star_level(theirs)
    if mine_stars != their_stars:
        differences.append(["Stars", mine_stars, their_stars])
        if their_stars > mine_stars:
            steps += get_star_steps(item_id, mine_stars, their_stars, items_info, prices)

    names = []
    for name in list(a["enchants"]) + list(b["enchants"]):
        if name not in names:
            names.append(name)
    for name in sorted(names):
        mine_level = a["enchants"].get(name, 0)
        their_level = b["enchants"].get(name, 0)
        if mine_level == their_level:
            continue
        differences.append([get_nice_name(name), mine_level or "-", their_level or "-"])
        if their_level > mine_level:
            book = f"ENCHANTMENT_{name}_{their_level}".upper()
            steps.append(make_step(f"{get_nice_name(name)} {their_level} book", book, items_info, prices))

    slots = []
    for slot in list(a["gems"]) + list(b["gems"]):
        if slot not in slots:
            slots.append(slot)
    for slot in sorted(slots):
        mine_gem = a["gems"].get(slot)
        their_gem = b["gems"].get(slot)
        if mine_gem == their_gem:
            continue
        differences.append([f"Gem {get_nice_name(slot)}", get_nice_name(mine_gem or "empty"), get_nice_name(their_gem or "empty")])
        if their_gem:
            gem_id = their_gem.replace(" ", "_").upper() + "_GEM"
            steps.append(make_step(f"{get_nice_name(their_gem)} gem", gem_id, items_info, prices))

    if a["recomb"] != b["recomb"]:
        differences.append(["Recombobulated", "yes" if a["recomb"] else "no", "yes" if b["recomb"] else "no"])
        if b["recomb"]:
            steps.append(make_step("Recombobulator 3000", RECOMB_ID, items_info, prices))

    if a["potato"] != b["potato"]:
        differences.append(["Potato books", a["potato"], b["potato"]])
        hot = max(0, min(b["potato"], HOT_POTATO_BOOKS) - min(a["potato"], HOT_POTATO_BOOKS))
        fuming = max(0, max(b["potato"] - HOT_POTATO_BOOKS, 0) - max(a["potato"] - HOT_POTATO_BOOKS, 0))
        if hot:
            steps.append(make_step(f"{hot}x Hot Potato Book", "HOT_POTATO_BOOK", items_info, prices, hot))
        if fuming:
            steps.append(make_step(f"{fuming}x Fuming Potato Book", "FUMING_POTATO_BOOK", items_info, prices, fuming))

    mine_parts = a.get("parts") or {}
    their_parts = b.get("parts") or {}
    names = []
    for name in list(mine_parts) + list(their_parts):
        if name not in names:
            names.append(name)
    for name in names:
        if mine_parts.get(name) != their_parts.get(name):
            differences.append([name, get_nice_name(mine_parts.get(name) or "") or "none",
                                get_nice_name(their_parts.get(name) or "") or "none"])
    return differences, steps


def compare_items(slot, mine, theirs, items_info, prices):
    # one slot: {"slot", "mine", "theirs", "same", "differences", "steps", "cost"}
    differences = []
    steps = []
    if is_empty(mine) and is_empty(theirs):
        pass
    elif is_empty(theirs):
        differences.append(["Item", mine["name"], "nothing"])
    elif is_empty(mine) or mine["extra"]["id"] != theirs["extra"]["id"]:
        their_id = theirs["extra"]["id"]
        if is_empty(mine):
            differences.append(["Item", "nothing", theirs["name"]])
        else:
            differences.append(["Item", mine["name"], theirs["name"]])
        buy = make_step(f"Buy {theirs['name']}", their_id, items_info, prices)
        steps.append(buy)
        upgrades, upgrade_steps = get_upgrade_diff(None, theirs, items_info, prices)
        steps += upgrade_steps
    else:
        differences, steps = get_upgrade_diff(mine, theirs, items_info, prices)
    return {"slot": slot, "mine": mine, "theirs": theirs, "same": not differences,
            "differences": differences, "steps": steps, "cost": add_costs(steps)}


# ---------- loadouts ----------

def get_choices(profile_data, member, trees):
    # what each side can pick: what they wear now, then every loadout
    gear = profile_data["armor_and_equipment"]
    accessories = profile_data.get("accessories") or {}
    selected = (member.get("skill_tree") or {}).get("selected_skill_tree_slot") or {}
    worn_trees = {}
    for key, tree, title in TREES:
        slot = selected.get(tree)
        if slot is None and ((member.get("skill_tree") or {}).get("nodes") or {}).get(tree):
            slot = 1                      # only one preset: Hypixel doesn't save which is picked
        worn_trees[key] = get_tree(member, tree, slot, trees)
    choices = [{
        "name": "Wearing now",
        "armor": gear["armor"],
        "equipment": gear["equipment"],
        "pet": (profile_data.get("pets") or {}).get("active"),
        "power": accessories.get("selected_power") or "None",
        "tuning": [],
        "trees": worn_trees,
    }]
    for loadout in profile_data.get("loadouts") or []:
        choices.append(loadout)
    return choices


def compare_pets(mine, theirs, prices):
    # one pet against another: rarity, level, held item, skin
    differences = []
    steps = []
    if not mine and not theirs:
        return {"mine": mine, "theirs": theirs, "same": True, "differences": [], "steps": [], "cost": 0}
    if not theirs:
        differences.append(["Pet", mine["name"], "none"])
    elif not mine or mine["type"] != theirs["type"]:
        differences.append(["Pet", mine["name"] if mine else "none", theirs["name"]])
        steps.append({"text": f"Get a {theirs['rarity_name']} {theirs['name']}", "cost": None, "note": "Pet prices vary by level"})
    else:
        if mine["rarity"] != theirs["rarity"]:
            differences.append(["Rarity", mine["rarity_name"], theirs["rarity_name"]])
            if get_rarity_number(theirs["rarity"]) > get_rarity_number(mine["rarity"]):
                steps.append({"text": f"Upgrade to {theirs['rarity_name']} (Kat)", "cost": None, "note": ""})
        if mine["level"] != theirs["level"]:
            differences.append(["Level", mine["level"], theirs["level"]])
            if theirs["level"] > mine["level"]:
                steps.append({"text": f"Level up to {theirs['level']}", "cost": None, "note": ""})
    if mine and theirs and mine.get("held_item") != theirs.get("held_item"):
        differences.append(["Held item", mine.get("held_item_name") or "none", theirs.get("held_item_name") or "none"])
        if theirs.get("held_item"):
            held = theirs["held_item"]
            info = get_buy_info(held, None, prices)
            steps.append({"text": theirs.get("held_item_name") or get_nice_name(held), "cost": info["price"], "note": info["note"]})
    return {"mine": mine, "theirs": theirs, "same": not differences,
            "differences": differences, "steps": steps, "cost": add_costs(steps)}


def compare_stat_rows(mine_stats, their_stats):
    # [{"name", "colour", "total"}, ...] both sides -> rows with the gap
    totals = {}
    order = []
    for side, stats in (("mine", mine_stats), ("theirs", their_stats)):
        for stat in stats:
            if stat["name"] in NOT_STATS:
                continue
            if stat["name"] not in totals:
                totals[stat["name"]] = {"name": stat["name"], "colour": stat["colour"], "mine": 0, "theirs": 0}
                order.append(stat["name"])
            totals[stat["name"]][side] += stat["total"]
    rows = []
    for name in order:
        row = totals[name]
        row["gap"] = row["mine"] - row["theirs"]
        rows.append(row)
    return rows


def get_pet_stats(pet):
    stats = []
    for name, value in ((pet or {}).get("stats") or {}).items():
        stats.append({"name": get_nice_name(name), "colour": "f", "total": value})
    return stats


def compare_trees(mine_tree, their_tree):
    # perks with a different level or switched on / off
    differences = []
    changed = []
    if not mine_tree and not their_tree:
        return {"mine": None, "theirs": None, "differences": [], "changed": []}
    if not mine_tree or not their_tree:
        # one side has no preset: every perk would differ, so no list
        return {"mine": mine_tree, "theirs": their_tree, "differences": [], "changed": []}
    mine_perks = {}
    for perk in (mine_tree or {}).get("perks") or []:
        mine_perks[perk["id"]] = perk
    for perk in (their_tree or {}).get("perks") or []:
        own = mine_perks.get(perk["id"]) or {"level": 0, "enabled": True}
        if own["level"] != perk["level"] or (perk["level"] and own["enabled"] != perk["enabled"]):
            changed.append(perk["id"])
            mine_text = str(own["level"])
            their_text = str(perk["level"])
            if own["enabled"] != perk["enabled"]:
                mine_text += " (on)" if own["enabled"] else " (off)"
                their_text += " (on)" if perk["enabled"] else " (off)"
            differences.append([perk["name"], mine_text, their_text])
    return {"mine": mine_tree, "theirs": their_tree, "differences": differences, "changed": changed}


def compare_setups(mine, theirs, items_info, prices):
    # two loadout choices side by side
    slots = []
    for index, name in enumerate(ARMOR_SLOTS):
        slots.append(compare_items(name, mine["armor"][index], theirs["armor"][index], items_info, prices))
    for index, name in enumerate(EQUIPMENT_SLOTS):
        slots.append(compare_items(name, mine["equipment"][index], theirs["equipment"][index], items_info, prices))
    pet = compare_pets(mine.get("pet"), theirs.get("pet"), prices)

    extras = []
    if mine.get("power") != theirs.get("power"):
        extras.append(["Power stone", mine.get("power"), theirs.get("power")])
    mine_tuning = []
    for stat in mine.get("tuning") or []:
        mine_tuning.append(f"{stat['name']} {stat['value']}")
    their_tuning = []
    for stat in theirs.get("tuning") or []:
        their_tuning.append(f"{stat['name']} {stat['value']}")
    if mine_tuning != their_tuning:
        extras.append(["Tuning", ", ".join(mine_tuning) or "none", ", ".join(their_tuning) or "none"])

    mine_stats = get_stat_totals(mine["armor"] + mine["equipment"]) + get_pet_stats(mine.get("pet"))
    their_stats = get_stat_totals(theirs["armor"] + theirs["equipment"]) + get_pet_stats(theirs.get("pet"))

    trees = {}
    for key, tree, title in TREES:
        trees[key] = compare_trees((mine.get("trees") or {}).get(key), (theirs.get("trees") or {}).get(key))

    cost = pet["cost"]
    for slot in slots:
        cost += slot["cost"]
    return {"slots": slots, "pet": pet, "extras": extras, "stats": compare_stat_rows(mine_stats, their_stats),
            "trees": trees, "cost": cost}


# ---------- weapons and tools ----------

def get_all_items(profile_data):
    # every item the player carries or stores (inventory, ender chest, backpacks, vault)
    items = []
    inventory = (profile_data.get("inventory") or {}).get("normal") or {}
    items += inventory.get("main") or []
    items += inventory.get("hotbar") or []
    storage = profile_data.get("storage") or {}
    for page in storage.get("ender_chest") or []:
        items += page
    for backpack in storage.get("backpacks") or []:
        items += backpack["slots"]
    items += storage.get("personal_vault") or []
    return items


def get_upgrade_score(item):
    # how upgraded one copy is, so a clean copy loses to the one actually used
    extra = item["extra"]
    score = get_star_level(item) + len(extra["enchants"]) + len(extra["gems"]) + extra["potato"]
    score += len(extra.get("parts") or {}) + (1 if extra["recomb"] else 0) + (1 if extra["reforge"] else 0)
    return score


def get_item_rank(item, prices):
    return ((prices or {}).get(item["extra"]["id"]) or 0, get_upgrade_score(item))


def get_lookup_items(profile_data, items_info, prices):
    # every weapon / tool, A to Z by kind, the best copy of each item first
    found = []
    for item in get_all_items(profile_data):
        if is_empty(item):
            continue
        category = ((items_info or {}).get(item["extra"]["id"]) or {}).get("category")
        group = WEAPON_GROUPS.get(category)
        if group:
            rank = get_item_rank(item, prices)
            found.append((group, -rank[0], -rank[1], item["name"], item))
    found.sort(key=get_sort_key)
    items = []
    for entry in found:
        entry[4]["group"] = entry[0]
        items.append(entry[4])
    return items


def get_sort_key(entry):
    return entry[:4]


def get_best_in_group(items, group, prices):
    best = None
    for item in items:
        if item["group"] == group and (best is None or get_item_rank(item, prices) > get_item_rank(best, prices)):
            best = item
    return best


def get_match(item, items, prices):
    # same item on the other side (most upgraded copy), else the best of the same kind
    if not item:
        return None
    best = None
    for other in items:
        if other["extra"]["id"] == item["extra"]["id"]:
            if best is None or get_upgrade_score(other) > get_upgrade_score(best):
                best = other
    return best or get_best_in_group(items, item["group"], prices)


# ---------- pets, skills, museum, profile ----------

def get_best_pets(profile_data):
    # pet type -> the best one (highest rarity, then level)
    best = {}
    for pet in (profile_data.get("pets") or {}).get("pets") or []:
        rank = (get_rarity_number(pet["rarity"]), pet["level"])
        if pet["type"] not in best or rank > best[pet["type"]][1]:
            best[pet["type"]] = (pet, rank)
    picked = {}
    for pet_type, pair in best.items():
        picked[pet_type] = pair[0]
    return picked


def get_pet_rank(pet):
    return (get_rarity_number(pet["rarity"]), pet["level"])


def get_lookup_pets(profile_data):
    # every pet, A to Z, the best one of each type first
    found = []
    for pet in (profile_data.get("pets") or {}).get("pets") or []:
        rank = get_pet_rank(pet)
        found.append((pet["name"], -rank[0], -rank[1], pet["type"], pet))
    found.sort(key=get_sort_key)
    pets = []
    for entry in found:
        pets.append(entry[4])
    return pets


def get_pet_match(pet, pets):
    if not pet:
        return None
    best = get_best_pets({"pets": {"pets": pets}})
    return best.get(pet["type"])


def get_skill_xp(member, skill_key):
    experience = (member.get("player_data") or {}).get("experience") or {}
    return experience.get("SKILL_" + skill_key, 0)


def compare_skills(mine_member, their_member, mine_data, their_data, skills_resource):
    mine_levels = {}
    for skill in mine_data.get("skills") or []:
        mine_levels[skill["name"]] = skill["level"]
    their_levels = {}
    for skill in their_data.get("skills") or []:
        their_levels[skill["name"]] = skill["level"]
    rows = []
    for key in SKILL_KEYS:
        info = (skills_resource or {}).get(key)
        if not info:
            continue
        name = info["name"]
        mine_level = mine_levels.get(name, 0)
        their_level = their_levels.get(name, 0)
        gap = get_skill_xp(mine_member, key) - get_skill_xp(their_member, key)
        rows.append({"name": name, "mine": mine_level, "theirs": their_level, "xp_gap": int(gap)})
    return rows


def get_museum_ids(museum_member):
    ids = []
    for item_id in ((museum_member or {}).get("items") or {}):
        ids.append(item_id)
    return ids


def load_museum_sets():
    try:
        with open(get_data_path("museum_sets.json"), encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return {}


def get_museum_name(item_id, items_info, museum_sets):
    # armour sets are saved by set id, e.g. "PUMPKIN"
    if item_id in (museum_sets or {}):
        return f"{get_nice_name(item_id)} set ({len(museum_sets[item_id])} pieces)"
    name = ((items_info or {}).get(item_id) or {}).get("name") or get_nice_name(item_id)
    return remove_minecraft_color_codes(name)


def get_only_names(ids, other, items_info, museum_sets):
    # names donated on one side but not the other, A to Z
    names = []
    for item_id in ids:
        if item_id not in other:
            names.append(get_museum_name(item_id, items_info, museum_sets))
    names.sort()
    return names


def compare_museum(mine_museum, their_museum, items_info, museum_sets=None):
    mine = get_museum_ids(mine_museum)
    theirs = get_museum_ids(their_museum)
    return {"mine": len(mine), "theirs": len(theirs),
            "only_mine": get_only_names(mine, theirs, items_info, museum_sets),
            "only_theirs": get_only_names(theirs, mine, items_info, museum_sets),
            "mine_loaded": mine_museum is not None, "theirs_loaded": their_museum is not None}


def compare_profile(mine_data, their_data):
    # the big numbers side by side
    def numbers(data):
        overview = data.get("overview") or {}
        accessories = data.get("accessories") or {}
        dungeons = data.get("dungeons") or {}
        networth = data.get("networth") or {}
        skill_levels = []
        for skill in data.get("skills") or []:
            if skill["name"] not in ("Runecrafting", "Social"):
                skill_levels.append(skill["level"])
        average = sum(skill_levels) / len(skill_levels) if skill_levels else 0
        return {
            "SkyBlock level": int((overview.get("level_experience") or 0) / 100),
            "Networth": networth.get("total") or 0,
            "Magical power": accessories.get("magical_power") or 0,
            "Skill average": round(average, 2),
            "Catacombs": (dungeons.get("catacombs") or {}).get("level") or 0,
        }
    mine = numbers(mine_data)
    theirs = numbers(their_data)
    rows = []
    for name in mine:
        rows.append({"name": name, "mine": mine[name], "theirs": theirs[name]})
    return rows
