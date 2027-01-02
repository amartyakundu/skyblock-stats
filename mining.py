# Mining page data: Heart of the Mountain, powders, commissions, Crystal Hollows, Glacite Tunnels,
# the forge and the best mining gear the player owns

import time

from forge import HOTM_XP, get_hotm_tier, get_quick_forge, get_forge_speedup, get_forge_slots
from gear import STAT_LINE
from rarity import get_rarity_number
from skill_trees import FIRST_PRESET, get_preset_key, get_powders, get_tree
from units import HOUR

HOTM_MAX = len(HOTM_XP)
# Tokens of the Mountain each HotM tier gives (wiki / SkyCrypt): 20 over tiers 1-10
HOTM_TOKENS = [1, 2, 2, 2, 2, 2, 3, 2, 2, 2]
# Peak of the Mountain levels that give tokens: 5 more, 25 in total
POTM_TOKENS = {1: 1, 5: 1, 7: 1, 10: 2}
POTM_MAX = 10
PRESET_COUNT = 5                # HotM presets in-game
PASS_LENGTH = 5 * HOUR          # Crystal Hollows pass, same as SkyCrypt
MILESTONE_PREFIX = "commission_milestone_reward_mining_xp_tier_"
MILESTONE_MAX = 6

# Crystal Nucleus crystals; a full run places all five
NUCLEUS_CRYSTALS = ["jade", "amber", "amethyst", "sapphire", "topaz"]
OTHER_CRYSTALS = ["jasper", "ruby", "opal", "aquamarine", "peridot", "citrine", "onyx"]

# Glacite Tunnels: fossil id, name, item for the picture (Helix's item has no _FOSSIL)
FOSSILS = [("CLAW", "Claw"), ("SPINE", "Spine"), ("CLUBBED", "Clubbed"), ("UGLY", "Ugly"),
           ("HELIX", "Helix"), ("FOOTPRINT", "Footprint"), ("WEBBED", "Webbed"), ("TUSK", "Tusk")]
# corpse key, name, the helmet it drops (its picture)
CORPSES = [("lapis", "Lapis", "LAPIS_ARMOR_HELMET"), ("tungsten", "Tungsten", "MINERAL_HELMET"),
           ("umber", "Umber", "ARMOR_OF_YOG_HELMET"),
           ("vanguard", "Vanguard", "SKYBLOCK_CORPSE_VANGUARD")]     # its helmet has no skin in NEU: the corpse head
PRECURSOR_PARTS = [("ELECTRON_TRANSMITTER", "Electron Transmitter"), ("FTX_3070", "FTX 3070"),
                   ("ROBOTRON_REFLECTOR", "Robotron Reflector"), ("SUPERLITE_MOTOR", "Superlite Motor"),
                   ("CONTROL_SWITCH", "Control Switch"), ("SYNTHETIC_HEART", "Synthetic Heart")]

# Sky Mall perk of the day (HotM): only mining_fortune is a confirmed API id, the rest fall back to title case
SKY_MALL = {
    "mining_speed": ("Mining Speed", "Gain +100 Mining Speed."),
    "mining_fortune": ("Mining Fortune", "Gain +50 Mining Fortune."),
    "extra_powder": ("Extra Powder", "Gain +15% more Powder while mining."),
    "pickaxe_ability_cooldown": ("Ability Cooldown", "-20% Pickaxe Ability cooldowns."),
    "golden_goblin_chance": ("Goblin Chance", "10x chance to find Golden and Diamond Goblins."),
    "titanium_drops": ("Titanium Drops", "Gain 5x Titanium drops."),
}

# mining gear, picked from everything the player owns
TOOL_CATEGORIES = ("DRILL", "PICKAXE", "GAUNTLET")
ARMOR_SLOTS = ("HELMET", "CHESTPLATE", "LEGGINGS", "BOOTS")
EQUIPMENT_SLOTS = ("NECKLACE", "CLOAK", "BELT", "GLOVES")
SLOT_ALIASES = {"BRACELET": "GLOVES"}
MISC_CATEGORIES = ("CHISEL",)
MINING_STATS = ("Mining Speed", "Mining Fortune", "Ore Fortune", "Block Fortune", "Gemstone Fortune",
                "Mining Spread", "Pristine")
MAX_TOOLS = 6


def get_name(key):
    # "mining_speed_boost" -> "Mining Speed Boost"
    return str(key).replace("_", " ").title()


