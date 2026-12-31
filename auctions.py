# Auction house viewer: Hypixel's whole AH list (keyless) searched for one item
import json
import time

from inventory import get_inventory_items
from rarity import PET_RARITIES, get_rarity_name
from units import DAY, HOUR, MINUTE


def get_needle(item_id, name):
    # how to spot the item in listings: plain items by name then id, pets by name + rarity, books by enchant
    if ";" not in item_id:
        return {"kind": "item", "id": item_id, "text": name.lower()}
    key, _, level = item_id.partition(";")
    if name.endswith(" Pet"):
        rarity = PET_RARITIES[int(level)] if level.isdigit() and int(level) < len(PET_RARITIES) else None
        words = name.removesuffix(" Pet").split(" ")
        if rarity and words and words[0].upper() == rarity:
            words = words[1:]
        return {"kind": "pet", "id": key, "text": "] " + " ".join(words).lower(), "tier": rarity}
    enchant = name.rsplit(" ", 1)[0]
    return {"kind": "book", "id": key.lower(), "level": int(level) if level.isdigit() else 0,
            "text": enchant.lower()}


def get_extra(auction):
    # the item's ExtraAttributes, decoded from item_bytes (only done for listings that already look right)
    items = get_inventory_items(auction.get("item_bytes"))
    if not items:
        return None, 1
    item = items[0]
    tag = item.get("tag") or {}
    return tag.get("ExtraAttributes") or {}, int(item.get("Count", 1))


def is_match(auction, needle):
    name = auction.get("item_name", "").lower()
    if needle["kind"] == "pet":
        if needle["text"] not in name or auction.get("tier") != needle["tier"]:
            return False
        extra, count = get_extra(auction)
        try:
            pet = json.loads(str((extra or {}).get("petInfo", "{}")))
        except ValueError:
            return False
        return pet.get("type") == needle["id"]
    if needle["kind"] == "book":
        if name != "enchanted book" or needle["text"] not in auction.get("item_lore", "").lower():
            return False
        extra, count = get_extra(auction)
        enchants = (extra or {}).get("enchantments") or {}
        return int(enchants.get(needle["id"], 0)) == needle["level"]
    if needle["text"] not in name:
        return False
    extra, count = get_extra(auction)
    return extra is not None and str(extra.get("id", "")) == needle["id"]


def slim_auction(auction):
    # only what the page shows: the 2 MB pages are thrown away straight after
    count = 1
    if auction.get("item_bytes"):
        extra, count = get_extra(auction)
    bids = auction.get("bids") or []
    return {"uuid": auction.get("uuid"), "name": auction.get("item_name", "?"),
            "lore": auction.get("item_lore", "").split("\n"), "rarity": get_rarity_name(auction.get("tier", "COMMON")),
            "bin": bool(auction.get("bin")), "starting_bid": auction.get("starting_bid", 0),
            "highest_bid": auction.get("highest_bid_amount", 0), "bids": len(bids),
            "end": auction.get("end", 0) / 1000, "count": count}


def find_in_page(page, needle):
    found = []
    for auction in page.get("auctions") or []:
        if is_match(auction, needle):
            found.append(slim_auction(auction))
    return found


def get_price(listing):
    # BIN = its price; an auction = the top bid, or the starting bid while nobody has bid
    if listing["bin"] or not listing["bids"]:
        return listing["starting_bid"]
    return listing["highest_bid"]


def get_time_left(end, now=None):
    left = int(end - (now or time.time()))
    if left <= 0:
        return "Ended"
    days, left = divmod(left, DAY)
    hours, left = divmod(left, HOUR)
    minutes = left // MINUTE
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{max(minutes, 1)}m"


def get_end(listing):
    return listing["end"]


def get_listings(auctions, show, sort, now=None):
    # filter by kind, drop ended ones, sort
    now = now or time.time()
    shown = []
    for listing in auctions:
        if listing["end"] <= now:
            continue
        if show == "bin" and not listing["bin"]:
            continue
        if show == "auction" and listing["bin"]:
            continue
        shown.append(listing)
    if sort == "ending":
        shown.sort(key=get_end)
    else:
        shown.sort(key=get_price, reverse=sort == "price_down")
    return shown


def get_lowest_bin(auctions):
    lowest = None
    for listing in auctions:
        if listing["bin"] and (lowest is None or listing["starting_bid"] < lowest):
            lowest = listing["starting_bid"]
    return lowest
