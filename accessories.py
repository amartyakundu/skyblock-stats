"""Accessories: what's in the bag, magical power, what's missing, cheapest MP.

Data sources:
- the player's talisman bag + inventory (Hypixel API)
- every accessory and its rarity (Hypixel items resource, already loaded for networth)
- upgrade chains, e.g. Talisman -> Ring -> Artifact (NEU repo constants/misc.json, MIT)
- prices (SkyHelper prices, already loaded for networth)
"""

import base64
import json

from formatting import remove_minecraft_color_codes
from gear import get_item_display_data
from inventory import get_inventory_items


# magical power per rarity
MAGICAL_POWER = {
    "COMMON": 3, "UNCOMMON": 5, "RARE": 8, "EPIC": 12, "LEGENDARY": 16,
    "MYTHIC": 22, "DIVINE": 22, "SPECIAL": 3, "VERY_SPECIAL": 5,
}
RARITY_ORDER = ["COMMON", "UNCOMMON", "RARE", "EPIC", "LEGENDARY", "MYTHIC", "DIVINE",
                "SPECIAL", "VERY_SPECIAL"]
RECOMB_ID = "RECOMBOBULATOR_3000"


def get_rarity_key(rarity_name):
    # "Very Special" -> "VERY_SPECIAL"
    return (rarity_name or "COMMON").upper().replace(" ", "_")


def get_rarity_name(rarity_key):
    # "VERY_SPECIAL" -> "Very Special"
    return (rarity_key or "COMMON").replace("_", " ").title()


def get_lore_rarity(lore):
    # last lore line says it best: "§d§l§ka§r §d§lMYTHIC ACCESSORY §d§l§ka" -> "MYTHIC"
    if not lore:
        return None
    last_line = remove_minecraft_color_codes(lore[-1]).upper()
    for rarity_key in sorted(MAGICAL_POWER, key=len, reverse=True):   # VERY_SPECIAL before SPECIAL
        if rarity_key.replace("_", " ") in last_line:
            return rarity_key
    return None


def get_magical_power(rarity_key, accessory_id):
    power = MAGICAL_POWER.get(rarity_key, 0)
    if accessory_id == "HEGEMONY_ARTIFACT":
        power *= 2                        # Hegemony counts double
    return power


def next_rarity(rarity_key):
    # one rarity up (what a recombobulator does)
    if rarity_key not in RARITY_ORDER[:6]:
        return None
    return RARITY_ORDER[RARITY_ORDER.index(rarity_key) + 1]


TIER_SUFFIXES = ["_TALISMAN", "_RING", "_ARTIFACT", "_RELIC"]


def add_missing_chains(upgrades, items_info):
    """NEU's list can lag behind new accessories (e.g. Fish Affinity).
    For accessories it doesn't mention: X_TALISMAN -> X_RING -> X_ARTIFACT -> X_RELIC."""
    listed = set(upgrades) | {item for chain in upgrades.values() for item in chain}
    groups = {}
    for accessory_id, info in items_info.items():
        if info.get("category") != "ACCESSORY" or accessory_id in listed:
            continue
        for order, suffix in enumerate(TIER_SUFFIXES):
            if accessory_id.endswith(suffix):
                groups.setdefault(accessory_id[:-len(suffix)], []).append((order, accessory_id))
    for tiers in groups.values():
        if len(tiers) > 1:
            chain = [accessory_id for _, accessory_id in sorted(tiers)]
            upgrades[chain[0]] = chain[1:]


def get_families(items_info, accessory_constants):
    """Every accessory id -> (family name, step in the family).
    Family = the lowest tier, e.g. WOLF_TALISMAN -> WOLF_RING (step 1) -> WOLF_ARTIFACT (step 2)."""
    upgrades = dict(accessory_constants.get("talisman_upgrades") or {})
    add_missing_chains(upgrades, items_info)
    higher_tiers = {item for chain in upgrades.values() for item in chain}

    families, chains = {}, {}
    for accessory_id, info in items_info.items():
        if info.get("category") != "ACCESSORY" or accessory_id in higher_tiers:
            continue
        chain = [accessory_id] + [item for item in upgrades.get(accessory_id, []) if item in items_info]
        chains[accessory_id] = chain
        for step, item in enumerate(chain):
            families.setdefault(item, (accessory_id, step))
    return families, chains


def get_resource_display(info):
    """Display data (like gear.py makes) for an accessory the player doesn't own,
    built from the Hypixel items resource, so the GUI can draw its picture."""
    skin_url = None
    skin = info.get("skin")
    if isinstance(skin, dict) and skin.get("value"):
        try:
            skin_url = json.loads(base64.b64decode(skin["value"]))["textures"]["SKIN"]["url"]
        except (KeyError, ValueError, TypeError):
            skin_url = None

    item_model = info.get("item_model")
    if not item_model and not skin_url:
        item_model = "minecraft:" + info.get("material", "paper").lower()

    rarity = get_rarity_name(info.get("tier"))
    return {
        "slot": "", "name": remove_minecraft_color_codes(info.get("name", info.get("id"))), "rarity": rarity,
        "stars": 0, "master_stars": 0, "item_id": 0, "damage": info.get("durability", 0),
        "skin_url": skin_url, "leather_color": None, "item_model": item_model, "lore": [],
    }


