CATEGORIES = ["FARMING", "MINING", "COMBAT", "FORAGING", "FISHING", "RIFT"]


# Boss textures and rewards from SkyCrypt (MIT), in floor order followed by Kuudra.
BOSS_COLLECTIONS = [
    ("Bonzo", "12716ecbf5b8da00b05f316ec6af61e8bd02805b21eb8e440151468dc656549c", [
        ("Red Nose", 25),
        ("Bonzo's Mask", 50),
        ("Golden Bonzo Head", 100),
        ("Bonzo's Staff", 150),
        ("Recombobulator 3000", 250),
        ("Diamond Bonzo Head", 1000),
    ]),
    ("Scarf", "7de7bbbdf22bfe17980d4e20687e386f11d59ee1db6f8b4762391b79a5ac532d", [
        ("Red Scarf", 25),
        ("Scarf's Thesis", 50),
        ("Golden Scarf Head", 100),
        ("Adaptive Blade", 150),
        ("Recombobulator 3000", 250),
        ("Diamond Scarf Head", 1000),
    ]),
    ("Professor", "9971cee8b833a62fc2a612f3503437fdf93cad692d216b8cf90bbb0538c47dd8", [
        ("Suspicious Vial", 25),
        ("Adaptive Leggings", 50),
        ("Golden Professor Head", 100),
        ("Adaptive Chestplate", 150),
        ("Recombobulator 3000", 250),
        ("Diamond Professor Head", 1000),
    ]),
    ("Thorn", "8b6a72138d69fbbd2fea3fa251cabd87152e4f1c97e5f986bf685571db3cc0", [
        ("Spirit Stone", 50),
        ("Golden Thorn Head", 100),
        ("Spirit Bow", 150),
        ("Recombobulator 3000", 250),
        ("Spirit Boots", 400),
        ("Diamond Thorn Head", 1000),
    ]),
    ("Livid", "c1007c5b7114abec734206d4fc613da4f3a0e99f71ff949cedadc99079135a0b", [
        ("Dark Orb", 50),
        ("Golden Livid Head", 100),
        ("Livid Dagger", 150),
        ("Recombobulator 3000", 250),
        ("Last Breath", 500),
        ("Shadow Assasin Chestplate", 750),
        ("Diamond Livid Head", 1000),
    ]),
    ("Sadan", "fa06cb0c471c1c9bc169af270cd466ea701946776056e472ecdaeb49f0f4a4dc", [
        ("Giant Tooth", 50),
        ("Golden Sadan Head", 100),
        ("Necromancer Lord Helmet", 150),
        ("Recombobulator 3000", 250),
        ("Necromancer Lord Chestplate", 500),
        ("Necromancer Sword", 750),
        ("Diamond Sadan Head", 1000),
    ]),
    ("Necron", "a435164c05cea299a3f016bbbed05706ebb720dac912ce4351c2296626aecd9a", [
        ("Wither Blood", 50),
        ("Golden Necron Head", 100),
        ("Wither Helmet", 150),
        ("Recombobulator 3000", 250),
        ("Wither Leggings", 500),
        ("Wither Chestplate", 750),
        ("Diamond Necron Head", 1000),
    ]),
    ("Kuudra", "82ee25414aa7efb4a2b4901c6e33e5eaa705a6ab212ebebfd6a4de984125c7a0", [
        ("Kuudra Pet", 10),
        ("Kuudra Chunk", 100),
        ("Meaty Kuudra Chunk", 500),
        ("Hardened Kuudra Chunk", 2000),
        ("Enriched Kuudra Chunk", 5000),
    ]),
]


def boss_collections(member):
    types = (member.get("dungeons") or {}).get("dungeon_types") or {}
    normal = (types.get("catacombs") or {}).get("tier_completions") or {}
    master = (types.get("master_catacombs") or {}).get("tier_completions") or {}
    nether = member.get("nether_island_player_data") or {}
    runs = nether.get("kuudra_completed_tiers") or {}
    items = []
    for floor, (name, texture, rewards) in enumerate(BOSS_COLLECTIONS, 1):
        if name == "Kuudra":
            amount = runs.get("none", runs.get("basic", 0))
            for weight, key in enumerate(("hot", "burning", "fiery", "infernal"), 2):
                amount += weight * runs.get(key, 0)
        else:
            amount = int(normal.get(str(floor), 0) + 2 * master.get(str(floor), 0))
        tier = sum(amount >= required for _, required in rewards)
        items.append({"name": name, "texture": texture, "rewards": rewards,
                      "amount": amount, "tier": tier, "max_tier": len(rewards),
                      "maxed": tier == len(rewards)})
    return items


def get_collections(profile, member_uuid, resource):
    groups = (resource or {}).get("collections") or {}
    members = profile.get("members") or {}
    mine = members.get(member_uuid, {}).get("collection") or {}
    amounts = {}
    unlocked = {}
    for member in members.values():
        for key, amount in (member.get("collection") or {}).items():
            amounts[key] = amounts.get(key, 0) + amount
        for value in (member.get("player_data") or {}).get("unlocked_coll_tiers") or []:
            key, _, tier = value.rpartition("_")
            if tier.isdigit():
                unlocked[key] = max(unlocked.get(key, 0), int(tier))

    categories = []
    for group in sorted(groups, key=lambda k: CATEGORIES.index(k) if k in CATEGORIES else len(CATEGORIES)):
        items = []
        for key, data in (groups[group].get("items") or {}).items():
            amount = amounts.get(key, 0)
            tiers = sorted(data.get("tiers") or [], key=lambda t: t["tier"])
            maximum = data.get("maxTiers") or max((t["tier"] for t in tiers), default=0)
            reached = max((t["tier"] for t in tiers if amount >= t["amountRequired"]), default=0)
            tier = min(maximum, max(reached, unlocked.get(key, 0)))
            target = next((t["amountRequired"] for t in tiers if tier < t["tier"] <= maximum), None)
            items.append({"id": key, "name": data.get("name") or key, "amount": amount,
                          "your_amount": mine.get(key, 0), "tier": tier, "max_tier": maximum,
                          "next_amount": target, "maxed": maximum > 0 and tier == maximum})
        if items:
            categories.append({"name": group.title(), "items": items, "total": len(items),
                               "maxed": sum(item["maxed"] for item in items)})
    bosses = boss_collections(members.get(member_uuid) or {})
    categories.append({"name": "Boss", "items": bosses, "total": len(bosses),
                       "maxed": sum(item["maxed"] for item in bosses)})
    return {"categories": categories, "total": sum(c["total"] for c in categories),
            "maxed": sum(c["maxed"] for c in categories)}
