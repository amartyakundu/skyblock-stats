# Desktop window for SkyBlock Stats, built with CustomTkinter.
#
# This file only DISPLAYS data. All the stats come from the same functions
# Main.py uses (get_profile_data and friends), so nothing here does maths.
#
# Layout: a menu on the left (like AlecaFrame), and the chosen page on the right.
#
# Navy/mint look with an Overview page, networth donut, thicker bars, and a light /
# dark mode that's remembered. Runs on Windows and Linux (X11 for the picture tricks).

import ctypes
import io
import json
import os
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
try:
    from ctypes import wintypes      # Windows-only bits below
except (ImportError, ValueError):
    wintypes = None

import customtkinter as ctk
import httpx
from PIL import Image, ImageChops, ImageDraw, ImageGrab, ImageTk

from accessories import get_resource_display
from api import InvalidUsernameError, load_forge_prices, load_market_prices, load_skyblock_data
from bits import (DEFAULT_SETTINGS as BITS_DEFAULTS, filter_and_sort as filter_bits, get_bits_rows,
                  load_shop as load_bits_shop)
from crafting import (DEFAULT_SETTINGS as CRAFT_DEFAULTS, compare_craft_and_buy, get_bazaar_id, get_skin_url,
                      search_items)
from forge import (DEFAULT_SETTINGS as FORGE_DEFAULTS, filter_and_sort, format_duration, get_forge_count, get_forge_profits,
                   get_pet_parts, get_player_forge_info, load_recipes, parse_coins)
from formatting import format_money, format_level
from Main import get_selected_profile, get_profile_data, get_player_profiles, find_profile
from textures import TextureLoader, render_head
from banner import skyblock_scene, SCENES, ISLAND_LEFT
from skin_render import get_skin_info, SkinModel, DEFAULT_YAW, DEFAULT_PITCH
from storage import (save_last_search, load_last_search, get_saved_age_text,
                     get_profile_choice, save_profile_choice, SAVE_FOLDER)
from startscreen import APP_NAME, START_FLAG, StartScreen, blend, main as start_screen_main
from build_heads import BUILD_FLAG, main as build_heads_main, start_in_background as start_head_builder

WINDOWS = sys.platform == "win32"


# ---------- colours ----------

# Two palettes; apply_theme() copies one into the module's colour names below.
# Everything is drawn with those names, so switching = rebuilding the window.
THEMES = {
    "dark": {
        "BACKGROUND": "#0c1019",      # window
        "SIDEBAR": "#0f1520",
        "CARD": "#151c29",
        "CARD_OUTLINE": "#253043",
        "ACCENT": "#5de5bd",          # mint: maxed bars, Search button, chosen tab text
        "ACCENT_TEXT": "#0c1019",     # text on an ACCENT button
        "SELECTED": "#17312f",        # chosen menu item / segment background
        "BUTTON": "#1a2232",
        "BUTTON_HOVER": "#243047",
        "TEXT": "#f0f4ff",
        "MUTED": "#a1afc4",
        "FAINT": "#5d6a80",
        "GOLD": "#ffd375",
        "GREEN": "#5de5bd",
        "BLUE": "#76b6ff",            # bars still levelling
        "PINK": "#ff8ec6",
        "LILAC": "#c099ff",
        "RED": "#ff6b6b",
        "ROW_HOVER": "#1f2a3c",
        "EMPTY_SLOT": "#1a2231",
        "BAR_BACKGROUND": "#263145",
        "DONUT_COLORS": ["#5de5bd", "#76b6ff", "#c099ff", "#ffd375", "#fa899a", "#667995"],
        "FLOOR_OUTLINES": {"normal_floors": "#3fbf5f", "master_floors": "#e04848"},
        # player banner (dusk scene): text sits on a dark fade
        "LEVEL_COLOR": "#5ee6b8", "BANNER_FADE": (20, 20, 28), "BANNER_NAME": "#ffffff",
        "BANNER_SUBTEXT": "#c8c8d4", "BANNER_CHIP": (40, 40, 56, 230), "BANNER_TILE": (24, 24, 34, 215),
        "BANNER_BAR": "#2b2b3a", "BANNER_MENU": ("#16161e", "#282838", "#33334a", "#44445e"),
        "RARITY_COLORS": {
            "Common": "#f0f4ff", "Uncommon": "#55ff55", "Rare": "#6b8cff", "Epic": "#c34fd6",
            "Legendary": "#ffaa00", "Mythic": "#ff55ff", "Divine": "#55ffff",
            "Special": "#ff5555", "Very Special": "#ff5555",
        },
    },
    "light": {
        "BACKGROUND": "#eef2f8",
        "SIDEBAR": "#ffffff",
        "CARD": "#ffffff",
        "CARD_OUTLINE": "#d8e0eb",
        "ACCENT": "#12a37f",
        "ACCENT_TEXT": "#ffffff",
        "SELECTED": "#dcf4ec",
        "BUTTON": "#e6ecf4",
        "BUTTON_HOVER": "#d8e0eb",
        "TEXT": "#18202e",
        "MUTED": "#5c6a80",
        "FAINT": "#9aa6b8",
        "GOLD": "#c98a00",
        "GREEN": "#12a37f",
        "BLUE": "#2f7de1",
        "PINK": "#d63f8c",
        "LILAC": "#7c4ddb",
        "RED": "#d64545",
        "ROW_HOVER": "#e8eef6",
        "EMPTY_SLOT": "#e4eaf2",
        "BAR_BACKGROUND": "#e0e6ef",
        "DONUT_COLORS": ["#12a37f", "#2f7de1", "#8b5cf6", "#e0a000", "#e0607a", "#8391a7"],
        "FLOOR_OUTLINES": {"normal_floors": "#2e9e4a", "master_floors": "#cf3c3c"},
        # player banner (day scene): text sits on a pale fade
        "LEVEL_COLOR": "#0f9a77", "BANNER_FADE": (244, 248, 255), "BANNER_NAME": "#18202e",
        "BANNER_SUBTEXT": "#4a5568", "BANNER_CHIP": (255, 255, 255, 215), "BANNER_TILE": (255, 255, 255, 190),
        "BANNER_BAR": "#d3deec", "BANNER_MENU": ("#f4f8ff", "#ffffff", "#e6ecf4", "#d8e0eb"),
        # Minecraft's colours are made for a dark screen: deeper ones read on white
        "RARITY_COLORS": {
            "Common": "#4a5568", "Uncommon": "#1f9d45", "Rare": "#2f5fe0", "Epic": "#9431b8",
            "Legendary": "#d98200", "Mythic": "#cc33c0", "Divine": "#139bb5",
            "Special": "#d64545", "Very Special": "#d64545",
        },
    },
}
THEME = "dark"
SETTINGS_FILE = os.path.join(SAVE_FOLDER, "settings.json")


def load_settings():
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as file:
            settings = json.load(file)
    except (OSError, ValueError):
        return {}
    return settings if isinstance(settings, dict) else {}


def save_settings(settings):
    os.makedirs(SAVE_FOLDER, exist_ok=True)
    with open(SETTINGS_FILE, "w", encoding="utf-8") as file:
        json.dump(settings, file)


def apply_theme(name):
    # copies one palette into the colour names used everywhere in this file
    global THEME, DEFAULT_TEXT_COLOR
    THEME = name if name in THEMES else "dark"
    globals().update(THEMES[THEME])
    DEFAULT_TEXT_COLOR = TEXT
    ctk.set_appearance_mode(THEME)


apply_theme(load_settings().get("theme", "dark"))

TOOLTIP_BACKGROUND = "#100010"   # Minecraft's tooltip colours
TOOLTIP_BORDER = "#3a1584"

# Minecraft colour code for each rarity (for tooltips)
RARITY_CODES = {
    "Common": "§f", "Uncommon": "§a", "Rare": "§9", "Epic": "§5", "Legendary": "§6",
    "Mythic": "§d", "Divine": "§b", "Special": "§c", "Very Special": "§c",
}

ROMAN_TIERS = ["I", "II", "III", "IV", "V"]

# slayer boss heads: skins from NEU's repo (MIT), the *_1_BOSS items
SLAYER_HEADS = {
    "zombie": "1fc0184473fe882d2895ce7cbc8197bd40ff70bf10d3745de97b6c2a9c5fc78f",
    "spider": "cd541541daaff50896cd258bdbdd4cf80c3ba816735726078bfe393927e57f1",
    "wolf": "69d1d3113ec43ac2961dd59f28175fb4718873c6c448dfca8722317d67",
    "enderman": "7a59bb0a7a32965b3d90d8eafa899d1835f424509eadd4e6b709ada50b9cf",
    "blaze": "b78ef2e4cf2c41a2d14bfde9caff10219f5b1bf5b35a49eb51c6467882cb5f0",
    "vampire": "5aa29ea961757dc3c90bfabf302c5abe9d308fb4a7d3864e5788ad2cc9160aa2",
}

# dungeon boss heads, floor 0 (Entrance) to 7. Skins from NEU's repo (MIT): the *_BOSS items,
# the Watcher from its bestiary. Master Mode has the same bosses (floors 1-7).
DUNGEON_BOSS_HEADS = [
    ("skin", "daa8fc8de6417b48d48c80b443cf5326e3d9da4dbe9b25fcd49549d96168fc0"),   # The Watcher
    ("skin", "12716ecbf5b8da00b05f316ec6af61e8bd02805b21eb8e440151468dc656549c"),  # Bonzo
    ("skin", "7de7bbbdf22bfe17980d4e20687e386f11d59ee1db6f8b4762391b79a5ac532d"),  # Scarf
    ("skin", "9971cee8b833a62fc2a612f3503437fdf93cad692d216b8cf90bbb0538c47dd8"),  # The Professor
    ("skin", "8b6a72138d69fbbd2fea3fa251cabd87152e4f1c97e5f986bf685571db3cc0"),    # Thorn
    ("skin", "c1007c5b7114abec734206d4fc613da4f3a0e99f71ff949cedadc99079135a0b"),  # Livid
    ("skin", "fa06cb0c471c1c9bc169af270cd466ea701946776056e472ecdaeb49f0f4a4dc"),  # Sadan
    ("entity", "minecraft:entity/skeleton/wither_skeleton"),                        # Necron (wither skull)
]
BANNER_HEIGHT = 150        # player banner at the top
BANNER_SCENE_ROWS = 50     # scene rows it shows: the scene is blown up to fill the height

# slide-in offsets (pixels) per animation frame, ease-out
SLIDE_STEPS = [70, 54, 41, 30, 21, 14, 9, 5, 3, 1, 0]   # ease-out, ~180 ms

# hidden pages sit this far left: outside the window, so they cost nothing to keep
OFFSCREEN_X = -20000

# Minecraft's colour codes: "§6" means gold text, "§l" means bold, "§r" resets
MINECRAFT_COLORS = {
    "0": "#000000", "1": "#0000aa", "2": "#00aa00", "3": "#00aaaa",
    "4": "#aa0000", "5": "#aa00aa", "6": "#ffaa00", "7": "#aaaaaa",
    "8": "#555555", "9": "#5555ff", "a": "#55ff55", "b": "#55ffff",
    "c": "#ff5555", "d": "#ff55ff", "e": "#ffff55", "f": "#ffffff",
}

# Forge page: option rows (label, setting, [(value, chip text)]) and on/off options
FORGE_CHOICES = [
    ("Buy materials", "buy", [("insta_buy", "Insta-buy"), ("buy_order", "Buy order")]),
    ("Bazaar sale", "sell", [("insta_sell", "Insta-sell"), ("sell_offer", "Sell offer")]),
    ("Sell on", "sell_where", [("bazaar", "Bazaar"), ("ah", "Auction house"), ("both", "Both")]),
    ("Sort by", "sort", [("profit", "Profit"), ("profit_hour", "Profit/hour"), ("profit_percent", "Profit %"),
                         ("cost_up", "Cost \u2191"), ("cost_down", "Cost \u2193"),
                         ("duration_up", "Time \u2191"), ("duration_down", "Time \u2193")]),
]
FORGE_TOGGLES = [("hide_drills", "Hide drills"), ("hide_gemstones", "Hide gemstones"),
                 ("hide_unaffordable", "Hide can't afford"), ("hide_locked", "Hide locked"),
                 ("chains", "Forge parts myself")]
FORGE_CARD_WIDTH = 250        # cards are at least this wide; as many columns as fit
FORGE_ROWS_PER_PAGE = 4       # rows of cards per page, then Next
FORGE_REFRESH_SECONDS = 5 * 60

# Bits page: the "Ignore ..." options (setting, chip text)
BITS_TOGGLES = [("ignore_enrichments", "Enrichments"), ("ignore_abicases", "Abicases"),
                ("ignore_dyes", "Dyes"), ("ignore_enchantments", "Enchantments")]

# gear bonus line: "Mining Fortune" -> "MngFrt" (anything not here shows its full name)
STAT_SHORT = {
    "Health": "HP", "Defense": "Def", "Strength": "Str", "Speed": "Spd", "Crit Chance": "CC",
    "Crit Damage": "CD", "Intelligence": "Int", "Bonus Attack Speed": "Atk Spd",
    "Ferocity": "Fero", "Ability Damage": "AD", "True Defense": "TDef", "Magic Find": "MF",
    "Pet Luck": "PL", "Sea Creature Chance": "SCC", "Fishing Speed": "FshSpd",
    "Health Regen": "HReg", "Heat Resistance": "HRes", "Cold Resistance": "CRes",
    "Vitality": "Vit", "Mending": "Mend", "Mining Speed": "MngSpd", "Mining Fortune": "MngFrt",
    "Farming Fortune": "FrmFrt", "Foraging Fortune": "FrgFrt", "Pristine": "Prs",
    "Swing Range": "Range", "Combat Wisdom": "CW", "Mining Wisdom": "MW",
}
STAT_ORDER = ["Defense", "Health", "Heat Resistance", "Cold Resistance", "True Defense", "Strength",
              "Crit Chance", "Crit Damage", "Intelligence", "Speed", "Ferocity",
              "Mining Fortune", "Mining Speed"]

# Inventory page list: section name -> SkyBlock id its picture comes from
INVENTORY_SECTIONS = [
    ("Inventory", "CHEST"), ("Backpack", "JUMBO_BACKPACK"), ("Ender Chest", "ENDER_CHEST"),
    ("Personal Vault", "IRON_CHEST"), ("Accessory Bag", "BAG_OF_GOLD"),
    ("Potion Bag", "GOD_POTION_2"), ("Fishing Bag", "LARGE_BAIT_SACK"), ("Quiver", "ARROW"),
    ("Sacks", "LARGE_ENCHANTED_MINING_SACK"), ("Wardrobe", "ARMOR_STAND"),
    ("Rift Inventory", "RIFT_PRISM"), ("Rift Ender Chest", "ENDER_CHEST"),
]

# the player's pages are sections of one long page; the menu jumps to them
SCROLL_PAGES = ["Overview", "Accessories", "Pets", "Inventory", "Dungeons", "Slayer"]

# The menu: (group title, [(page name, is it ready yet?)])
MENU = [
    ("PROFILE", [("Overview", True)]),
    ("ITEMS", [("Accessories", True), ("Pets", True), ("Inventory", True)]),
    ("COMBAT", [("Dungeons", True), ("Slayer", True)]),
    ("MONEY", [("Forge", True), ("Craft", True), ("Bits", True)]),
    ("PROGRESS", [("Collections", False), ("Minions", False)]),
]


def remove_hidden_icons(text):
    # Hypixel draws some symbols with its own texture pack (characters U+E000-U+F8FF).
    # No normal font has them, so they'd show up as empty boxes.
    return "".join(char for char in text if not "\ue000" <= char <= "\uf8ff").strip()


def split_color_codes(text):
    # Turn "§6Gold §lBold" into pieces: [("Gold ", "#ffaa00", False), ("Bold", "#ffaa00", True)]
    pieces = []
    color, bold = MINECRAFT_COLORS["7"], False   # lore is grey unless it says otherwise
    scrambled = False   # §k: text that flickers randomly in game, so we hide it
    current = ""
    index = 0

    while index < len(text):
        if text[index] == "§" and index + 1 < len(text):
            if current:
                pieces.append((current, color, bold))
                current = ""
            code = text[index + 1].lower()
            if code in MINECRAFT_COLORS:
                color, bold, scrambled = MINECRAFT_COLORS[code], False, False  # a new colour resets
            elif code == "l":
                bold = True
            elif code == "k":
                scrambled = True
            elif code == "r":
                color, bold, scrambled = MINECRAFT_COLORS["7"], False, False
            index += 2   # skip the § and its code letter
        else:
            if not scrambled:
                current += text[index]
            index += 1

    if current:
        pieces.append((current, color, bold))
    return pieces


class ItemTooltip:
    # The box that pops up when you hover over an item, like in game.
    #
    # Each item row is a "hover box". While the mouse is anywhere inside that
    # box the tooltip stays open and follows the mouse; leave the box and it
    # closes. Moving into a different row switches straight to that item.

    def __init__(self, root):
        self.root = root
        self.window = None
        self.row = None        # the row (hover box) the tooltip belongs to
        self.tile = None       # or: (grid, tile number) for canvas grids
        self.pinned = False    # clicked: stays open (and selectable) until you click elsewhere
        root.bind_all("<Button-1>", self.on_click, add="+")
        root.bind_all("<Escape>", lambda event: self.close(), add="+")

    # ---- pinning ----

    def on_click(self, event):
        # click while a tooltip shows: pin it; click anywhere else while pinned: close it
        if not isinstance(event.widget, tk.Misc) or event.widget.winfo_class() == "Menu":
            return                     # the right-click copy menu: leave the tooltip alone
        inside = self.window is not None and str(event.widget).startswith(str(self.window))
        if self.pinned:
            if not inside:
                self.close()
        elif self.window is not None and not inside:
            self.pin()

    def pin(self):
        self.pinned = True
        for widget in [self.window] + all_children(self.window):
            if isinstance(widget, tk.Text):
                widget.configure(cursor="xterm")      # its text can be selected now
        tk.Label(self.window, text="Pinned  \u00b7  select or right-click to copy  \u00b7  click outside / Esc to close",
                 bg="#140c1c", fg=MUTED, font=(UI_FONT, 8)).pack(fill="x", padx=2, pady=(0, 2))

    def hover_close(self):
        # the mouse left the item: close, unless it's pinned
        if not self.pinned:
            self.close()

    def open_for_tile(self, grid, index, item, build=None):
        # TileGrid does its own hover tracking; this just shows the window
        if self.tile == (grid, index) or self.pinned:
            return
        self.close()
        self.tile = (grid, index)
        (build or self.build_window)(item)
        self.follow_pointer()

    def follow_pointer(self):
        if self.window and not self.pinned:
            self.place_near(*self.root.winfo_pointerxy())

    def attach(self, row, item, build=None):
        # Entering any part of the row (background, picture, name, stars) opens it.
        # build: which window to make, item lore by default
        for widget in [row] + all_children(row):
            widget.bind("<Enter>", lambda event: self.open_for(row, item, build), add="+")

    def open_for(self, row, item, build=None):
        if row is self.row or self.pinned:
            return                     # already showing this item (or one is pinned)
        self.close()
        self.row = row
        set_row_color(row, ROW_HOVER)   # highlight the hovered row
        (build or self.build_window)(item)
        self.follow_mouse()

    def follow_mouse(self):
        # Checked every 30ms: is the mouse still inside the row's box?
        if self.row is None:
            return
        mouse_x, mouse_y = self.root.winfo_pointerxy()
        left, top = self.row.winfo_rootx(), self.row.winfo_rooty()
        right, bottom = left + self.row.winfo_width(), top + self.row.winfo_height()

        if self.pinned:
            return                     # pinned: stays where it is
        if left <= mouse_x < right and top <= mouse_y < bottom:
            self.place_near(mouse_x, mouse_y)
            self.root.after(30, self.follow_mouse)
        else:
            self.close()

    def build_window(self, item):
        # Minecraft-style tooltip: near-black purple box, purple inner border
        border = RARITY_COLORS.get(item["rarity"], MUTED)      # item name colour
        self.window = tk.Toplevel(self.root)
        self.window.overrideredirect(True)          # no title bar or buttons
        self.window.configure(bg=TOOLTIP_BACKGROUND)
        frame = tk.Frame(self.window, bg=TOOLTIP_BORDER)
        frame.pack(padx=2, pady=2)

        lines = [f"§l{remove_hidden_icons(item['name'])}"] + item["lore"]
        text = tk.Text(
            frame, bg=TOOLTIP_BACKGROUND, relief="flat", padx=12, pady=10,
            font=(UI_FONT, 10), highlightthickness=0, cursor="arrow",
            width=max(len(remove_codes(line)) for line in lines) + 2,
            height=len(lines),
        )
        text.pack(padx=2, pady=2)          # the purple frame shows round it

        for line_number, line in enumerate(lines):
            for piece, color, bold in split_color_codes(remove_hidden_icons(line)):
                tag = f"{color}-{bold}"
                text.tag_configure(tag, foreground=color,
                                   font=(UI_FONT, 10, "bold" if bold else "normal"))
                text.insert("end", piece, tag)
            if line_number < len(lines) - 1:
                text.insert("end", "\n")

        # the item name at the top uses the rarity colour
        text.tag_add("title", "1.0", "1.end")
        text.tag_configure("title", foreground=border, font=(UI_FONT, 11, "bold"))
        text.configure(state="disabled")            # read-only

    def build_networth_window(self, networth):
        # SkyCrypt-style breakdown: name, green bar, value, percent of total
        bg = "#16161c"
        self.window = tk.Toplevel(self.root)
        self.window.overrideredirect(True)
        self.window.configure(bg="#3a3a46")           # thin grey border

        box = tk.Frame(self.window, bg=bg, padx=14, pady=12)
        box.pack(padx=1, pady=1)

        tk.Label(box, text="Networth", bg=bg, fg="white",
                 font=(UI_FONT, 11, "bold")).grid(row=0, column=0, columnspan=4, sticky="w")
        tk.Label(box, text="Networth calculations by SkyHelper.", bg=bg,
                 fg=MUTED, font=(UI_FONT, 9, "italic")).grid(row=1, column=0, columnspan=4, sticky="w")
        tk.Frame(box, bg="#3a3a46", height=1).grid(row=2, column=0, columnspan=4,
                                                   sticky="ew", pady=(6, 8))

        parts = [("Purse", networth["purse"]), ("Bank", networth["bank"])]
        parts += [(name.replace("_", " ").title(), value)
                  for name, value in networth["containers"].items()]
        parts = sorted((part for part in parts if part[1] > 0), key=lambda part: part[1], reverse=True)

        total = networth["total"] or 1
        biggest = parts[0][1] if parts else 1
        bar_width = 110

        for index, (name, value) in enumerate(parts, start=3):
            percent = value / total * 100
            percent_text = "<1%" if percent < 1 else f"{percent:.0f}%"

            tk.Label(box, text=name, bg=bg, fg="#dddddd",
                     font=(UI_FONT, 10)).grid(row=index, column=0, sticky="e", padx=(0, 8))

            bar = tk.Canvas(box, width=bar_width, height=14, bg=bg, highlightthickness=0)
            bar.grid(row=index, column=1, sticky="w")
            fill = max(2, int(bar_width * value / biggest))   # tiny ones still show a sliver
            bar.create_rectangle(0, 1, fill, 13, fill=GREEN, width=0)

            tk.Label(box, text=format_money(value), bg=bg, fg="white",
                     font=(UI_FONT, 10, "bold")).grid(row=index, column=2, sticky="e", padx=(10, 8))
            tk.Label(box, text=percent_text, bg=bg, fg=MUTED,
                     font=(UI_FONT, 10)).grid(row=index, column=3, sticky="e")

        bottom = len(parts) + 3
        tk.Frame(box, bg="#3a3a46", height=1).grid(row=bottom, column=0, columnspan=4,
                                                   sticky="ew", pady=8)
        footer = [
            ("Unsoulbound Networth:", format_money(networth["unsoulbound_total"])),
            ("Non-Cosmetic Networth:", format_money(networth["non_cosmetic_total"])),
        ]
        for offset, (label, value) in enumerate(footer, start=1):
            line = tk.Frame(box, bg=bg)
            line.grid(row=bottom + offset, column=0, columnspan=4, sticky="w")
            tk.Label(line, text=label, bg=bg, fg="white", font=(UI_FONT, 10)).pack(side="left")
            tk.Label(line, text=f" {value}", bg=bg, fg="white",
                     font=(UI_FONT, 10, "bold")).pack(side="left")

        tk.Label(box, text="Total Networth:", bg=bg, fg="white",
                 font=(UI_FONT, 10)).grid(row=bottom + 3, column=0, columnspan=4, sticky="w", pady=(6, 0))
        tk.Label(box, text=f"{networth['total']:,.0f} ({format_money(networth['total'])})",
                 bg=bg, fg="white", font=(UI_FONT, 10, "bold")).grid(
                     row=bottom + 4, column=0, columnspan=4, sticky="w")

        # warn when part of the data couldn't load
        missing = []
        if not networth["items_info_loaded"]:
            missing.append("star/gem data")
        if not networth["museum_loaded"]:
            missing.append("museum")
        if missing:
            tk.Label(box, text="Missing: " + ", ".join(missing), bg=bg, fg=RED,
                     font=(UI_FONT, 9, "italic")).grid(row=bottom + 5, column=0, columnspan=4, sticky="w")

    def place_near(self, mouse_x, mouse_y):
        self.window.update_idletasks()
        x, y = mouse_x + 18, mouse_y + 18
        # keep it on screen
        if y + self.window.winfo_height() > self.root.winfo_screenheight():
            y = max(0, self.root.winfo_screenheight() - self.window.winfo_height() - 8)
        if x + self.window.winfo_width() > self.root.winfo_screenwidth():
            x = mouse_x - self.window.winfo_width() - 18
        self.window.geometry(f"+{x}+{y}")

    def close(self):
        self.pinned = False
        if self.row is not None and self.row.winfo_exists():
            set_row_color(self.row, "transparent")
        self.row = None
        if self.tile is not None:
            grid = self.tile[0]
            self.tile = None
            if grid.winfo_exists():
                grid.clear_hover()
        if self.window:
            self.window.destroy()
            self.window = None


def format_stat(value):
    # 50.0 -> "50", 12.345 -> "12.3"
    return f"{value:.1f}".rstrip("0").rstrip(".")


def all_children(widget):
    # every widget inside this one, including widgets inside widgets
    children = []
    for child in widget.winfo_children():
        children.append(child)
        children.extend(all_children(child))
    return children


def remove_codes(text):
    return "".join(piece for piece, _, _ in split_color_codes(text))


# ---------- light labels ----------
# A CTkLabel is really 3 little windows (frame + canvas + label), and Windows
# repaints every one of them each time the app is resized. FastLabel is a single
# plain tkinter label that takes the same options, so pages draw ~3x less.

