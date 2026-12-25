from inventory import get_slots
from pets import format_pet


ARMOR = ("HELMET", "CHESTPLATE", "LEGGINGS", "BOOTS")
# necklace, cloak, belt, gloves
EQUIPMENT_SLOTS = 4
equipment_keys = []
for i in range(1, EQUIPMENT_SLOTS + 1):
    equipment_keys.append(f"EQUIPMENT_SLOT_{i}")
EQUIPMENT = tuple(equipment_keys)
STATS = [
    ("attack_speed", "Atk", "e", 0.3, "%"),
    ("critical_damage", "CD", "9", 1, "%"),
    ("health", "HP", "c", 5, ""),
    ("strength", "Str", "c", 1, ""),
    ("critical_chance", "CC", "9", 0.2, "%"),
    ("defense", "Def", "a", 1, ""),
    ("intelligence", "Int", "b", 2, ""),
    ("walk_speed", "Spd", "f", 1.5, ""),
]


def preset(slot):
    return f"Preset {slot}" if slot is not None else "None"


def get_entry_id(row):
    return row["id"]


def get_loadouts(member, pet_numbers=None, items_info=None):
    data = member.get("loadout") or {}
    entries = data.get("loadouts") or {}
    if not entries:
        return []

    tuning = (member.get("accessory_bag_storage") or {}).get("tuning") or {}
    pets = {}
    for pet in (member.get("pets_data") or {}).get("pets") or []:
        for key in ("uuid", "uniqueId"):
            if pet.get(key):
                pets[pet[key]] = pet

    decoded = {}

    def pieces(kind, number, keys):
        if (kind, number) not in decoded:
            saved = (data.get(kind) or {}).get(str(number)) or {}
            equipment_slots = []
            for candidate_key in keys:
                equipment_slots.append(get_slots((saved.get(candidate_key) or {}).get("data"), 1)[0])
            decoded[kind, number] = equipment_slots
        return decoded[kind, number]

    result = []
    for entry in sorted(entries.values(), key=get_entry_id):
        pet = pets.get(entry.get("pet"))
        slot = entry.get("tuning_points_slot")
        points = tuning.get(f"slot_{slot}") or {}
        stats = []
        for key, name, colour, factor, unit in STATS:
            if points.get(key):
                value = points[key] * factor
                # stat you get, then the raw Maxwell points (what SkyCrypt shows)
                stats.append({"name": name, "colour": colour,
                              "value": f"+{value:g}{unit}  ({points[key]} pts)"})
        result.append({
            "name": entry.get("name") or f"Loadout {entry['id']}",
            "armor": pieces("armor", entry.get("armor_set_id"), ARMOR),
            "equipment": pieces("equipment", entry.get("equipment_set_id"), EQUIPMENT),
            "pet": format_pet(pet, pet_numbers, items_info) if pet else None,
            "power": (entry.get("power_stone") or "None").replace("_", " ").title(),
            "hotm": preset(entry.get("mining_core_selected_slot")),
            "hotf": preset(entry.get("foraging_core_selected_slot")),
            "tuning": stats,
        })
    return result