def get_hotm(member):
    tree = member.get("skill_tree") or {}
    slot = (tree.get("selected_skill_tree_slot") or {}).get("mining") or FIRST_PRESET
    key = get_preset_key("mining", slot)
    nodes = (tree.get("nodes") or {}).get(key) or {}
    xp = (tree.get("experience") or {}).get("mining") or (member.get("mining_core") or {}).get("experience") or 0
    tier = get_hotm_tier(member) if xp else 0       # 0 XP = never opened HotM
    potm = int(nodes.get("core_of_the_mountain") or 0)

    tokens = 0
    for index in range(min(tier, HOTM_MAX)):
        tokens += HOTM_TOKENS[index]
    for level, amount in POTM_TOKENS.items():
        if potm >= level:
            tokens += amount
    spent = (tree.get("tokens_spent") or {}).get(get_preset_key("mountain", slot)) or 0

    if tier >= HOTM_MAX:
        current_xp, xp_needed = 0, 0
    else:
        start = HOTM_XP[tier - 1] if tier else 0
        current_xp, xp_needed = xp - start, HOTM_XP[tier] - start
    ability = (tree.get("selected_ability") or {}).get(key)
    presets = []
    for number in range(FIRST_PRESET, PRESET_COUNT + 1):
        preset_key = get_preset_key("mining", number)
        if preset_key in (tree.get("nodes") or {}):
            presets.append({"slot": number, "selected": number == slot,
                            "name": (tree.get(preset_key) or {}).get("custom_name") or f"Preset {number}",
                            "tokens": int((tree.get("tokens_spent") or {}).get(get_preset_key("mountain", number)) or 0)})
    return {
        "presets": presets,
        "slot": slot,
        "level": {"name": "Heart of the Mountain", "level": tier, "max_level": HOTM_MAX, "current_xp": current_xp,
                  "xp_needed": xp_needed, "overflow_xp": max(0, xp - HOTM_XP[-1])},
        "xp": xp,
        "tokens": tokens,
        "tokens_spent": int(spent),
        "potm": potm,
        "ability": get_name(ability) if ability else None,
        "powders": get_powders(member, "mining", slot),
    }


def get_commission_milestone(member):
    milestone = 0
    for entry in (member.get("objectives") or {}).get("tutorial") or []:
        if str(entry).startswith(MILESTONE_PREFIX):
            number = str(entry)[len(MILESTONE_PREFIX):]
            if number.isdigit():
                milestone = max(milestone, int(number))
    return milestone


def get_nucleus_runs(crystals):
    # a run places all five: the fewest placed is how many full runs
    runs = None
    for name in NUCLEUS_CRYSTALS:
        placed = (crystals.get(name + "_crystal") or {}).get("total_placed")
        if placed is not None:
            runs = placed if runs is None else min(runs, placed)
    return int(runs or 0)


def get_crystals(crystals):
    rows = []
    for name in NUCLEUS_CRYSTALS + OTHER_CRYSTALS:
        info = crystals.get(name + "_crystal") or {}
        rows.append({"id": name.upper() + "_CRYSTAL", "name": name.title(), "nucleus": name in NUCLEUS_CRYSTALS,
                     "state": info.get("state") or "NOT_FOUND", "found": int(info.get("total_found") or 0),
                     "placed": int(info.get("total_placed") or 0)})
    return rows


def get_crystal_hollows(core, now):
    crystals = core.get("crystals") or {}
    biomes = core.get("biomes") or {}
    last_access = (core.get("greater_mines_last_access") or 0) / 1000
    ends = last_access + PASS_LENGTH
    delivered = (biomes.get("precursor") or {}).get("parts_delivered") or []
    parts = []
    for part_id, name in PRECURSOR_PARTS:
        parts.append({"id": part_id, "name": name, "delivered": part_id in delivered})
    return {
        "pass_active": bool(last_access) and ends > now,
        "pass_ends": ends,
        "last_access": last_access,
        "nucleus_runs": get_nucleus_runs(crystals),
        "crystals": get_crystals(crystals),
        "king_quests": int((biomes.get("goblin") or {}).get("king_quests_completed") or 0),
        "statues": list((biomes.get("dwarven") or {}).get("statues_placed") or []),
        "parts": parts,
    }


def get_glacite(member):
    glacite = member.get("glacite_player_data") or {}
    donated = glacite.get("fossils_donated") or []
    fossils = []
    for fossil_id, name in FOSSILS:
        icon = fossil_id if fossil_id == "HELIX" else fossil_id + "_FOSSIL"
        fossils.append({"id": fossil_id, "name": name, "icon": icon, "donated": fossil_id in donated})
    looted = glacite.get("corpses_looted") or {}
    corpses = []
    for key, name, icon in CORPSES:
        corpses.append({"id": key, "name": name, "icon": icon, "count": int(looted.get(key) or 0)})
    return {"mineshafts": int(glacite.get("mineshafts_entered") or 0), "fossils": fossils,
            "fossils_found": len(donated), "corpses": corpses}


def get_forge(member, recipes, items_info):
    # what's in each forge slot and when it's done
    speedup = get_forge_speedup(get_quick_forge(member))
    durations = {}
    for recipe in recipes:
        durations[recipe["id"]] = recipe["duration"]
    slots = []
    for process in ((member.get("forge") or {}).get("forge_processes") or {}).values():
        for entry in process.values():
            item_id = entry.get("id") or ""
            start = (entry.get("startTime") or 0) / 1000
            ends = None
            if item_id in durations:
                ends = start + durations[item_id] * (1 - speedup) + (entry.get("processTimeModifier") or 0) / 1000
            name = (items_info.get(item_id) or {}).get("name") or get_name(item_id)
            slots.append({"slot": int(entry.get("slot") or len(slots) + 1), "id": item_id, "name": name,
                          "start": start, "ends": ends})
    return sorted(slots, key=get_slot_number)


