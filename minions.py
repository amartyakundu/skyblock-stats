import json
from pathlib import Path


SLOT_THRESHOLDS = [5, 15, 30, 50, 75, 100, 125, 150, 175, 200, 225, 250, 275, 300,
                   350, 400, 450, 500, 550, 600, 650, 700]


def load_minions():
    try:
        with Path(__file__).with_name("minions.json").open(encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return {}


def get_minions(profile, minions_data):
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
        item = dict(data, id=key, crafted=crafted.get(key, set()))
        categories.setdefault(data["category"], []).append(item)
        possible += data["max_tier"]

    unique = sum(len(tiers) for tiers in crafted.values())
    states = (profile.get("community_upgrades") or {}).get("upgrade_states") or []
    bonus = max((s["tier"] for s in states if s.get("upgrade") == "minion_slots" and s.get("tier")), default=0)
    slots = 5 + sum(unique >= threshold for threshold in SLOT_THRESHOLDS)
    needed = next((threshold - unique for threshold in SLOT_THRESHOLDS if threshold > unique), None)
    return {"categories": categories, "unique": unique, "possible": possible,
            "slots": slots + bonus, "bonus": bonus, "needed": needed}