DEFAULT_FONT = ("Roboto", 13, "normal")
UI_FONT = "Segoe UI" if WINDOWS else "Roboto"          # tooltips (Linux has no Segoe; CTk brings Roboto)
SYMBOL_FONT = "Segoe UI Symbol" if WINDOWS else "DejaVu Sans"   # sun / moon on the theme button


def get_background(widget):
    # the colour actually showing behind a widget ("transparent" means: ask the parent)
    while widget is not None:
        try:
            color = widget.cget("fg_color")
        except (ValueError, tk.TclError):
            return widget.cget("bg")           # plain tkinter widget: bg is real
        if color != "transparent":
            if isinstance(color, (list, tuple)):
                return color[1] if THEME == "dark" else color[0]
            return color
        widget = widget.master
    return BACKGROUND


class FastLabel(tk.Label):
    # Drop-in for ctk.CTkLabel: same options, one window instead of three.

    def __init__(self, master, text="", text_color=None, font=None, image=None,
                 width=0, height=0, anchor="center", fg_color="transparent", **options):
        self.follows_background = fg_color == "transparent"   # recoloured on row hover
        background = get_background(master) if self.follows_background else fg_color
        scaling = ctk.ScalingTracker.get_widget_scaling(master)

        super().__init__(master, bg=background, bd=0, highlightthickness=0, anchor=anchor,
                         padx=0, pady=0 if image is not None else 3, **options)
        self.scaling = scaling
        self.blank = None
        self.configure(text=text, text_color=text_color or DEFAULT_TEXT_COLOR,
                       font=font, image=image, width=width)

    def configure(self, cnf=None, **options):
        if cnf:
            options.update(cnf)          # label["text"] = ... comes in as a dict
        if not options:
            return super().configure()   # no options: tkinter lists them all
        if "text_color" in options:
            color = options.pop("text_color")
            if isinstance(color, (list, tuple)):
                color = color[1] if THEME == "dark" else color[0]
            options["fg"] = color
        if "font" in options:
            options["font"] = self.make_font(options["font"])
        if isinstance(options.get("image"), ctk.CTkImage):
            # keep a reference, or tkinter throws the picture away
            self.photo = options["image"].create_scaled_photo_image(self.scaling, "dark")
            options["image"] = self.photo
        elif "image" in options and options["image"] is None:
            options["image"] = ""
        if options.get("width"):
            # CTk widths are pixels; tkinter counts text widths in characters,
            # unless the label also has a (blank) picture
            if not self.cget("image") and not options.get("image"):
                self.blank = self.blank or tk.PhotoImage(width=1, height=1)
                options["image"] = self.blank
                options["compound"] = "center"
            options["width"] = round(options["width"] * self.scaling)
        else:
            options.pop("width", None)
        if options.get("wraplength"):
            options["wraplength"] = round(options["wraplength"] * self.scaling)
        if options:
            super().configure(**options)

    config = configure

    def make_font(self, font):
        if font is None:
            family, size, weight = DEFAULT_FONT
        elif isinstance(font, ctk.CTkFont):
            family, size, weight = font.cget("family"), font.cget("size"), font.cget("weight")
        else:
            return font
        # negative size = pixels, same as CustomTkinter, so text matches exactly
        return (family, -round(abs(size) * self.scaling), weight)


if WINDOWS:
    class BITMAPINFOHEADER(ctypes.Structure):  # for grab_widget
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                    ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                    ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long),
                    ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


def grab_widget_x11(widget):
    # Linux: copy of that bit of the screen (the app is on top while this runs).
    # Wayland won't hand out screen pictures without asking: no picture there
    display = os.environ.get("DISPLAY")
    if not display or os.environ.get("WAYLAND_DISPLAY"):
        return None
    try:
        x, y = widget.winfo_rootx(), widget.winfo_rooty()
        picture = ImageGrab.grab(bbox=(x, y, x + widget.winfo_width(), y + widget.winfo_height()),
                                 xdisplay=display)
        return picture.convert("RGB")
    except (OSError, ValueError, TypeError):
        return None


def maximise(window):
    # windowed full screen: "zoomed" on Windows, -zoomed on Linux.
    # CTk hides the window at first (title bar colour); zooming it then is undone when it's shown
    try:
        if window.state() == "withdrawn":
            window.after(20, maximise, window)
            return
        if WINDOWS:
            window.state("zoomed")
        else:
            window.attributes("-zoomed", True)
    except tk.TclError:
        pass                            # window manager can't: stays at its normal size


def grab_widget(widget):
    # Picture of a widget exactly as it looks right now, or None.
    if not WINDOWS:
        return grab_widget_x11(widget)
    try:
        user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
        window = user32.GetAncestor(widget.winfo_id(), 2)      # the whole app window
        # inside of the window only (no title bar or invisible borders)
        rect = wintypes.RECT()
        user32.GetClientRect(window, ctypes.byref(rect))
        corner = wintypes.POINT(0, 0)
        user32.ClientToScreen(window, ctypes.byref(corner))   # its top-left on screen
        width, height = rect.right, rect.bottom

        # ask Windows to draw the window into a picture in memory
        window_dc = user32.GetDC(window)
        memory_dc = gdi32.CreateCompatibleDC(window_dc)
        bitmap = gdi32.CreateCompatibleBitmap(window_dc, width, height)
        gdi32.SelectObject(memory_dc, bitmap)
        user32.PrintWindow(window, memory_dc, 3)              # 1 = inside only, 2 = full content
        info = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), width, -height, 1, 32)
        pixels = ctypes.create_string_buffer(width * height * 4)
        gdi32.GetDIBits(memory_dc, bitmap, 0, height, pixels, ctypes.byref(info), 0)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory_dc)
        user32.ReleaseDC(window, window_dc)

        picture = Image.frombuffer("RGBA", (width, height), pixels, "raw", "BGRA", 0, 1)
        left, top = widget.winfo_rootx() - corner.x, widget.winfo_rooty() - corner.y
        return picture.crop((left, top, left + widget.winfo_width(),
                             top + widget.winfo_height())).convert("RGB")
    except (OSError, AttributeError, ValueError):
        return None


# ---------- tile grids ----------
# A grid of 100 pets used to be ~300 widgets (each one a window Windows has to
# create and repaint). TileGrid draws the whole grid on ONE canvas instead:
# rounded squares, pictures and text are just drawings, not windows.

TILE_PICTURES = {}     # smooth rounded squares, shared by every grid
ICON_PHOTOS = {}       # item pictures already turned into tkinter images
LATE_PHOTOS = {}       # id(blank head) -> ICON_PHOTOS keys made from it, repainted when it arrives
LATE_LABELS = {}       # id(blank head) -> (label, size) showing it (the active pet tile)


def rounded_tile(width, height, radius, color):
    # rounded rectangle drawn 4x bigger then shrunk: smooth corners
    key = (width, height, radius, color)
    if key not in TILE_PICTURES:
        big = Image.new("RGBA", (width * 4, height * 4), (0, 0, 0, 0))
        ImageDraw.Draw(big).rounded_rectangle(
            (0, 0, width * 4 - 1, height * 4 - 1), radius * 4, fill=color)
        TILE_PICTURES[key] = big.resize((width, height), Image.LANCZOS)
    return TILE_PICTURES[key]


