# Accessories: what's in the bag, magical power, what's missing, cheapest MP.
#
# Data sources:
# - the player's talisman bag + inventory (Hypixel API)
# - every accessory and its rarity (Hypixel items resource, already loaded for networth)
# - upgrade chains, e.g. Talisman -> Ring -> Artifact (NEU repo constants/misc.json, MIT)
# - prices (SkyHelper prices, already loaded for networth)

import base64
import json

from formatting import remove_minecraft_color_codes
from gear import get_item_display_data
from craft_upgrades import get_craft_up
from inventory import get_inventory_items
from rarity import RARITIES, get_lore_rarity, get_rarity_name, next_rarity


# magical power per rarity
MAGICAL_POWER = {
    "COMMON": 3, "UNCOMMON": 5, "RARE": 8, "EPIC": 12, "LEGENDARY": 16,
    "MYTHIC": 22, "DIVINE": 22, "SPECIAL": 3, "VERY_SPECIAL": 5,
}
RECOMB_ID = "RECOMBOBULATOR_3000"
# abicase: 1 magical power per 2 Abiphone contacts
CONTACTS_PER_POWER = 2
# Rift Prism, eaten in the Rift: flat 11 magical power
RIFT_PRISM_POWER = 11


def get_magical_power(rarity_key, accessory_id):
    power = MAGICAL_POWER.get(rarity_key, 0)
    if accessory_id == "HEGEMONY_ARTIFACT":
        power *= 2                        # Hegemony counts double
    return power




TIER_SUFFIXES = ["_TALISMAN", "_RING", "_ARTIFACT", "_RELIC", "_HEIRLOOM"]


def add_missing_chains(upgrades, items_info, ignored):
    # NEU's list can lag behind new accessories (e.g. Fish Affinity).
    # For accessories it doesn't mention: X_TALISMAN -> X_RING -> X_ARTIFACT -> X_RELIC -> X_HEIRLOOM.
    # Ignored ones (Bingo Heirloom) never join a chain
    upgrade_items = set()
    for upgrade_chain in upgrades.values():
        for current_item in upgrade_chain:
            upgrade_items.add(current_item)
    listed = set(upgrades) | upgrade_items
    groups = {}
    for accessory_id, info in items_info.items():
        if info.get("category") != "ACCESSORY" or accessory_id in listed or accessory_id in ignored:
            continue
        for order, suffix in enumerate(TIER_SUFFIXES):
            if accessory_id.endswith(suffix):
                groups.setdefault(accessory_id[:-len(suffix)], []).append((order, accessory_id))
    for base, tiers in groups.items():
        chain = []
        for _, tier_id in sorted(tiers):
            chain.append(tier_id)
        # NEU knows the lower tiers but not the new top one (Wolf Artifact): add it to that chain
        if extend_chain(upgrades, base, min(tiers)[0], chain):
            continue
        if len(chain) > 1:
            upgrades[chain[0]] = chain[1:]


def extend_chain(upgrades, base, order, new_tiers):
    # chain whose top is the tier right under the new ones; True when it was added there
    for lower in range(order - 1, -1, -1):
        lower_id = base + TIER_SUFFIXES[lower]
        for first, rest in upgrades.items():
            top = rest[-1] if rest else first
            if top == lower_id:
                upgrades[first] = list(rest) + new_tiers
                return True
    return False


def get_families(items_info, accessory_constants):
    # Every accessory id -> (family name, step in the family).
    # Family = the lowest tier, e.g. WOLF_TALISMAN -> WOLF_RING (step 1) -> WOLF_ARTIFACT (step 2).
    upgrades = dict(accessory_constants.get("talisman_upgrades") or {})
    add_missing_chains(upgrades, items_info, set(accessory_constants.get("ignored_talisman") or []))
    higher_tiers = set()
    for upgrade_chain in upgrades.values():
        for current_item in upgrade_chain:
            higher_tiers.add(current_item)

    families, chains = {}, {}
    for accessory_id, info in items_info.items():
        if info.get("category") != "ACCESSORY" or accessory_id in higher_tiers:
            continue
        higher_items = []
        for current_item in upgrades.get(accessory_id, []):
            if current_item in items_info:
                higher_items.append(current_item)
        chain = [accessory_id] + higher_items
        chains[accessory_id] = chain
        for step, item in enumerate(chain):
            families.setdefault(item, (accessory_id, step))
    return families, chains


