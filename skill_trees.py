# HotM (mining) and HotF (foraging) trees: which perks a preset has and where they sit.
# Grid spots come from skill_trees.json (made by build_recipes.py from the NEU repo).

import json

from neu_data import get_data_path


# a preset's perks live under "mining" for preset 1, then "mining_2" .. "mining_5"
FIRST_PRESET = 1

# powder kinds each tree saves, in the order shown
POWDERS = ("mithril", "gemstone", "glacite")
WHISPERS = ("forest", "desert")


def load_trees():
    try:
        with open(get_data_path("skill_trees.json"), encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return {}


def get_preset_key(tree, slot):
    if slot == FIRST_PRESET:
        return tree
    return f"{tree}_{slot}"


def get_powder_name(powder):
    # "MITHRIL" -> "Mithril Powder", "FOREST_WHISPERS" -> "Forest Whispers"
    if not powder:
        return None
    name = powder.replace("_", " ").title()
    if "Whispers" not in name:
        name += " Powder"
    return name


def get_tree(member, tree, slot, trees):
    layout = (trees or {}).get(tree)
    if slot is None or not layout:
        return None

    skill_tree = member.get("skill_tree") or {}
    key = get_preset_key(tree, slot)
    nodes = (skill_tree.get("nodes") or {}).get(key) or {}
    name = (skill_tree.get(key) or {}).get("custom_name") or f"Preset {slot}"
    ability = (skill_tree.get("selected_ability") or {}).get(key)

    perks = []
    width = 0
    height = 0
    for perk_id, info in layout.items():
        level = nodes.get(perk_id) or 0
        perks.append({
            "id": perk_id,
            "name": info["name"],
            "x": info["x"],
            "y": info["y"],
            "level": int(level),
            "max": info["max"],
            "powder": get_powder_name(info.get("powder")),
            # perks you can switch off in-game; missing key = on
            "enabled": nodes.get("toggle_" + perk_id, True) is not False,
            "selected": perk_id == ability,
        })
        width = max(width, info["x"] + 1)
        height = max(height, info["y"] + 1)

    return {"tree": tree, "slot": slot, "name": name, "perks": perks, "width": width, "height": height,
            "powders": get_powders(member, tree, slot)}


def get_spent_key(powder, slot, kind="spent"):
    # kind "spent" (perks) or "spent_non_refundable" (Core of the Mountain upgrades)
    if slot == FIRST_PRESET:
        return f"powder_{kind}_{powder}"
    return f"powder_{kind}_{powder}_{slot}"


def get_powders(member, tree, slot):
    # [{"name", "earned", "spent", "left"}] for one preset
    # powder_<kind> is everything earned, each preset spends from that
    rows = []
    if tree == "mining":
        core = member.get("mining_core") or {}
        for powder in POWDERS:
            earned = core.get(f"powder_{powder}") or 0
            spent = (core.get(get_spent_key(powder, slot)) or 0) + \
                (core.get(get_spent_key(powder, slot, "spent_non_refundable")) or 0)
            if earned or spent:
                rows.append({"name": get_powder_name(powder.upper()), "earned": int(earned), "spent": int(spent),
                             "left": int(max(0, earned - spent))})
    else:
        whispers = (member.get("foraging_core") or {}).get("whispers") or {}
        for kind in WHISPERS:
            info = whispers.get(kind) or {}
            earned = info.get("total") or 0
            spent = (info.get(str(slot)) or {}).get("spent") or 0
            if earned or spent:
                rows.append({"name": get_powder_name(kind.upper() + "_WHISPERS"), "earned": int(earned),
                             "spent": int(spent), "left": int(max(0, earned - spent))})
    return rows
