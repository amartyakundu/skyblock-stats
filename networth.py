"""Work out a basic networth for a SkyBlock profile member.

Prices come from SkyHelper's price list (the same one SkyCrypt uses).
Networth logic based on SkyHelper-Networth (MIT, (c) Altpapier).

Basic version: base price x count only. No recombs, books, stars, enchants
or pets yet, so the total comes out lower than SkyCrypt's.
"""

import time

from inventory import get_inventory_items


PRICES_URL = "https://raw.githubusercontent.com/SkyHelperBot/Prices/main/pricesV2.json"

# Upgrades stuck on an item are worth less than buying them new,
# you can't take them back off and sell them. Numbers from SkyHelper.
APPLICATION_WORTH = {
    "hot_potato_book": 1,
    "fuming_potato_book": 0.6,
    "recombobulator": 0.8,
    "enchantments": 0.85,
    "dye": 0.9,
    "master_star": 1,
    "gemstone": 1,
    "skin": 0.8,
}
PRICES_CACHE_SECONDS = 5 * 60

# kept between searches so GitHub isn't asked every time
cached_prices = None
cached_prices_time = 0


def get_prices(client):
    #prices api (no key needed)
    global cached_prices, cached_prices_time

    if cached_prices is not None and time.time() - cached_prices_time < PRICES_CACHE_SECONDS:
        return cached_prices

    prices_response = client.get(PRICES_URL)

    if prices_response.status_code != 200:
        raise RuntimeError(f"Prices API Error: {prices_response.status_code}")

    cached_prices = prices_response.json()
    cached_prices_time = time.time()
    return cached_prices


def get_extra_attributes(item):
    #all the skyblock info lives inside tag -> ExtraAttributes
    tag = item.get("tag") or {}
    return tag.get("ExtraAttributes") or {}


# ================= upgrade handlers =================
# Each handler looks at one kind of upgrade.
# Takes (extra, prices), returns how many coins that upgrade adds (0 if none).


def get_potato_books_value(extra, prices):
    # Hot Potato Books: first 10 are normal, the rest (up to 5) are fuming
    potato_count = int(extra.get("hot_potato_count", 0))

    hot_count = min(potato_count, 10)
    fuming_count = potato_count - hot_count

    hot_value = (
        prices.get("HOT_POTATO_BOOK", 0)
        * hot_count
        * APPLICATION_WORTH["hot_potato_book"]
    )
    fuming_value = (
        prices.get("FUMING_POTATO_BOOK", 0)
        * fuming_count
        * APPLICATION_WORTH["fuming_potato_book"]
    )

    return hot_value + fuming_value


def get_recomb_value(extra, prices):
    # Recombobulator: rarity_upgrades is 1 if the item was recombed
    if int(extra.get("rarity_upgrades", 0)) == 0:
        return 0

    return prices.get("RECOMBOBULATOR_3000", 0) * APPLICATION_WORTH["recombobulator"]


# Every handler goes in this list, get_item_value runs them all
HANDLERS = [
    get_potato_books_value,
    get_recomb_value,
]


def get_item_value(item, prices):
    #price of one slot: base price x count + every upgrade on it
    extra = get_extra_attributes(item)
    item_id = extra.get("id")
    if item_id is None:
        return 0

    count = int(item.get("Count", 1))
    value = prices.get(str(item_id), 0) * count

    for handler in HANDLERS:
        value += handler(extra, prices)

    return value


def get_container_value(encoded_data, prices):
    #add up every item in one container
    total = 0
    for item in get_inventory_items(encoded_data):
        total += get_item_value(item, prices)

    return total


def get_data(container):
    # most containers look like {"type": 0, "data": "H4sI..."}
    return (container or {}).get("data")


def get_backpacks_value(inventory, prices):
    #storage: the backpacks themselves + what's inside them
    total = 0
    for backpack in (inventory.get("backpack_icons") or {}).values():
        total += get_container_value(get_data(backpack), prices)

    for backpack in (inventory.get("backpack_contents") or {}).values():
        total += get_container_value(get_data(backpack), prices)

    return total


def get_loadout_value(player, prices):
    #wardrobe + equipment loadouts: loadout -> armor/equipment -> "1".."N" -> each piece
    loadout = player.get("loadout") or {}
    total = 0
    for section in ("armor", "equipment"):
        for layout in (loadout.get(section) or {}).values():
            if not isinstance(layout, dict):
                continue
            for piece in layout.values():
                if isinstance(piece, dict):   # skips the "id" number
                    total += get_container_value(get_data(piece), prices)

    return total


def get_sacks_value(inventory, prices):
    #sacks are plain counts, not NBT: {"ENCHANTED_DIAMOND": 12, ...}
    total = 0
    for item_id, count in (inventory.get("sacks_counts") or {}).items():
        total += prices.get(item_id, 0) * count

    return total


def get_essence_value(player, prices):
    #essence: {"WITHER": {"current": 500}, ...} priced as ESSENCE_WITHER
    currencies = player.get("currencies") or {}
    total = 0
    for essence_type, essence in (currencies.get("essence") or {}).items():
        total += prices.get(f"ESSENCE_{essence_type}", 0) * (essence.get("current") or 0)

    return total


def get_networth(player, profile, prices):
    #basic networth: purse + banks + item containers
    if prices is None:
        return None

    currencies = player.get("currencies") or {}
    profile_data = player.get("profile") or {}
    banking = profile.get("banking") or {}
    inventory = player.get("inventory") or {}
    bags = inventory.get("bag_contents") or {}

    purse = currencies.get("coin_purse") or 0
    bank = banking.get("balance") or 0                     # coop bank
    personal_bank = profile_data.get("bank_account") or 0  # personal bank

    containers = {
        "armor": get_data(inventory.get("inv_armor")),
        "equipment": get_data(inventory.get("equipment_contents")),
        "inventory": get_data(inventory.get("inv_contents")),
        "ender_chest": get_data(inventory.get("ender_chest_contents")),
        "personal_vault": get_data(inventory.get("personal_vault_contents")),
        "accessories": get_data(bags.get("talisman_bag")),
        "fishing_bag": get_data(bags.get("fishing_bag")),
        "potion_bag": get_data(bags.get("potion_bag")),
        "quiver": get_data(bags.get("quiver")),
    }

    container_values = {}
    for name, encoded_data in containers.items():
        container_values[name] = get_container_value(encoded_data, prices)

    container_values["wardrobe"] = get_loadout_value(player, prices)
    container_values["storage"] = get_backpacks_value(inventory, prices)
    container_values["sacks"] = get_sacks_value(inventory, prices)
    container_values["essence"] = get_essence_value(player, prices)

    total = purse + bank + personal_bank + sum(container_values.values())

    return {
        "total": total,
        "purse": purse,
        "bank": bank + personal_bank,
        "containers": container_values,
    }