def get_resource_display(info):
    # Display data (like gear.py makes) for an accessory the player doesn't own,
    # built from the Hypixel items resource, so the GUI can draw its picture.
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


def get_storage_sources(inventory):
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


def get_owned_accessories(player, items_info):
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
                "counts": counts,                 # in storage = never active
                "rift_only": info.get("origin") == "RIFT" and not info.get("rift_transferrable"),
            })
            display["magical_power"] = 0 if display["rift_only"] else get_magical_power(rarity_key, accessory_id)
            owned.append(display)
    return owned


def sort_key(accessory):
    # highest rarity first, then by name
    rarity = accessory.get("rarity_key", "COMMON")
    return (-RARITIES.index(rarity) if rarity in RARITIES else 0, accessory["name"])


def get_stored_rank(a):
    return (a["step"], a["magical_power"])


def get_missing_rank(entry):
    return (not entry.get("stored_in"), entry["per_power"] is None, entry["per_power"] or 0)


def get_upgrade_rank(entry):
    return (entry["per_power"] is None, entry["per_power"] or 0)


def get_per_power(entry):
    return entry["per_power"]


def get_maxed_rank(entry):
    # free ones first, then cost per MP; no price goes last
    return (entry["kind"] != "storage", entry["per_power"] is None, entry["per_power"] or 0)


def get_recomb_note(current, new_key, new_id):
    # yours is recombobulated: MP from a straight swap, and with the new one recombed too
    if not current or not current.get("recombobulated"):
        return None
    yours = get_magical_power(current["rarity_key"], current["id"])
    note = {"now": get_magical_power(new_key, new_id) - yours, "recombed": None}
    recombed_key = next_rarity(new_key)
    if recombed_key:
        note["recombed"] = get_magical_power(recombed_key, new_id) - yours
    return note


def get_maxed(counted_families, chains, best, inactive, items_info, prices, unlocks):
    # straight to the top tier of every family that isn't maxed, after selling the one you wear,
    # or crafted up from it when that's cheaper (unlocks: what the player has for the recipes)
    # MP gain is tier against tier (like SkyHelper): recombs are their own entries in Cheapest MP
    maxed = []
    for family in counted_families:
        top = chains[family][-1]
        current = best.get(family)
        if current and current["id"] == top:
            continue
        rarity_key = items_info[top].get("tier") or "COMMON"
        gain = get_magical_power(rarity_key, top)
        if current:
            gain -= get_magical_power(items_info[current["id"]].get("tier") or "COMMON", current["id"])
        if gain <= 0:
            continue
        stored = None
        for candidate in inactive:
            if candidate["id"] == top:
                stored = candidate
                break
        if stored:
            maxed.append({"kind": "storage", "name": stored["name"], "id": top, "rarity": stored["rarity"],
                          "cost": 0, "magical_power": gain, "per_power": 0, "stored_in": stored["source"],
                          "display": stored})
            continue
        entry = get_resource_display(items_info[top])
        price = prices.get(top)
        sell = 0
        sold = None
        if current:
            sell = prices.get(current["id"]) or 0
            sold = current["name"]
        cost = None
        if price:
            cost = max(price - sell, 0)
        craft = None
        if current and unlocks:
            craft = get_craft_up(chains[family], current["id"], prices, unlocks)
        crafted_from = None
        craft_hint = None
        if craft and (cost is None or craft["cost"] < cost):
            if craft["needs"]:
                craft_hint = craft          # cheaper, but a requirement is missing: keep buying, say what it needs
            else:
                crafted_from = current["name"]
                cost = craft["cost"]
        per_power = None
        if cost is not None:
            per_power = cost / gain
        maxed.append({"kind": "maxed", "name": entry["name"], "id": top, "rarity": entry["rarity"],
                      "cost": cost, "magical_power": gain, "per_power": per_power,
                      "sold": sold if sell and not crafted_from else None, "crafted_from": crafted_from,
                      "craft": craft, "craft_hint": craft_hint, "buy_cost": max(price - sell, 0) if price else None,
                      "recomb_note": get_recomb_note(current, rarity_key, top), "display": entry})
    maxed.sort(key=get_maxed_rank)
    return maxed


