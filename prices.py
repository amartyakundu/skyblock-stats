# Every price the app uses: what each kind means, buying, selling, taxes. Downloaded in api.py.
#
# Two kinds, kept apart because they answer different questions:
# - SkyHelper prices: one averaged price per item (the list SkyCrypt uses), for what you own:
#   networth, accessories, minions. Keys like "LVL_100_LEGENDARY_ENDER_DRAGON" live only here.
# - market prices: live bazaar from Hypixel + auction house from SkyCofl, for what you'd pay now:
#   Forge, Craft, Bits. Shaped {"bazaar": {...}, "ah": {...}} (+ "sales" for Forge).
# Like everything in the backend, these functions return data and never print.

from items import get_bazaar_id

BAZAAR_TAX = 0.0125      # 1.25% off every bazaar sale (less with the Bazaar Flipper upgrade)


def get_bazaar_prices(bazaar):
    # Hypixel's names are backwards: sell_summary holds the BUY orders (what you insta-sell into)
    products = {}
    for item_id, product in (bazaar or {}).get("products", {}).items():
        buy_orders = product.get("sell_summary") or []
        sell_offers = product.get("buy_summary") or []
        quick = product.get("quick_status") or {}
        top_order = buy_orders[0]["pricePerUnit"] if buy_orders else quick.get("sellPrice", 0)
        top_offer = sell_offers[0]["pricePerUnit"] if sell_offers else quick.get("buyPrice", 0)
        products[item_id] = {
            "insta_buy": top_offer,
            "buy_order": top_order,
            "insta_sell": top_order,
            "sell_offer": top_offer,
            "sales_week": quick.get("buyMovingWeek", 0),
        }
    return products


# ---------- buying and selling ----------

def get_ah_tax(price):
    # listing fee (1% / 2% / 2.5% by price) + 1% when collecting anything over 1M
    if price < 10_000_000:
        listing = 0.01
    elif price < 100_000_000:
        listing = 0.02
    else:
        listing = 0.025
    claim = 0.01 if price > 1_000_000 else 0
    return price * (listing + claim)


def get_buy_price(item_id, prices, settings, pet_types=()):
    # (price for one, "bazaar" / "ah" / "coins") or (None, None) when nobody sells it
    # NEU or Hypixel ids both work; pet_types keeps "TYRANNOSAURUS;4" a pet, not a book
    if item_id == "SKYBLOCK_COIN":
        return 1, "coins"
    market_id = get_bazaar_id(item_id)
    if ";" in item_id and item_id.partition(";")[0] in pet_types:
        market_id = item_id
    bazaar = prices["bazaar"].get(market_id) or prices["bazaar"].get(item_id)
    if bazaar and bazaar[settings["buy"]] > 0:
        return bazaar[settings["buy"]], "bazaar"
    lowest_bin = prices["ah"].get(item_id) or prices["ah"].get(market_id)
    if lowest_bin:
        return lowest_bin, "ah"
    return None, None
