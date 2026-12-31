import base64
import gzip
import io
import threading

import nbtlib


# player inventory: 9 hotbar slots + 27 above them
INVENTORY_SLOTS = 36
HOTBAR_SLOTS = 9
# ender chest page: 5 rows of 9
ENDER_CHEST_PAGE = 45

# per thread: encoded data -> decoded items, only while one profile loads (Main.get_profile_data)
decode_cache = threading.local()


def decode_inventory_data(encoded_data):
    raw_data = base64.b64decode(encoded_data)
    # whole gzip at once: faster than reading through GzipFile
    return nbtlib.File.parse(io.BytesIO(gzip.decompress(raw_data)))


def start_decode_cache():
    # the same bag is decoded by gear, accessories, inventory and networth: once is enough
    decode_cache.items = {}


def stop_decode_cache():
    decode_cache.items = None


def get_inventory_items(encoded_data):
    if not encoded_data:
        return []

    cache = getattr(decode_cache, "items", None)
    if cache is not None and not isinstance(encoded_data, (str, bytes)):
        cache = None
    if cache is not None and encoded_data in cache:
        return list(cache[encoded_data])       # a new list: callers add to it

    try:
        nbt_data = decode_inventory_data(encoded_data)
    except (ValueError, OSError, EOFError):
        # bad base64, bad gzip or cut-off data
        return []

    # Some nbtlib versions keep the outer "" key, others don't
    root = nbt_data.get("", nbt_data)
    items = root.get("i") or []
    if cache is not None:
        cache[encoded_data] = items
    return list(items)


# ---------- inventory page ----------

def get_inventory_grid(inventory_data):
    # 36 slots -> {"main": 27 items (3 rows), "hotbar": 9 items}, or None if the API is off.
    if not inventory_data or not inventory_data.get("data"):
        return None

    # imported here: gear.py imports this file too (stops a circular import)
    from gear import get_item_display_data

    raw_items = list(get_inventory_items(inventory_data["data"]))
    raw_items += [None] * (INVENTORY_SLOTS - len(raw_items))      # pad short lists

    slots = []
    for item in raw_items[:INVENTORY_SLOTS]:
        display = get_item_display_data(item, "")
        display["count"] = int(item.get("Count", 1)) if item else 0   # stack size
        slots.append(display)

    # slots 0-8 = hotbar, 9-35 = the 3 rows above it
    return {"main": slots[HOTBAR_SLOTS:], "hotbar": slots[:HOTBAR_SLOTS]}


def get_inventory_data(player):
    inventory = player.get("inventory") or {}
    rift_inventory = (player.get("rift") or {}).get("inventory") or {}

    return {
        "normal": get_inventory_grid(inventory.get("inv_contents")),
        "rift": get_inventory_grid(rift_inventory.get("inv_contents")),
    }


# ---------- storage page ----------

def get_slots(encoded_data, size=None):
    # encoded NBT -> list of display dicts (empty slots too), padded to size.
    from gear import get_item_display_data

    raw_items = list(get_inventory_items(encoded_data))
    if size:
        raw_items += [None] * (size - len(raw_items))
    slots = []
    for item in raw_items:
        display = get_item_display_data(item, "")
        display["count"] = int(item.get("Count", 1)) if item else 0
        slots.append(display)
    return slots


def get_contents(container):
    # {"type":..., "data": "..."} -> the data, or None if the API has it off
    return (container or {}).get("data")


def get_ender_chest(inventory):
    # one long list, 45 slots (5 rows) per page
    data = get_contents(inventory.get("ender_chest_contents"))
    if not data:
        return []
    slots = get_slots(data)
    pages = []
    for start in range(0, len(slots), ENDER_CHEST_PAGE):
        pages.append(slots[start:start + ENDER_CHEST_PAGE])
    return pages


def get_sack_count(sack):
    return sack["count"]


def get_sacks(inventory):
    # {"ENCHANTED_COAL": 1200, ...} -> biggest first, empty ones left out
    counts = inventory.get("sacks_counts") or {}
    sacks = []
    for item_id, count in counts.items():
        if count:
            sacks.append({"id": item_id, "count": int(count)})
    return sorted(sacks, key=get_sack_count, reverse=True)


def get_storage_data(player):
    inventory = player.get("inventory") or {}
    rift_inventory = (player.get("rift") or {}).get("inventory") or {}
    ender_chest = get_ender_chest(inventory)

    # backpacks: contents + the backpack item itself (for its picture and name)
    backpacks = []
    icons = inventory.get("backpack_icons") or {}
    contents = inventory.get("backpack_contents") or {}
    for number in sorted(contents, key=int):
        slots = get_slots(get_contents(contents[number]))
        icon = get_slots(get_contents(icons.get(number)), 1)[0]
        backpack_flags = []
        for candidate_slot in slots:
            backpack_flags.append(candidate_slot["name"] != "Empty")
        backpacks.append({
            "number": int(number) + 1,     # the game counts from 1
            "name": icon["name"] if icon["name"] != "Empty" else "Backpack",
            "rarity": icon["rarity"],
            "icon": icon,
            "slots": slots,
            "used": sum(backpack_flags),
        })

    # bags: (name, API key); only the ones the API sent
    bag_contents = inventory.get("bag_contents") or {}
    bags = []
    for name, key in (("Accessory Bag", "talisman_bag"), ("Potion Bag", "potion_bag"),
                      ("Quiver", "quiver"), ("Fishing Bag", "fishing_bag"), ("Sacks Bag", "sacks_bag")):
        data = get_contents(bag_contents.get(key))
        if data:
            slots = get_slots(data)
            bag_flags = []
            for candidate_slot in slots:
                bag_flags.append(candidate_slot["name"] != "Empty")
            bags.append({"name": name, "slots": slots,
                         "used": sum(bag_flags)})

    vault = get_contents(inventory.get("personal_vault_contents"))
    wardrobe = get_contents(inventory.get("wardrobe_contents"))
    return {
        "ender_chest": ender_chest,
        "backpacks": backpacks,
        "personal_vault": get_slots(vault) if vault else None,
        "wardrobe": get_slots(wardrobe) if wardrobe else None,
        "bags": bags,
        "sacks": get_sacks(inventory),
        "rift_ender_chest": get_ender_chest(rift_inventory),
    }