def make_gear_tile(size, radius, color, flag=None):
    key = ("gear_tile", size, radius, color, flag)
    if key not in TILE_PICTURES:
        tile = rounded_tile(size, size, radius, color).copy()
        if flag:
            corner = Image.new("RGBA", tile.size, (0, 0, 0, 0))
            ImageDraw.Draw(corner).polygon([(size - size // 4, 0), (size, 0), (size, size // 4)], fill=flag)
            corner.putalpha(ImageChops.multiply(corner.getchannel("A"), tile.getchannel("A")))
            tile.alpha_composite(corner)
        TILE_PICTURES[key] = tile
    return TILE_PICTURES[key]


def get_photo(picture, size, key=None):
    # PIL picture -> tkinter image at this size, made once and reused
    key = key or (id(picture), size)
    if key not in ICON_PHOTOS:
        if picture.info.get("late"):
            LATE_PHOTOS.setdefault(id(picture), []).append(key)
        if picture.size != size:
            picture = picture.resize(size)
        ICON_PHOTOS[key] = (picture, ImageTk.PhotoImage(picture))   # picture kept alive too
    return ICON_PHOTOS[key][1]


SLOT_SIZE, SLOT_ICON = 66, 50    # inventory / storage slots (were 56 and 40)


def slot_color(item):
    # an item slot gets a soft tint of its rarity colour; empty slots stay plain
    colour = RARITY_COLORS.get(item.get("rarity")) if item["name"] != "Empty" else None
    return blend(colour, EMPTY_SLOT, 0.68) if colour else EMPTY_SLOT


def get_score_grade(score):
    # dungeon score -> coloured grade, like the end-of-run screen
    for minimum, grade in ((300, "§6S+"), (270, "§eS"), (230, "§aA"), (160, "§9B"), (100, "§5C")):
        if score >= minimum:
            return grade
    return "§cD"


def format_run_time(milliseconds):
    # 185836 -> "3m 05.8s"
    seconds = milliseconds / 1000
    return f"{int(seconds // 60)}m {seconds % 60:04.1f}s"


class TileGrid(tk.Canvas):
    # A whole grid of tiles on ONE canvas (Windows sees one widget, not hundreds).
    #
    # tiles: list of dicts, all keys optional except color:
    #     color, icon (PIL), fallback (text when no icon), fallback_color,
    #     caption, caption_color, caption_bold, count, tooltip (item), build,
    #     badge (colour of a small dot in the top-right corner),
    #     outline (colour of a ring around the square, e.g. the selected one)
    # on_click: called with the tile's index when a tile is clicked

    def __init__(self, parent, app, tiles, columns, tile_size=56, icon_size=44,
                 radius=10, inner_pad=4, gap=6, caption_size=12, fallback_size=14,
                 breaks=None, on_click=None, fill=False):
        # fill=True: as many columns as fit the parent's width (columns is the first guess),
        # re-flowing when the window gets wider or narrower
        self.scale = ctk.ScalingTracker.get_widget_scaling(parent)
        self.app = app
        self.tiles = tiles
        self.hover_index = None
        self.cells = []
        self.columns = None
        self.sizes = (tile_size, icon_size, radius, inner_pad, gap, caption_size, fallback_size)
        self.breaks = breaks or {}         # {row number: space above it, or (space, label); a line is drawn}
        super().__init__(parent, bg=get_background(parent), highlightthickness=0, bd=0)
        self.layout(columns)

        self.bind("<Motion>", self.on_motion)
        self.bind("<Leave>", lambda event: self.app.tooltip.hover_close())
        if on_click:
            self.configure(cursor="hand2")
            self.bind("<Button-1>", lambda event: self.tile_at(event.x, event.y) is not None
                      and on_click(self.tile_at(event.x, event.y)))
        if fill:
            parent.bind("<Configure>", self.fit_width, add="+")

    def fit_width(self, event):
        tile_size, icon_size, radius, inner_pad, gap, caption_size, fallback_size = self.sizes
        step = round((tile_size + 2 * inner_pad + gap) * self.scale)
        room = event.width - round(40 * self.scale)            # card padding on both sides
        columns = max(1, min(len(self.tiles), (room + round(gap * self.scale)) // step))
        if columns != self.columns:
            self.layout(columns)

    def layout(self, columns):
        tile_size, icon_size, radius, inner_pad, gap, caption_size, fallback_size = self.sizes
        scale, tiles, breaks = self.scale, self.tiles, self.breaks
        self.columns = columns
        self.delete("all")
        self.hover_index = None

        def px(value):
            return round(value * scale)

        cell_width = tile_size + 2 * inner_pad

        # pass 1: draw captions to measure them (long names can wrap to 2-3 lines)
        caption_ids, caption_heights = [], []
        for tile in tiles:
            if tile.get("caption"):
                item_id = self.create_text(
                    0, 0, text=tile["caption"], fill=tile.get("caption_color", TEXT),
                    width=px(cell_width), justify="center", anchor="n",
                    font=("Roboto", -px(caption_size), "bold" if tile.get("caption_bold", True) else "normal"))
                left, top, right, bottom = self.bbox(item_id)
                caption_ids.append(item_id)
                caption_heights.append(bottom - top)
            else:
                caption_ids.append(None)
                caption_heights.append(0)

        # pass 2: row heights, then place everything
        row_count = (len(tiles) + columns - 1) // columns
        row_tops, y = [], 0
        for row in range(row_count):
            if row in breaks:
                # a number (space with a line) or (space, label): "Hotbar ----"
                space, label = breaks[row] if isinstance(breaks[row], tuple) else (breaks[row], None)
                line_y = y + px(space) / 2 - px(gap) / 2
                line_left = px(4)
                if label:
                    label_id = self.create_text(px(4), line_y, text=label, anchor="w", fill=MUTED,
                                                font=("Roboto", -px(13), "bold"))
                    line_left = self.bbox(label_id)[2] + px(10)
                self.create_line(line_left, line_y, columns * px(cell_width + gap) - px(gap) - px(4), line_y,
                                 fill=CARD_OUTLINE, width=px(1 if label else 2))
                y += px(space)
            captions = caption_heights[row * columns:(row + 1) * columns]
            height = px(inner_pad * 2 + tile_size) + (max(captions) + px(2) if max(captions) else 0)
            row_tops.append((y, height))
            y += height + px(gap)

        self.configure(width=columns * px(cell_width + gap) - px(gap), height=max(y - px(gap), 1))

        # hover highlight: one rounded picture moved to whichever tile is hovered
        self.hover_photos = {}
        self.hover_id = self.create_image(0, 0, anchor="nw", state="hidden")

        self.cells = []
        for index, tile in enumerate(tiles):
            row, column = divmod(index, columns)
            top, height = row_tops[row]
            left = column * px(cell_width + gap)
            self.cells.append((left, top, left + px(cell_width), top + height))

            if tile.get("outline"):           # ring: a slightly bigger square behind
                ring = rounded_tile(px(tile_size + 6), px(tile_size + 6), px(radius + 3), tile["outline"])
                self.create_image(left + px(inner_pad - 3), top + px(inner_pad - 3), anchor="nw",
                                  image=get_photo(ring, ring.size, ("tile", ring.size, tile["outline"], px(radius + 3))))
            square = rounded_tile(px(tile_size), px(tile_size), px(radius), tile["color"])
            self.create_image(left + px(inner_pad), top + px(inner_pad), anchor="nw",
                              image=get_photo(square, square.size, ("tile", square.size, tile["color"], px(radius))))
            middle_x = left + px(cell_width) / 2
            middle_y = top + px(inner_pad + tile_size / 2)

            if tile.get("icon") is not None:
                self.create_image(middle_x, middle_y,
                                  image=get_photo(tile["icon"], (px(icon_size), px(icon_size))))
            elif tile.get("fallback"):
                self.create_text(middle_x, middle_y, text=tile["fallback"],
                                 fill=tile.get("fallback_color", TEXT),
                                 font=("Roboto", -px(fallback_size), "bold"))

            count_text = tile.get("count_text") or (str(tile["count"]) if tile.get("count", 0) > 1 else None)
            if count_text:                   # stack size, bottom-right of the square
                self.create_text(left + px(inner_pad + tile_size - 4), top + px(inner_pad + tile_size - 2),
                                 text=count_text, anchor="se", fill=TEXT,
                                 font=("Roboto", -px(12), "bold"))

            if tile.get("badge"):            # small dot, top-right corner
                size = px(10)
                ring = rounded_tile(size + px(4), size + px(4), (size + px(4)) // 2, CARD)
                dot = rounded_tile(size, size, size // 2, tile["badge"])
                corner_x, corner_y = left + px(inner_pad + tile_size) - px(1), top + px(inner_pad) + px(1)
                self.create_image(corner_x, corner_y, anchor="center",
                                  image=get_photo(ring, ring.size, ("dot", ring.size, CARD)))
                self.create_image(corner_x, corner_y, anchor="center",
                                  image=get_photo(dot, dot.size, ("dot", dot.size, tile["badge"])))

            if caption_ids[index] is not None:
                self.coords(caption_ids[index], middle_x, top + px(inner_pad * 2 + tile_size))
                self.tag_raise(caption_ids[index])

    def tile_at(self, x, y):
        for index, (left, top, right, bottom) in enumerate(self.cells):
            if left <= x < right and top <= y < bottom:
                return index
        return None

    def on_motion(self, event):
        index = self.tile_at(event.x, event.y)
        if index is None or self.tiles[index].get("tooltip") is None:
            self.app.tooltip.hover_close()
            return
        if index != self.hover_index:
            tile = self.tiles[index]
            # tooltip first: opening it closes the old one, which clears the old highlight
            self.app.tooltip.open_for_tile(self, index, tile["tooltip"], tile.get("build"))
            self.show_hover(index)
        self.app.tooltip.follow_pointer()

    def show_hover(self, index):
        self.hover_index = index
        left, top, right, bottom = self.cells[index]
        size = (right - left, bottom - top)
        if size not in self.hover_photos:
            picture = rounded_tile(size[0], size[1], round(8 * self.scale), ROW_HOVER)
            self.hover_photos[size] = ImageTk.PhotoImage(picture)
        self.itemconfigure(self.hover_id, image=self.hover_photos[size], state="normal")
        self.coords(self.hover_id, left, top)
        self.tag_lower(self.hover_id)

    def clear_hover(self):
        self.hover_index = None
        self.itemconfigure(self.hover_id, state="hidden")


# ---------- drawn panels ----------
# Like TileGrid, but for cards full of text and bars (overview, dungeons, slayer, gear).
# Everything is drawn on ONE canvas, so Windows sees one widget instead of dozens.
# It redraws itself when its width changes, and right-click copies the text.

PANEL_FONTS = {}       # (pixel size, bold) -> tkinter font, made once
BAR_PHOTOS = {}        # rounded bar pictures by size and colour


def get_font(size, bold=False):
    key = (size, bold)
    if key not in PANEL_FONTS:
        PANEL_FONTS[key] = tkfont.Font(family="Roboto", size=-size, weight="bold" if bold else "normal")
    return PANEL_FONTS[key]


def get_bar_photo(width, height, color):
    key = (width, height, color)
    if key not in BAR_PHOTOS:
        if len(BAR_PHOTOS) > 400:          # resizing makes new widths: don't keep them forever
            BAR_PHOTOS.clear()
        picture = rounded_tile(width, height, height // 2, color)
        BAR_PHOTOS[key] = (picture, ImageTk.PhotoImage(picture))
    return BAR_PHOTOS[key][1]


def repaint_now(widget):
    # Windows only repaints the bits a scroll uncovered once the app goes idle; mid-glide it never
    # does, so old pictures get dragged along (ghost copies). This makes it repaint straight away.
    if WINDOWS:
        # RDW_INVALIDATE | RDW_ALLCHILDREN | RDW_UPDATENOW
        ctypes.windll.user32.RedrawWindow(widget.winfo_id(), None, None, 0x0001 | 0x0080 | 0x0100)
    widget.update()                          # Tk draws what Windows asked for


class SmoothScroll:
    # A page's wheel scrolling and menu jumps glide there instead of snapping.
    # CustomTkinter's wheel handler calls canvas.yview("scroll", n, "units"): that call is
    # caught here and turned into a target; every frame moves part of the way to it.

    WHEEL_SPEED = 3          # Windows scrolls 20px a notch by default: 60 feels like a browser

    def __init__(self, frame):
        self.canvas = frame._parent_canvas
        self.real_yview = self.canvas.yview
        self.canvas.yview = self.yview
        self.canvas.yview_scroll = self.yview_scroll         # Linux wheel
        frame._scrollbar.configure(command=self.from_scrollbar)
        self.position = 0
        self.target = 0
        self.start = 0                       # where this glide began, and when
        self.began = 0
        self.duration = 0
        self.job = None
        self.jumping = False                 # a menu jump is still on its way

    def yview(self, *args):
        if len(args) == 3 and args[0] == "scroll" and args[2] == "units":
            self.yview_scroll(int(args[1]), "units")
            return None
        return self.real_yview(*args)

    def yview_scroll(self, number, what):
        if what != "units":
            self.stop()
            self.real_yview("scroll", number, what)
            return
        step = int(self.canvas.cget("yscrollincrement") or 1)
        if step == 1:
            step = self.WHEEL_SPEED
        start = self.target if self.job else self.get_position()
        self.glide_to(start + number * step)

    def from_scrollbar(self, *args):
        self.stop()                          # dragging the bar: follow the mouse exactly
        result = self.real_yview(*args)
        repaint_now(self.canvas)
        return result

    def get_sizes(self):
        # (height of everything, height of the window onto it), in pixels
        region = str(self.canvas.cget("scrollregion")).split()
        total = float(region[3]) if len(region) == 4 else float(self.canvas.winfo_height())
        return max(total, 1), self.canvas.winfo_height()

    def get_position(self):
        total, _ = self.get_sizes()
        return self.real_yview()[0] * total

    def glide_to(self, pixels, jump=False):
        # timed, not counted in frames: a slow frame just skips ahead, it never drags on
        total, view = self.get_sizes()
        if self.job is None:
            self.position = self.get_position()
        self.target = max(0, min(pixels, total - view))
        self.start, self.began = self.position, time.perf_counter()
        distance = abs(self.target - self.start)
        self.duration = min(0.45, 0.16 + distance / 12000)    # longer trips take a bit longer
        self.jumping = jump
        if self.job is None:
            self.step()

    def step(self):
        done = min(1, (time.perf_counter() - self.began) / max(self.duration, 0.001))
        eased = 1 - (1 - done) ** 3          # fast then slow
        self.position = self.start + (self.target - self.start) * eased
        self.move()
        if done >= 1:
            self.job = None
            self.jumping = False
            return
        self.job = self.canvas.after(8, self.step)    # a little gap: Windows gets a breather too

    def move(self):
        total, _ = self.get_sizes()
        self.real_yview("moveto", self.position / total)
        repaint_now(self.canvas)

    def stop(self):
        if self.job is not None:
            self.canvas.after_cancel(self.job)
            self.job = None
        self.jumping = False

    def jump_now(self, pixels):
        # straight there, no gliding (a page that isn't on screen yet)
        self.stop()
        total, _ = self.get_sizes()
        self.target = self.position = pixels
        self.real_yview("moveto", pixels / total)


class GrowArea:
    # A strip of the page whose contents get swapped (toggles, inventory sections).
    # Its height glides from the old size to the new one instead of jumping.

    DURATION = 0.22          # seconds

    def __init__(self, parent, **pack_options):
        self.clip = tk.Frame(parent, bg=get_background(parent), height=1, bd=0, highlightthickness=0)
        self.clip.pack(**(pack_options or {"fill": "x"}))
        self.clip.pack_propagate(False)
        self.inner = None
        self.job = None

    def show(self, build):
        # build(frame) fills a new frame; it replaces the old one with a glide
        new = ctk.CTkFrame(self.clip, fg_color="transparent", height=1)   # empty: 1px, not 200
        new.place(x=0, y=0, relwidth=1)
        if self.inner is not None:
            new.lower(self.inner)            # hidden under the old contents while it's built
        build(new)
        new.update()                         # sized fully (some parts size themselves a moment later)
        old, self.inner = self.inner, new
        start = self.clip.winfo_height() if old is not None else 0
        end = new.winfo_reqheight()
        new.bind("<Configure>", self.follow, add="+")
        if old is None or not self.clip.winfo_ismapped():
            # first time, or not on screen: no glide
            if old is not None:
                old.destroy()
            self.set_height(end)
            return
        if end >= start:
            old.destroy()                    # growing: new contents show while it opens up
        self.glide(start, end, old if end < start else None)

    def glide(self, start, end, old):
        if self.job is not None:
            self.clip.after_cancel(self.job)
        began = time.time()

        def step():
            done = min(1, (time.time() - began) / self.DURATION)
            eased = 1 - (1 - done) ** 3      # fast then slow
            self.set_height(start + (end - start) * eased)
            if done < 1:
                self.job = self.clip.after(12, step)
                return
            self.job = None
            if old is not None and old.winfo_exists():
                old.destroy()
            self.follow()
        step()

    def set_height(self, height):
        self.clip.configure(height=max(1, round(height)))

    def follow(self, event=None):
        # contents changed size on their own (window resized): keep fitting them
        if self.job is None and self.inner is not None and self.inner.winfo_exists():
            self.set_height(self.inner.winfo_reqheight())


class DrawnPanel(tk.Canvas):
    # draw(panel, width) draws everything with the helpers below and returns the height.

    def __init__(self, parent, app, draw):
        self.scale = ctk.ScalingTracker.get_widget_scaling(parent)
        # width=1: the panel never asks for width (that fed back into the layout), it fills what it gets
        super().__init__(parent, bg=get_background(parent), highlightthickness=0, bd=0, height=1, width=1)
        self.app = app
        self.draw_function = draw
        self.drawn_width = None
        self.regions = []              # hover boxes: (left, top, right, bottom, item, build)
        self.links = []                # click boxes: (left, top, right, bottom, command)
        self.hover_index = None
        self.hover_photos = {}
        self.bind("<Configure>", self.on_resize)
        self.bind("<Motion>", self.on_motion)
        self.bind("<Leave>", lambda event: self.app.tooltip.hover_close())
        self.bind("<Button-1>", self.on_click)

    def px(self, value):
        return round(value * self.scale)

    def redraw(self, width):
        self.drawn_width = width
        self.app.tooltip.close() if self.app.tooltip.tile and self.app.tooltip.tile[0] is self else None
        self.delete("all")
        self.regions = []
        self.links = []
        self.hover_id = self.create_image(0, 0, anchor="nw", state="hidden")
        height = self.draw_function(self, width)
        self.configure(height=max(1, height))

    def on_resize(self, event):
        if event.width > 1 and event.width != self.drawn_width:
            self.redraw(event.width)

    def draw_now(self, width):
        # first draw with a guessed width, so the page has the right height straight away
        self.redraw(max(width, 200))

    # --- drawing helpers (all positions in real pixels; use px() for sizes) ---

    def text(self, x, y, text, color=None, size=13, bold=False, anchor="w"):
        # Draws text and returns its width.
        font = get_font(self.px(size), bold)
        self.create_text(x, y, text=text, fill=color or TEXT, font=font, anchor=anchor)
        return font.measure(text)

    def measure(self, text, size=13, bold=False):
        return get_font(self.px(size), bold).measure(text)

    def bar(self, x, y, width, height, fill, color):
        # rounded progress bar: grey track, coloured part on top
        width, height = max(1, round(width)), max(2, height)
        self.create_image(x, y, anchor="nw", image=get_bar_photo(width, height, BAR_BACKGROUND))
        filled = round(width * max(0, min(1, fill)))
        if filled > 0:
            self.create_image(x, y, anchor="nw", image=get_bar_photo(max(filled, height), height, color))

    def picture(self, x, y, image, size, anchor="nw"):
        self.create_image(x, y, anchor=anchor, image=get_photo(image, (size, size)))

    def box(self, left, top, right, bottom, color, radius=12):
        # rounded background (for cards drawn inside the panel)
        picture = rounded_tile(round(right - left), round(bottom - top), self.px(radius), color)
        self.create_image(left, top, anchor="nw",
                          image=get_photo(picture, picture.size, ("box", picture.size, color, radius)))

    def outlined_box(self, left, top, right, bottom, fill, outline, radius=10, thickness=1.5):
        # rounded box with a coloured border: a bigger rounded shape behind a smaller one
        width, height = round(right - left), round(bottom - top)
        edge = max(1, round(self.px(thickness)))
        # fill=None: just the ring, see-through inside (so the hover highlight shows)
        key = ("outlined", width, height, fill, outline, radius)
        if key not in ICON_PHOTOS:
            picture = rounded_tile(width, height, self.px(radius), outline).copy()
            inner = rounded_tile(width - 2 * edge, height - 2 * edge, max(1, self.px(radius) - edge), fill or "#000000")
            if fill:
                picture.alpha_composite(inner, (edge, edge))
            else:
                hole = Image.new("L", picture.size, 0)
                hole.paste(inner.getchannel("A"), (edge, edge))
                picture.putalpha(ImageChops.subtract(picture.getchannel("A"), hole))
            ICON_PHOTOS[key] = (picture, ImageTk.PhotoImage(picture))
        self.create_image(left, top, anchor="nw", image=ICON_PHOTOS[key][1])

    def hover_box(self, left, top, right, bottom, item, build=None):
        # hovering this area shows a tooltip (and a highlight behind it)
        self.regions.append((left, top, right, bottom, item, build))

    def link(self, left, top, right, bottom, command):
        # clicking this area runs command (e.g. "All skills" -> Skills page)
        self.links.append((left, top, right, bottom, command))

    def link_at(self, x, y):
        return next((command for left, top, right, bottom, command in self.links
                     if left <= x < right and top <= y < bottom), None)

    def on_click(self, event):
        command = self.link_at(event.x, event.y)
        if command:
            command()

    # --- hover ---

    def on_motion(self, event):
        if self.links:
            self.configure(cursor="hand2" if self.link_at(event.x, event.y) else "")
        index = next((i for i, (left, top, right, bottom, *_) in enumerate(self.regions)
                      if left <= event.x < right and top <= event.y < bottom), None)
        if index is None:
            self.app.tooltip.hover_close()
            return
        if index != self.hover_index:
            left, top, right, bottom, item, build = self.regions[index]
            self.app.tooltip.open_for_tile(self, index, item, build)
            self.show_hover(index)
        self.app.tooltip.follow_pointer()

    def show_hover(self, index):
        self.hover_index = index
        left, top, right, bottom = [round(value) for value in self.regions[index][:4]]
        size = (right - left, bottom - top)
        if size not in self.hover_photos:
            self.hover_photos[size] = ImageTk.PhotoImage(rounded_tile(*size, self.px(8), ROW_HOVER))
        self.itemconfigure(self.hover_id, image=self.hover_photos[size], state="normal")
        self.coords(self.hover_id, left, top)
        self.tag_lower(self.hover_id)

    def clear_hover(self):
        self.hover_index = None
        self.itemconfigure(self.hover_id, state="hidden")


# ---------- right-click copy ----------
# Labels and canvases can't be selected like a text box, so right-click gives
# "Copy" (the bit you clicked) and "Copy all" (everything in that box).

def canvas_texts(canvas):
    # every text on a canvas in reading order: top to bottom, then left to right,
    # with bits on the same line joined up
    pieces = []
    for item in canvas.find_all():
        if canvas.type(item) == "text" and canvas.itemcget(item, "state") != "hidden":
            text = canvas.itemcget(item, "text").strip()
            if text:
                left, top, right, bottom = canvas.bbox(item)
                pieces.append(((top + bottom) // 2, left, text))
    pieces.sort()
    lines, current, last_middle = [], [], None
    for middle, left, text in pieces:
        if last_middle is not None and abs(middle - last_middle) > 6:
            lines.append(" ".join(current))
            current = []
        current.append(text)
        last_middle = middle
    if current:
        lines.append(" ".join(current))
    return "\n".join(lines)


def text_at(canvas, x, y):
    # TileGrid: the hovered item's name; anything else: the text under the mouse
    if isinstance(canvas, TileGrid):
        index = canvas.tile_at(x, y)
        item = canvas.tiles[index].get("tooltip") if index is not None else None
        return remove_codes(item["name"]) if item else None
    for item in reversed(canvas.find_overlapping(x - 2, y - 2, x + 2, y + 2)):
        if canvas.type(item) == "text":
            return canvas.itemcget(item, "text").strip()
    return None


# ---------- 3D skin ----------

class SkinViewer(tk.Canvas):
    # The player's skin in 3D under the menu. Drag to turn it any way, double-click to reset.

    def __init__(self, parent, app):
        super().__init__(parent, bg=SIDEBAR, highlightthickness=0, bd=0, width=1, height=1, cursor="fleur")
        self.app = app
        self.model = None
        self.yaw, self.pitch = DEFAULT_YAW, DEFAULT_PITCH
        self.drag_from = None
        self.photo = None
        self.image_id = self.create_image(0, 0, anchor="center")
        self.bind("<Configure>", lambda event: self.draw())
        self.bind("<ButtonPress-1>", self.start_drag)
        self.bind("<B1-Motion>", self.drag)
        self.bind("<ButtonRelease-1>", self.stop_drag)
        self.bind("<Double-Button-1>", self.reset)

    def set_model(self, model):
        self.model = model
        self.yaw, self.pitch = DEFAULT_YAW, DEFAULT_PITCH
        self.draw()

    def draw(self, quick=False):
        # quick: while dragging, render without smoothing (about 3x faster)
        width, height = self.winfo_width(), self.winfo_height()
        size = min(height, width, 420)      # square picture: fits the sidebar's width too
        if self.model is None or size < 120:
            self.itemconfigure(self.image_id, image="")
            self.photo = None
            return
        picture = self.model.render(self.yaw, self.pitch, size, supersample=1 if quick else 2)
        self.photo = ImageTk.PhotoImage(picture)
        self.itemconfigure(self.image_id, image=self.photo)
        self.coords(self.image_id, width // 2, height // 2)

    def start_drag(self, event):
        self.drag_from = (event.x, event.y, self.yaw, self.pitch)

    def drag(self, event):
        if self.drag_from is None or self.model is None:
            return
        start_x, start_y, yaw, pitch = self.drag_from
        # left/right turns it round, up/down tips it (stops before it flips over)
        self.yaw = (yaw + (event.x - start_x) * 0.8) % 360
        self.pitch = max(-89, min(89, pitch + (event.y - start_y) * 0.6))
        self.draw(quick=True)

    def stop_drag(self, event):
        self.drag_from = None
        self.draw()                      # one smooth frame where you let go

    def reset(self, event=None):
        self.yaw, self.pitch = DEFAULT_YAW, DEFAULT_PITCH
        self.draw()


def install_copy_menu(app):
    menu = tk.Menu(app, tearoff=0, bg=CARD, fg="#ffffff", activebackground=ACCENT,
                   activeforeground="#ffffff", bd=0)

    def copy(text):
        app.clipboard_clear()
        app.clipboard_append(text)

    def show(event, one, everything):
        menu.configure(bg=CARD, fg=TEXT, activebackground=SELECTED, activeforeground=TEXT)
        menu.delete(0, "end")
        if one:
            menu.add_command(label=f"Copy  \u201c{one[:40]}{'...' if len(one) > 40 else ''}\u201d",
                             command=lambda: copy(one))
        if everything and everything != one:
            menu.add_command(label="Copy all", command=lambda: copy(everything))
        if one or everything:
            menu.tk_popup(event.x_root, event.y_root)

    def on_label(event):
        text = str(event.widget.cget("text")).strip()
        window = event.widget.winfo_toplevel()
        if window is not app:
            # inside a tooltip (e.g. networth): "Copy all" = the whole box, line by line
            rows = {}
            for child in all_children(window):
                if isinstance(child, tk.Label) and str(child.cget("text")).strip() and "Pinned" not in child.cget("text"):
                    rows.setdefault(child.winfo_rooty() // 6, []).append((child.winfo_rootx(), str(child.cget("text")).strip()))
            everything = "\n".join(" ".join(t for _, t in sorted(row)) for _, row in sorted(rows.items()))
        else:
            siblings = [child for child in event.widget.master.winfo_children()
                        if isinstance(child, tk.Label) and str(child.cget("text")).strip()]
            everything = " ".join(str(child.cget("text")).strip() for child in siblings)
        show(event, text, everything)

    def on_text(event):
        # the item tooltip is a read-only text box: copy the selection, or all of it
        widget = event.widget
        try:
            selected = widget.get("sel.first", "sel.last")
        except tk.TclError:
            selected = None
        show(event, selected, widget.get("1.0", "end-1c"))

    def on_canvas(event):
        canvas = event.widget
        if not isinstance(canvas, (DrawnPanel, TileGrid)) and not getattr(canvas, "copyable", False):
            return                       # CustomTkinter's own canvases (buttons etc.)
        everything = canvas_texts(canvas)
        if isinstance(canvas, TileGrid):
            everything = "\n".join(remove_codes(tile["tooltip"]["name"]) for tile in canvas.tiles
                                   if tile.get("tooltip"))
        show(event, text_at(canvas, event.x, event.y), everything)

    app.bind_class("Label", "<Button-3>", on_label, add="+")
    app.bind_class("Text", "<Button-3>", on_text, add="+")
    app.bind_class("Canvas", "<Button-3>", on_canvas, add="+")


def set_row_color(row, color):
    # hover highlight: the row and the light labels sitting straight on it
    row.configure(fg_color=color)
    background = get_background(row)
    for child in row.winfo_children():
        if isinstance(child, FastLabel) and child.follows_background:
            child.configure(bg=background)


# ---------- mouse back / forward buttons ----------
# Tk 8.6 ignores the side buttons, so we watch this app's own message queue for them
# (a hook on our thread only: it never sees other programs' input).
# Calling Tk from inside the hook crashes Python, so the hook only notes the click
# and a light timer picks it up.

WM_XBUTTONUP = 0x020C
WH_GETMESSAGE = 3
PM_REMOVE = 1
HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM) if WINDOWS else None


def quiet_scrollbars():
    # CTkScrollbar._draw ends with update_idletasks(): a full window layout on every
    # scroll change. Building the pages moved scrollbars ~50 times (~2.5 s of layouts);
    # Tk redraws by itself when idle, so that call is dropped
    original_draw = ctk.CTkScrollbar._draw

    def draw(self, no_color_updates=False):
        self._canvas.update_idletasks = lambda: None
        original_draw(self, no_color_updates)
    ctk.CTkScrollbar._draw = draw


quiet_scrollbars()


def install_mouse_buttons(app, on_back, on_forward):
    if not WINDOWS:
        # X11 hands Tk the side buttons as buttons 8 (back) and 9 (forward)
        def on_button(event):
            if event.num == 8:
                on_back()
            elif event.num == 9:
                on_forward()
        app.bind_all("<ButtonRelease>", on_button, add="+")
        return
    user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    user32.SetWindowsHookExW.restype = wintypes.HHOOK
    user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
    user32.CallNextHookEx.restype = ctypes.c_ssize_t
    user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]

    clicks = []      # buttons pressed since the last check: 1 = back, 2 = forward

    @HOOKPROC
    def hook(code, removing, message_pointer):
        if code == 0 and removing == PM_REMOVE:
            message = ctypes.cast(message_pointer, ctypes.POINTER(wintypes.MSG)).contents
            if message.message == WM_XBUTTONUP:
                clicks.append((message.wParam >> 16) & 0xFFFF)
        return user32.CallNextHookEx(None, code, removing, message_pointer)

    def check():
        while clicks:
            (on_back if clicks.pop(0) == 1 else on_forward)()
        app.after(80, check)

    handle = user32.SetWindowsHookExW(WH_GETMESSAGE, hook, None, kernel32.GetCurrentThreadId())
    app.mouse_button_hook = (hook, handle)     # kept alive: Windows calls it later
    check()


# ---------- player banner ----------

class PlayerBanner(tk.Canvas):
    # Top banner: pixel-art SkyBlock scene with the player's 3D head, name, profile and level.

    def __init__(self, parent, app):
        self.scale = ctk.ScalingTracker.get_widget_scaling(parent)
        self.background = get_background(parent)
        super().__init__(parent, bg=self.background, highlightthickness=0, bd=0,
                         height=self.px(BANNER_HEIGHT), width=1)
        self.app = app
        self.info = None          # (name, profile name, profile type, level xp)
        self.head = None          # 3D head picture, comes in later from the skin thread
        self.drawn = None
        self.photos = []          # tk images in use, kept alive
        self.bind("<Configure>", lambda event: self.redraw())
        # profile switcher: sits where the profile chip goes when there's more than one profile
        self.show_menu = False
        self.profile_menu = ctk.CTkOptionMenu(
            self, values=[""], command=app.on_profile_chosen, width=210, height=30,
            font=ctk.CTkFont(size=14, weight="bold"), bg_color=BANNER_MENU[0], text_color=BANNER_NAME,
            fg_color=BANNER_MENU[1], button_color=BANNER_MENU[2], button_hover_color=BANNER_MENU[3],
            dropdown_fg_color=CARD,
        )

    def px(self, value):
        return round(value * self.scale)

    def show(self, name, profile_name, profile_type, level_xp):
        self.info = (name, profile_name, profile_type, level_xp)
        self.redraw()

    def set_head(self, head):
        self.head = head
        self.redraw()

    def set_menu(self, show):
        self.show_menu = show
        self.redraw()

    def make_background(self, width, height):
        # scene blown up with NEAREST (crisp pixels)
        scene = skyblock_scene(THEME)
        factor = max(1, round(height / BANNER_SCENE_ROWS))
        base_width, base_height = -(-width // factor), -(-height // factor)
        # the island sits towards the right on wide banners, just past the text on narrow ones
        text_end = self.px(24 + 100 + 22 + 380)
        island_x = max(text_end + self.px(60), width - self.px(700))
        left = max(0, min(scene.width - base_width, ISLAND_LEFT - island_x // factor))
        top = max(0, scene.height - base_height)
        part = Image.new("RGB", (base_width, base_height), SCENES[THEME]["sky"][0][1])
        part.paste(scene.crop((left, top, left + base_width, scene.height)), (0, base_height - (scene.height - top)))
        picture = part.resize((base_width * factor, base_height * factor), Image.NEAREST)
        picture = picture.crop((picture.width - width, picture.height - height, picture.width, picture.height))

        # fade on the left so the text is easy to read
        fade = Image.new("L", (width, 1))
        for x in range(width):
            fade.putpixel((x, 0), round(225 * max(0.0, 1 - x / (width * 0.55)) ** 1.4))
        picture.paste(BANNER_FADE, (0, 0, width, height), fade.resize((width, height)))

        # rounded corners
        mask = Image.new("L", (width * 4, height * 4), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, width * 4 - 1, height * 4 - 1), self.px(16) * 4, fill=255)
        rgb = tuple(value // 256 for value in self.winfo_rgb(self.background))
        framed = Image.new("RGB", (width, height), rgb)
        framed.paste(picture, (0, 0), mask.resize((width, height), Image.LANCZOS))
        return framed

    def redraw(self):
        width, height = self.winfo_width(), self.px(BANNER_HEIGHT)
        if width < 50 or self.info is None:
            return
        key = (width, self.info, id(self.head), self.show_menu)
        if key == self.drawn:
            return
        self.drawn = key
        name, profile_name, profile_type, level_xp = self.info
        px = self.px
        self.delete("all")
        self.photos = [ImageTk.PhotoImage(self.make_background(width, height))]
        self.create_image(0, 0, anchor="nw", image=self.photos[0])

        # avatar: the player's head in a rounded box
        box = px(100)
        top = (height - box) // 2
        tile = rounded_tile(box, box, px(18), BANNER_TILE)
        self.photos.append(ImageTk.PhotoImage(tile))
        self.create_image(px(24), top, anchor="nw", image=self.photos[-1])
        if self.head is not None:
            self.photos.append(ImageTk.PhotoImage(self.head.resize((px(80), px(80)), Image.LANCZOS)))
            self.create_image(px(24) + box // 2, top + box // 2, image=self.photos[-1])

        # name, profile chip, level bar
        x = px(24) + box + px(22)
        self.create_text(x, top - px(4), text=name, anchor="nw", fill=BANNER_NAME,
                         font=("Roboto", -px(30), "bold"))
        if self.show_menu:
            self.create_window(x, top + px(40), anchor="nw", window=self.profile_menu)
        else:
            self.draw_chip(x, top, profile_name, profile_type)
        self.draw_level(x, top, level_xp)

    def draw_chip(self, x, top, profile_name, profile_type):
        # one profile: plain chip instead of a menu
        px = self.px
        chip_text = self.create_text(x + px(12), top + px(54), anchor="w", fill=BANNER_NAME,
                                     text=f"{profile_name}  \u00b7  {profile_type.title()}",
                                     font=("Roboto", -px(14), "bold"))
        left, chip_top, right, chip_bottom = self.bbox(chip_text)
        chip = rounded_tile(right - left + px(24), px(28), px(8), BANNER_CHIP)
        self.photos.append(ImageTk.PhotoImage(chip))
        self.create_image(x, top + px(40), anchor="nw", image=self.photos[-1])
        self.tag_raise(chip_text)

    def draw_level(self, x, top, level_xp):
        px = self.px
        if level_xp is not None:
            bar_width, bar_y = px(340), top + px(100)
            self.create_text(x, bar_y - px(6), anchor="sw", fill=LEVEL_COLOR,
                             text=f"SkyBlock Level {level_xp // 100}", font=("Roboto", -px(14), "bold"))
            self.create_text(x + bar_width, bar_y - px(6), anchor="se", fill=BANNER_SUBTEXT,
                             text=f"{level_xp % 100} / 100 XP", font=("Roboto", -px(12)))
            self.create_rectangle(x, bar_y, x + bar_width, bar_y + px(6), fill=BANNER_BAR, width=0)
            filled = round(bar_width * (level_xp % 100) / 100)
            if filled:
                self.create_rectangle(x, bar_y, x + filled, bar_y + px(6), fill=LEVEL_COLOR, width=0)


# ---------- networth donut ----------

DONUT_PICTURES = {}


def make_donut(values, colors, size, thickness):
    # ring split into coloured parts, drawn 4x bigger then shrunk: smooth edges
    key = (tuple(values), tuple(colors), size, thickness)
    if key not in DONUT_PICTURES:
        big = size * 4
        picture = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        draw = ImageDraw.Draw(picture)
        total = sum(values) or 1
        gap = 2.2 if len([value for value in values if value > 0]) > 1 else 0   # degrees between parts
        start = -90
        for value, color in zip(values, colors):
            sweep = value / total * 360
            if sweep - gap > 0.4:
                draw.pieslice((0, 0, big - 1, big - 1), start + gap / 2, start + sweep - gap / 2, fill=color)
            start += sweep
        hole = thickness * 4
        draw.ellipse((hole, hole, big - 1 - hole, big - 1 - hole), fill=(0, 0, 0, 0))
        DONUT_PICTURES[key] = picture.resize((size, size), Image.LANCZOS)
    return DONUT_PICTURES[key]


SKILL_ITEMS = {      # vanilla item drawn next to each skill
    "Farming": "wheat", "Mining": "diamond_pickaxe", "Combat": "diamond_sword",
    "Foraging": "oak_sapling", "Fishing": "fishing_rod", "Enchanting": "enchanting_table",
    "Alchemy": "brewing_stand", "Carpentry": "crafting_table", "Runecrafting": "magma_cream",
    "Social": "emerald", "Taming": "bone", "Hunting": "bow",
}
STAT_ITEMS = {"networth": "gold_ingot", "purse": "gold_nugget", "bank": "chest",
              "magical_power": "amethyst_shard"}


# start screen: see startscreen.py (own window + thread, so it animates smoothly)


class SkyblockApp(ctk.CTk):

    def __init__(self):
        super().__init__()
        ctk.set_default_color_theme("green")      # switches, toggles, buttons match the emerald accent
        self.configure(fg_color=BACKGROUND)

        self.title(APP_NAME)
        self.geometry("1100x760")       # size it goes back to when un-maximised
        self.minsize(860, 560)
        self.after(0, lambda: maximise(self))   # opens maximised (windowed full screen)

        self.profile_data = None      # filled in after a search
        self.profile_id = None        # profile on screen
        self.username = None
        self.item_icons = {}          # gear pictures, made during the search
        self.textures = TextureLoader()
        self.textures.defer_heads = True     # never wait on Mojang for a head
        self.tooltip = ItemTooltip(self)
        install_copy_menu(self)  # right-click copy everywhere
        install_mouse_buttons(self, self.go_back, self.go_forward)
        self.bind_all("<Escape>", lambda event: self.close_settings(), add="+")
        self.bind_all("<Shift-MouseWheel>", self.scroll_sideways, add="+")
        self.bind_all("<Shift-Button-4>", self.scroll_sideways, add="+")    # Linux wheel up
        self.bind_all("<Shift-Button-5>", self.scroll_sideways, add="+")    # Linux wheel down
        self.current_page = "Overview"
        self.back_pages = []           # pages to go back to (mouse back button)
        self.forward_pages = []        # pages to go forward to again
        self.menu_buttons = {}
        self.page_frames = {}          # sections already built, reused when switching
        self.page_frame = None         # the section being built right now
        self.result_id = 0             # bumps on every new result (stops old pre-builds)
        self.forge_prices = None       # bazaar + AH prices for the forge page, fetched on first visit
        self.forge_loading = False
        self.forge_error = None
        self.forge_icons = {}
        self.forge_page_index = 0
        self.forge_settings = {**FORGE_DEFAULTS, **load_settings().get("forge", {})}
        self.market_prices = None      # bazaar + lowest BINs for the craft and bits pages
        self.market_loading = False
        self.market_error = None
        self.market_icons = {}
        self.bits_page_index = 0
        self.bits_settings = {**BITS_DEFAULTS, **load_settings().get("bits", {})}
        self.craft_settings = {**CRAFT_DEFAULTS, **load_settings().get("craft", {})}
        self.craft_matches = []        # search results to pick from
        self.craft_message = None      # "no item called ..." under the search box
        self.slide_id = 0              # bumps on every page switch (stops old animations)
        self.visible_page = None       # the page on top right now
        self.resize_job = None         # pending "drag stopped" check
        self.freeze_label = None       # picture of the page shown while dragging
        self.skin_model = self.banner_head = None    # kept for rebuilding after a theme switch
        self.skyblock_data = None          # raw data of the player on screen, reused when switching
        self.profile_choices = {}          # menu text -> profile id

        self.build_sidebar()
        self.build_main_area()
        self.show_page(self.current_page)

        # start screen on top until everything's loaded
        # window starts see-through, so nothing shows before the start screen is up
        self.start_screen = None
        try:
            self.attributes("-alpha", 0.0)
        except tk.TclError:
            pass
        self.after(10, self.open_start_screen)

    def open_start_screen(self):
        self.update_idletasks()           # window needs its real size and position first
        self.start_screen = StartScreen(self, ctk.ScalingTracker.get_widget_scaling(self))
        self.bind("<Configure>", self.on_window_moved, add="+")
        self.after(15000, self.finish_startup)       # never stuck on it, whatever happens
        self.after(100, self.load_saved_search)  # last player on start
        self.wait_for_start_screen(time.time())

    def wait_for_start_screen(self, since):
        # fade in only once the start screen covers the window (max 2 s wait)
        ready = self.start_screen is None or self.start_screen.is_ready()
        if ready or time.time() - since > 2:
            self.fade_in()
        else:
            self.after(10, self.wait_for_start_screen, since)

    def on_window_moved(self, event):
        # start screen follows the app window if it's moved or resized while loading
        if event.widget is self and self.start_screen is not None:
            self.start_screen.move(self)

    def fade_in(self, step=0):
        # whole window goes from see-through to solid over ~0.3 s
        try:
            self.attributes("-alpha", min(1.0, step / 18))
        except tk.TclError:
            return                     # this system can't do see-through windows
        if step < 18:
            self.after(16, self.fade_in, step + 1)

    def finish_startup(self):
        if self.start_screen is not None:
            self.start_screen.close()
            self.start_screen = None

    def startup_status(self, text):
        if self.start_screen is not None:
            self.start_screen.set_status(text)

    # ================= layout =================

    def build_sidebar(self):
        sidebar = ctk.CTkFrame(self, width=190, corner_radius=0, fg_color=SIDEBAR,
                               border_width=0)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)   # keep it 190 wide
        self.sidebar = sidebar

        FastLabel(sidebar, text="").pack(pady=4)     # small gap above the menu

        # --- credit (Hypixel's texture licence: don't claim the art or imply endorsement) ---
        FastLabel(
            sidebar, text="Item textures © Hypixel Inc.\nNot affiliated with Hypixel",
            text_color=FAINT, font=ctk.CTkFont(size=10), justify="left", anchor="w",
        ).pack(side="bottom", fill="x", padx=16, pady=10)

        # --- 3D skin: fills the space between the menu and the credit line ---
        self.skin_viewer = SkinViewer(sidebar, self)
        self.skin_viewer.pack(side="bottom", fill="both", expand=True)
        self.skin_uuid = None

        # --- menu ---
        for group_title, pages in MENU:
            FastLabel(
                sidebar, text=group_title, text_color=FAINT,
                font=ctk.CTkFont(size=11, weight="bold"), anchor="w"
            ).pack(fill="x", padx=22, pady=(12, 3))

            for page_name, is_ready in pages:
                button = ctk.CTkButton(
                    sidebar,
                    text=page_name if is_ready else f"{page_name}  (soon)",
                    anchor="w",
                    height=36,
                    corner_radius=10,
                    font=ctk.CTkFont(size=14, weight="bold"),
                    fg_color="transparent",
                    hover_color=BUTTON_HOVER,
                    text_color=MUTED if is_ready else FAINT,
                    state="normal" if is_ready else "disabled",
                    # page=page_name remembers which page THIS button is for
                    command=lambda page=page_name: self.show_page(page),
                )
                button.pack(fill="x", padx=12, pady=1)
                self.menu_buttons[page_name] = button

    def build_main_area(self):
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(side="left", fill="both", expand=True)

        # top bar: name on the left, search in the middle, buttons on the right
        # (both sides share the spare room equally, so the search stays centred)
        header = ctk.CTkFrame(main, fg_color="transparent")
        header.pack(fill="x", padx=24, pady=(16, 4))
        header.grid_columnconfigure((0, 2), weight=1)
        self.page_title = FastLabel(
            header, text=APP_NAME, font=ctk.CTkFont(size=24, weight="bold")
        )
        self.page_title.grid(row=0, column=0, sticky="w")

        search_bar = ctk.CTkFrame(header, fg_color="transparent")
        search_bar.grid(row=0, column=1, padx=10)
        self.username_entry = ctk.CTkEntry(
            search_bar, placeholder_text="Search player...", height=38, width=300, corner_radius=10,
            fg_color=CARD, border_color=CARD_OUTLINE, border_width=1, text_color=TEXT,
            placeholder_text_color=FAINT, font=ctk.CTkFont(size=14),
        )
        self.username_entry.pack(side="left")
        # Pressing Enter does the same as clicking Search
        self.username_entry.bind("<Return>", lambda event: self.start_search())
        self.search_button = ctk.CTkButton(
            search_bar, text="Search", height=38, width=84, corner_radius=10, fg_color=ACCENT,
            hover_color=BLUE, text_color=ACCENT_TEXT, font=ctk.CTkFont(size=14, weight="bold"),
            command=self.start_search,
        )
        self.search_button.pack(side="left", padx=(8, 0))

        buttons = ctk.CTkFrame(header, fg_color="transparent")
        buttons.grid(row=0, column=2, sticky="e")
        # refresh: download everything again for the player on screen
        self.refresh_button = ctk.CTkButton(
            buttons, text="\u27f3  Refresh", width=100, height=34, command=self.refresh, corner_radius=10,
            fg_color=BUTTON, hover_color=BUTTON_HOVER, text_color=TEXT,
            border_width=1, border_color=CARD_OUTLINE,
        )                                  # packed once a player is loaded
        # settings: small gear, always in the top right corner
        self.settings_button = ctk.CTkButton(
            buttons, text="\u2699", width=36, height=34, font=ctk.CTkFont(size=17), corner_radius=10,
            command=lambda: self.show_page("Settings"),
            fg_color=BUTTON, hover_color=BUTTON_HOVER, text_color=TEXT,
            border_width=1, border_color=CARD_OUTLINE,
        )
        self.settings_button.pack(side="right", padx=(8, 0))
        # light / dark: sun shows in dark mode (click for light), moon in light mode
        self.theme_button = ctk.CTkButton(
            buttons, text="\u2600" if THEME == "dark" else "\u263e", width=36, height=34,
            font=ctk.CTkFont(family=SYMBOL_FONT, size=16), corner_radius=10,
            command=self.toggle_theme,
            fg_color=BUTTON, hover_color=BUTTON_HOVER, text_color=TEXT,
            border_width=1, border_color=CARD_OUTLINE,
        )
        self.theme_button.pack(side="right", padx=(12, 0))
        # status ("Updated 02:44", "Searching...") on a small line under the search
        self.status_label = FastLabel(header, text="", text_color=MUTED, font=ctk.CTkFont(size=12))
        self.status_label.grid(row=1, column=0, columnspan=3)
        self.player_banner = PlayerBanner(main, self)      # packed once a player is loaded
        self.profile_menu = self.player_banner.profile_menu

        # Each section gets its own scrolling area, stacked in here.
        # Switching just swaps which one is on top, so nothing is redrawn.
        self.pages_holder = ctk.CTkFrame(main, fg_color="transparent")
        self.pages_holder.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        # resizing: only the visible page follows, and only once dragging stops
        self.pages_holder.bind("<Configure>", self.on_resize)

    # ================= light / dark =================

    def toggle_theme(self):
        self.set_theme("light" if THEME == "dark" else "dark")

    def set_theme(self, name):
        if name == THEME:
            return
        settings = load_settings()
        settings["theme"] = name
        try:
            save_settings(settings)
        except OSError:
            pass                           # can't save: switches anyway, just not remembered
        cover = self.cover_window()
        # old widgets go first: recolouring them for the new theme would be wasted work
        self.tooltip.close()
        typed = self.username_entry.get()
        status = self.status_label.cget("text")
        for child in self.winfo_children():
            if isinstance(child, (ctk.CTkFrame, tk.Frame)):
                child.destroy()
        # CustomTkinter hides and re-shows the whole window to recolour the title bar:
        # that was the "closes and reopens" flash, so the title bar is done here instead
        self._deactivate_windows_window_header_manipulation = True
        apply_theme(name)
        self._deactivate_windows_window_header_manipulation = False
        self.set_title_bar(name)
        self.rebuild_window(typed, status)
        self.fade_cover(cover)

    def set_title_bar(self, name):
        if not WINDOWS:
            return
        try:
            window = ctypes.windll.user32.GetParent(self.winfo_id())
            dark = ctypes.c_int(1 if name == "dark" else 0)
            for attribute in (20, 19):         # dark title bar (19 on older Windows 10)
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(window, attribute, ctypes.byref(dark),
                                                              ctypes.sizeof(dark)) == 0:
                    break
            # Windows only repaints the title bar when it's told it changed focus
            active = ctypes.windll.user32.GetForegroundWindow() == window
            ctypes.windll.user32.SendMessageW(window, 0x0086, not active, 0)    # WM_NCACTIVATE
            ctypes.windll.user32.SendMessageW(window, 0x0086, active, 0)
        except (OSError, AttributeError):
            pass

    def cover_window(self):
        # see-through-able window on top showing the app as it looks now
        picture = grab_widget(self)
        if picture is None:
            return None
        cover = tk.Toplevel(self)
        cover.overrideredirect(True)
        cover.geometry(f"{picture.width}x{picture.height}+{self.winfo_rootx()}+{self.winfo_rooty()}")
        cover.photo = ImageTk.PhotoImage(picture)
        tk.Label(cover, image=cover.photo, bd=0, highlightthickness=0).pack()
        cover.update()                         # on screen before anything changes under it
        return cover

    def fade_cover(self, cover, step=0, steps=14):
        # old look fades out over the new one (~0.23 s)
        if cover is None or not cover.winfo_exists():
            return
        if step >= steps:
            cover.destroy()
            return
        try:
            cover.attributes("-alpha", 1 - (step / steps) ** 2)
        except tk.TclError:
            cover.destroy()                    # no see-through windows here: just swap
            return
        self.after(16, self.fade_cover, cover, step + 1, steps)

    def rebuild_window(self, typed, status):
        # every colour is fixed when a widget is made, so the window is built again
        # from the data already in memory (no downloading)
        self.quiet_rebuild = True              # no slide-in while the window is rebuilt
        self.prebuild_delay = 600              # other pages wait until the fade is over
        self.configure(fg_color=BACKGROUND)
        self.menu_buttons = {}
        self.page_frames = {}
        self.page_frame = None
        self.visible_page = None
        self.freeze_label = None
        self.slide_id += 1
        self.build_sidebar()
        self.build_main_area()
        self.username_entry.insert(0, typed)
        if self.profile_data is None:
            self.show_page(self.current_page, from_history=True)
            self.status_label.configure(text=status)
            self.finish_theme_switch()
            return
        page = self.current_page
        skin_uuid, model, head = self.skin_uuid, self.skin_model, self.banner_head
        self.show_result(self.username, ("ok", (self.profile_data, self.item_icons,
                                                self.skyblock_data, self.profile_id)), status)
        self.skin_uuid, self.skin_model, self.banner_head = skin_uuid, model, head
        self.skin_viewer.set_model(model)
        self.player_banner.set_head(head)
        if page != self.current_page:
            self.show_page(page, from_history=True)
        self.finish_theme_switch()

    def finish_theme_switch(self):
        self.update_idletasks()                # new window fully laid out under the cover
        self.quiet_rebuild = False
        self.prebuild_delay = 150

    # ================= search =================

    def start_search(self):
        username = self.username_entry.get().strip()
        if not username:
            self.status_label.configure(text="Please enter a username.")
            return

        self.search_button.configure(state="disabled")
        self.status_label.configure(text=f"Searching for {username}...")

        # The API calls take a few seconds. Running them on a separate thread
        # stops the window from freezing while we wait.
        threading.Thread(target=self.search, args=(username,), daemon=True).start()

    def refresh(self):
        if self.username is None or self.search_button.cget("state") == "disabled":
            return                         # nothing loaded, or already loading
        self.search_button.configure(state="disabled")
        self.refresh_button.configure(state="disabled", text="Refreshing...")
        self.status_label.configure(text="")
        threading.Thread(target=self.search, args=(self.username, None, self.profile_id),
                         daemon=True).start()

    def search(self, username, saved=None, profile_id=None):
        # Runs on the background thread: no window changes allowed in here
        # saved: a saved lookup to show first (app start), then refresh it
        # profile_id: keep showing this profile (refresh after switching), None = selected one
        age = None
        profile_id = profile_id or get_profile_choice(username)  # last profile picked for them
        if saved is not None:
            age = get_saved_age_text(saved.get("saved_at"))
            result = self.build_result(saved["data"], profile_id)
            self.after(0, self.show_result, username, result, f"Saved data ({age}) · refreshing...")

        try:
            skyblock_data = load_skyblock_data(username)
            # same player still on screen: stay on whatever profile they switched to
            if profile_id is None and self.username and self.username.lower() == username.lower():
                profile_id = self.profile_id
            result = self.build_result(skyblock_data, profile_id)
            if result[0] == "ok":
                try:
                    save_last_search(username, skyblock_data)
                except OSError:
                    pass   # can't save: the app still works, just no memory

        except InvalidUsernameError as error:
            result = ("error", str(error))
        except (RuntimeError, httpx.RequestError) as error:
            result = ("error", f"Couldn't load data: {error}")
        except Exception as error:
            result = ("error", f"Something went wrong: {error}")

        # refresh failed: keep the saved data on screen and say so
        if saved is not None and result[0] == "error":
            result = ("error", f"Showing saved data ({age}). {result[1]}")

        # Hand the result back to the main thread, which is allowed to update the window
        note = f"Updated {time.strftime('%H:%M')}" if result[0] == "ok" else ""
        self.after(0, self.show_result, username, result, note)

    def build_result(self, skyblock_data, profile_id=None):
        # raw API data -> ("ok", (profile_data, icons, skyblock_data, profile id)) or ("error", text)
        try:
            if profile_id:  # a profile picked in the menu
                selected_profile = find_profile(skyblock_data["profiles"], profile_id)
            else:
                selected_profile = get_selected_profile(skyblock_data["profiles"])

            if selected_profile is None:
                return ("error", "No selected SkyBlock profile found.")
            else:
                profile_data = get_profile_data(
                    selected_profile,
                    skyblock_data["uuid"],
                    skyblock_data["skills_resource"],
                    skyblock_data["prices"],
                    skyblock_data["items_info"],
                    skyblock_data["museum"],
                    skyblock_data["pet_numbers"],
                    skyblock_data.get("accessory_constants"),  # .get: old saves lack it
                )
                # Make the item pictures here too. Heads not in heads/ come back blank
                # and fill in after the page is up (fill_late_heads)
                self.textures.prepare(on_status=self.show_status_later)
                icons = {}
                gear = profile_data["armor_and_equipment"]
                for section in ("armor", "equipment"):
                    icons[section] = [self.textures.get_item_icon(item) for item in gear[section]]

                # pet heads (first time downloads them from NEU, then they're cached)
                pets = profile_data["pets"]
                all_pets = pets["pets"] + pets["more_pets"] + pets["missing_pets"]
                if pets["active"]:
                    all_pets.append(pets["active"])
                pet_keys = {(pet["type"], pet["rarity"], pet.get("skin")) for pet in all_pets}
                self.show_status_later("Loading pet pictures...")
                self.textures.prepare_pet_heads(pet_keys)
                icons["pets"] = {key: self.textures.get_pet_icon(*key) for key in pet_keys}

                # accessory pictures (owned ones from the item, missing ones from Hypixel's list)
                icons["accessories"] = {}
                accessories = profile_data["accessories"]
                if accessories:
                    for part in ("active", "inactive", "missing", "missing_upgrades"):
                        for entry in accessories[part]:
                            icons["accessories"][id(entry)] = self.textures.get_item_icon(entry)

                # inventory pictures, for normal and rift
                icons["inventory"] = {}
                for mode, grid in profile_data["inventory"].items():
                    if grid:
                        icons["inventory"][mode] = {
                            part: [self.textures.get_item_icon(item) for item in grid[part]]
                            for part in ("main", "hotbar")
                        }

                # storage pictures: ender chest, backpacks, vault, bags
                storage = profile_data["storage"]
                stored = [slot for page in storage["ender_chest"] for slot in page]
                for backpack in storage["backpacks"]:
                    stored += backpack["slots"] + [backpack["icon"]]
                for bag in storage["bags"]:
                    stored += bag["slots"]
                stored += (storage["personal_vault"] or []) + (storage["wardrobe"] or [])
                stored += [slot for page in storage["rift_ender_chest"] for slot in page]
                stored = [slot for slot in stored if slot["name"] != "Empty"]
                icons["storage"] = {id(slot): self.textures.get_item_icon(slot) for slot in stored}

                # sack items and the Inventory page's list come from Hypixel's item list
                items_info = skyblock_data["items_info"] or {}
                icons["sack_items"] = {sack["id"]: self.get_id_display(sack["id"], items_info)
                                       for sack in storage["sacks"]}
                icons["sacks"] = {item_id: self.get_id_icon(display)
                                  for item_id, display in icons["sack_items"].items()}
                icons["inventory_menu"] = {
                    item_id: self.get_id_icon(self.get_id_display(item_id, items_info))
                    for _, item_id in INVENTORY_SECTIONS
                }

                # slayer boss heads
            def head(texture):
                return self.textures.get_item_icon({
                    "item_model": None, "item_id": 397, "damage": 3, "leather_color": None,
                    "skin_url": f"http://textures.minecraft.net/texture/{texture}",
                })
            icons["slayer"] = {boss: head(texture) for boss, texture in SLAYER_HEADS.items()}
            def boss_head(kind, value):
                if kind == "entity":
                    # a mob texture: its head sits where a player skin's head is
                    data = self.textures.read_file(value, "textures", "png")
                    if data is None:
                        return None
                    return render_head(Image.open(io.BytesIO(data)))
                return head(value)
            bosses = [boss_head(*entry) for entry in DUNGEON_BOSS_HEADS]
            icons["dungeons"] = {"normal_floors": bosses, "master_floors": bosses[1:]}  # boss heads

            # vanilla item pictures for the skills and the overview's stat cards
            def model(name):
                try:
                    return self.textures.make_model_icon("minecraft:" + name, {"item_id": 0})
                except Exception:
                    return None             # pack missing: the card just has no picture
            icons["skills"] = {skill: model(name) for skill, name in SKILL_ITEMS.items()}
            icons["stats"] = {stat: model(name) for stat, name in STAT_ITEMS.items()}

            result = ("ok", (profile_data, icons, skyblock_data, selected_profile.get("profile_id")))

        except Exception as error:
            result = ("error", f"Something went wrong: {error}")
        return result

    def load_saved_search(self):
        # app start: show the last player straight away, then refresh
        saved = load_last_search()
        if saved is None:
            self.finish_startup()          # nothing saved: straight to the search screen
            return
        username = saved["username"]
        self.startup_status(f"Loading {username}...")
        self.username_entry.insert(0, username)
        self.search_button.configure(state="disabled")
        self.status_label.configure(text=f"Loading saved data for {username}...")
        threading.Thread(target=self.search, args=(username, saved), daemon=True).start()

    def load_skin(self, uuid):  # background thread
        # Mojang -> skin picture -> 3D model; no skin (offline etc.) just shows nothing
        try:
            url, slim = get_skin_info(uuid)
            skin = self.textures.load_skin(url) if url else None
            model = SkinModel(skin, slim) if skin else None
            head = render_head(skin, 128) if skin else None      # for the banner
        except Exception:
            model = head = None
        self.after(0, self.show_skin, uuid, model, head)

    def show_skin(self, uuid, model, head):
        if uuid == self.skin_uuid:
            self.skin_model, self.banner_head = model, head
            self.skin_viewer.set_model(model)
            self.player_banner.set_head(head)

    def update_profile_menu(self):
        # one line per profile: "Pomegranate · Normal", the one picked in-game gets a star
        profiles = get_player_profiles(self.skyblock_data["profiles"], self.skyblock_data["uuid"])
        profiles.sort(key=lambda profile: not profile["selected"])     # in-game one at the top
        self.profile_choices = {}
        current = None
        for profile in profiles:
            text = ("\u2605 " if profile["selected"] else "") + f"{profile['name']} · {profile['type']}"
            self.profile_choices[text] = profile["profile_id"]
            if profile["profile_id"] == self.profile_id:
                current = text
        if len(profiles) < 2:
            self.player_banner.set_menu(False)   # one profile: just the chip, nothing to switch to
            return
        self.profile_menu.configure(values=list(self.profile_choices))
        self.profile_menu.set(current or "")
        self.player_banner.set_menu(True)

    def on_profile_chosen(self, text):
        profile_id = self.profile_choices.get(text)
        if not profile_id or profile_id == self.profile_id or self.skyblock_data is None:
            return
        try:
            save_profile_choice(self.username, profile_id)  # open on it next time
        except OSError:
            pass   # can't save: still switches, just won't remember
        self.profile_menu.configure(state="disabled")
        self.search_button.configure(state="disabled")
        self.status_label.configure(text=f"Switching to {text.split(' · ')[0]}...")
        # the data's already downloaded: just rebuild the pages for the other profile
        threading.Thread(target=self.switch_profile,
                         args=(self.username, self.skyblock_data, profile_id), daemon=True).start()

    def switch_profile(self, username, skyblock_data, profile_id):  # background thread
        result = self.build_result(skyblock_data, profile_id)
        self.after(0, self.show_result, username, result)

    def show_status_later(self, text):
        # Safe to call from the background thread: the window updates on the main thread
        self.after(0, lambda: self.status_label.configure(text=text))

    def show_result(self, username, result, note=""):
        self.search_button.configure(state="normal")
        self.profile_menu.configure(state="normal")
        self.refresh_button.configure(state="normal", text="\u27f3  Refresh")
        status, data = result

        if status == "error":
            self.status_label.configure(text=data)
            if self.profile_data is None:
                self.finish_startup()      # nothing to show: reveal the error
            return

        self.status_label.configure(text=note)
        self.profile_data, self.item_icons, self.skyblock_data, self.profile_id = data
        self.username = username
        self.update_profile_menu()
        if self.skyblock_data["uuid"] != self.skin_uuid:      # new player: get their skin
            self.skin_uuid = self.skyblock_data["uuid"]
            self.skin_model = self.banner_head = None
            self.skin_viewer.set_model(None)
            self.player_banner.set_head(None)
            threading.Thread(target=self.load_skin, args=(self.skin_uuid,), daemon=True).start()

        overview = self.profile_data["overview"]
        self.refresh_button.pack(side="right", padx=(12, 0))
        self.player_banner.show(username, overview["profile_name"], overview["profile_type"],
                                overview["level_experience"])
        if not self.player_banner.winfo_ismapped():
            self.player_banner.pack(fill="x", padx=24, pady=(4, 10), before=self.pages_holder)
        self.clear_content()            # new player: old sections go
        self.result_id += 1
        self.show_page(self.current_page)
        self.finish_startup()  # first page is ready; the rest build behind the start screen

        # build the other sections in the background so their first click is instant too
        others = [name for name in self.get_page_builders() if name != self.current_page]
        self.after(getattr(self, "prebuild_delay", 150), self.prebuild_pages, others, self.result_id)
        threading.Thread(target=self.load_late_heads, daemon=True).start()

    def load_late_heads(self):  # background thread
        done = self.textures.load_late_heads()
        if done:
            self.after(0, self.fill_late_heads, done)

    def fill_late_heads(self, done):
        # paint each blank head in place: every tile already showing it updates too
        for blank, head in done:
            blank.paste(head)
            blank.info.pop("late", None)
            for key in LATE_PHOTOS.pop(id(blank), []):
                if key in ICON_PHOTOS:
                    picture, photo = ICON_PHOTOS[key]
                    picture = blank.resize(picture.size) if picture.size != blank.size else blank.copy()
                    photo.paste(picture)
                    ICON_PHOTOS[key] = (picture, photo)
            for label, size in LATE_LABELS.pop(id(blank), []):
                if label.winfo_exists():
                    label.configure(image=ctk.CTkImage(light_image=blank, dark_image=blank, size=size))

    # ================= pages =================

    def show_page(self, page_name, from_history=False):
        if not from_history and page_name != self.current_page:
            self.back_pages.append(self.current_page)
            self.forward_pages.clear()        # new path: nothing to go forward to
        self.current_page = page_name
        self.highlight_menu(page_name)
        self.tooltip.close()
        if page_name == "Settings":
            self.slide_in(self.build_settings_page())
            return
        if self.profile_data is None:
            self.clear_content()
            frame = self.new_page_frame()
            FastLabel(frame, text="Search for a player at the top to see their stats.",
                         text_color=MUTED).pack(pady=60)
            self.place_page(frame, x=0, y=0, width=self.get_page_width(), relheight=1)
            self.page_frames["(message)"] = frame
            self.slide_in(frame)
            return

        # build the section the first time (or reuse it); it slides in on top of the old one
        frame = self.build_page(page_name)
        if page_name in SCROLL_PAGES:
            self.jump_to_section(frame, page_name)
            if self.visible_page is not frame:
                self.slide_in(frame)
            return

        # start each section scrolled to the top
        frame.smooth.jump_now(0)
        self.slide_in(frame)

    def highlight_menu(self, page_name):
        for name, button in self.menu_buttons.items():
            if button.cget("state") == "disabled":
                continue
            chosen = name == page_name
            button.configure(fg_color=SELECTED if chosen else "transparent",
                             text_color=ACCENT if chosen else MUTED)

    def jump_to_section(self, frame, page_name):
        # scroll the long page so this section starts at the top
        frame.update_idletasks()
        canvas = frame._parent_canvas
        canvas.configure(scrollregion=canvas.bbox("all"))
        top = self.profile_sections[page_name]["frame"].winfo_y()
        if self.visible_page is frame:
            frame.smooth.glide_to(top, jump=True)
        else:
            frame.smooth.jump_now(top)          # it's about to slide in: start there

    def follow_scroll(self):
        # scrolling the long page lights up the section at the top in the menu
        frame = self.page_frames.get("(profile)")
        if frame is None or self.visible_page is not frame:
            return
        if frame.smooth.jumping:
            return                             # a menu click is moving it: keep that one lit
        canvas = frame._parent_canvas
        view_top = canvas.canvasy(0)
        line = view_top + 120 * ctk.ScalingTracker.get_widget_scaling(frame)
        built = [name for name in SCROLL_PAGES if self.profile_sections[name]["built"]]
        current = built[0] if built else self.current_page
        for name in built:
            if self.profile_sections[name]["frame"].winfo_y() <= line:
                current = name
        if built and view_top + canvas.winfo_height() >= frame.winfo_height() - 4:
            current = built[-1]                # scrolled to the bottom: the last one
        if current != self.current_page:
            self.current_page = current
            self.highlight_menu(current)

    def go_back(self):
        if self.back_pages:
            self.forward_pages.append(self.current_page)
            self.show_page(self.back_pages.pop(), from_history=True)

    def go_forward(self):
        if self.forward_pages:
            self.back_pages.append(self.current_page)
            self.show_page(self.forward_pages.pop(), from_history=True)

    def close_settings(self):
        # Esc or the red cross: back to where you were
        if self.current_page != "Settings":
            return
        if self.back_pages:
            self.go_back()
        else:
            self.show_page("Overview")

    def build_settings_page(self):
        # works with or without a player loaded; kept like the other pages
        if "Settings" in self.page_frames:
            return self.page_frames["Settings"]
        frame = self.new_page_frame()
        self.page_frame = frame
        top_row = ctk.CTkFrame(frame, fg_color="transparent")
        top_row.pack(fill="x", padx=10, pady=(14, 0))
        FastLabel(top_row, text="Settings", font=ctk.CTkFont(size=24, weight="bold")).pack(side="left")
        self.settings_close_button = ctk.CTkButton(
            top_row, text="\u2715", width=30, height=30, font=ctk.CTkFont(size=15, weight="bold"),
            fg_color="#c0392b", hover_color="#e04848", command=self.close_settings,
        )
        self.settings_close_button.pack(side="right")
        card = self.add_card("Appearance")
        switch = ctk.CTkSwitch(card, text="Dark mode", progress_color=ACCENT,
                               font=ctk.CTkFont(size=14, weight="bold"), text_color=TEXT,
                               command=lambda: self.set_theme("dark" if switch.get() else "light"))
        if THEME == "dark":
            switch.select()
        switch.pack(anchor="w", padx=16, pady=(0, 6))
        self.add_note(card, "Remembered for next time. The sun / moon button at the top does the same.")
        self.place_page(frame, x=OFFSCREEN_X, y=0, width=self.get_page_width(), relheight=1)
        self.page_frames["Settings"] = frame
        return frame

    def get_page_builders(self):
        return {
            "Overview": self.show_overview_page,
            "Accessories": self.show_accessories_page,
            "Pets": self.show_pets_page,
            "Inventory": self.show_inventory_page,
            "Dungeons": self.show_dungeons_page,
            "Slayer": self.show_slayer_page,
            "Forge": self.show_forge_page,
            "Craft": self.show_craft_page,
            "Bits": self.show_bits_page,
        }

    # ================= forge =================

    def show_forge_page(self):
        # forge profits as cards, like SkyHelper's /forgeprofits, filling the page width
        self.section_heading.configure(text="Forge Profits")
        self.forge_panel = DrawnPanel(self.page_frame, self, self.draw_forge)
        self.forge_panel.pack(fill="x")
        self.forge_panel.draw_now(self.get_page_width())
        if self.forge_prices is None or time.time() - self.forge_prices["fetched"] > FORGE_REFRESH_SECONDS:
            self.load_forge_prices()

    def load_forge_prices(self):
        if self.forge_loading:
            return
        self.forge_loading = True
        threading.Thread(target=self.fetch_forge_prices, daemon=True).start()

    def fetch_forge_prices(self):  # background thread
        try:
            prices = load_forge_prices()
            icons = self.make_forge_icons()
            error = None
        except (RuntimeError, httpx.RequestError, ValueError) as problem:
            prices, icons, error = None, {}, str(problem)
        self.after(0, self.forge_prices_loaded, prices, icons, error)

    def make_forge_icons(self):  # background thread
        items_info = (self.skyblock_data or {}).get("items_info") or {}
        icons, pets = {}, {}
        for recipe in load_recipes():
            pet = get_pet_parts(recipe["id"])
            if pet:
                pets[recipe["id"]] = (pet[0], pet[1], None)
        self.textures.prepare_pet_heads(set(pets.values()))
        for recipe in load_recipes():
            item_id = recipe["id"]
            try:
                if item_id in pets:
                    icons[item_id] = self.textures.get_pet_icon(*pets[item_id])
                elif item_id in items_info:
                    icons[item_id] = self.textures.get_item_icon(get_resource_display(items_info[item_id]))
            except Exception:
                icons[item_id] = None        # a broken picture should never stop the page
        return icons

    def forge_prices_loaded(self, prices, icons, error):
        self.forge_loading = False
        self.forge_error = error
        if prices is not None:
            self.forge_prices = prices
        self.forge_icons.update(icons)
        self.redraw_forge()
        threading.Thread(target=self.load_late_heads, daemon=True).start()   # heads not drawn yet

    def redraw_forge(self):
        panel = getattr(self, "forge_panel", None)
        if panel is not None and panel.winfo_exists():
            panel.redraw(panel.drawn_width or self.get_page_width())

    def set_forge_setting(self, key, value):
        self.forge_settings[key] = value
        self.forge_page_index = 0
        settings = load_settings()
        settings["forge"] = self.forge_settings
        try:
            save_settings(settings)
        except OSError:
            pass                           # can't save: still changes, just not remembered
        self.redraw_forge()

    def turn_forge_page(self, step):
        self.forge_page_index += step
        self.redraw_forge()

    def get_forge_rows(self):
        profile = find_profile(self.skyblock_data["profiles"], self.profile_id)
        member = (profile or {}).get("members", {}).get(self.skyblock_data["uuid"], {})
        overview = self.profile_data["overview"]
        player = get_player_forge_info(member, self.forge_prices["collections"],
                                       overview["purse"], overview["bank"])
        rows = get_forge_profits(player, self.forge_prices, self.forge_settings,
                                 self.skyblock_data.get("items_info"))
        return player, rows

    def draw_forge(self, panel, width):
        px = panel.px
        left, right = px(8), width - px(8)
        if self.forge_prices is None:
            # first visit: prices still on their way (or they failed)
            panel.outlined_box(left, 0, right, px(90), CARD, CARD_OUTLINE, radius=14, thickness=1)
            if self.forge_error and not self.forge_loading:
                panel.text(left + px(22), px(32), "Couldn't load prices: " + self.forge_error, RED)
                link_width = panel.text(left + px(22), px(62), "Try again  \u203a", ACCENT, bold=True)
                panel.link(left + px(16), px(48), left + px(28) + link_width, px(76), self.load_forge_prices)
            else:
                panel.text(left + px(22), px(45), "Loading bazaar and auction prices...", MUTED)
            return px(98)

        player, rows = self.get_forge_rows()
        shown, notes = filter_and_sort(rows, self.forge_settings)
        top = self.draw_forge_header(panel, left, right, player, rows, shown, notes)
        top = self.draw_forge_controls(panel, left, right, top, player)
        top = self.draw_forge_cards(panel, left, right, top, shown)
        return top + px(8)

    def draw_forge_header(self, panel, left, right, player, rows, shown, notes):
        px = panel.px
        forges = get_forge_count(player, self.forge_settings)
        overview = self.profile_data["overview"]
        sellable = len([row for row in rows if row["profit"] is not None])
        lines = [("Showing ", MUTED), (f"{len(shown)}", TEXT), (" out of ", MUTED), (f"{sellable}", TEXT),
                 (" items:", MUTED)]
        height = px(132) + len(notes) * px(22)
        panel.outlined_box(left, 0, right, height, CARD, CARD_OUTLINE, radius=14, thickness=1)
        x = left + px(22)
        panel.text(x, px(30), f"{self.username}'s Forge Profits on {overview['profile_name']}", ACCENT,
                   size=18, bold=True)
        speed = round(player["speedup"] * 100)
        info = (f"Quick Forge: {player['quick_forge']} (-{speed}% Forge Time)    "
                f"HOTM: {player['hotm']}    Balance: {format_money(player['balance'])}")
        panel.text(x, px(60), info, TEXT, size=14)
        for text, colour in lines:
            x += panel.text(x, px(92), text, colour, size=14, bold=colour == TEXT)
        for index, (label, text) in enumerate(notes):
            if label == "Coins" and self.forge_settings["budget"] is not None:
                budget = self.forge_settings["budget"]
                plural = "forge" if forges == 1 else "forges"
                text += f" ({format_money(budget)} over {forges} {plural} = {format_money(budget / forges)} each)"
            y = px(118) + index * px(22)
            label_width = panel.text(left + px(26), y, f"\u2022 {label}: ", TEXT, size=13, bold=True)
            panel.text(left + px(26) + label_width, y, text, MUTED, size=13)

        # prices age + refresh, top right
        fetched = time.strftime("%H:%M", time.localtime(self.forge_prices["fetched"]))
        refresh = "Refreshing..." if self.forge_loading else "Refresh prices  \u203a"
        link_width = panel.text(right - px(22), px(30), refresh, ACCENT, size=13, bold=True, anchor="e")
        if not self.forge_loading:
            panel.link(right - px(30) - link_width, px(16), right - px(14), px(44), self.load_forge_prices)
        panel.text(right - px(22), px(56), f"Prices from {fetched}", MUTED, size=12, anchor="e")
        return height + px(16)

    def draw_forge_controls(self, panel, left, right, top, player):
        # every option as a row of chips: click one to switch
        px = panel.px
        settings = self.forge_settings
        forge_chips = [(f"Mine ({player['slots']})", settings["forges"] is None,
                        lambda: self.set_forge_setting("forges", None))]
        for count in range(1, 8):
            forge_chips.append((str(count), settings["forges"] == count,
                                lambda count=count: self.set_forge_setting("forges", count)))
        rows = [("Forges", forge_chips)] + [(label, [(text, settings[key] == value, lambda key=key, value=value: self.set_forge_setting(key, value))
                         for value, text in choices])
                for label, key, choices in FORGE_CHOICES]
        rows.append(("Options", [(text, settings[key], lambda key=key: self.set_forge_setting(key, not settings[key]))
                                 for key, text in FORGE_TOGGLES]))
        chip_height, gap = px(28), px(8)
        label_width = px(130)

        # lay the chips out first (they wrap on narrow windows), then draw the card round them;
        # the budget row goes first, drawn after the card
        placed = []
        budget_y = top + px(18)
        y = budget_y + chip_height + gap + px(4)
        for label, chips in rows:
            x = left + px(22) + label_width
            placed.append(("label", left + px(22), y, label, None, None))
            for text, chosen, command in chips:
                chip_width = panel.measure(text, 13, True) + px(24)
                if x + chip_width > right - px(22) and x > left + px(22) + label_width:
                    x = left + px(22) + label_width
                    y += chip_height + gap
                placed.append(("chip", x, y, text, chosen, command))
                x += chip_width + gap
            y += chip_height + gap + px(4)
        bottom = y + px(10)

        panel.outlined_box(left, top, right, bottom, CARD, CARD_OUTLINE, radius=14, thickness=1)
        self.draw_forge_budget(panel, left + px(22), left + px(22) + label_width, budget_y, chip_height)
        for kind, x, y, text, chosen, command in placed:
            if kind == "label":
                panel.text(x, y + chip_height / 2, text, MUTED, size=13, bold=True)
                continue
            chip_width = panel.measure(text, 13, True) + px(24)
            panel.box(x, y, x + chip_width, y + chip_height, SELECTED if chosen else BUTTON, radius=8)
            panel.text(x + chip_width / 2, y + chip_height / 2, text, ACCENT if chosen else MUTED,
                       size=13, bold=True, anchor="center")
            panel.link(x, y, x + chip_width, y + chip_height, command)
        return bottom + px(16)

    def draw_forge_budget(self, panel, label_x, x, y, height):
        # how much the player wants to put in: typed in, never guessed from their purse + bank
        px = panel.px
        panel.text(label_x, y + height / 2, "Budget", MUTED, size=13, bold=True)
        entry = getattr(panel, "budget_entry", None)
        if entry is None:          # made once per panel; every redraw just places it again
            entry = tk.Entry(panel, bg=BUTTON, fg=TEXT, insertbackground=TEXT, relief="flat",
                             font=get_font(px(13), True), highlightthickness=1,
                             highlightbackground=CARD_OUTLINE, highlightcolor=ACCENT)
            budget = self.forge_settings["budget"]
            if budget is not None:
                entry.insert(0, format_money(budget))
            entry.bind("<Return>", lambda event: self.set_forge_budget(entry.get()))
            panel.budget_entry = entry
        entry_width = px(150)
        panel.create_window(x, y, anchor="nw", window=entry, width=entry_width, height=height)
        x += entry_width + px(8)
        for text, command in (("Set", lambda: self.set_forge_budget(entry.get())),
                              ("Clear", lambda: self.set_forge_budget(""))):
            chip_width = panel.measure(text, 13, True) + px(24)
            panel.box(x, y, x + chip_width, y + height, BUTTON, radius=8)
            panel.text(x + chip_width / 2, y + height / 2, text, ACCENT if text == "Set" else MUTED,
                       size=13, bold=True, anchor="center")
            panel.link(x, y, x + chip_width, y + height, command)
            x += chip_width + px(8)
        if getattr(self, "forge_budget_error", False):
            hint, colour = "Type an amount like 350m or 1.2b", RED
        else:
            balance = self.profile_data["overview"]
            total = (balance["purse"] or 0) + (balance["bank"] or 0)
            hint, colour = f"e.g. 350m or 1.2b  \u00b7  purse + bank: {format_money(total)}", MUTED
        panel.text(x + px(4), y + height / 2, hint, colour, size=12)

    def set_forge_budget(self, text):
        # empty = no budget (nothing hidden for cost)
        self.forge_budget_error = False
        entry = getattr(self.forge_panel, "budget_entry", None)
        if text.strip() == "":
            if entry is not None:
                entry.delete(0, "end")
            self.set_forge_setting("budget", None)
            return
        amount = parse_coins(text)
        if amount is None:
            self.forge_budget_error = True
            self.redraw_forge()
            return
        if entry is not None:
            entry.delete(0, "end")
            entry.insert(0, format_money(amount))       # "350m" shown back as "350M"
        self.set_forge_setting("budget", amount)

    def draw_forge_cards(self, panel, left, right, top, shown):
        px = panel.px
        gap = px(16)
        inner = right - left
        columns = max(1, int((inner + gap) // (px(FORGE_CARD_WIDTH) + gap)))
        card_width = (inner - gap * (columns - 1)) / columns
        card_height = px(214)
        per_page = columns * FORGE_ROWS_PER_PAGE
        pages = max(1, -(-len(shown) // per_page))
        self.forge_page_index = max(0, min(self.forge_page_index, pages - 1))
        start = self.forge_page_index * per_page

        if not shown:
            panel.outlined_box(left, top, right, top + px(70), CARD, CARD_OUTLINE, radius=14, thickness=1)
            panel.text(left + px(22), top + px(35), "Nothing matches these options.", MUTED)
            return top + px(70)

        for index, row in enumerate(shown[start:start + per_page]):
            x = left + (index % columns) * (card_width + gap)
            y = top + (index // columns) * (card_height + gap)
            self.draw_forge_card(panel, x, y, card_width, card_height, row)
        used_rows = -(-min(per_page, len(shown) - start) // columns)
        top += used_rows * (card_height + gap)

        # pager: Previous / Page x of y / Next
        middle = (left + right) / 2
        panel.text(middle, top + px(16), f"Page {self.forge_page_index + 1} / {pages}", TEXT,
                   size=14, bold=True, anchor="center")
        if self.forge_page_index > 0:
            width = panel.text(left + px(8), top + px(16), "\u2039  Previous", ACCENT, size=14, bold=True)
            panel.link(left, top, left + px(16) + width, top + px(32), lambda: self.turn_forge_page(-1))
        if self.forge_page_index < pages - 1:
            width = panel.text(right - px(8), top + px(16), "Next  \u203a", ACCENT, size=14, bold=True, anchor="e")
            panel.link(right - px(16) - width, top, right, top + px(32), lambda: self.turn_forge_page(1))

        # credits: SkyCofl asks for a link wherever their prices are shown
        top += px(48)
        width = panel.text(middle, top, "AH prices and sales provided by SkyCofl", MUTED, size=12, anchor="center")
        panel.link(middle - width / 2, top - px(10), middle + width / 2, top + px(10),
                   lambda: webbrowser.open("https://sky.coflnet.com/data"))
        panel.text(middle, top + px(20), "Bazaar prices from Hypixel  \u00b7  Recipes from NotEnoughUpdates",
                   MUTED, size=12, anchor="center")
        return top + px(32)

    def draw_forge_card(self, panel, x, y, width, height, row):
        px = panel.px
        panel.outlined_box(x, y, x + width, y + height, CARD, CARD_OUTLINE, radius=14, thickness=1)
        colour = RARITY_COLORS.get(row["rarity"], TEXT)

        # picture + name (shortened if it doesn't fit)
        icon = self.forge_icons.get(row["id"])
        name_x = x + px(16)
        if icon is not None:
            panel.picture(x + px(16), y + px(28), icon, px(30), anchor="w")
            name_x += px(40)
        name = row["name"] + (f" x{row['count']:g}" if row["count"] > 1 else "")
        room = x + width - px(16) - name_x
        while len(name) > 4 and panel.measure(name, 14, True) > room:
            name = name[:-2].rstrip() + "\u2026"
            name = name.replace("\u2026\u2026", "\u2026")
        panel.text(name_x, y + px(28), name, colour, size=14, bold=True)

        def money(value):
            return format_money(value) if value is not None else "?"

        sales = f"{row['sales']:,}" if row["sales"] is not None else "?"
        lines = [
            ("Profit", money(row["profit"]), GREEN if row["profit"] >= 0 else RED),
            ("Cost", money(row["cost"]), TEXT),
            (f"Price ({row['sold_on']})", money(row["price"]), TEXT),
            ("Sales (7d)", sales, TEXT),
            ("Profit/Hour", money(row["profit_hour"]) if row["profit_hour"] >= 0 else "-" + money(-row["profit_hour"]),
             GREEN if row["profit_hour"] >= 0 else RED),
            ("Duration", format_duration(row["duration"]), TEXT),
        ]
        if row["hotm"]:
            lines.append(("HOTM", str(row["hotm"]), RED if row["problems"] else TEXT))
        if row["profit"] < 0:
            lines[0] = ("Loss", "-" + money(-row["profit"]), RED)
        for index, (label, value, value_colour) in enumerate(lines):
            line_y = y + px(62) + index * px(21)
            panel.text(x + px(16), line_y, label, MUTED, size=13)
            panel.text(x + width - px(16), line_y, value, value_colour, size=13, bold=True, anchor="e")
        panel.hover_box(x, y, x + width, y + height, self.get_forge_tooltip(row))

    def get_forge_tooltip(self, row):
        # Minecraft-style tooltip: materials, every sell option, tax, time, requirements
        def money(value):
            return format_money(value) if value is not None else "?"
        code = RARITY_CODES.get(row["rarity"], "§f")
        lore = ["§7Materials:"]
        for material in row["materials"]:
            where = {"bazaar": "Bazaar", "ah": "AH", "forged": "forge it", "coins": ""}.get(material["source"], "no price")
            colour = "§c" if material["source"] is None else "§6"
            lore.append(f" §f{material['count']:g}x {material['name']} §8- {colour}{money(material['total'])}"
                        + (f" §8({where})" if where else ""))
        if row["unpriced"]:
            lore.append("§cNo price for: " + ", ".join(row["unpriced"]) + " (counted as free)")
        lore += ["", f"§7Cost: §6{money(row['cost'])}", "§7Sell for:"]
        options = row["options"]
        for key, label in (("insta_sell", "Insta-sell"), ("sell_offer", "Sell offer"), ("lowest_bin", "Lowest BIN")):
            if options[key]:
                lore.append(f" §7{label}: §6{money(options[key])}")
        lore.append(f"§7Tax: §c-{money(row['tax'])}")
        sign = "§a" if row["profit"] >= 0 else "§c"
        lore.append(f"§7Profit: {sign}{money(row['profit'])}"
                    + (f" §8({row['profit_percent']:.1f}%)" if row["profit_percent"] is not None else ""))
        lore += ["", f"§7Duration: §f{format_duration(row['duration'])}"]
        if row["requires"]:
            lore.append(f"§7Requires: §f{row['requires']}")
        if row["problems"]:
            lore.append("§cYou still need: " + ", ".join(row["problems"]))
        return {"name": code + row["name"], "rarity": row["rarity"], "lore": lore}

    # ================= craft vs buy + bits (shared prices) =================

    def load_market_prices(self):
        if self.market_loading:
            return
        self.market_loading = True
        threading.Thread(target=self.fetch_market_prices, daemon=True).start()

    def fetch_market_prices(self):  # background thread
        try:
            prices = load_market_prices()
            icons = self.make_market_icons([entry["id"] for entry in load_bits_shop()])
            error = None
        except (RuntimeError, httpx.RequestError, ValueError) as problem:
            prices, icons, error = None, {}, str(problem)
        self.after(0, self.market_prices_loaded, prices, icons, error)

    def market_prices_loaded(self, prices, icons, error):
        self.market_loading = False
        self.market_error = error
        if prices is not None:
            self.market_prices = prices
        self.market_icons.update(icons)
        self.redraw_market()
        threading.Thread(target=self.load_late_heads, daemon=True).start()   # heads not drawn yet

    def redraw_market(self):
        for name in ("craft_panel", "bits_panel"):
            panel = getattr(self, name, None)
            if panel is not None and panel.winfo_exists():
                panel.redraw(panel.drawn_width or self.get_page_width())

    def make_market_icons(self, item_ids):
        # pictures for shop items and materials; books share the enchanted book picture
        items_info = (self.skyblock_data or {}).get("items_info") or {}
        icons = {}
        for item_id in item_ids:
            if item_id in self.market_icons:
                continue
            picture_id = get_bazaar_id(item_id)
            if ";" in item_id:
                picture_id = "ENCHANTED_BOOK"
            skin_url = get_skin_url(item_id)
            try:
                if picture_id in items_info:
                    display = get_resource_display(items_info[picture_id])
                    if skin_url and not display["skin_url"]:
                        display["skin_url"] = skin_url
                        display["item_model"] = None
                    icons[item_id] = self.textures.get_item_icon(display)
                elif skin_url:
                    # not in Hypixel's list (dyes, abicases): a head from NEU's skin
                    display = {"slot": "", "name": item_id, "rarity": "Common", "stars": 0, "master_stars": 0,
                               "item_id": 0, "damage": 0, "skin_url": skin_url, "leather_color": None,
                               "item_model": None, "lore": []}
                    icons[item_id] = self.textures.get_item_icon(display)
                else:
                    icons[item_id] = None
            except Exception:
                icons[item_id] = None        # a broken picture should never stop the page
        return icons

    def market_prices_old(self):
        prices = self.market_prices
        return prices is None or time.time() - prices["fetched"] > FORGE_REFRESH_SECONDS

    def save_market_setting(self, page, settings):
        saved = load_settings()
        saved[page] = settings
        try:
            save_settings(saved)
        except OSError:
            pass                           # can't save: still changes, just not remembered

    def draw_market_waiting(self, panel, left, right):
        # first visit: prices still on their way (or they failed)
        px = panel.px
        panel.outlined_box(left, 0, right, px(90), CARD, CARD_OUTLINE, radius=14, thickness=1)
        if self.market_error and not self.market_loading:
            panel.text(left + px(22), px(32), "Couldn't load prices: " + self.market_error, RED)
            link_width = panel.text(left + px(22), px(62), "Try again  ›", ACCENT, bold=True)
            panel.link(left + px(16), px(48), left + px(28) + link_width, px(76), self.load_market_prices)
        else:
            panel.text(left + px(22), px(45), "Loading bazaar and auction prices...", MUTED)
        return px(98)

    def draw_market_refresh(self, panel, right, top):
        # prices age + refresh link, top right of a header card
        px = panel.px
        fetched = time.strftime("%H:%M", time.localtime(self.market_prices["fetched"]))
        refresh = "Refreshing..." if self.market_loading else "Refresh prices  ›"
        link_width = panel.text(right - px(22), top + px(30), refresh, ACCENT, size=13, bold=True, anchor="e")
        if not self.market_loading:
            panel.link(right - px(30) - link_width, top + px(16), right - px(14), top + px(44),
                       self.load_market_prices)
        panel.text(right - px(22), top + px(56), f"Prices from {fetched}", MUTED, size=12, anchor="e")

    def draw_chip_rows(self, panel, left, right, top, rows, first_row_height=0):
        # option rows as chips inside one card: [(label, [(text, chosen, command)])]
        # first_row_height leaves room at the top for something drawn by the caller
        px = panel.px
        chip_height, gap = px(28), px(8)
        label_width = px(130)
        placed = []
        y = top + px(18) + first_row_height
        for label, chips in rows:
            x = left + px(22) + label_width
            placed.append(("label", left + px(22), y, label, None, None))
            for text, chosen, command in chips:
                chip_width = panel.measure(text, 13, True) + px(24)
                if x + chip_width > right - px(22) and x > left + px(22) + label_width:
                    x = left + px(22) + label_width
                    y += chip_height + gap
                placed.append(("chip", x, y, text, chosen, command))
                x += chip_width + gap
            y += chip_height + gap + px(4)
        bottom = y + px(10)
        panel.outlined_box(left, top, right, bottom, CARD, CARD_OUTLINE, radius=14, thickness=1)
        for kind, x, y, text, chosen, command in placed:
            if kind == "label":
                panel.text(x, y + chip_height / 2, text, MUTED, size=13, bold=True)
                continue
            chip_width = panel.measure(text, 13, True) + px(24)
            panel.box(x, y, x + chip_width, y + chip_height, SELECTED if chosen else BUTTON, radius=8)
            panel.text(x + chip_width / 2, y + chip_height / 2, text, ACCENT if chosen else MUTED,
                       size=13, bold=True, anchor="center")
            panel.link(x, y, x + chip_width, y + chip_height, command)
        return bottom

    def draw_market_credits(self, panel, left, right, top, recipes):
        px = panel.px
        middle = (left + right) / 2
        width = panel.text(middle, top, "AH prices provided by SkyCofl", MUTED, size=12, anchor="center")
        panel.link(middle - width / 2, top - px(10), middle + width / 2, top + px(10),
                   lambda: webbrowser.open("https://sky.coflnet.com/data"))
        source = "Bazaar prices from Hypixel"
        if recipes:
            source += "  ·  Recipes from NotEnoughUpdates"
        panel.text(middle, top + px(20), source, MUTED, size=12, anchor="center")
        return top + px(32)

    # ----- craft vs buy -----

    def show_craft_page(self):
        # look up one item: cheaper to craft it or to buy it?
        self.section_heading.configure(text="Craft or Buy")
        self.craft_panel = DrawnPanel(self.page_frame, self, self.draw_craft)
        self.craft_panel.pack(fill="x")
        self.craft_panel.draw_now(self.get_page_width())
        if self.market_prices_old():
            self.load_market_prices()

    def set_craft_setting(self, key, value):
        self.craft_settings[key] = value
        self.save_market_setting("craft", self.craft_settings)
        self.redraw_market()

    def craft_lookup(self, text):
        # Enter / Look up: one clear match opens it, several show as choices
        items_info = (self.skyblock_data or {}).get("items_info") or {}
        matches = search_items(text, items_info)
        self.craft_matches = []
        self.craft_message = None
        if text.strip() == "":
            self.craft_message = "Type an item name, like Terminator."
        elif not matches:
            self.craft_message = f"No craftable item called \"{text.strip()}\"."
        elif len(matches) == 1 or matches[0][1].lower() == text.strip().lower():
            self.pick_craft_item(matches[0][0])
            return
        else:
            self.craft_matches = matches
        self.redraw_market()

    def pick_craft_item(self, item_id):
        self.craft_matches = []
        self.craft_message = None
        entry = getattr(self.craft_panel, "craft_entry", None)
        if entry is not None:
            entry.delete(0, "end")
        self.set_craft_setting("item", item_id)

    def draw_craft(self, panel, width):
        px = panel.px
        left, right = px(8), width - px(8)
        if self.market_prices is None:
            return self.draw_market_waiting(panel, left, right)

        top = self.draw_craft_search(panel, left, right)
        settings = self.craft_settings
        rows = [
            ("Buy with", [(text, settings["buy"] == value, lambda value=value: self.set_craft_setting("buy", value))
                          for value, text in (("insta_buy", "Insta-buy"), ("buy_order", "Buy order"))]),
            ("Options", [("Craft parts myself", settings["chains"],
                          lambda: self.set_craft_setting("chains", not settings["chains"]))]),
        ]
        top = self.draw_chip_rows(panel, left, right, top, rows) + px(16)
        if settings["item"] is not None:
            items_info = (self.skyblock_data or {}).get("items_info") or {}
            result = compare_craft_and_buy(settings["item"], self.market_prices, settings, items_info)
            top = self.draw_craft_result(panel, left, right, top, result)
        return self.draw_market_credits(panel, left, right, top + px(24), True) + px(8)

    def draw_craft_search(self, panel, left, right):
        # search box + matches to pick from
        px = panel.px
        height = px(28)
        lines = 0
        if self.craft_matches:
            lines = 1
        if self.craft_message:
            lines = 1
        bottom = px(110) + lines * px(44)
        panel.outlined_box(left, 0, right, bottom, CARD, CARD_OUTLINE, radius=14, thickness=1)
        panel.text(left + px(22), px(30), "Is it cheaper to craft or to buy?", ACCENT, size=18, bold=True)
        self.draw_market_refresh(panel, right, 0)

        entry = getattr(panel, "craft_entry", None)
        if entry is None:          # made once per panel; every redraw just places it again
            entry = tk.Entry(panel, bg=BUTTON, fg=TEXT, insertbackground=TEXT, relief="flat",
                             font=get_font(px(13), True), highlightthickness=1,
                             highlightbackground=CARD_OUTLINE, highlightcolor=ACCENT)
            entry.bind("<Return>", lambda event: self.craft_lookup(entry.get()))
            panel.craft_entry = entry
        y = px(62)
        entry_width = px(280)
        panel.create_window(left + px(22), y, anchor="nw", window=entry, width=entry_width, height=height)
        x = left + px(22) + entry_width + px(8)
        chip_width = panel.measure("Look up", 13, True) + px(24)
        panel.box(x, y, x + chip_width, y + height, BUTTON, radius=8)
        panel.text(x + chip_width / 2, y + height / 2, "Look up", ACCENT, size=13, bold=True, anchor="center")
        panel.link(x, y, x + chip_width, y + height, lambda: self.craft_lookup(entry.get()))
        panel.text(x + chip_width + px(12), y + height / 2, "e.g. Terminator, Hyperion, Null Blade", MUTED, size=12)

        y += height + px(16)
        if self.craft_message:
            panel.text(left + px(22), y + height / 2, self.craft_message, RED, size=13)
        elif self.craft_matches:
            x = left + px(22) + panel.text(left + px(22), y + height / 2, "Did you mean:", MUTED, size=13) + px(10)
            for item_id, name in self.craft_matches:
                chip_width = panel.measure(name, 13, True) + px(24)
                if x + chip_width > right - px(22):
                    break                  # only what fits on one line
                panel.box(x, y, x + chip_width, y + height, BUTTON, radius=8)
                panel.text(x + chip_width / 2, y + height / 2, name, ACCENT, size=13, bold=True, anchor="center")
                panel.link(x, y, x + chip_width, y + height, lambda item_id=item_id: self.pick_craft_item(item_id))
                x += chip_width + px(8)
        return bottom + px(16)

    def draw_craft_result(self, panel, left, right, top, result):
        px = panel.px
        craft = result["craft"]

        def money(value):
            return format_money(value) if value is not None else "no price"

        # the materials as rows (parts made yourself are indented under what they're for)
        rows = []
        if craft is not None:
            self.add_craft_rows(rows, craft["materials"], 0)
        missing = []
        for row in rows:
            if row["id"] not in self.market_icons:
                missing.append(row["id"])
        if result["id"] not in self.market_icons:
            missing.append(result["id"])
        if missing:
            self.market_icons.update(self.make_market_icons(missing))
            threading.Thread(target=self.load_late_heads, daemon=True).start()   # heads not drawn yet

        row_height = px(30)
        height = px(150) + len(rows) * row_height + (px(40) if rows else px(10))
        if craft is not None and craft["unpriced"]:
            height += px(26)
        panel.outlined_box(left, top, right, top + height, CARD, CARD_OUTLINE, radius=14, thickness=1)

        # name + verdict
        x = left + px(22)
        icon = self.market_icons.get(result["id"])
        if icon is not None:
            panel.picture(x, top + px(32), icon, px(34), anchor="w")
            x += px(46)
        panel.text(x, top + px(32), result["name"], RARITY_COLORS.get(result["rarity"], TEXT), size=18, bold=True)
        if result["verdict"] == "craft" and result["difference"] is not None:
            verdict, colour = f"Craft it: saves {format_money(result['difference'])}", GREEN
        elif result["verdict"] == "craft":
            verdict, colour = "Craft it: nobody is selling one right now", GREEN
        elif result["verdict"] == "buy" and result["difference"] is not None:
            verdict, colour = f"Buy it: {format_money(-result['difference'])} cheaper than crafting", BLUE
        elif result["verdict"] == "buy":
            verdict, colour = "Buy it: no recipe to craft it", BLUE
        else:
            verdict, colour = "No prices for this item or its materials", RED
        panel.text(left + px(22), top + px(72), verdict, colour, size=16, bold=True)

        where = {"bazaar": "Bazaar", "ah": "Lowest BIN"}.get(result["buy_source"], "")
        buy_text = money(result["buy_price"]) + (f"  ({where})" if where else "")
        craft_text = money(craft["cost"]) if craft is not None else "no recipe"
        if craft is not None and craft["batch"] > 1:
            craft_text += f"  (recipe makes {craft['batch']}, this is per item)"
        if craft is not None and craft["how"] == "forge":
            craft_text += "  (forged)"
        label_width = px(110)
        panel.text(left + px(22), top + px(104), "Buy price", MUTED, size=13)
        panel.text(left + px(22) + label_width, top + px(104), buy_text, TEXT, size=13, bold=True)
        panel.text(left + px(22), top + px(128), "Craft cost", MUTED, size=13)
        panel.text(left + px(22) + label_width, top + px(128), craft_text, TEXT, size=13, bold=True)

        # materials table
        y = top + px(150)
        if rows:
            panel.text(left + px(22), y + px(14), "Materials", MUTED, size=13, bold=True)
            panel.text(right - px(22), y + px(14), "Total", MUTED, size=13, bold=True, anchor="e")
            panel.text(right - px(160), y + px(14), "Each", MUTED, size=13, bold=True, anchor="e")
            panel.text(right - px(300), y + px(14), "From", MUTED, size=13, bold=True, anchor="e")
            y += px(34)
        sources = {"bazaar": "Bazaar", "ah": "Lowest BIN", "craft": "Craft it", "forge": "Forge it", "coins": "Coins"}
        for row in rows:
            x = left + px(22) + row["depth"] * px(28)
            if row["depth"]:
                panel.text(x - px(16), y + row_height / 2, "└", FAINT, size=13)
            icon = self.market_icons.get(row["id"])
            if icon is not None:
                panel.picture(x, y + row_height / 2, icon, px(24), anchor="w")
            x += px(32)
            panel.text(x, y + row_height / 2, f"{row['count']:g}x {row['name']}", TEXT, size=13,
                       bold=row["depth"] == 0)
            source = sources.get(row["source"], "no price")
            panel.text(right - px(300), y + row_height / 2, source, RED if row["source"] is None else MUTED,
                       size=13, anchor="e")
            panel.text(right - px(160), y + row_height / 2, money(row["price"]), TEXT, size=13, anchor="e")
            panel.text(right - px(22), y + row_height / 2, money(row["total"]), GOLD, size=13, bold=True, anchor="e")
            y += row_height
        if craft is not None and craft["unpriced"]:
            panel.text(left + px(22), y + px(14), "No price for: " + ", ".join(craft["unpriced"])
                       + " (left out of the craft cost)", RED, size=13)
        return top + height

    def add_craft_rows(self, rows, materials, depth):
        # flattens the material tree: each part made yourself is followed by its own parts
        for material in materials:
            rows.append({**material, "depth": depth})
            if material["parts"] is not None:
                self.add_craft_rows(rows, material["parts"]["materials"], depth + 1)

    # ----- bits -----

    def show_bits_page(self):
        # coins per bit for everything Elizabeth sells, like SkyHelper's /bits
        self.section_heading.configure(text="Bits Shop")
        self.bits_panel = DrawnPanel(self.page_frame, self, self.draw_bits)
        self.bits_panel.pack(fill="x")
        self.bits_panel.draw_now(self.get_page_width())
        if self.market_prices_old():
            self.load_market_prices()

    def set_bits_setting(self, key, value):
        self.bits_settings[key] = value
        self.bits_page_index = 0
        self.save_market_setting("bits", self.bits_settings)
        self.redraw_market()

    def turn_bits_page(self, step):
        self.bits_page_index += step
        self.redraw_market()

    def draw_bits(self, panel, width):
        px = panel.px
        left, right = px(8), width - px(8)
        if self.market_prices is None:
            return self.draw_market_waiting(panel, left, right)

        items_info = (self.skyblock_data or {}).get("items_info") or {}
        rows = get_bits_rows(self.market_prices, self.bits_settings, items_info)
        shown, notes = filter_bits(rows, self.bits_settings)

        # header
        priced = len([row for row in rows if row["coins"] is not None])
        height = px(100) + len(notes) * px(22)
        panel.outlined_box(left, 0, right, height, CARD, CARD_OUTLINE, radius=14, thickness=1)
        panel.text(left + px(22), px(30), "Best things to buy with bits", ACCENT, size=18, bold=True)
        x = left + px(22)
        for text, colour in (("Showing ", MUTED), (str(len(shown)), TEXT), (" out of ", MUTED),
                             (str(priced), TEXT), (" items, sorted by what you get after tax", MUTED)):
            x += panel.text(x, px(64), text, colour, size=14, bold=colour == TEXT)
        for index, (label, text) in enumerate(notes):
            y = px(92) + index * px(22)
            label_width = panel.text(left + px(26), y, f"• {label}: ", TEXT, size=13, bold=True)
            panel.text(left + px(26) + label_width, y, text, MUTED, size=13)
        self.draw_market_refresh(panel, right, 0)
        top = height + px(16)

        # options
        settings = self.bits_settings
        choices = [
            ("Bazaar sale", "sell", (("insta_sell", "Insta-sell"), ("sell_offer", "Sell offer"))),
            ("Sort by", "sort", (("coins_per_bit", "Coins/bit"), ("profit", "Coins"),
                                 ("bits_up", "Bits ↑"), ("bits_down", "Bits ↓"))),
        ]
        option_rows = []
        for label, key, values in choices:
            chips = []
            for value, text in values:
                chips.append((text, settings[key] == value, lambda key=key, value=value: self.set_bits_setting(key, value)))
            option_rows.append((label, chips))
        ignore_chips = []
        for key, text in BITS_TOGGLES:
            ignore_chips.append((text, settings[key], lambda key=key: self.set_bits_setting(key, not settings[key])))
        option_rows.append(("Ignore", ignore_chips))
        top = self.draw_chip_rows(panel, left, right, top, option_rows) + px(16)

        # cards
        gap = px(16)
        inner = right - left
        columns = max(1, int((inner + gap) // (px(FORGE_CARD_WIDTH) + gap)))
        card_width = (inner - gap * (columns - 1)) / columns
        card_height = px(150)
        per_page = columns * FORGE_ROWS_PER_PAGE
        pages = max(1, -(-len(shown) // per_page))
        self.bits_page_index = max(0, min(self.bits_page_index, pages - 1))
        start = self.bits_page_index * per_page
        if not shown:
            panel.outlined_box(left, top, right, top + px(70), CARD, CARD_OUTLINE, radius=14, thickness=1)
            panel.text(left + px(22), top + px(35), "Nothing matches these options.", MUTED)
            return self.draw_market_credits(panel, left, right, top + px(100), False) + px(8)
        page_rows = shown[start:start + per_page]
        for index in range(len(page_rows)):
            x = left + (index % columns) * (card_width + gap)
            y = top + (index // columns) * (card_height + gap)
            self.draw_bits_card(panel, x, y, card_width, card_height, page_rows[index], start + index + 1)
        used_rows = -(-len(page_rows) // columns)
        top += used_rows * (card_height + gap)

        # pager
        middle = (left + right) / 2
        panel.text(middle, top + px(16), f"Page {self.bits_page_index + 1} / {pages}", TEXT,
                   size=14, bold=True, anchor="center")
        if self.bits_page_index > 0:
            width = panel.text(left + px(8), top + px(16), "‹  Previous", ACCENT, size=14, bold=True)
            panel.link(left, top, left + px(16) + width, top + px(32), lambda: self.turn_bits_page(-1))
        if self.bits_page_index < pages - 1:
            width = panel.text(right - px(8), top + px(16), "Next  ›", ACCENT, size=14, bold=True, anchor="e")
            panel.link(right - px(16) - width, top, right, top + px(32), lambda: self.turn_bits_page(1))
        return self.draw_market_credits(panel, left, right, top + px(48), True) + px(8)

    def draw_bits_card(self, panel, x, y, width, height, row, place):
        px = panel.px
        panel.outlined_box(x, y, x + width, y + height, CARD, CARD_OUTLINE, radius=14, thickness=1)
        colour = RARITY_COLORS.get(row["rarity"], TEXT)
        icon = self.market_icons.get(row["id"])
        name_x = x + px(16)
        if icon is not None:
            panel.picture(x + px(16), y + px(28), icon, px(30), anchor="w")
            name_x += px(40)
        name = f"{place}. {row['name']}"
        room = x + width - px(16) - name_x
        while len(name) > 4 and panel.measure(name, 14, True) > room:
            name = name[:-2].rstrip() + "…"
            name = name.replace("……", "…")
        panel.text(name_x, y + px(28), name, colour, size=14, bold=True)
        lines = [
            ("Coins/bit", f"{row['coins_per_bit']:,.1f}", GREEN),
            ("Bits", f"{row['bits']:,}", TEXT),
            (f"Price ({row['sold_on']})", format_money(row["price"]), TEXT),
            ("After tax", format_money(row["coins"]), TEXT),
        ]
        for index, (label, value, value_colour) in enumerate(lines):
            line_y = y + px(62) + index * px(21)
            panel.text(x + px(16), line_y, label, MUTED, size=13)
            panel.text(x + width - px(16), line_y, value, value_colour, size=13, bold=True, anchor="e")
        panel.hover_box(x, y, x + width, y + height, self.get_bits_tooltip(row))

    def get_bits_tooltip(self, row):
        code = RARITY_CODES.get(row["rarity"], "§f")
        lore = [
            f"§7Costs: §b{row['bits']:,} Bits",
            f"§7Sells for: §6{format_money(row['price'])} §8({row['sold_on']})",
            f"§7Tax: §c-{format_money(row['tax'])}",
        ]
        if row["extra_names"]:
            lore.append(f"§7Also needs: §f{', '.join(row['extra_names'])} §8(-{format_money(row['extra_cost'])})")
        lore += ["", f"§7You get: §6{format_money(row['coins'])}", f"§7Per bit: §a{row['coins_per_bit']:,.1f} coins"]
        return {"name": code + row["name"], "rarity": row["rarity"], "lore": lore}

    def build_page(self, page_name):
        # first time: build the section into its own frame (hidden), then keep it
        if page_name in SCROLL_PAGES:
            return self.build_profile_section(page_name)
        if page_name in self.page_frames:
            return self.page_frames[page_name]

        frame = self.new_page_frame()
        self.page_frame = frame
        self.section_heading = FastLabel(
            frame, text=page_name, font=ctk.CTkFont(size=24, weight="bold")
        )
        self.section_heading.pack(anchor="w", padx=10, pady=(8, 2))
        self.get_page_builders()[page_name]()

        # parked off to the left: Windows doesn't paint it there, slide_in moves it back
        self.place_page(frame, x=OFFSCREEN_X, y=0, width=self.get_page_width(), relheight=1)
        self.page_frames[page_name] = frame
        return frame

    def build_profile_section(self, page_name):
        # the long page: an empty slot per section, filled the first time it's needed.
        # Every section above is built too, so nothing above grows and pushes the view.
        frame = self.page_frames.get("(profile)")
        if frame is None:
            frame = self.new_page_frame()
            self.profile_sections = {}
            for name in SCROLL_PAGES:
                slot = ctk.CTkFrame(frame, fg_color="transparent", height=1)
                slot.pack(fill="x")
                self.profile_sections[name] = {"frame": slot, "built": False}
            scrollbar, canvas = frame._scrollbar, frame._parent_canvas
            canvas.configure(yscrollcommand=lambda first, last: (scrollbar.set(first, last), self.follow_scroll()))
            self.place_page(frame, x=OFFSCREEN_X, y=0, width=self.get_page_width(), relheight=1)
            self.page_frames["(profile)"] = frame

        for name in SCROLL_PAGES[:SCROLL_PAGES.index(page_name) + 1]:
            section = self.profile_sections[name]
            if section["built"]:
                continue
            section["built"] = True
            self.page_frame = section["frame"]
            self.section_heading = FastLabel(
                section["frame"], text=name, font=ctk.CTkFont(size=24, weight="bold")
            )
            self.section_heading.pack(anchor="w", padx=10, pady=(8 if name == SCROLL_PAGES[0] else 32, 2))
            self.get_page_builders()[name]()
        return frame

    def prebuild_pages(self, names, result_id):
        # one section per tick so the window never freezes
        if result_id != self.result_id:
            return
        if not names:
            self.finish_startup()          # every page built: reveal the app
            return
        self.startup_status(f"Building {names[0]}...")
        self.build_page(names[0])
        self.after(1, self.prebuild_pages, names[1:], result_id)

    def new_page_frame(self):
        frame = ctk.CTkScrollableFrame(self.pages_holder, fg_color="transparent",
                                       scrollbar_button_color=CARD_OUTLINE,
                                       scrollbar_button_hover_color=FAINT)
        frame.smooth = SmoothScroll(frame)
        return frame

    def get_page_width(self):
        width = self.pages_holder.winfo_width()
        return width if width > 1 else 800   # window not drawn yet

    def place_page(self, frame, **options):
        # CustomTkinter won't take a width in place(), so plain tkinter's place is used
        # on the scrollable frame's outer box
        tk.Place.place_configure(frame._parent_frame, **options)

    def fit_page(self, frame):
        # pages have a fixed width (not "stretch with window"), so hidden ones never redraw
        outer = frame._parent_frame
        width = self.get_page_width()
        if outer.winfo_width() != width:
            self.place_page(frame, width=width)

    def on_resize(self, event):
        # called for every pixel while dragging: wait until it stops for 150 ms
        if self.resize_job is None:
            self.freeze_page()             # drag just started
        else:
            self.after_cancel(self.resize_job)
        self.resize_job = self.after(150, self.finish_resize)

    def freeze_page(self):
        # swap the page for one picture of itself: a picture costs nothing to repaint
        page = self.visible_page
        if page is None or not page.winfo_exists() or page._parent_frame.winfo_x() != 0:
            return
        picture = grab_widget(self.pages_holder)   # the whole area, even mid-slide
        if picture is None:
            return                         # couldn't take the picture: just lag a bit
        self.freeze_photo = ImageTk.PhotoImage(picture)   # kept, or tkinter drops it
        self.freeze_label = tk.Label(self.pages_holder, image=self.freeze_photo, anchor="nw",
                                     bd=0, highlightthickness=0, bg=get_background(self.pages_holder))
        self.freeze_label.place(x=0, y=0, relwidth=1, relheight=1)
        self.place_page(page, x=OFFSCREEN_X)

    def finish_resize(self):
        # drag stopped: real page back at the new size, picture gone
        self.resize_job = None
        page = self.visible_page
        if page is not None and page.winfo_exists():
            self.fit_page(page)
            self.place_page(page, x=0)
        if self.freeze_label is not None:
            self.freeze_label.destroy()
            self.freeze_label = None

    def slide_in(self, frame):
        # section slides up into place; moving it doesn't redraw what's inside
        self.slide_id += 1
        slide_id = self.slide_id

        # park the old page off to the left (still built, just not painted)
        old_page = self.visible_page
        if old_page is not None and old_page is not frame and old_page.winfo_exists():
            self.place_page(old_page, x=OFFSCREEN_X)

        self.visible_page = frame
        self.fit_page(frame)      # window may have changed size since it was built

        # a scrollable frame sits inside an outer frame: that's the one to move
        outer = frame._parent_frame

        # the page slides up as a picture: moving the real widgets left bits of the
        # old page showing in the gap (Windows doesn't repaint it in time)
        self.place_page(frame, x=0, y=0)
        outer.lift()
        if not getattr(self, "quiet_rebuild", False):
            self.slide_page_picture(slide_id)

    def slide_page_picture(self, slide_id):
        holder = self.pages_holder
        holder.update()                       # new page fully drawn before the picture
        picture = grab_widget(holder)
        if picture is None or picture.height < 2:
            return                            # no picture: just show the page
        width, height = picture.size
        bar = round(24 * ctk.ScalingTracker.get_widget_scaling(holder))    # page scrollbar strip
        cover = tk.Canvas(holder, bg=get_background(holder), highlightthickness=0, bd=0)
        cover.place(x=0, y=0, relwidth=1, relheight=1)
        self.slide_photos = [ImageTk.PhotoImage(picture.crop((0, 0, width - bar, height))),
                             ImageTk.PhotoImage(picture.crop((width - bar, 0, width, height)))]
        page = cover.create_image(0, SLIDE_STEPS[0], anchor="nw", image=self.slide_photos[0])
        cover.create_image(width - bar, 0, anchor="nw", image=self.slide_photos[1])   # scrollbar, still

        def step(index=1):
            if slide_id != self.slide_id or index >= len(SLIDE_STEPS) or not cover.winfo_exists():
                cover.destroy()               # done (or another page was clicked)
                return
            cover.coords(page, 0, SLIDE_STEPS[index])
            self.after(16, step, index + 1)

        self.after(16, step)

    # ---------- overview ----------

    def show_overview_page(self):
        data = self.profile_data
        overview, networth, skills = data["overview"], data["networth"], data["skills"]
        accessories, dungeons, pets = data["accessories"], data["dungeons"], data["pets"]
        stat_icons = self.item_icons.get("stats", {})
        skill_icons = self.item_icons.get("skills", {})
        gear = data["armor_and_equipment"]
        self.section_heading.pack_forget()       # the banner already says who this is

        def money(value):
            return format_money(value) if value is not None else "Unavailable"

        stats = [      # label, value, icon key, page it opens (None: no page for it)
            ("Networth", money(networth["total"]) if networth else "Unavailable", "networth", None),
            ("Purse", money(overview["purse"]), "purse", None),
            ("Bank", money(overview["bank"]), "bank", None),
            ("Magical Power", f"{accessories['magical_power']:,}" if accessories else "Unavailable",
             "magical_power", "Accessories" if accessories else None),
        ]
        slayer_xp = sum(boss["xp"] for boss in data["slayer"])
        extras = [     # label, value, colour, page it opens (None: no page for it)
            ("Fairy Souls", overview["fairy_souls"] if overview["fairy_souls"] is not None else "?", PINK, None),
            ("Catacombs", dungeons["catacombs"]["level"] if dungeons else "?", LILAC, "Dungeons"),
            ("Slayer XP", format_money(slayer_xp), GOLD, "Slayer"),
        ]

        def draw(panel, width):
            px = panel.px
            gap = px(16)
            left, right = px(8), width - px(8)
            inner = right - left

            # --- row 1: four stat cards (two per row when narrow) ---
            per_row = 4 if inner > px(760) else 2
            box_width = (inner - gap * (per_row - 1)) / per_row
            box_height = px(96)
            for index, (label, value, key, page) in enumerate(stats):
                x = left + (index % per_row) * (box_width + gap)
                y = (index // per_row) * (box_height + gap)
                panel.outlined_box(x, y, x + box_width, y + box_height, CARD, CARD_OUTLINE, radius=14, thickness=1)
                label_width = panel.text(x + px(20), y + px(28), label, MUTED, size=13)
                panel.text(x + px(20), y + px(62), str(value), size=26, bold=True)
                if page:            # the whole card opens its page
                    panel.text(x + px(26) + label_width, y + px(28), "\u203a", ACCENT, size=15, bold=True)
                    panel.link(x, y, x + box_width, y + box_height, lambda page=page: self.show_page(page))
                icon = stat_icons.get(key)
                if icon is not None and box_width > px(200):
                    panel.box(x + box_width - px(76), y + px(20), x + box_width - px(20), y + px(76),
                              blend(ACCENT, CARD, 0.88), radius=28)
                    panel.picture(x + box_width - px(48), y + px(48), icon, px(32), anchor="center")
                if key == "networth" and networth:
                    panel.hover_box(x, y, x + box_width, y + box_height, networth,
                                    self.tooltip.build_networth_window)
            top = ((len(stats) + per_row - 1) // per_row) * (box_height + gap)

            # --- row 2: networth donut | skill progress (stacked when narrow) ---
            two = inner > px(980)
            half = (inner - gap) / 2 if two else inner
            skill_height = max(px(330), self.get_skill_card_height(panel, skills))
            height = skill_height if two else px(330)       # side by side: same height
            self.draw_networth_card(panel, left, top, half, height, networth)
            skill_left, skill_top = (left + half + gap, top) if two else (left, top + height + gap)
            self.draw_skill_card(panel, skill_left, skill_top, half, skill_height, skills, skill_icons)
            top = skill_top + skill_height + gap

            # --- row 3: active pet | fairy souls, catacombs, slayer ---
            small = px(96)
            self.draw_active_pet_card(panel, left, top, half, small, pets["active"])
            extra_left, extra_top = (left + half + gap, top) if two else (left, top + small + gap)
            panel.outlined_box(extra_left, extra_top, extra_left + half, extra_top + small,
                               CARD, CARD_OUTLINE, radius=14, thickness=1)
            column = half / len(extras)
            for index, (label, value, colour, page) in enumerate(extras):
                x = extra_left + index * column
                if index:
                    panel.create_line(x, extra_top + px(22), x, extra_top + small - px(22), fill=CARD_OUTLINE)
                label_width = panel.text(x + px(20), extra_top + px(32), label, MUTED, size=13)
                panel.text(x + px(20), extra_top + px(64), str(value), colour, size=22, bold=True)
                if page:            # the whole column opens its page
                    panel.text(x + px(26) + label_width, extra_top + px(32), "\u203a", ACCENT, size=15, bold=True)
                    panel.link(x + px(4), extra_top + px(8), x + column - px(4), extra_top + small - px(8),
                               lambda page=page: self.show_page(page))
            top = extra_top + small + gap

            # --- row 4: armour | equipment ---
            cards = [("Armour", "armor", gear.get("armor_set")), ("Equipment", "equipment", None)]
            gear_height = max(self.get_gear_card_height(panel, half, gear, key, armor_set)
                              for _, key, armor_set in cards)
            for index, (title, key, armor_set) in enumerate(cards):
                x, y = (left + index * (half + gap), top) if two else (left, top + index * (gear_height + gap))
                self.draw_gear_card(panel, x, y, half, gear_height, title, gear, key, armor_set)
            bottom = top + gear_height if two else top + 2 * gear_height + gap
            return bottom + px(8)

        panel = DrawnPanel(self.page_frame, self, draw)
        panel.pack(fill="x", padx=0, pady=(8, 0))
        panel.draw_now(self.get_page_width() - 16)

    def draw_card_title(self, panel, left, top, width, title, link=None, command=None):
        px = panel.px
        panel.text(left + px(22), top + px(32), title, size=17, bold=True)
        if link:
            link_width = panel.text(left + width - px(22), top + px(32), link + "  \u203a", ACCENT,
                                    size=13, bold=True, anchor="e")
            panel.link(left + width - px(30) - link_width, top + px(18), left + width - px(14),
                       top + px(46), command)

    def draw_networth_card(self, panel, left, top, width, height, networth):
        px = panel.px
        panel.outlined_box(left, top, left + width, top + height, CARD, CARD_OUTLINE, radius=14, thickness=1)
        self.draw_card_title(panel, left, top, width, "Networth breakdown")
        if not networth:
            panel.text(left + px(22), top + px(80), "Networth unavailable", MUTED)
            return
        parts = [("Purse", networth["purse"]), ("Bank", networth["bank"])]
        parts += [(name.replace("_", " ").title(), value) for name, value in networth["containers"].items()]
        parts = sorted((part for part in parts if part[1] > 0), key=lambda part: part[1], reverse=True)
        if len(parts) > 6:                     # biggest five, the rest as "Other"
            parts = parts[:5] + [("Other", sum(value for _, value in parts[5:]))]
        colors = DONUT_COLORS[:len(parts)]

        size = min(px(220), height - px(90), round(width * 0.45))
        donut_x, donut_y = left + px(24), top + px(66) + (height - px(66) - size) // 2 - px(8)
        donut = make_donut([value for _, value in parts], colors, size, px(22))
        panel.create_image(donut_x, donut_y, anchor="nw", image=get_photo(donut, donut.size))
        middle_x, middle_y = donut_x + size / 2, donut_y + size / 2
        panel.text(middle_x, middle_y - px(10), format_money(networth["total"]), size=22, bold=True, anchor="center")
        panel.text(middle_x, middle_y + px(16), "Total coins", MUTED, size=12, anchor="center")
        panel.hover_box(donut_x, donut_y, donut_x + size, donut_y + size, networth,
                        self.tooltip.build_networth_window)

        legend_left = donut_x + size + px(28)
        legend_right = left + width - px(22)
        row = px(34)
        legend_top = middle_y - row * len(parts) / 2 + row / 2
        for index, ((name, value), colour) in enumerate(zip(parts, colors)):
            y = legend_top + index * row
            dot = px(10)
            panel.box(legend_left, y - dot / 2, legend_left + dot, y + dot / 2, colour, radius=5)
            panel.text(legend_left + px(20), y, name, MUTED, size=13)
            panel.text(legend_right, y, format_money(value), size=13, bold=True, anchor="e")

    def get_skill_card_height(self, panel, skills):
        px = panel.px
        rows = (len(skills) + 1) // 2
        return px(66) + rows * px(60) + px(10)

    def draw_skill_card(self, panel, left, top, width, height, skills, icons):
        px = panel.px
        panel.outlined_box(left, top, left + width, top + height, CARD, CARD_OUTLINE, radius=14, thickness=1)
        self.draw_card_title(panel, left, top, width, "Skills")
        if not skills:
            panel.text(left + px(22), top + px(80), "Skills unavailable (Skills API may be disabled)", MUTED)
            return
        maxed = sum(skill["level"] >= skill["max_level"] for skill in skills)
        panel.text(left + width - px(22), top + px(32), f"{maxed} of {len(skills)} maxed", MUTED,
                   size=13, bold=True, anchor="e")
        column = (width - px(44) - px(28)) / 2
        for index, skill in enumerate(skills):
            x = left + px(22) + (index % 2) * (column + px(28))
            y = top + px(66) + (index // 2) * px(60)
            self.draw_thick_bar(panel, x, y, column, skill, icons.get(skill["name"]))
            panel.hover_box(x - px(8), y - px(6), x + column + px(8), y + px(44), self.get_skill_tooltip(skill))

    def get_skill_tooltip(self, skill):
        lore = [f"§7Level: §a{skill['level']}§7/§a{skill['max_level']}", ""]
        if skill["level"] >= skill["max_level"]:
            lore += ["§b§lMAX LEVEL", f"§7Overflow XP: §e{format_money(skill['overflow_xp'])}"]
        else:
            needed = skill["xp_needed"]
            lore.append(f"§7Progress: §e{format_money(skill['current_xp'])}§7/§e{format_money(needed)} XP")
            if needed:
                lore.append(f"§7To Level {skill['level'] + 1}: §e{skill['current_xp'] / needed * 100:.1f}%")
        return {"name": skill["name"], "rarity": None, "lore": lore}

    # ---------- gear (on the overview) ----------

    def get_bonus_lines(self, panel, width, bonus):
        # "Bonus: 580 Def // 660 HP // ..." split into lines that fit the card
        stats = sorted(bonus, key=lambda stat: STAT_ORDER.index(stat["name"])
                       if stat["name"] in STAT_ORDER else len(STAT_ORDER))
        parts = [(f"{stat['total']:,.0f} {STAT_SHORT.get(stat['name'], stat['name'])}",
                  MINECRAFT_COLORS.get(stat["colour"], TEXT)) for stat in stats]
        lines, line, used = [], [], panel.measure("Bonus: ", 13, True)
        for text, colour in parts:
            needed = panel.measure(" // " + text, 13, True)
            if line and used + needed > width:
                lines.append(line)
                line, used = [], 0
            line.append((text, colour))
            used += needed
        if line:
            lines.append(line)
        return lines

    def get_gear_card_height(self, panel, width, gear, key, armor_set):
        px = panel.px
        lines = len(self.get_bonus_lines(panel, width - px(44), gear.get(key + "_bonus") or []))
        text_lines = (1 if armor_set else 0) + lines
        return px(52) + text_lines * px(24) + px(12) + px(64) + px(20)

    def draw_gear_card(self, panel, left, top, width, height, title, gear, key, armor_set):
        px = panel.px
        panel.outlined_box(left, top, left + width, top + height, CARD, CARD_OUTLINE, radius=14, thickness=1)
        self.draw_card_title(panel, left, top, width, title)
        x, y = left + px(22), top + px(64)
        if armor_set:
            label = panel.text(x, y, "Set: ", MUTED, size=13, bold=True)
            panel.text(x + label, y, armor_set["name"], RARITY_COLORS.get(armor_set["rarity"], TEXT),
                       size=13, bold=True)
            y += px(24)
        for index, line in enumerate(self.get_bonus_lines(panel, width - px(44), gear.get(key + "_bonus") or [])):
            line_x = x + (panel.text(x, y, "Bonus: ", MUTED, size=13, bold=True) if index == 0 else 0)
            for number, (text, colour) in enumerate(line):
                if number or index:
                    line_x += panel.text(line_x, y, " // " if number else "// ", FAINT, size=13, bold=True)
                line_x += panel.text(line_x, y, text, colour, size=13, bold=True)
            y += px(24)

        # one rarity-coloured tile per slot; hover for the lore
        tile, tile_gap = px(64), px(12)
        tile_top = top + height - px(20) - tile
        icons = self.item_icons.get(key) or [None] * len(gear[key])
        for index, (item, icon) in enumerate(zip(gear[key], icons)):
            tile_left = x + index * (tile + tile_gap)
            if item["name"] == "Empty":
                picture = make_gear_tile(tile, px(12), blend(MUTED, CARD, 0.85))
            else:
                recombobulated = any("§k" in line for line in item["lore"][-2:])
                picture = make_gear_tile(tile, px(12), RARITY_COLORS.get(item["rarity"], MUTED),
                                         GOLD if recombobulated else None)
            panel.create_image(tile_left, tile_top, anchor="nw",
                               image=get_photo(picture, picture.size, ("gear", picture.size, id(picture))))
            if icon is not None:
                panel.picture(tile_left + tile / 2, tile_top + tile / 2, icon, px(44), anchor="center")
            if item["lore"]:
                panel.hover_box(tile_left, tile_top, tile_left + tile, tile_top + tile, item)

    def draw_thick_bar(self, panel, x, y, width, level_data, icon=None, level_text=None):
        # icon, "Farming .... 60", thick bar under it; mint when maxed, blue while levelling
        px = panel.px
        text_x = x
        if icon is not None:
            panel.picture(x + px(14), y + px(18), icon, px(28), anchor="center")
            text_x = x + px(40)
        maxed = level_data["level"] >= level_data["max_level"]
        needed = level_data["xp_needed"]
        fill = 1 if maxed else (level_data["current_xp"] / needed if needed else 0)
        colour = ACCENT if maxed else BLUE
        panel.text(text_x, y + px(10), level_data["name"], size=14, bold=True)
        panel.text(x + width, y + px(10), level_text or str(level_data["level"]), colour,
                   size=14, bold=True, anchor="e")
        panel.bar(text_x, y + px(26), x + width - text_x, px(10), fill, colour)

    def draw_active_pet_card(self, panel, left, top, width, height, pet):
        px = panel.px
        panel.outlined_box(left, top, left + width, top + height, CARD, CARD_OUTLINE, radius=14, thickness=1)
        if not pet:
            panel.text(left + px(22), top + height / 2, "No active pet", MUTED, size=14)
            self.draw_pets_link(panel, left, top, width, height)
            return
        icon = self.item_icons.get("pets", {}).get((pet["type"], pet["rarity"], pet.get("skin")))
        colour = RARITY_COLORS.get(pet["rarity_name"], MUTED)
        tile = px(60)
        tile_top = top + (height - tile) / 2
        panel.box(left + px(18), tile_top, left + px(18) + tile, tile_top + tile, blend(colour, CARD, 0.78), radius=12)
        if icon is not None:
            panel.picture(left + px(18) + tile / 2, tile_top + tile / 2, icon, px(46), anchor="center")
        text_x = left + px(18) + tile + px(16)
        panel.text(text_x, top + px(32), "Active pet", MUTED, size=13)
        self.draw_pets_link(panel, left, top, width, height)
        panel.text(text_x, top + px(62), pet["name"], colour, size=18, bold=True)
        level_x = text_x + panel.measure(pet["name"], 18, True) + px(12)
        panel.text(level_x, top + px(63), f"Lvl {pet['level']}", MUTED, size=14, bold=True)
        panel.hover_box(left, top, left + width, top + height, self.get_pet_tooltip(pet))

    def draw_pets_link(self, panel, left, top, width, height):
        px = panel.px
        right, middle = left + width - px(22), top + height / 2
        link_width = panel.text(right, middle, "All pets  \u203a", ACCENT, size=13, bold=True, anchor="e")
        panel.link(right - link_width - px(8), middle - px(16), right + px(8), middle + px(16),
                   lambda: self.show_page("Pets"))

    def add_panel(self, card, draw):
        # a drawn panel filling a card (cards are 8px in from each side of the page)
        panel = DrawnPanel(card, self, draw)
        panel.pack(fill="x", padx=4, pady=(0, 6))     # padx: don't cover the card's outline
        panel.draw_now(self.get_page_width() - 22)
        return panel

    def show_dungeons_page(self):
        dungeons = self.profile_data["dungeons"]
        if not dungeons:
            self.show_message("No dungeon data available.")
            return

        selected_class = dungeons.get("selected_class")
        secrets = dungeons.get("secrets")

        def draw_catacombs(panel, width):
            px = panel.px
            y = self.draw_stat_row(panel, px(16), 0, width - px(32), [
                ("Selected Class", selected_class.title() if selected_class else "None"),
                ("Secrets Found", f"{secrets:,}" if secrets is not None else "Unavailable"),
            ])
            return self.draw_level_bar(panel, px(16), y + px(4), width - px(32), dungeons["catacombs"]) + px(8)

        self.add_panel(self.add_card("Catacombs", outline=True), draw_catacombs)
        self.add_panel(self.add_card("Classes", outline=True),
                       lambda panel, width: self.draw_level_grid(panel, width, dungeons["class_levels"]))

        for title, key in (("Floor Completions", "normal_floors"),
                           ("Master Mode Completions", "master_floors")):
            stats = [(floor["name"], f"{int(floor['completions']):,}") for floor in dungeons[key]]
            # hover a floor for its run stats
            tooltips = [self.get_floor_tooltip(floor, key == "master_floors") for floor in dungeons[key]]
            heads = self.item_icons.get("dungeons", {}).get(key)
            self.add_panel(self.add_card(title, outline=FLOOR_OUTLINES[key]),   # green / red
                           # values passed in now (key=key...): a lambda reads loop variables late
                           lambda panel, width, stats=stats, tooltips=tooltips, heads=heads, key=key:
                           self.draw_stat_row(panel, panel.px(16), 0, width - panel.px(32), stats,
                                              tooltips, heads, boxes=FLOOR_OUTLINES[key]) + panel.px(8))

    def show_slayer_page(self):  # all boss cards on one drawn panel
        bosses = [boss for boss in self.profile_data["slayer"] if boss["xp"] > 0]
        if not bosses:
            self.show_message("This player hasn't done any slayer yet.")
            return

        total_xp = sum(boss["xp"] for boss in bosses)
        self.section_heading.configure(text=f"Slayer  \u00b7  {total_xp:,} XP")

        def draw(panel, width):
            # two boss cards per row, drawn as rounded boxes
            px = panel.px
            gap = px(16)
            card_width = (width - px(16) - gap) / 2
            card_height = px(178)
            for index, boss in enumerate(bosses):
                left = px(8) + (index % 2) * (card_width + gap)
                top = px(8) + (index // 2) * (card_height + gap)
                panel.outlined_box(left, top, left + card_width, top + card_height, CARD, CARD_OUTLINE,
                                   radius=14, thickness=1)
                self.draw_slayer_card(panel, left, top, card_width, boss)
            rows = (len(bosses) + 1) // 2
            return px(8) + rows * (card_height + gap) - gap + px(8)

        panel = DrawnPanel(self.page_frame, self, draw)
        panel.pack(fill="x")
        panel.draw_now(self.get_page_width())

    def draw_slayer_card(self, panel, left, top, width, boss):
        px = panel.px
        middle = left + width / 2

        # boss head + name, centred
        name = boss["display_name"].upper()
        icon = self.item_icons.get("slayer", {}).get(boss["name"])
        name_width = panel.measure(name, 16, True) + (px(36) if icon is not None else 0)
        x = middle - name_width / 2
        if icon is not None:
            panel.picture(x, top + px(26), icon, px(28), anchor="w")
            x += px(36)
        panel.text(x, top + px(26), name, size=16, bold=True)

        # TIER I ... TIER V, TOTAL
        columns = [(f"TIER {ROMAN_TIERS[i]}", kills) for i, kills in enumerate(boss["tier_kills"])]
        columns.append(("TOTAL", boss["total_kills"]))
        column_width = (width - px(24)) / len(columns)
        for index, (label, kills) in enumerate(columns):
            x = left + px(12) + column_width * (index + 0.5)
            panel.text(x, top + px(58), label, MUTED, size=11, bold=True, anchor="center")
            panel.text(x, top + px(78), f"{kills:,}", size=14, bold=True, anchor="center")

        panel.text(middle, top + px(108), f"{boss['name'].title()} Level {boss['level']}", MUTED, anchor="center")
        next_xp = boss["next_level_total_xp"]
        if next_xp is None:
            fill, color, xp_text = 1, ACCENT, f"{format_money(boss['xp'])} XP  \u00b7  MAX"
        else:
            fill, color = boss["xp"] / next_xp, BLUE
            xp_text = f"{format_money(boss['xp'])} / {format_money(next_xp)} XP"
        panel.bar(left + px(12), top + px(122), width - px(24), px(12), fill, color)
        panel.text(middle, top + px(152), xp_text, MUTED, anchor="center")

    # ---------- accessories ----------

    def show_accessories_page(self):
        accessories = self.profile_data["accessories"]
        if accessories is None:
            self.show_message("Accessory data didn't load (needs Hypixel's item list and NEU's data).")
            return

        # --- summary ---
        unique, total = accessories["unique"], accessories["total_unique"]
        highest = accessories["highest_magical_power"]
        power = accessories["magical_power"]
        enriched = accessories["enrichments"]
        self.add_stat_boxes([
            ("Magical Power" + (f"  (best {highest:,})" if highest and highest > power else ""), f"{power:,}"),
            ("Power", accessories["selected_power"]),
            ("Unique", f"{unique} / {total}"),
            ("Recombobulated", f"{accessories['recombobulated']} / {accessories['recomb_total']}"),
            ("Enrichments", f"{enriched} / {enriched + accessories['missing_enrichments']}"),
        ])

        # --- active is always shown ---
        if accessories["active"]:
            card = self.add_card(f"Active Accessories ({len(accessories['active'])})")
            self.add_accessory_grid(card, accessories["active"], False)

        # --- the rest behind toggles (like the pets page) ---
        sections = [
            ("inactive", "Show Inactive", "Inactive Accessories", accessories["inactive"],
             "Lower tiers, copies, and accessories sitting in storage (hover to see where). "
             "Gold dot: none of this family is active, so it's missing too."),
            ("missing", "Show Missing", "Missing Accessories", accessories["missing"],
             "Gold dot: you own it but it's in storage, free magical power. "
             "Then cheapest first, by coins per MP."),
            ("upgrades", "Show Missing Upgrades", "Missing Accessory Upgrades", accessories["missing_upgrades"],
             "Next tier of accessories you already have, cheapest per MP first."),
            ("cheapest", "Show Cheapest MP", "Cheapest Magical Power", accessories["cheapest"],
             "Coins per magical power gained, cheapest first. "
             "\"After selling\": price minus selling the accessory it replaces."),
        ]
        toggles = ctk.CTkFrame(self.page_frame, fg_color=CARD, corner_radius=14,
                               border_width=1, border_color=CARD_OUTLINE)
        toggles.pack(fill="x", padx=8, pady=8)
        extra_area = GrowArea(self.page_frame)    # opens and closes smoothly

        if not hasattr(self, "accessory_toggles"):
            self.accessory_toggles = {key: False for key, *_ in sections}

        def refresh_extra():
            self.tooltip.close()
            extra_area.show(build_extra)

        def build_extra(area):
            for key, _, title, entries, note in sections:
                if not self.accessory_toggles[key]:
                    continue
                if key == "cheapest":
                    card = self.add_card(title, parent=area)
                    if entries:
                        self.add_note(card, note)
                        self.add_cheapest_pages(card, entries)
                    else:
                        self.add_note(card, "No prices loaded.")
                    continue
                card = self.add_card(f"{title} ({len(entries)})", parent=area)
                if entries:
                    self.add_note(card, note)
                    self.add_accessory_grid(card, entries, True)
                else:
                    self.add_note(card, "Nothing here!")

        for key, label, *_ in sections:
            switch = ctk.CTkSwitch(toggles, text=label, progress_color=ACCENT, text_color=TEXT,
                                   font=ctk.CTkFont(size=14, weight="bold"))
            switch.pack(side="left", padx=16, pady=12)
            if self.accessory_toggles[key]:
                switch.select()

            def on_toggle(key=key, switch=switch):
                self.accessory_toggles[key] = bool(switch.get())
                refresh_extra()
            switch.configure(command=on_toggle)

        refresh_extra()

    def add_accessory_grid(self, card, entries, faded):
        icons = self.item_icons.get("accessories", {})
        tiles = []
        for entry in entries:
            colour = RARITY_COLORS.get(entry["rarity"], MUTED)
            tiles.append({
                # soft tint of the rarity colour with a ring in it; missing / inactive: fainter, no ring
                "color": blend(colour, CARD, 0.86 if faded else 0.74),
                "outline": None if faded else blend(colour, CARD, 0.35),
                "icon": icons.get(id(entry)),
                "fallback": entry["name"][:2], "fallback_color": colour,
                # owned but only in storage: inactive AND missing
                "badge": GOLD if entry.get("missing_too") or entry.get("stored_in") else None,
                "tooltip": self.get_owned_tooltip(entry) if entry.get("lore") else self.get_accessory_tooltip(entry),
            })
        TileGrid(card, self, tiles, columns=15, fallback_size=14, fill=True).pack(padx=12, pady=(0, 12))

    def get_owned_tooltip(self, entry):
        # real lore, plus where it is and why it doesn't count (like SkyCrypt)
        if not entry.get("inactive_reason"):
            return entry
        lore = entry["lore"] + ["", f"§7Inactive: §c{entry['inactive_reason']}"]
        if entry.get("missing_too") or entry.get("stored_in"):
            lore.append(f"§6Not active anywhere: put it in your bag for §a+{entry['magical_power']} MP")
        return dict(entry, lore=lore)

    def get_accessory_tooltip(self, entry):
        # lore for accessories the player doesn't own
        code = RARITY_CODES.get(entry["rarity"], "§f")
        lore = []
        if entry.get("upgrade_from"):
            lore.append(f"§7Upgrade from: §f{entry['upgrade_from']}")
        lore.append(f"§7Magical Power: §a+{entry['magical_power']}")
        if entry.get("price"):
            lore.append(f"§7Price: §6{format_money(entry['price'])}")
        if entry.get("per_power"):
            lore.append(f"§7Per MP: §6{format_money(entry['per_power'])}")
        elif not entry.get("price"):
            lore.append("§8No price (can't be bought or sold)")
        lore += ["", f"{code}§l{entry['rarity'].upper()} ACCESSORY"]
        return {"name": entry["name"], "rarity": entry["rarity"], "lore": lore}

    CHEAPEST_PER_PAGE = 15

    def add_cheapest_pages(self, card, entries):
        # one page of the list at a time, with Previous / Next buttons
        pages = (len(entries) + self.CHEAPEST_PER_PAGE - 1) // self.CHEAPEST_PER_PAGE
        state = {"page": 0, "list": None}
        holder = ctk.CTkFrame(card, fg_color="transparent")
        holder.pack(fill="x", padx=12)
        bar = ctk.CTkFrame(card, fg_color="transparent")
        bar.pack(anchor="w", padx=16, pady=(6, 12))
        previous = ctk.CTkButton(bar, text="< Previous", width=90, command=lambda: go(-1))
        previous.pack(side="left")
        page_label = FastLabel(bar, text="", text_color=MUTED)
        page_label.pack(side="left", padx=12)
        following = ctk.CTkButton(bar, text="Next >", width=90, command=lambda: go(1))
        following.pack(side="left")

        def go(step):
            state["page"] = max(0, min(pages - 1, state["page"] + step))
            self.tooltip.close()
            if state["list"] is not None:
                state["list"].destroy()
            first = state["page"] * self.CHEAPEST_PER_PAGE
            state["list"] = self.add_cheapest_list(holder, entries[first:first + self.CHEAPEST_PER_PAGE], first)
            page_label.configure(text=f"Page {state['page'] + 1} / {pages}")
            previous.configure(state="normal" if state["page"] > 0 else "disabled")
            following.configure(state="normal" if state["page"] < pages - 1 else "disabled")

        go(0)

    def add_cheapest_list(self, parent, entries, first=0):
        # drawn on ONE canvas: a tk.Text smeared while the page scrolled
        scale = ctk.ScalingTracker.get_widget_scaling(parent)

        def px(value):
            return round(value * scale)

        icons = self.item_icons.get("accessories", {})
        canvas = tk.Canvas(parent, bg=get_background(parent), highlightthickness=0, bd=0)
        canvas.copyable = True             # right-click copy
        normal = tkfont.Font(family="Roboto", size=-px(13))
        bold = tkfont.Font(family="Roboto", size=-px(13), weight="bold")
        canvas.fonts = (normal, bold)      # tkinter deletes fonts nobody holds on to
        row_height, icon_size = px(24), px(18)
        widest = 0

        for row, entry in enumerate(entries):
            middle = row * row_height + row_height // 2
            x = px(4)
            canvas.create_text(x, middle, text=f"{first + row + 1}.", fill=MUTED, font=normal, anchor="w")
            x += px(28)
            display = entry.get("display")
            icon = icons.get(id(display)) if display else None
            if icon is not None:
                canvas.create_image(x, middle, image=get_photo(icon, (icon_size, icon_size)), anchor="w")
            x += icon_size + px(6)

            if entry["kind"] == "storage":  # owned, just not in the bag
                parts = [(entry["name"], RARITY_COLORS.get(entry["rarity"], TEXT), normal),
                         ("  -  ", MUTED, normal), ("Free", GREEN, bold),
                         (f": move it from your {entry['stored_in']} to your bag", MUTED, normal),
                         (f"  (+{entry['magical_power']} MP)", MUTED, normal)]
                for text, colour, font in parts:
                    canvas.create_text(x, middle, text=text, fill=colour, font=font, anchor="w")
                    x += font.measure(text)
                widest = max(widest, x)
                continue
            if entry["kind"] == "recomb":
                parts = [(f"Recombobulate {entry['count']} ", TEXT, normal),
                         (entry["rarity"], RARITY_COLORS.get(entry["rarity"], TEXT), normal),
                         (" accessories", TEXT, normal)]
            else:
                parts = [(entry["name"], RARITY_COLORS.get(entry["rarity"], TEXT), normal)]
            parts += [("  -  ", MUTED, normal),
                      (format_money(entry["per_power"]), GOLD, bold),
                      (" per MP", MUTED, normal)]
            if entry["kind"] == "upgrade":
                parts.append((f" after selling {entry['sold']}", MUTED, normal))
            parts.append((f"  ({format_money(entry['cost'])}, +{entry['magical_power']} MP)", MUTED, normal))

            for text, colour, font in parts:
                canvas.create_text(x, middle, text=text, fill=colour, font=font, anchor="w")
                x += font.measure(text)
            widest = max(widest, x)

        canvas.configure(width=widest + px(4), height=max(len(entries) * row_height, 1))
        canvas.pack(anchor="w")
        return canvas

    def show_pets_page(self):
        pets = self.profile_data["pets"]
        if not pets["active"] and not pets["pets"]:
            self.show_message("This player has no pets yet.")
            return

        # --- summary ---
        total = pets["total_unique_pets"] or "?"
        self.add_stat_boxes([
            ("Unique Pets", f"{pets['unique_pets']} / {total}"),
            ("Pet Score", f"{pets['pet_score']}  (+{pets['pet_score_magic_find']} MF)"),
            ("Pet Skins", pets["unique_skins"]),
            ("Candies Used", pets["total_candies"]),
            ("Total Pet XP", format_money(pets["total_exp"])),
        ])

        # --- active pet ---
        active = pets["active"]
        card = self.add_card("Active Pet")
        if active:
            if active["stats"]:
                bonus = "  //  ".join(f"+{format_stat(value)} {stat.replace('_', ' ').title()}"
                                      for stat, value in active["stats"].items())
                line = ctk.CTkFrame(card, fg_color="transparent")
                line.pack(anchor="w", padx=16)
                FastLabel(line, text="Bonus:", text_color=MUTED).pack(side="left")
                FastLabel(line, text=f" {bonus}", text_color=GREEN,
                             font=ctk.CTkFont(weight="bold")).pack(side="left")

            row = ctk.CTkFrame(card, fg_color="transparent", corner_radius=8)
            row.pack(anchor="w", padx=10, pady=(6, 12))
            self.add_pet_tile(row, active, show_level=False).pack(side="left", padx=(6, 12), pady=6)
            text = ctk.CTkFrame(row, fg_color="transparent")
            text.pack(side="left", padx=(0, 12))
            FastLabel(text, text=f"{active['rarity_name']} {active['name']}",
                         text_color=RARITY_COLORS.get(active["rarity_name"], TEXT),
                         font=ctk.CTkFont(size=16, weight="bold")).pack(anchor="w")
            FastLabel(text, text=f"Level {active['level']}",
                         font=ctk.CTkFont(size=14)).pack(anchor="w")
            self.tooltip.attach(row, self.get_pet_tooltip(active))
        else:
            self.add_note(card, "No active pet")

        # --- every other pet ---
        card = self.add_card("Other Pets")
        self.add_pet_grid(card, pets["pets"])

        # --- toggles instead of SkyCrypt's drop downs ---
        toggles = ctk.CTkFrame(self.page_frame, fg_color=CARD, corner_radius=14,
                               border_width=1, border_color=CARD_OUTLINE)
        toggles.pack(fill="x", padx=8, pady=8)
        extra_area = GrowArea(self.page_frame)    # opens and closes smoothly

        if not hasattr(self, "pet_toggles"):
            self.pet_toggles = {"more": False, "missing": False}

        def refresh_extra():
            self.tooltip.close()
            extra_area.show(build_extra)

        def build_extra(area):
            if self.pet_toggles["more"]:
                more_card = self.add_card(f"More Pets ({len(pets['more_pets'])})", parent=area)
                if pets["more_pets"]:
                    self.add_pet_grid(more_card, pets["more_pets"])
                else:
                    self.add_note(more_card, "No duplicate pets")
            if self.pet_toggles["missing"]:
                missing_card = self.add_card(f"Missing Pets ({len(pets['missing_pets'])})", parent=area)
                if pets["missing_pets"]:
                    self.add_pet_grid(missing_card, pets["missing_pets"], missing=True)
                elif pets["total_unique_pets"] is None:
                    self.add_note(missing_card, "Pet list didn't load")
                else:
                    self.add_note(missing_card, "Every pet collected!")

        for key, label in (("more", "Show More Pets"), ("missing", "Show Missing Pets")):
            switch = ctk.CTkSwitch(toggles, text=label, progress_color=ACCENT, text_color=TEXT,
                                   font=ctk.CTkFont(size=14, weight="bold"))
            switch.pack(side="left", padx=16, pady=12)
            if self.pet_toggles[key]:
                switch.select()

            def on_toggle(key=key, switch=switch):
                self.pet_toggles[key] = bool(switch.get())
                refresh_extra()
            switch.configure(command=on_toggle)

        refresh_extra()

    # ---------- inventory (inventory, storage, bags, sacks and rift on one page) ----------

    def get_id_display(self, item_id, items_info):
        # SkyBlock id -> display data like gear.py makes (None: nothing to draw it from)
        info = items_info.get(item_id)
        skin_id = item_id
        if item_id.startswith("RUNE_"):
            kind, level = item_id[5:].rsplit("_", 1)
            skin_id = f"{kind}_RUNE;{level}"          # NEU's name: "RUNE_LAVA_1" -> "LAVA_RUNE;1"
        skin_url = get_skin_url(skin_id)            # NEU's skin: some heads lack one in Hypixel's list
        if info:
            display = get_resource_display(info)
            if skin_url and not display["skin_url"]:
                display["skin_url"], display["item_model"] = skin_url, None
            return display
        if skin_url:
            return {"slot": "", "name": item_id, "rarity": None, "stars": 0, "master_stars": 0,
                    "item_id": 0, "damage": 0, "skin_url": skin_url, "leather_color": None,
                    "item_model": None, "lore": []}
        return None

    def get_sack_name(self, item_id, display):
        # "RUNE_BLOOD_2_1" -> "Blood 2 Rune I"; anything else: its name, or the id tidied up
        if item_id.startswith("RUNE_"):
            kind, level = item_id[5:].rsplit("_", 1)
            roman = ROMAN_TIERS[int(level) - 1] if level.isdigit() and 0 < int(level) <= 5 else level
            return f"{kind.replace('_', ' ').title()} Rune {roman}"
        if display and display["name"] != item_id:
            return display["name"]
        return item_id.replace("_", " ").title()

    def get_id_icon(self, display):
        if display is None:
            return None
        try:
            return self.textures.get_item_icon(display)
        except Exception:
            return None                    # a broken picture should never stop the page

    def get_inventory_sections(self):
        # [(name, has it got anything to show?)] in the list's order
        inventory, storage = self.profile_data["inventory"], self.profile_data["storage"]
        bags = {bag["name"] for bag in storage["bags"]}
        ready = {
            "Inventory": inventory["normal"] is not None,
            "Backpack": bool(storage["backpacks"]),
            "Ender Chest": bool(storage["ender_chest"]),
            "Personal Vault": storage["personal_vault"] is not None,
            "Accessory Bag": "Accessory Bag" in bags,
            "Potion Bag": "Potion Bag" in bags,
            "Fishing Bag": "Fishing Bag" in bags,
            "Quiver": "Quiver" in bags,
            "Sacks": bool(storage["sacks"]) or "Sacks Bag" in bags,
            "Wardrobe": storage["wardrobe"] is not None,
            "Rift Inventory": inventory["rift"] is not None,
            "Rift Ender Chest": bool(storage["rift_ender_chest"]),
        }
        sections = [(name, ready[name]) for name, _ in INVENTORY_SECTIONS]
        # wardrobe only when the API sends it
        return [(name, is_ready) for name, is_ready in sections if name != "Wardrobe" or is_ready]

    def show_inventory_page(self):
        sections = self.get_inventory_sections()
        chosen = getattr(self, "inventory_section", "Inventory")
        ready = [name for name, is_ready in sections if is_ready]
        if chosen not in ready:
            chosen = ready[0] if ready else "Inventory"

        # list on the left, a line, the chosen section on the right
        card = ctk.CTkFrame(self.page_frame, fg_color=CARD, corner_radius=14,
                            border_width=1, border_color=CARD_OUTLINE)
        card.pack(fill="x", padx=8, pady=8)
        menu = ctk.CTkFrame(card, fg_color="transparent")
        menu.pack(side="left", fill="y", padx=(12, 0), pady=12)
        ctk.CTkFrame(card, width=2, fg_color=CARD_OUTLINE, corner_radius=1).pack(side="left", fill="y", padx=12, pady=16)
        self.inventory_area = GrowArea(card, side="left", fill="x", expand=True, anchor="n",
                                       padx=(0, 12), pady=12)

        icons = self.item_icons.get("inventory_menu", {})
        pictures = dict(INVENTORY_SECTIONS)
        self.inventory_buttons = {}
        for name, is_ready in sections:
            icon = icons.get(pictures[name])
            button = ctk.CTkButton(
                menu, text=name, anchor="w", compound="left", width=200, height=42, corner_radius=21,
                image=ctk.CTkImage(icon, size=(26, 26)) if icon is not None else None,
                fg_color="transparent", hover_color=BUTTON_HOVER, text_color=MUTED,
                text_color_disabled=FAINT, font=ctk.CTkFont(size=14, weight="bold"),
                state="normal" if is_ready else "disabled",
                command=lambda name=name: self.switch_inventory(name))
            button.pack(anchor="w", pady=2)
            self.inventory_buttons[name] = button
        self.switch_inventory(chosen)

    def switch_inventory(self, name):
        self.inventory_section = name
        self.tooltip.close()
        for other, button in self.inventory_buttons.items():
            if button.cget("state") == "disabled":
                continue
            chosen = other == name
            button.configure(fg_color=SELECTED if chosen else "transparent",
                             text_color=ACCENT if chosen else MUTED)
        self.inventory_area.show(lambda area: self.build_inventory_section(area, name))

    def build_inventory_section(self, area, name):
        heading = ctk.CTkFrame(area, fg_color="transparent")
        heading.pack(anchor="w", padx=8, pady=(0, 4))
        FastLabel(heading, text=name, font=ctk.CTkFont(size=17, weight="bold")).pack(side="left")
        note = self.get_section_note(name)
        if note:
            FastLabel(heading, text="   " + note, text_color=MUTED,
                      font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
        self.draw_inventory_section(area, name)

    def get_section_note(self, name):
        # small grey text next to a section's name
        storage = self.profile_data["storage"]
        bags = {bag["name"]: bag for bag in storage["bags"]}
        if name == "Backpack":
            return f"{len(storage['backpacks'])} backpacks"
        if name in ("Ender Chest", "Rift Ender Chest"):
            pages = storage["rift_ender_chest" if name.startswith("Rift") else "ender_chest"]
            return f"{len(pages)} pages"
        if name == "Sacks":
            return f"{len(storage['sacks'])} items"
        if name in bags:
            return f"{bags[name]['used']} / {len(bags[name]['slots'])}"
        return None

    def draw_inventory_section(self, parent, name):
        storage = self.profile_data["storage"]
        area = self.side_scroller(parent)
        bags = {bag["name"]: bag for bag in storage["bags"]}

        if name in ("Inventory", "Rift Inventory"):
            self.add_inventory_grid(area, "rift" if name == "Rift Inventory" else "normal")

        elif name in ("Ender Chest", "Rift Ender Chest"):
            pages = storage["rift_ender_chest" if name == "Rift Ender Chest" else "ender_chest"]
            holder, blocks = self.new_flow(area), []
            for number, page in enumerate(pages, start=1):
                used = sum(slot["name"] != "Empty" for slot in page)
                blocks.append(self.add_slot_grid(holder, page, f"Page {number}  ({used} / {len(page)})", pack=False))
            self.flow_blocks(holder, blocks)

        elif name == "Backpack":
            self.draw_backpacks(area, storage["backpacks"])

        elif name == "Personal Vault":
            self.add_slot_grid(area, storage["personal_vault"])

        elif name == "Wardrobe":
            self.add_slot_grid(area, storage["wardrobe"])

        elif name == "Sacks":
            if "Sacks Bag" in bags:
                bag = bags["Sacks Bag"]
                self.add_slot_grid(area, bag["slots"], f"Sacks Bag  ({bag['used']} / {len(bag['slots'])})")
            self.draw_sacks(area, storage["sacks"])

        else:  # one of the bags
            self.add_slot_grid(area, bags[name]["slots"])

    def add_inventory_grid(self, area, key):
        # 3 rows of 9, a line, then the hotbar (like SkyCrypt), all on one canvas
        grid = self.profile_data["inventory"][key]
        icons = self.item_icons.get("inventory", {}).get(key, {})
        items = grid["main"] + grid["hotbar"]
        pictures = (icons.get("main") or [None] * 27) + (icons.get("hotbar") or [None] * 9)
        tiles = []
        for item, icon in zip(items, pictures):
            filled = item["name"] != "Empty"
            tiles.append({
                "color": slot_color(item), "icon": icon,
                "fallback": item["name"][:2] if filled else None,   # no picture: first letters
                "fallback_color": RARITY_COLORS.get(item["rarity"], TEXT),
                "count": item.get("count", 0),
                "tooltip": item if filled else None,
            })
        TileGrid(area, self, tiles, columns=9, tile_size=SLOT_SIZE, icon_size=SLOT_ICON,
                 radius=8, inner_pad=3, gap=0, breaks={3: (44, "Hotbar")}).pack()

    def draw_backpacks(self, area, backpacks):
        chosen = getattr(self, "storage_backpack", 0)
        chosen = chosen if chosen < len(backpacks) else 0
        # picker: every backpack as a tile with its number, click one to open it
        icons = self.item_icons.get("storage", {})
        tiles = [{
            "color": blend(RARITY_COLORS.get(backpack["rarity"], MUTED), CARD, 0.72),
            "outline": ACCENT if index == chosen else None,
            "icon": icons.get(id(backpack["icon"])),
            "fallback": str(backpack["number"]), "fallback_color": TEXT,
            "caption": str(backpack["number"]),
            "caption_color": TEXT if index == chosen else MUTED,
            "tooltip": backpack["icon"] if backpack["icon"]["name"] != "Empty" else None,
        } for index, backpack in enumerate(backpacks)]

        def open_backpack(index):
            # only this section is redrawn, so the page stays where it is
            self.storage_backpack = index
            self.tooltip.close()
            for child in area.winfo_children():
                child.destroy()
            self.draw_backpacks(area, backpacks)

        TileGrid(area, self, tiles, columns=min(len(tiles), 9), tile_size=SLOT_SIZE, icon_size=SLOT_ICON - 6,
                 radius=8, inner_pad=3, gap=4, on_click=open_backpack).pack(pady=(0, 6))
        backpack = backpacks[chosen]
        self.add_slot_grid(area, backpack["slots"],
                           f"Backpack {backpack['number']}  \u00b7  {backpack['name']}  "
                           f"({backpack['used']} / {len(backpack['slots'])})")

    def draw_sacks(self, area, sacks):
        # every item in the sacks, biggest pile first; hover for the exact amount
        if not sacks:
            return
        icons = self.item_icons.get("sacks", {})
        displays = self.item_icons.get("sack_items", {})
        tiles = []
        for sack in sacks:
            display = displays.get(sack["id"])
            name = self.get_sack_name(sack["id"], display)
            rarity = display["rarity"] if display and not sack["id"].startswith("RUNE_") else None
            count = sack["count"]
            tiles.append({
                "color": slot_color({"name": name, "rarity": rarity}), "icon": icons.get(sack["id"]),
                "fallback": name[:2], "fallback_color": RARITY_COLORS.get(rarity, TEXT),
                "count_text": f"{count:,}" if count < 10_000 else format_money(count),
                "tooltip": {"name": name, "rarity": rarity, "lore": [f"§7In sacks: §e{count:,}"]},
            })
        block = ctk.CTkFrame(area, fg_color="transparent")
        block.pack()
        FastLabel(block, text="In your sacks", text_color=MUTED,
                  font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=4, pady=(8, 2))
        TileGrid(block, self, tiles, columns=9, tile_size=SLOT_SIZE, icon_size=SLOT_ICON,
                 radius=8, inner_pad=3, gap=0).pack(anchor="w")

    def add_slot_grid(self, parent, slots, title=None, pack=True):  # returns its block
        # one container (9 wide) as a single canvas, like the inventory
        block = ctk.CTkFrame(parent, fg_color="transparent")
        if pack:
            block.pack()                   # centred
        if title:
            FastLabel(block, text=title, text_color=MUTED,
                      font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=4, pady=(8, 2))
        icons = self.item_icons.get("storage", {})
        tiles = []
        for item in slots:
            filled = item["name"] != "Empty"
            tiles.append({
                "color": slot_color(item), "icon": icons.get(id(item)),
                "fallback": item["name"][:2] if filled else None,
                "fallback_color": RARITY_COLORS.get(item["rarity"], TEXT),
                "count": item.get("count", 0),
                "tooltip": item if filled else None,
            })
        TileGrid(block, self, tiles, columns=9, tile_size=SLOT_SIZE, icon_size=SLOT_ICON,
                 radius=8, inner_pad=3, gap=0).pack(anchor="w")
        return block

    def flow_blocks(self, holder, blocks):
        # side by side, as many per row as fit; re-flows when the window is resized
        # holder: an empty frame made with new_flow(), blocks: its children
        if not blocks:
            return
        gap = round(24 * ctk.ScalingTracker.get_widget_scaling(holder))
        state = {"per_row": None}

        def place(event=None):
            block_width = max(block.winfo_reqwidth() for block in blocks)
            width = holder.winfo_width() if holder.winfo_width() > 1 else self.get_page_width()
            per_row = max(1, width // (block_width + gap))
            old = state["per_row"]
            if per_row == old:
                return                    # same layout: nothing to move
            state["per_row"] = per_row
            # empty stretchy columns either side keep the blocks centred
            if old:
                holder.grid_columnconfigure(old + 1, weight=0)
            holder.grid_columnconfigure(0, weight=1)
            holder.grid_columnconfigure(per_row + 1, weight=1)
            for index, block in enumerate(blocks):
                block.grid(row=index // per_row, column=index % per_row + 1, sticky="nw",
                           padx=gap // 2, pady=(0, 6))

        place()
        holder.bind("<Configure>", place)

    def side_scroller(self, parent):
        # a frame that scrolls sideways (bar + Shift+wheel) when the window is too narrow for
        # what's in it; when there's room the bar hides and the content sits centred
        background = get_background(parent)
        holder = tk.Frame(parent, bg=background)
        holder.pack(fill="x")
        viewport = tk.Canvas(holder, bg=background, highlightthickness=0, bd=0, height=1,
                             xscrollincrement=round(30 * ctk.ScalingTracker.get_widget_scaling(parent)))
        viewport.side_scroll = True        # Shift+wheel looks for this
        viewport.pack(fill="x")
        bar = ctk.CTkScrollbar(holder, orientation="horizontal", command=viewport.xview, height=14)
        viewport.configure(xscrollcommand=bar.set)
        inner = tk.Frame(viewport, bg=background)
        window = viewport.create_window(0, 0, anchor="nw", window=inner)
        state = {"bar": False}

        def narrowest():
            # widest grid inside: grids never shrink, rows of blocks re-flow around them
            widths, pending = [0], list(inner.winfo_children())
            while pending:
                widget = pending.pop()
                if isinstance(widget, TileGrid):
                    widths.append(widget.winfo_reqwidth())
                pending.extend(widget.winfo_children())
            return max(widths) + round(8 * ctk.ScalingTracker.get_widget_scaling(parent))

        def fit(event=None):
            view = viewport.winfo_width()
            if view <= 1:
                return
            need = narrowest()
            width = max(view, need)
            height = max(1, inner.winfo_reqheight())
            viewport.itemconfigure(window, width=width)
            viewport.configure(height=height, scrollregion=(0, 0, width, height))
            show = need > view
            if show != state["bar"]:
                state["bar"] = show
                if show:
                    bar.pack(fill="x", pady=(4, 0))
                else:
                    bar.pack_forget()
                    viewport.xview_moveto(0)

        viewport.bind("<Configure>", fit, add="+")
        inner.bind("<Configure>", fit, add="+")
        return inner

    def scroll_sideways(self, event):
        # Shift+wheel over a side scroller moves it left/right
        widget = self.winfo_containing(event.x_root, event.y_root)
        while widget is not None:
            if getattr(widget, "side_scroll", False):
                up = event.delta > 0 or event.num == 4       # Windows: delta, Linux: button 4 / 5
                widget.xview_scroll(-1 if up else 1, "units")
                return
            widget = widget.master

    def new_flow(self, area):
        holder = ctk.CTkFrame(area, fg_color="transparent")
        holder.pack(fill="x")
        return holder

    def add_pet_grid(self, card, pets, missing=False):  # one canvas, not ~3 widgets per pet
        # SkyCrypt-style: rarity coloured squares with the level underneath
        icons = self.item_icons.get("pets", {})
        tiles = []
        for pet in pets:
            if missing:
                caption, caption_color = pet["name"], MUTED
            else:
                caption = f"LVL {pet['level']}"
                caption_color = ACCENT if pet["level"] >= pet["max_level"] else TEXT
            colour = RARITY_COLORS.get(pet["rarity_name"], MUTED)
            tiles.append({
                "color": EMPTY_SLOT if missing else blend(colour, CARD, 0.74),
                "outline": None if missing else blend(colour, CARD, 0.35),
                "icon": icons.get((pet["type"], pet["rarity"], pet.get("skin"))),
                "fallback": pet["name"][:2], "fallback_color": colour,
                "caption": caption, "caption_color": caption_color,
                "tooltip": self.get_pet_tooltip(pet, missing),
            })
        TileGrid(card, self, tiles, columns=12, caption_size=11 if missing else 12,
                 fallback_size=16, fill=True).pack(padx=12, pady=(0, 12))

    def add_pet_tile(self, parent, pet, show_level=True, missing=False):
        colour = EMPTY_SLOT if missing else blend(RARITY_COLORS.get(pet["rarity_name"], MUTED), CARD, 0.74)
        tile = ctk.CTkFrame(parent, width=56, height=56, fg_color=colour, corner_radius=10,
                            border_width=0 if missing else 2,
                            border_color=blend(RARITY_COLORS.get(pet["rarity_name"], MUTED), CARD, 0.35))
        tile.pack_propagate(False)

        icon = self.item_icons.get("pets", {}).get((pet["type"], pet["rarity"], pet.get("skin")))
        if icon is not None:
            picture = ctk.CTkImage(light_image=icon, dark_image=icon, size=(44, 44))
            label = FastLabel(tile, image=picture, text="")
            label.place(relx=0.5, rely=0.5, anchor="center")
            if icon.info.get("late"):
                LATE_LABELS.setdefault(id(icon), []).append((label, (44, 44)))
        else:
            FastLabel(tile, text=pet["name"][:2], text_color=TEXT,
                         font=ctk.CTkFont(size=16, weight="bold")).place(relx=0.5, rely=0.5, anchor="center")
        return tile

    def get_pet_tooltip(self, pet, missing=False):
        # in-game style lore for the hover box (same tooltip as gear)
        rarity_code = RARITY_CODES.get(pet["rarity_name"], "§f")
        if missing:
            return {"name": pet["name"], "rarity": pet["rarity_name"],
                    "lore": [f"{rarity_code}§l{pet['rarity_name'].upper()} PET", "", "§cNot collected yet"]}

        lore = [f"§8{pet['rarity_name']} Pet"]
        if pet["stats"]:
            lore.append("")
            for stat, value in pet["stats"].items():
                lore.append(f"§7{stat.replace('_', ' ').title()}: §a+{format_stat(value)}")

        lore.append("")
        if pet["held_item_name"]:
            lore.append(f"§7Held Item: §6{pet['held_item_name']}")
        if pet["skin_name"]:
            lore.append(f"§7Skin: §d{pet['skin_name']}")
        if pet["candy_used"]:
            lore.append(f"§7Pet Candy Used: §e{pet['candy_used']}§7/§e10")

        if pet["xp_needed"] is None:
            lore.append("§b§lMAX LEVEL")
        else:
            percent = pet["current_xp"] / pet["xp_needed"] * 100
            lore.append(f"§7Progress to Level {pet['level'] + 1}: §e{percent:.1f}%")
            lore.append(f"§e{format_money(pet['current_xp'])}§6/§e{format_money(pet['xp_needed'])}")
        lore.append(f"§7Total XP: §e{format_money(pet['exp'])}")

        return {"name": f"[Lvl {pet['level']}] {pet['name']}", "rarity": pet["rarity_name"], "lore": lore}

    # ================= building blocks =================

    def clear_content(self):
        self.tooltip.close()
        for widget in self.pages_holder.winfo_children():
            widget.destroy()
        self.page_frames = {}
        self.page_frame = None

    def show_message(self, text):
        FastLabel(self.page_frame, text=text, text_color=MUTED).pack(pady=60)

    def add_card(self, title, parent=None, outline=False):  # optional outline
        # A rounded box with a bold title, like the sections on SkyCrypt
        # outline: True = grey, or a colour like "#3fbf5f"
        # outline: a colour like the floor cards' green / red, otherwise the soft grey edge
        card = ctk.CTkFrame(parent or self.page_frame, fg_color=CARD, corner_radius=14,
                            border_width=2 if isinstance(outline, str) else 1,
                            border_color=outline if isinstance(outline, str) else CARD_OUTLINE)
        card.pack(fill="x", padx=8, pady=8)
        FastLabel(
            card, text=title, font=ctk.CTkFont(size=17, weight="bold")
        ).pack(anchor="w", padx=18, pady=(14, 8))
        return card

    def add_stat_boxes(self, stats):
        # a row of cards: small grey label, big value (wraps to more rows when narrow)
        def draw(panel, width):
            px = panel.px
            gap = px(16)
            left, inner = px(8), width - px(16)
            per_row = max(1, min(len(stats), int((inner + gap) // px(200))))
            box_width = (inner - gap * (per_row - 1)) / per_row
            box_height = px(84)
            for index, (label, value) in enumerate(stats):
                x = left + (index % per_row) * (box_width + gap)
                y = px(4) + (index // per_row) * (box_height + gap)
                panel.outlined_box(x, y, x + box_width, y + box_height, CARD, CARD_OUTLINE, radius=14, thickness=1)
                panel.text(x + px(18), y + px(26), label, MUTED, size=13)
                panel.text(x + px(18), y + px(56), str(value), size=20, bold=True)
            rows = (len(stats) + per_row - 1) // per_row
            return px(4) + rows * (box_height + gap) - gap + px(8)

        panel = DrawnPanel(self.page_frame, self, draw)
        panel.pack(fill="x", pady=(8, 0))
        panel.draw_now(self.get_page_width() - 16)

    def add_note(self, parent, text):
        FastLabel(parent, text=text, text_color=MUTED).pack(anchor="w", padx=18, pady=(0, 14))

    def draw_stat_row(self, panel, left, top, width, stats, tooltips=None, icons=None, boxes=None):
        # a row of "small grey label / big value" pairs, spread evenly
        # tooltips: one hover box per pair (e.g. dungeon floors); icons: a picture before each pair
        # boxes: an outline colour -> each pair sits in its own outlined box
        px = panel.px
        column = width / max(1, len(stats))
        inset = px(10) if boxes else 0          # content starts this far inside its box
        for index, (label, value) in enumerate(stats):
            start = left + index * column
            if boxes:
                panel.outlined_box(start, top + px(2), start + column - px(10), top + px(66), None, boxes)
            x, y = start + inset, top + (px(6) if boxes else 0)
            if icons and index < len(icons) and icons[index] is not None:
                panel.picture(x, y + px(26), icons[index], px(36), anchor="w")   # boss head
                x += px(44)
            panel.text(x, y + px(10), label, MUTED)
            panel.text(x, y + px(34), str(value), size=20, bold=True)
            if tooltips and tooltips[index]:
                if boxes:
                    panel.hover_box(start, top + px(2), start + column - px(10), top + px(66), tooltips[index])
                else:
                    panel.hover_box(start - px(8), top, start + column - px(12), top + px(52), tooltips[index])
        return top + (px(72) if boxes else px(56))

    def get_floor_tooltip(self, floor, master):
        # in-game style lore for one dungeon floor's run stats
        stats = floor["stats"]
        lore = [f"§7Completions: §a{int(floor['completions']):,}"]
        if "times_played" in stats:
            lore.append(f"§7Times Played: §f{int(stats['times_played']):,}")
        if "best_score" in stats:
            score = int(stats["best_score"])
            lore.append(f"§7Best Score: {get_score_grade(score)} §8({score})")
        lore.append("")
        for key, label in (("fastest_time", "Fastest Run"), ("fastest_time_s", "Fastest S"),
                           ("fastest_time_s_plus", "Fastest S+")):
            if key in stats:
                lore.append(f"§7{label}: §e{format_run_time(stats[key])}")
        lore.append("")
        for key, label in (("mobs_killed", "Mobs Killed"), ("most_mobs_killed", "Most Mobs in a Run"),
                           ("watcher_kills", "Watcher Kills")):
            if key in stats:
                lore.append(f"§7{label}: §f{int(stats[key]):,}")
        damage = {key[len("most_damage_"):]: value for key, value in stats.items() if key.startswith("most_damage_")}
        if damage:
            best_class = max(damage, key=damage.get)
            lore.append(f"§7Most Damage: §c{format_money(damage[best_class])} §8({best_class.title()})")
        if "most_healing" in stats:
            lore.append(f"§7Most Healing: §a{format_money(stats['most_healing'])}")
        while lore and lore[-1] == "":
            lore.pop()
        if len(lore) == 1 and not floor["completions"]:
            lore = ["§8No runs on this floor yet."]
        name = (f"{'Master Mode' if master else 'Catacombs'} Floor {floor['floor']}"
                if floor["floor"] else "The Entrance")
        return {"name": name, "rarity": "Epic" if master else "Rare", "lore": lore}

    def draw_level_grid(self, panel, width, levels):
        # skills and dungeon classes: two progress bars per row
        px = panel.px
        left, inner = px(16), width - px(32)
        column = (inner - px(24)) / 2
        y = 0
        for index, level_data in enumerate(levels):
            x = left + (index % 2) * (column + px(24))
            y = self.draw_level_bar(panel, x, (index // 2) * px(66), column, level_data)
        return y + px(10)

    def draw_level_bar(self, panel, x, y, width, level_data):
        # anything with name/level/max_level/current_xp/xp_needed/overflow_xp
        px = panel.px
        panel.text(x, y + px(10), level_data["name"], size=14, bold=True)
        if level_data["level"] >= level_data["max_level"]:
            fill, color = 1, ACCENT
            xp_text = f"MAX  \u00b7  Overflow {format_money(level_data['overflow_xp'])} XP"
        else:
            needed = level_data["xp_needed"]
            fill, color = (level_data["current_xp"] / needed if needed else 0), BLUE
            xp_text = f"{format_money(level_data['current_xp'])} / {format_money(needed)} XP"
        panel.text(x + width, y + px(10), str(level_data["level"]), color, size=14, bold=True, anchor="e")
        panel.bar(x, y + px(24), width, px(12), fill, color)
        panel.text(x, y + px(48), xp_text, MUTED, size=12)
        return y + px(58)



if __name__ == "__main__":
    if START_FLAG in sys.argv:
        # the .exe (later) launched itself as the start screen
        start_screen_main(sys.argv[sys.argv.index(START_FLAG) + 1:])
    elif BUILD_FLAG in sys.argv:
        build_heads_main()           # the .exe (later) launched itself as the head builder
    else:
        app = SkyblockApp()
        app.after(5000, start_head_builder)   # first run only, after the first page is up
        app.mainloop()

