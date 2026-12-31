import re

from units import BILLION, MILLION, THOUSAND

# Minecraft font's own stat and badge symbols: Unicode private use area
FONT_SYMBOLS_START = "\ue000"
FONT_SYMBOLS_END = "\uf8ff"


def round_to_hundredths(amount, unit):
    # How many hundredths of a unit, rounded (128,906 in K -> 12891, i.e. 128.91)
    # Uses whole numbers so no tiny decimal errors sneak in
    return (amount * 100 + unit // 2) // unit


def format_money(amount):
    amount = int(amount)
    if amount < 0:
        return "-" + format_money(-amount)

    if amount >= BILLION:
        unit, suffix = BILLION, "B"
    elif amount >= MILLION:
        unit, suffix = MILLION, "M"
    elif amount >= THOUSAND:
        unit, suffix = THOUSAND, "K"
    else:
        return str(amount)

    hundredths = round_to_hundredths(amount, unit)

    # Rounding can push 999,999 up to "1000K", so move up a unit ("1M")
    if hundredths >= 100_000 and suffix == "K":
        unit, suffix = MILLION, "M"
        hundredths = round_to_hundredths(amount, unit)
    elif hundredths >= 100_000 and suffix == "M":
        unit, suffix = BILLION, "B"
        hundredths = round_to_hundredths(amount, unit)

    whole = hundredths // 100
    decimals = hundredths % 100

    # Like SkyCrypt: 400K not 400.00K, but 1.10K keeps its 0
    if decimals == 0:
        return f"{whole}{suffix}"
    return f"{whole}.{decimals:02d}{suffix}"
def format_level(experience):

    level = experience // 100
    progress = experience % 100

    return f"{level}.{progress:02d}"


def get_skill_progress(skill_xp, skill_levels):
    previous_total_xp = 0

    for level_data in skill_levels:
        level = level_data["level"]
        total_xp_for_level = level_data["totalExpRequired"]

        if skill_xp < total_xp_for_level:
            xp_into_level = skill_xp - previous_total_xp
            xp_needed_for_next_level = total_xp_for_level - previous_total_xp

            return level - 1, xp_into_level, xp_needed_for_next_level, 0

        previous_total_xp = total_xp_for_level

    max_level = skill_levels[-1]["level"]
    overflow_xp = skill_xp - previous_total_xp

    return max_level, 0, 0, overflow_xp


def remove_minecraft_color_codes(text):
    clean_text = ""
    skip_next_character = False

    for character in str(text):
        if skip_next_character:
            skip_next_character = False

        elif character == "§":
            skip_next_character = True

        else:
            clean_text += character

    return clean_text


def remove_font_symbols(text):
    # drop symbols only Minecraft's font has, then the spaces they leave
    letters = []
    for letter in str(text):
        if not FONT_SYMBOLS_START <= letter <= FONT_SYMBOLS_END:
            letters.append(letter)
    return re.sub(" +", " ", "".join(letters)).strip()
