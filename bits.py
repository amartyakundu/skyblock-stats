# Bits shop: how many coins each bit is worth for every item Elizabeth sells.
#
# Shop list: bits_shop.json (build_recipes.py makes it from NEU's repo, MIT licence).
# Prices: bazaar from Hypixel, auction house lowest BIN from SkyCofl.
# Every item sells in one place only (bazaar or AH), so there's no "sell where" choice.
# Like everything in the backend, these functions return data and never print.

import json
import os

from crafting import get_display_name
from items import get_bazaar_id, get_item_rarity
from prices import BAZAAR_TAX, get_ah_tax, get_buy_price

HERE = os.path.dirname(os.path.abspath(__file__))
SHOP_FILE = os.path.join(HERE, "bits_shop.json")

DEFAULT_SETTINGS = {
    "sell": "sell_offer",          # bazaar items: "insta_sell" or "sell_offer"
    "sort": "coins_per_bit",       # "coins_per_bit", "profit", "bits_up", "bits_down"
    "ignore_enrichments": False,
    "ignore_abicases": False,
    "ignore_dyes": False,
    "ignore_enchantments": False,
}


def get_coins_per_bit(row):
    return row["coins_per_bit"]


def get_coins(row):
    return row["coins"]


def get_bits(row):
    return row["bits"]


SORTS = {
    "coins_per_bit": (get_coins_per_bit, True),
    "profit": (get_coins, True),
    "bits_up": (get_bits, False),
    "bits_down": (get_bits, True),
}

shop = None


def load_shop():
    global shop
    if shop is None:
        try:
            with open(SHOP_FILE, encoding="utf-8") as file:
                shop = json.load(file)
        except (OSError, ValueError):
            shop = []
    return shop


def get_kind(item_id):
    # which "Ignore ..." option covers this item (None = always shown)
    if item_id.startswith("TALISMAN_ENRICHMENT_"):
        return "enrichments"
    if item_id.startswith("ABICASE_"):
        return "abicases"
    if item_id.startswith("DYE_"):
        return "dyes"
    if ";" in item_id and not item_id.startswith("ATTRIBUTE_SHARD_"):
        return "enchantments"
    return None


def get_sell_price(item_id, prices, settings):
    # (price for one, "Bazaar"/"AH", tax for one) or (None, None, 0) when nobody buys it
    bazaar = prices["bazaar"].get(get_bazaar_id(item_id)) or prices["bazaar"].get(item_id)
    if bazaar and bazaar[settings["sell"]]:
        price = bazaar[settings["sell"]]
        return price, "Bazaar", price * BAZAAR_TAX
    lowest_bin = prices["ah"].get(item_id)
    if lowest_bin:
        return lowest_bin, "AH", get_ah_tax(lowest_bin)
    return None, None, 0


def get_bits_rows(prices, settings, items_info=None):
    # one row per shop item: what it sells for after tax, and that divided by its bits
    buy_settings = {"buy": "insta_buy"}
    rows = []
    for entry in load_shop():
        item_id = entry["id"]
        price, sold_on, tax = get_sell_price(item_id, prices, settings)
        # some items also take another item (Sumsung 2 needs a Sumsung 1): its price comes off
        extra_cost = 0
        extra_names = []
        for extra_id, count in entry["extra"].items():
            extra_price, _ = get_buy_price(extra_id, prices, buy_settings)
            extra_cost += (extra_price or 0) * count
            extra_names.append(get_display_name(extra_id, items_info))
        coins = price - tax - extra_cost if price is not None else None
        rows.append({
            "id": item_id,
            "name": get_display_name(item_id, items_info),
            "rarity": get_item_rarity(get_bazaar_id(item_id), items_info),
            "bits": entry["bits"],
            "price": price,
            "sold_on": sold_on,
            "tax": tax,
            "extra_cost": extra_cost,
            "extra_names": extra_names,
            "coins": coins,
            "coins_per_bit": coins / entry["bits"] if coins is not None else None,
            "kind": get_kind(item_id),
        })
    return rows


def filter_and_sort(rows, settings):
    # (rows to show, notes on what is hidden): items with no price always go
    shown = []
    for row in rows:
        if row["coins"] is None:
            continue
        if row["kind"] is not None and settings["ignore_" + row["kind"]]:
            continue
        shown.append(row)
    notes = []
    for kind in ("enrichments", "abicases", "dyes", "enchantments"):
        if settings["ignore_" + kind]:
            notes.append((kind.title(), "Hidden"))
    key, reverse = SORTS.get(settings["sort"], SORTS["coins_per_bit"])
    shown.sort(key=key, reverse=reverse)
    return shown, notes