def get_accessories_data(player, items_info, accessory_constants, prices=None, unlocks=None):
    if not items_info or not accessory_constants:
        return None                       # item list or NEU data didn't load
    prices = prices or {}
    families, chains = get_families(items_info, accessory_constants)
    ignored = set(accessory_constants.get("ignored_talisman") or [])

    # ---- active vs inactive: one per family, the highest tier wins ----
    owned = get_owned_accessories(player, items_info)
    best = {}
    owned_families = set()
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
    active_ids = set()
    for active_item in active:
        active_ids.add(id(active_item))
    inactive_items = []
    for candidate in owned:
        if id(candidate) not in active_ids:
            inactive_items.append(candidate)
    inactive = sorted(inactive_items, key=sort_key)
    for accessory in inactive:  # why it doesn't count
        winner = best.get(accessory["family"])
        if not accessory["counts"]:
            accessory["inactive_reason"] = f"Found in {accessory['source']}"
        elif winner and winner["id"] == accessory["id"]:
            accessory["inactive_reason"] = "Duplicate"
        else:
            accessory["inactive_reason"] = f"{winner['name']} is a higher tier" if winner else "Doesn't count"

    # ---- magical power ----
    powers = []
    for active_item in active:
        powers.append(active_item["magical_power"])
    magical_power = sum(powers)
    has_abicase = False
    for active_item in active:
        if active_item["id"] == "ABICASE":
            has_abicase = True
            break
    if has_abicase:
        contacts = ((player.get("nether_island_player_data") or {}).get("abiphone") or {}).get("active_contacts") or []
        magical_power += len(contacts) // CONTACTS_PER_POWER
    if ((player.get("rift") or {}).get("access") or {}).get("consumed_prism"):
        magical_power += RIFT_PRISM_POWER

    # ---- what's missing, with prices ----
    counted_families = []
    for chain_family in chains:
        if chain_family in ignored:
            continue
        if not (items_info[chain_family].get("origin") == "RIFT"
                and not items_info[chain_family].get("rift_transferrable")):
            counted_families.append(chain_family)
    missing, cheapest = [], []
    for family in counted_families:
        if family in best:
            continue
        if family in owned_families:      # owned but sitting in storage: free magical power
            stored_items = []
            for candidate in inactive:
                if candidate["family"] == family:
                    stored_items.append(candidate)
            stored = max(stored_items,
                         key=get_stored_rank)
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

    # cheapest first; no price goes last
    # nothing from its family is active: inactive AND missing (only families that count)
    stored_families = set()
    for missing_entry in missing:
        if missing_entry.get("stored_in"):
            stored_families.add(missing_entry["family"])
    for accessory in inactive:
        accessory["missing_too"] = not accessory["counts"] and accessory["family"] in stored_families

    # owned-in-storage first (free), then cheapest; no price goes last
    missing.sort(key=get_missing_rank)

    upgrades = []
    owned_ids = set()
    for owned_item in owned:
        owned_ids.add(owned_item["id"])
    for accessory in active:
        chain = chains.get(accessory["family"])
        if not chain or accessory["step"] + 1 >= len(chain):
            continue
        item = chain[accessory["step"] + 1]
        if item in owned_ids:             # already have the next tier in storage
            continue
        # tier against tier like get_maxed: a recomb is its own entry in Cheapest MP
        rarity_key = items_info[item].get("tier") or "COMMON"
        current_key = items_info[accessory["id"]].get("tier") or "COMMON"
        gain = get_magical_power(rarity_key, item) - get_magical_power(current_key, accessory["id"])
        if gain <= 0:
            continue
        entry = get_resource_display(items_info[item])
        price, sell = prices.get(item), prices.get(accessory["id"]) or 0
        cost = max(price - sell, 0) if price else None
        buy_cost = cost
        craft = None
        if unlocks:
            craft = get_craft_up(chain[:accessory["step"] + 2], accessory["id"], prices, unlocks)
        crafted = False
        craft_hint = None
        if craft and (cost is None or craft["cost"] < cost):
            if craft["needs"]:
                craft_hint = craft          # cheaper, but a requirement is missing
            else:
                crafted = True
                cost = craft["cost"]
        entry.update({"id": item, "rarity_key": rarity_key, "price": price, "upgrade_from": accessory["name"],
                      "magical_power": gain, "per_power": cost / gain if cost is not None else None,
                      "crafted": crafted, "craft": craft, "craft_hint": craft_hint, "buy_cost": buy_cost,
                      "recomb_note": get_recomb_note(accessory, rarity_key, item)})
        upgrades.append(entry)
    upgrades.sort(key=get_upgrade_rank)

    # cheapest MP: every family straight to its top tier, plus storage and recombs below
    maxed = get_maxed(counted_families, chains, best, inactive, items_info, prices, unlocks)
    cheapest_ids = set()
    for listed_entry in cheapest:
        cheapest_ids.add(listed_entry["id"])
    for maxed_entry in maxed:
        if maxed_entry["per_power"] is not None and maxed_entry["id"] not in cheapest_ids:
            cheapest.append(maxed_entry)

    # ---- recombobulators: grouped by rarity ----
    recomb_price = prices.get(RECOMB_ID)
    can_recomb = []
    for candidate in active:
        if not candidate["rift_only"] and next_rarity(candidate["rarity_key"]):
            can_recomb.append(candidate)
    if recomb_price:
        groups = {}
        for accessory in can_recomb:
            if not accessory["recombobulated"]:
                groups.setdefault(accessory["rarity_key"], []).append(accessory)
        for rarity_key, group in groups.items():
            gain = MAGICAL_POWER[next_rarity(rarity_key)] - MAGICAL_POWER[rarity_key]
            if gain <= 0:
                continue        # same magical power after recombobulating, never worth it
            cheapest.append({"kind": "recomb", "name": f"Recombobulate {len(group)} {get_rarity_name(rarity_key)}",
                             "id": RECOMB_ID, "rarity": get_rarity_name(rarity_key), "count": len(group),
                             "cost": recomb_price, "magical_power": gain, "per_power": recomb_price / gain})
    cheapest.sort(key=get_per_power)

    # ---- enrichments (legendary and up can have one) ----
    can_enrich = []
    for candidate in active:
        if candidate["rarity_key"] in ("LEGENDARY", "MYTHIC", "DIVINE"):
            can_enrich.append(candidate)
    storage = player.get("accessory_bag_storage") or {}
    collected_families = []
    for owned_family in best:
        if owned_family in counted_families:
            collected_families.append(owned_family)
    recomb_flags = []
    for candidate in can_recomb:
        recomb_flags.append(candidate["recombobulated"])
    enriched_flags = []
    for candidate in can_enrich:
        enriched_flags.append(candidate["enrichment"] is not None)
    empty_flags = []
    for candidate in can_enrich:
        empty_flags.append(candidate["enrichment"] is None)
    return {
        "active": active,
        "inactive": inactive,
        "missing": missing,
        "missing_upgrades": upgrades,
        "cheapest": cheapest,
        "unique": len(collected_families),
        "total_unique": len(counted_families),
        "recombobulated": sum(recomb_flags),
        "recomb_total": len(can_recomb),
        "enrichments": sum(enriched_flags),
        "missing_enrichments": sum(empty_flags),
        "magical_power": magical_power,
        "highest_magical_power": storage.get("highest_magical_power"),
        "selected_power": (storage.get("selected_power") or "none").replace("_", " ").title(),
    }
