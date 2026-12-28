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
        reward_flags = []
        for _, required in rewards:
            reward_flags.append(amount >= required)
        tier = sum(reward_flags)
        items.append({"name": name, "texture": texture, "rewards": rewards,
                      "amount": amount, "tier": tier, "max_tier": len(rewards),
                      "maxed": tier == len(rewards)})
    return items


def get_coop_collections(profile):
    # every coop member's counts added up, who got how much, and the highest tier anyone unlocked
    amounts = {}
    by_member = {}
    unlocked = {}
    for uuid, member in (profile.get("members") or {}).items():
        left = bool((member.get("profile") or {}).get("deletion_notice"))     # left or got kicked
        for key, amount in (member.get("collection") or {}).items():
            amounts[key] = amounts.get(key, 0) + amount
            if amount > 0:
                by_member.setdefault(key, []).append({"uuid": uuid, "amount": amount, "left": left})
        for value in (member.get("player_data") or {}).get("unlocked_coll_tiers") or []:
            key, _, tier = value.rpartition("_")
            if tier.isdigit():
                unlocked[key] = max(unlocked.get(key, 0), int(tier))
    for shares in by_member.values():
        shares.sort(key=get_share_order)
    return {"amounts": amounts, "by_member": by_member, "unlocked": unlocked}


def get_share_order(share):
    # most first
    return -share["amount"]


def get_category_order(k):
    return CATEGORIES.index(k) if k in CATEGORIES else len(CATEGORIES)


def get_tier(t):
    return t["tier"]


def get_collections(profile, member_uuid, resource):
    groups = (resource or {}).get("collections") or {}
    members = profile.get("members") or {}
    mine = members.get(member_uuid, {}).get("collection") or {}
    coop = get_coop_collections(profile)
    amounts = coop["amounts"]
    unlocked = coop["unlocked"]

    categories = []
    for group in sorted(groups, key=get_category_order):
        items = []
        for key, data in (groups[group].get("items") or {}).items():
            amount = amounts.get(key, 0)
            tiers = sorted(data.get("tiers") or [], key=get_tier)
            maximum = data.get("maxTiers")
            if not maximum:
                tier_numbers = []
                for tier_data in tiers:
                    tier_numbers.append(tier_data["tier"])
                maximum = max(tier_numbers, default=0)
            reached_tiers = []
            for tier_data in tiers:
                if amount >= tier_data["amountRequired"]:
                    reached_tiers.append(tier_data["tier"])
            reached = max(reached_tiers, default=0)
            tier = min(maximum, max(reached, unlocked.get(key, 0)))
            target = None
            for tier_data in tiers:
                if tier < tier_data["tier"] <= maximum:
                    target = tier_data["amountRequired"]
                    break
            items.append({"id": key, "name": data.get("name") or key, "amount": amount,
                          "your_amount": mine.get(key, 0), "members": coop["by_member"].get(key, []),
                          "tier": tier, "max_tier": maximum,
                          "next_amount": target, "maxed": maximum > 0 and tier == maximum})
        if items:
            item_flags = []
            for current_item in items:
                item_flags.append(current_item["maxed"])
            categories.append({"name": group.title(), "items": items, "total": len(items),
                               "maxed": sum(item_flags)})
    bosses = boss_collections(members.get(member_uuid) or {})
    boss_flags = []
    for current_item in bosses:
        boss_flags.append(current_item["maxed"])
    categories.append({"name": "Boss", "items": bosses, "total": len(bosses),
                       "maxed": sum(boss_flags)})
    totals = []
    for category in categories:
        totals.append(category["total"])
    maxed_counts = []
    for category in categories:
        maxed_counts.append(category["maxed"])
    return {"categories": categories, "total": sum(totals),
            "maxed": sum(maxed_counts)}