def get_storage_sources(inventory):  # <<< NEW
    # every place an accessory can sit: (where, encoded data, counts towards magical power?)
    sources = [
        ("Accessory Bag", ((inventory.get("bag_contents") or {}).get("talisman_bag") or {}).get("data"), True),
        ("Inventory", (inventory.get("inv_contents") or {}).get("data"), True),
        ("Ender Chest", (inventory.get("ender_chest_contents") or {}).get("data"), False),
        ("Personal Vault", (inventory.get("personal_vault_contents") or {}).get("data"), False),
        ("Wardrobe", (inventory.get("wardrobe_contents") or {}).get("data"), False),
    ]
    backpacks = inventory.get("backpack_contents") or {}
    for number in sorted(backpacks, key=int):
        sources.append((f"Backpack {int(number) + 1}", (backpacks[number] or {}).get("data"), False))
    return sources


def get_owned_accessories(player, items_info):  # <<< CHANGED
    # every accessory the player has: bag, inventory, ender chest, backpacks, vault
    inventory = player.get("inventory") or {}

    owned = []
    for source, data, counts in get_storage_sources(inventory):
        if not data:
            continue
        for item in get_inventory_items(data):
            if not item:
                continue
            extra = (item.get("tag") or {}).get("ExtraAttributes") or {}
            accessory_id = str(extra.get("id", ""))
            info = items_info.get(accessory_id)
            if not info or info.get("category") != "ACCESSORY":
                continue
            display = get_item_display_data(item, "")
            rarity_key = get_lore_rarity(display["lore"]) or info.get("tier") or "COMMON"
            display.update({
                "id": accessory_id,
                "rarity_key": rarity_key,
                "rarity": get_rarity_name(rarity_key),
                "recombobulated": int(extra.get("rarity_upgrades", 0) or 0) > 0,
                "enrichment": str(extra["talisman_enrichment"]) if "talisman_enrichment" in extra else None,
                "source": source,
                "counts": counts,                 # in storage = never active  # <<< NEW
                "rift_only": info.get("origin") == "RIFT" and not info.get("rift_transferrable"),
            })
            display["magical_power"] = 0 if display["rift_only"] else get_magical_power(rarity_key, accessory_id)
            owned.append(display)
    return owned


def sort_key(accessory):
    # highest rarity first, then by name
    rarity = accessory.get("rarity_key", "COMMON")
    return (-RARITY_ORDER.index(rarity) if rarity in RARITY_ORDER else 0, accessory["name"])


