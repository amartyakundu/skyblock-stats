# Crafting an accessory up from the tier you own, instead of selling it and buying the top tier.
# Recipes and their "Requires:" text come from the NEU repo (craft_recipes.json, built by build_recipes.py)

import json
import re

from build_recipes import roman_to_int
from neu_data import get_data_path


CRAFT_FILE = get_data_path("craft_recipes.json")
# "Spider Slayer 7" -> Hypixel's boss key
SLAYER_KEYS = {"Zombie": "zombie", "Revenant": "zombie", "Spider": "spider", "Tarantula": "spider",
               "Wolf": "wolf", "Sven": "wolf", "Enderman": "enderman", "Voidgloom": "enderman",
               "Blaze": "blaze", "Inferno": "blaze", "Vampire": "vampire", "Riftstalker": "vampire"}

recipes = None
has_requirements = False        # older data files kept no "Requires:" text: no craft suggestions from those


def load_recipes():
    global recipes, has_requirements
    if recipes is None:
        # built in locals first: another thread never sees recipes without has_requirements
        try:
            with open(CRAFT_FILE, encoding="utf-8") as file:
                loaded = json.load(file)
        except (OSError, ValueError):
            loaded = {}
        found = False
        for recipe in loaded.values():
            if "requires" in recipe:
                found = True
                break
        has_requirements = found
        recipes = loaded
    return recipes


def check_requirement(part, unlocks):
    # unlocks: {"hotm": tier, "slayers": {"spider": 7}, "collections": name -> (reached, top) or None}
    # one "Spider Slayer 7" / "HotM 8" / "Hemovibe IX": True met, False not met, None can't tell
    match = re.fullmatch(r"HotM (\d+)", part)
    if match:
        return unlocks["hotm"] >= int(match.group(1))
    match = re.fullmatch(r"(\w+) Slayer (\d+)", part)
    if match and match.group(1) in SLAYER_KEYS:
        return unlocks["slayers"].get(SLAYER_KEYS[match.group(1)], 0) >= int(match.group(2))
    match = re.fullmatch(r"(.+) ([IVXL]+)", part)
    if match:
        tiers = unlocks["collections"]
        if tiers is None or match.group(1) not in tiers:
            return None
        reached, top = tiers[match.group(1)]
        return reached >= min(roman_to_int(match.group(2)), top)
    return None


def get_requirement_parts(requires):
    # "Requires: Mithril X & HotM 5" -> ["Mithril X", "HotM 5"]
    parts = []
    for part in requires.replace("Requires:", "").split("&"):
        part = part.strip()
        if part:
            parts.append(part)
    return parts


def get_craft_up(chain, current_id, prices, unlocks):
    # cost of crafting every tier from current_id up to the top of chain, the owned piece going in.
    # None when a step has no recipe from the tier below or a material has no price
    all_recipes = load_recipes()
    if current_id not in chain or not has_requirements:
        return None
    cost = 0
    needs = []
    unknown = []
    start = chain.index(current_id) + 1
    if start >= len(chain):
        return None
    for index in range(start, len(chain)):
        step_id = chain[index]
        recipe = all_recipes.get(step_id)
        if not recipe or chain[index - 1] not in recipe["inputs"]:
            return None
        step_cost = 0
        for input_id, count in recipe["inputs"].items():
            if input_id == chain[index - 1]:
                count -= 1                  # one is yours or just crafted, more copies get bought
                if count <= 0:
                    continue
            price = prices.get(input_id)
            if not price:
                return None
            step_cost += price * count
        cost += step_cost / (recipe.get("count") or 1)
        for part in get_requirement_parts(recipe.get("requires", "")):
            met = check_requirement(part, unlocks)
            if met is False and part not in needs:
                needs.append(part)
            if met is None and part not in unknown:
                unknown.append(part)
    return {"cost": cost, "needs": needs, "unknown": unknown}