def get_slot_number(slot):
    return slot["slot"]


def get_sky_mall(core):
    effect = core.get("current_daily_effect")
    if not effect:
        return None
    name, text = SKY_MALL.get(effect, (get_name(effect), ""))
    return {"id": effect, "name": name, "text": text}


def get_mining(member, recipes, items_info, trees, now=None):
    now = now or time.time()
    core = member.get("mining_core") or {}
    hotm = get_hotm(member)
    return {
        "hotm": hotm,
        "tree": get_tree(member, "mining", hotm["slot"], trees),
        "milestone": get_commission_milestone(member),
        "milestone_max": MILESTONE_MAX,
        "sky_mall": get_sky_mall(core),
        "hollows": get_crystal_hollows(core, now),
        "glacite": get_glacite(member),
        "forge": get_forge(member, recipes, items_info or {}),
        "forge_slots": get_forge_slots(hotm["level"]["level"]),
        "quick_forge": get_forge_speedup(get_quick_forge(member)),
    }


def get_picture_ids(member):
    # SkyBlock ids the page draws pictures for: crystals, precursor parts, fossils, corpse helmets, forge items
    ids = []
    for name in NUCLEUS_CRYSTALS + OTHER_CRYSTALS:
        ids.append(name.upper() + "_CRYSTAL")
    for part_id, _ in PRECURSOR_PARTS:
        ids.append(part_id)
    for fossil_id, _ in FOSSILS:
        ids.append(fossil_id if fossil_id == "HELIX" else fossil_id + "_FOSSIL")
    for _, _, helmet in CORPSES:
        ids.append(helmet)
    for process in ((member.get("forge") or {}).get("forge_processes") or {}).values():
        for entry in process.values():
            if entry.get("id"):
                ids.append(entry["id"])
    return ids


# ---------- mining gear ----------

def get_mining_score(item):
    # mining stats from the lore added up; 0 = not a mining item
    score = 0
    for line in item.get("lore") or []:
        match = STAT_LINE.match(str(line))
        if match and match.group(1) in MINING_STATS:
            try:
                score += float(match.group(3).replace(",", ""))
            except ValueError:
                pass
    return score


def get_gear_rank(entry):
    return (entry["score"], get_rarity_number(entry["item"].get("rarity", "").upper().replace(" ", "_"), 0))


def get_tool_rank(entry):
    return (get_rarity_number(entry["item"].get("rarity", "").upper().replace(" ", "_"), 0), entry["score"])


def get_owned_items(profile_data):
    # every item the player has on them, in storage or in a wardrobe / loadout
    items = []
    inventory = (profile_data.get("inventory") or {}).get("normal") or {}
    for part in ("main", "hotbar"):
        items += inventory.get(part) or []
    gear = profile_data.get("armor_and_equipment") or {}
    items += gear.get("armor") or []
    items += gear.get("equipment") or []
    storage = profile_data.get("storage") or {}
    for page in storage.get("ender_chest") or []:
        items += page
    for backpack in storage.get("backpacks") or []:
        items += backpack["slots"]
    items += storage.get("personal_vault") or []
    for column in storage.get("wardrobe") or []:
        items += column
    for loadout in profile_data.get("loadouts") or []:
        items += loadout.get("armor") or []
        items += loadout.get("equipment") or []
    return items


def get_mining_gear(profile_data, items_info):
    best = {}
    tools = []
    misc = []
    seen = set()
    for item in get_owned_items(profile_data):
        extra = item.get("extra") or {}
        item_id = extra.get("id")
        if item.get("name") == "Empty" or not item_id:
            continue
        uuid = (item.get("name"), item_id, tuple(item.get("lore") or []))
        if uuid in seen:
            continue                    # the same piece shown twice (worn + in a loadout)
        seen.add(uuid)
        category = (items_info.get(item_id) or {}).get("category") or ""
        category = SLOT_ALIASES.get(category, category)
        entry = {"item": item, "score": get_mining_score(item)}
        if category in TOOL_CATEGORIES:
            tools.append(entry)
        elif category in MISC_CATEGORIES:
            misc.append(entry)
        elif category in ARMOR_SLOTS + EQUIPMENT_SLOTS and entry["score"] > 0:
            if category not in best or get_gear_rank(entry) > get_gear_rank(best[category]):
                best[category] = entry
    tools.sort(key=get_tool_rank, reverse=True)
    armor = []
    for slot in ARMOR_SLOTS:
        armor.append(best[slot]["item"] if slot in best else None)
    equipment = []
    for slot in EQUIPMENT_SLOTS:
        equipment.append(best[slot]["item"] if slot in best else None)
    tool_items = []
    for entry in tools[:MAX_TOOLS]:
        tool_items.append(entry["item"])
    misc_items = []
    for entry in misc:
        misc_items.append(entry["item"])
    return {"armor": armor, "equipment": equipment, "tools": tool_items, "misc": misc_items}
