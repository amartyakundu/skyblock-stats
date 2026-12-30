# Item rarities in one place: their order, colour codes and the name / key spellings.
#
# Two spellings come up everywhere:
# - key: how Hypixel's API writes it, "VERY_SPECIAL" (item list, pets, NEU)
# - name: how the app shows it, "Very Special" (tooltips, theme colours)

from formatting import remove_minecraft_color_codes


# lowest to highest, Hypixel's own order (pets count their rarity number along it)
RARITIES = ["COMMON", "UNCOMMON", "RARE", "EPIC", "LEGENDARY", "MYTHIC", "DIVINE",
            "SPECIAL", "VERY_SPECIAL", "ULTIMATE"]
# pets only go up to mythic
PET_RARITIES = RARITIES[:RARITIES.index("MYTHIC") + 1]
# a recombobulator works up to mythic (mythic -> divine), not on divine or special ones
RECOMB_RARITIES = RARITIES[:RARITIES.index("DIVINE")]
# Minecraft colour code each rarity's name is written in (special and very special share red)
CODES = {
    "COMMON": "§f", "UNCOMMON": "§a", "RARE": "§9", "EPIC": "§5", "LEGENDARY": "§6",
    "MYTHIC": "§d", "DIVINE": "§b", "SPECIAL": "§c", "VERY_SPECIAL": "§c",
}
# what an item's last lore line can say, beyond RARITIES
LORE_ONLY = ["ADMIN"]


def get_rarity_key(rarity_name):
    # "Very Special" -> "VERY_SPECIAL"
    return (rarity_name or "COMMON").upper().replace(" ", "_")


def get_rarity_name(rarity_key):
    # "VERY_SPECIAL" -> "Very Special"
    return (rarity_key or "COMMON").replace("_", " ").title()


def get_rarity_number(rarity_key, default=0):
    # place in RARITIES: "LEGENDARY" -> 4 (Hypixel's pet rarity number)
    if rarity_key in RARITIES:
        return RARITIES.index(rarity_key)
    return default


def next_rarity(rarity_key):
    # one rarity up (what a recombobulator does)
    if rarity_key not in RECOMB_RARITIES:
        return None
    return RARITIES[RARITIES.index(rarity_key) + 1]


def get_code_rarity(raw_item_name):
    # rarity from the colour of a name: "§dHyperion" -> "MYTHIC" (special for red)
    code = str(raw_item_name)[:2]
    for rarity_key, rarity_code in CODES.items():
        if rarity_code == code:
            return rarity_key
    return None


def get_lore_rarity(lore):
    # The rarity written on an item's last lore line: "§d§lMYTHIC DYE" -> "MYTHIC".
    # More reliable than the name colour (dyes have rainbow names, pets grey ones).
    lines = []
    for lore_line in lore or []:
        line = remove_minecraft_color_codes(str(lore_line)).upper()
        if line.strip():
            lines.append(line)
    if not lines:
        return None
    text = f" {' '.join(lines[-1].split())} "
    candidates = []
    for rarity_key in RARITIES + LORE_ONLY:
        candidates.append(rarity_key.replace("_", " "))
    # whole words, longest first: "VERY SPECIAL" before "SPECIAL" (and "UNCOMMON" isn't "COMMON")
    for rarity in sorted(candidates, key=len, reverse=True):
        if f" {rarity} " in text:
            return get_rarity_key(rarity)
    return None