def get_accessories_data(player, items_info, accessory_constants, prices=None):
    if not items_info or not accessory_constants:
        return None                       # item list or NEU data didn't load
    prices = prices or {}
    families, chains = get_families(items_info, accessory_constants)
    ignored = set(accessory_constants.get("ignored_talisman") or [])

    # ---- active vs inactive: one per family, the highest tier wins ----
    owned = get_owned_accessories(player, items_info)
    best = {}
    owned_families = set()                                     # <<< NEW
    for accessory in owned:
        family, step = families.get(accessory["id"], (accessory["id"], 0))
        accessory["family"], accessory["step"] = family, step
        owned_families.add(family)
        if not accessory["counts"]:
            continue                      # sitting in storage: doesn't give magical power
        current = best.get(family)
        if current is None or (step, accessory["magical_power"]) > (current["step"], current["magical_power"]):
            best[family] = accessory
    active = sorted(best.values(), key=sort_key)
    active_ids = {id(accessory) for accessory in active}
    inactive = sorted((a for a in owned if id(a) not in active_ids), key=sort_key)
    for accessory in inactive:                                 # <<< NEW: why it doesn't count
        winner = best.get(accessory["family"])
        if not accessory["counts"]:
            accessory["inactive_reason"] = f"Found in {accessory['source']}"
        elif winner and winner["id"] == accessory["id"]:
            accessory["inactive_reason"] = "Duplicate"
        else:
            accessory["inactive_reason"] = f"{winner['name']} is a higher tier" if winner else "Doesn't count"

    # ---- magical power ----
    magical_power = sum(accessory["magical_power"] for accessory in active)
    if any(accessory["id"] == "ABICASE" for accessory in active):
        contacts = ((player.get("nether_island_player_data") or {}).get("abiphone") or {}).get("active_contacts") or []
        magical_power += len(contacts) // 2
    if ((player.get("rift") or {}).get("access") or {}).get("consumed_prism"):
        magical_power += 11

    # ---- what's missing, with prices ----
    counted_families = [family for family in chains
                        if family not in ignored
                        and not (items_info[family].get("origin") == "RIFT"
                                 and not items_info[family].get("rift_transferrable"))]
    missing, cheapest = [], []
    for family in counted_families:
        if family in best:
            continue
        if family in owned_families:      # owned but sitting in storage: free magical power  # <<< CHANGED
            stored = max((a for a in inactive if a["family"] == family),
                         key=lambda a: (a["step"], a["magical_power"]))
            entry = dict(stored, price=None, per_power=None, stored_in=stored["source"],
                         magical_power=get_magical_power(stored["rarity_key"], stored["id"]))
            missing.append(entry)
            cheapest.append({"kind": "storage", "name": entry["name"], "id": entry["id"], "rarity": entry["rarity"],
                             "cost": 0, "magical_power": entry["magical_power"], "per_power": 0,
                             "stored_in": entry["stored_in"], "display": stored})
            continue
        # buying any tier works: pick the one with the cheapest coins per MP
        options = []
        for item in chains[family]:
            power = get_magical_power(items_info[item].get("tier") or "COMMON", item)
            price = prices.get(item)
            if price and power:
                options.append((price / power, item, price, power))
        if options:
            per_power, item, price, power = min(options)
        else:
            item, price, power, per_power = chains[family][0], None, get_magical_power(
                items_info[chains[family][0]].get("tier") or "COMMON", chains[family][0]), None
        entry = get_resource_display(items_info[item])
        entry.update({"id": item, "rarity_key": items_info[item].get("tier") or "COMMON",
                      "price": price, "magical_power": power, "per_power": per_power})
        missing.append(entry)
        if price:
            cheapest.append({"kind": "buy", "name": entry["name"], "id": item, "rarity": entry["rarity"],
                             "cost": price, "magical_power": power, "per_power": per_power,
                             "display": entry})

    # cheapest first; no price goes last
    # nothing from its family is active: inactive AND missing (only families that count)  # <<< NEW
    stored_families = {entry["family"] for entry in missing if entry.get("stored_in")}
    for accessory in inactive:
        accessory["missing_too"] = not accessory["counts"] and accessory["family"] in stored_families

    # owned-in-storage first (free), then cheapest; no price goes last  # <<< CHANGED
    missing.sort(key=lambda entry: (not entry.get("stored_in"), entry["per_power"] is None, entry["per_power"] or 0))

    upgrades = []
    owned_ids = {accessory["id"] for accessory in owned}  # <<< NEW
    for accessory in active:
        chain = chains.get(accessory["family"])
        if not chain or accessory["step"] + 1 >= len(chain):
            continue
        item = chain[accessory["step"] + 1]
        if item in owned_ids:             # already have the next tier in storage  # <<< NEW
            continue
        entry = get_resource_display(items_info[item])
        rarity_key = items_info[item].get("tier") or "COMMON"
        gain = get_magical_power(rarity_key, item) - accessory["magical_power"]
        price, sell = prices.get(item), prices.get(accessory["id"]) or 0
        cost = price - sell if price else None
        entry.update({"id": item, "rarity_key": rarity_key, "price": price, "upgrade_from": accessory["name"],
                      "magical_power": gain, "per_power": cost / gain if cost and gain > 0 else None})
        upgrades.append(entry)
        if cost and gain > 0:
            cheapest.append({"kind": "upgrade", "name": entry["name"], "id": item, "rarity": entry["rarity"],
                             "cost": cost, "magical_power": gain, "per_power": cost / gain,
                             "sold": accessory["name"], "display": entry})
    upgrades.sort(key=lambda entry: (entry["per_power"] is None, entry["per_power"] or 0))

    # ---- recombobulators: grouped by rarity ----
    recomb_price = prices.get(RECOMB_ID)
    can_recomb = [a for a in active if not a["rift_only"] and next_rarity(a["rarity_key"])]
    if recomb_price:
        groups = {}
        for accessory in can_recomb:
            if not accessory["recombobulated"]:
                groups.setdefault(accessory["rarity_key"], []).append(accessory)
        for rarity_key, group in groups.items():
            gain = MAGICAL_POWER[next_rarity(rarity_key)] - MAGICAL_POWER[rarity_key]
            cheapest.append({"kind": "recomb", "name": f"Recombobulate {len(group)} {get_rarity_name(rarity_key)}",
                             "id": RECOMB_ID, "rarity": get_rarity_name(rarity_key), "count": len(group),
                             "cost": recomb_price, "magical_power": gain, "per_power": recomb_price / gain})
    cheapest.sort(key=lambda entry: entry["per_power"])

    # ---- enrichments (legendary and up can have one) ----
    can_enrich = [a for a in active if a["rarity_key"] in ("LEGENDARY", "MYTHIC", "DIVINE")]
    storage = player.get("accessory_bag_storage") or {}
    return {
        "active": active,
        "inactive": inactive,
        "missing": missing,
        "missing_upgrades": upgrades,
        "cheapest": cheapest,
        "unique": len([f for f in best if f in counted_families]),
        "total_unique": len(counted_families),
        "recombobulated": sum(a["recombobulated"] for a in can_recomb),
        "recomb_total": len(can_recomb),
        "enrichments": sum(a["enrichment"] is not None for a in can_enrich),
        "missing_enrichments": sum(a["enrichment"] is None for a in can_enrich),
        "magical_power": magical_power,
        "highest_magical_power": storage.get("highest_magical_power"),
        "selected_power": (storage.get("selected_power") or "none").replace("_", " ").title(),
    }
