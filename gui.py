"""Desktop window for SkyBlock Stats, built with CustomTkinter.

This file only DISPLAYS data. All the stats come from the same functions
Main.py uses (get_profile_data and friends), so nothing here does maths.

Layout: a menu on the left (like AlecaFrame), and the chosen page on the right.
"""

import ctypes
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont  # <<< NEW
from ctypes import wintypes

import customtkinter as ctk
import httpx
from PIL import Image, ImageDraw, ImageTk

from api import InvalidUsernameError, load_skyblock_data
from formatting import format_money, format_level
from Main import get_selected_profile, get_profile_data, get_player_profiles, find_profile  # <<< CHANGED
from textures import TextureLoader
from storage import (save_last_search, load_last_search, get_saved_age_text,  # <<< CHANGED
                     get_profile_choice, save_profile_choice)
from startscreen import APP_NAME, START_FLAG, StartScreen, blend, main as start_screen_main  # <<< NEW


# ---------- colours ----------

ACCENT = "#7c4dff"         # highlighted menu item
SIDEBAR = "#1b1b22"
CARD = "#26262e"
GOLD = "#f5b82e"
GREEN = "#3fbf5f"
RED = "#ff5555"
MUTED = "#9a9a9a"

RARITY_COLORS = {
    "Common": "#ffffff",
    "Uncommon": "#55ff55",
    "Rare": "#6b8cff",
    "Epic": "#c34fd6",
    "Legendary": "#ffaa00",
    "Mythic": "#ff55ff",
    "Divine": "#55ffff",
    "Special": "#ff5555",
    "Very Special": "#ff5555",
}

# Minecraft colour code for each rarity (for tooltips)
RARITY_CODES = {
    "Common": "§f", "Uncommon": "§a", "Rare": "§9", "Epic": "§5", "Legendary": "§6",
    "Mythic": "§d", "Divine": "§b", "Special": "§c", "Very Special": "§c",
}

ROMAN_TIERS = ["I", "II", "III", "IV", "V"]

# slayer boss heads: Minecraft skin hashes (same heads SkyCrypt uses)  # <<< NEW
SLAYER_HEADS = {
    "zombie": "1fc0184473fe882d2895ce7cbc8197bd40ff70bf10d3745de97b6c2a9c5fc78f",
    "spider": "9d7e3b19ac4f3dee9c5677c135333b9d35a7f568b63d1ef4ada4b068b5a25",
    "wolf": "f83a2aa9d3734b919ac24c9659e5e0f86ecafbf64d4788cfa433bbec189e8",
    "enderman": "1b09a3752510e914b0bdc9096b392bb359f7a8e8a9566a02e7f66faff8d6f89e",
    "blaze": "b20657e24b56e1b2f8fc219da1de788c0c24f36388b1a409d0cd2d8dba44aa3b",
    "vampire": "5aa29ea961757dc3c90bfabf302c5abe9d308fb4a7d3864e5788ad2cc9160aa2",
}

# slide-in offsets (pixels) per animation frame, ease-out
SLIDE_STEPS = [26, 17, 11, 7, 4, 2, 1, 0]

# hidden pages sit this far left: outside the window, so they cost nothing to keep  # <<< NEW
OFFSCREEN_X = -20000
ROW_HOVER = "#34343f"       # background of the item row you're hovering

# Minecraft's colour codes: "§6" means gold text, "§l" means bold, "§r" resets
MINECRAFT_COLORS = {
    "0": "#000000", "1": "#0000aa", "2": "#00aa00", "3": "#00aaaa",
    "4": "#aa0000", "5": "#aa00aa", "6": "#ffaa00", "7": "#aaaaaa",
    "8": "#555555", "9": "#5555ff", "a": "#55ff55", "b": "#55ffff",
    "c": "#ff5555", "d": "#ff55ff", "e": "#ffff55", "f": "#ffffff",
}

# The menu: (group title, [(page name, is it ready yet?)])
MENU = [
    ("ITEMS", [("Gear", True), ("Accessories", True), ("Pets", True), ("Inventory", True),  # <<< CHANGED
               ("Storage", False)]),  # <<< NEW: ender chest, backpacks, bags later),
    ("COMBAT", [("Dungeons", True), ("Slayer", True)]),
    ("PROGRESS", [("Collections", False), ("Minions", False)]),
]


def remove_hidden_icons(text):
    # Hypixel draws some symbols with its own texture pack (characters U+E000-U+F8FF).
    # No normal font has them, so they'd show up as empty boxes.
    return "".join(char for char in text if not "\ue000" <= char <= "\uf8ff").strip()


def split_color_codes(text):
    """Turn "§6Gold §lBold" into pieces: [("Gold ", "#ffaa00", False), ("Bold", "#ffaa00", True)]"""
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
    """The box that pops up when you hover over an item, like in game.

    Each item row is a "hover box". While the mouse is anywhere inside that
    box the tooltip stays open and follows the mouse; leave the box and it
    closes. Moving into a different row switches straight to that item.
    """

    def __init__(self, root):
        self.root = root
        self.window = None
        self.row = None        # the row (hover box) the tooltip belongs to
        self.tile = None       # or: (grid, tile number) for canvas grids  # <<< NEW

    def open_for_tile(self, grid, index, item, build=None):  # <<< NEW
        # TileGrid does its own hover tracking; this just shows the window
        if self.tile == (grid, index):
            return
        self.close()
        self.tile = (grid, index)
        (build or self.build_window)(item)
        self.follow_pointer()

    def follow_pointer(self):  # <<< NEW
        if self.window:
            self.place_near(*self.root.winfo_pointerxy())

    def attach(self, row, item, build=None):
        # Entering any part of the row (background, picture, name, stars) opens it.
        # build: which window to make, item lore by default
        for widget in [row] + all_children(row):
            widget.bind("<Enter>", lambda event: self.open_for(row, item, build), add="+")

    def open_for(self, row, item, build=None):
        if row is self.row:
            return                     # already showing this item
        self.close()
        self.row = row
        set_row_color(row, ROW_HOVER)   # highlight the hovered row  # <<< CHANGED
        (build or self.build_window)(item)
        self.follow_mouse()

    def follow_mouse(self):
        # Checked every 30ms: is the mouse still inside the row's box?
        if self.row is None:
            return
        mouse_x, mouse_y = self.root.winfo_pointerxy()
        left, top = self.row.winfo_rootx(), self.row.winfo_rooty()
        right, bottom = left + self.row.winfo_width(), top + self.row.winfo_height()

        if left <= mouse_x < right and top <= mouse_y < bottom:
            self.place_near(mouse_x, mouse_y)
            self.root.after(30, self.follow_mouse)
        else:
            self.close()

    def build_window(self, item):
        border = RARITY_COLORS.get(item["rarity"], MUTED)
        self.window = tk.Toplevel(self.root)
        self.window.overrideredirect(True)          # no title bar or buttons
        self.window.configure(bg=border)            # shows as a coloured border

        lines = [f"§l{remove_hidden_icons(item['name'])}"] + item["lore"]
        text = tk.Text(
            self.window, bg="#140c1c", relief="flat", padx=12, pady=10,
            font=("Segoe UI", 10), highlightthickness=0, cursor="arrow",
            width=max(len(remove_codes(line)) for line in lines) + 2,
            height=len(lines),
        )
        text.pack(padx=2, pady=2)

        for line_number, line in enumerate(lines):
            for piece, color, bold in split_color_codes(remove_hidden_icons(line)):
                tag = f"{color}-{bold}"
                text.tag_configure(tag, foreground=color,
                                   font=("Segoe UI", 10, "bold" if bold else "normal"))
                text.insert("end", piece, tag)
            if line_number < len(lines) - 1:
                text.insert("end", "\n")

        # the item name at the top uses the rarity colour
        text.tag_add("title", "1.0", "1.end")
        text.tag_configure("title", foreground=border, font=("Segoe UI", 11, "bold"))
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
                 font=("Segoe UI", 11, "bold")).grid(row=0, column=0, columnspan=4, sticky="w")
        tk.Label(box, text="Networth calculations by SkyHelper.", bg=bg,
                 fg=MUTED, font=("Segoe UI", 9, "italic")).grid(row=1, column=0, columnspan=4, sticky="w")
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
                     font=("Segoe UI", 10)).grid(row=index, column=0, sticky="e", padx=(0, 8))

            bar = tk.Canvas(box, width=bar_width, height=14, bg=bg, highlightthickness=0)
            bar.grid(row=index, column=1, sticky="w")
            fill = max(2, int(bar_width * value / biggest))   # tiny ones still show a sliver
            bar.create_rectangle(0, 1, fill, 13, fill=GREEN, width=0)

            tk.Label(box, text=format_money(value), bg=bg, fg="white",
                     font=("Segoe UI", 10, "bold")).grid(row=index, column=2, sticky="e", padx=(10, 8))
            tk.Label(box, text=percent_text, bg=bg, fg=MUTED,
                     font=("Segoe UI", 10)).grid(row=index, column=3, sticky="e")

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
            tk.Label(line, text=label, bg=bg, fg="white", font=("Segoe UI", 10)).pack(side="left")
            tk.Label(line, text=f" {value}", bg=bg, fg="white",
                     font=("Segoe UI", 10, "bold")).pack(side="left")

        tk.Label(box, text="Total Networth:", bg=bg, fg="white",
                 font=("Segoe UI", 10)).grid(row=bottom + 3, column=0, columnspan=4, sticky="w", pady=(6, 0))
        tk.Label(box, text=f"{networth['total']:,.0f} ({format_money(networth['total'])})",
                 bg=bg, fg="white", font=("Segoe UI", 10, "bold")).grid(
                     row=bottom + 4, column=0, columnspan=4, sticky="w")

        # warn when part of the data couldn't load
        missing = []
        if not networth["items_info_loaded"]:
            missing.append("star/gem data")
        if not networth["museum_loaded"]:
            missing.append("museum")
        if missing:
            tk.Label(box, text="Missing: " + ", ".join(missing), bg=bg, fg=RED,
                     font=("Segoe UI", 9, "italic")).grid(row=bottom + 5, column=0, columnspan=4, sticky="w")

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
        if self.row is not None and self.row.winfo_exists():
            set_row_color(self.row, "transparent")  # <<< CHANGED
        self.row = None
        if self.tile is not None:  # <<< NEW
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


# ---------- light labels ----------  # <<< NEW
# A CTkLabel is really 3 little windows (frame + canvas + label), and Windows
# repaints every one of them each time the app is resized. FastLabel is a single
# plain tkinter label that takes the same options, so pages draw ~3x less.

DEFAULT_TEXT_COLOR = "#DCE4EE"     # CustomTkinter's dark-mode label colour
DEFAULT_FONT = ("Roboto", 13, "normal")


def get_background(widget):
    # the colour actually showing behind a widget ("transparent" means: ask the parent)
    while widget is not None:
        try:
            color = widget.cget("fg_color")
        except (ValueError, tk.TclError):
            return widget.cget("bg")           # plain tkinter widget: bg is real
        if color != "transparent":
            return color[1] if isinstance(color, (list, tuple)) else color   # dark mode
        widget = widget.master
    return "#242424"


class FastLabel(tk.Label):
    """Drop-in for ctk.CTkLabel: same options, one window instead of three."""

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
            options["fg"] = color[1] if isinstance(color, (list, tuple)) else color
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


class BITMAPINFOHEADER(ctypes.Structure):  # <<< NEW (for grab_widget)
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long),
                ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


def grab_widget(widget):  # <<< NEW
    """Picture of a widget exactly as it looks right now (Windows only), or None."""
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


# ---------- tile grids ----------  # <<< NEW
# A grid of 100 pets used to be ~300 widgets (each one a window Windows has to
# create and repaint). TileGrid draws the whole grid on ONE canvas instead:
# rounded squares, pictures and text are just drawings, not windows.

TILE_PICTURES = {}     # smooth rounded squares, shared by every grid
ICON_PHOTOS = {}       # item pictures already turned into tkinter images


def rounded_tile(width, height, radius, color):
    # rounded rectangle drawn 4x bigger then shrunk: smooth corners
    key = (width, height, radius, color)
    if key not in TILE_PICTURES:
        big = Image.new("RGBA", (width * 4, height * 4), (0, 0, 0, 0))
        ImageDraw.Draw(big).rounded_rectangle(
            (0, 0, width * 4 - 1, height * 4 - 1), radius * 4, fill=color)
        TILE_PICTURES[key] = big.resize((width, height), Image.LANCZOS)
    return TILE_PICTURES[key]


def get_photo(picture, size, key=None):
    # PIL picture -> tkinter image at this size, made once and reused
    key = key or (id(picture), size)
    if key not in ICON_PHOTOS:
        if picture.size != size:
            picture = picture.resize(size)
        ICON_PHOTOS[key] = (picture, ImageTk.PhotoImage(picture))   # picture kept alive too
    return ICON_PHOTOS[key][1]


class TileGrid(tk.Canvas):
    """A whole grid of tiles on ONE canvas (Windows sees one widget, not hundreds).

    tiles: list of dicts, all keys optional except color:
        color, icon (PIL), fallback (text when no icon), fallback_color,
        caption, caption_color, caption_bold, count, tooltip (item), build,
        badge (colour of a small dot in the top-right corner)
    """

    def __init__(self, parent, app, tiles, columns, tile_size=56, icon_size=44,
                 radius=10, inner_pad=4, gap=6, caption_size=12, fallback_size=14,
                 breaks=None):
        self.scale = scale = ctk.ScalingTracker.get_widget_scaling(parent)
        self.app = app
        self.tiles = tiles
        self.hover_index = None
        breaks = breaks or {}              # {row number: extra space above it (a line is drawn)}

        def px(value):
            return round(value * scale)

        super().__init__(parent, bg=get_background(parent), highlightthickness=0, bd=0)
        cell_width = tile_size + 2 * inner_pad

        # pass 1: draw captions to measure them (long names can wrap to 2-3 lines)
        caption_ids, caption_heights = [], []
        for tile in tiles:
            if tile.get("caption"):
                item_id = self.create_text(
                    0, 0, text=tile["caption"], fill=tile.get("caption_color", "#ffffff"),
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
                line_y = y + px(breaks[row]) / 2 - px(gap) / 2
                self.create_line(px(4), line_y, columns * px(cell_width + gap) - px(gap) - px(4), line_y,
                                 fill="#3a3a46", width=px(2))
                y += px(breaks[row])
            captions = caption_heights[row * columns:(row + 1) * columns]
            height = px(inner_pad * 2 + tile_size) + (max(captions) + px(2) if max(captions) else 0)
            row_tops.append((y, height))
            y += height + px(gap)

        self.configure(width=columns * px(cell_width + gap) - px(gap), height=max(y - px(gap), 1))

        # hover highlight: one rounded picture moved to whichever tile is hovered
        hover_height = max(height for _, height in row_tops) if row_tops else 1
        self.hover_photos = {}
        self.hover_id = self.create_image(0, 0, anchor="nw", state="hidden")

        self.cells = []
        for index, tile in enumerate(tiles):
            row, column = divmod(index, columns)
            top, height = row_tops[row]
            left = column * px(cell_width + gap)
            self.cells.append((left, top, left + px(cell_width), top + height))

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
                                 fill=tile.get("fallback_color", "#ffffff"),
                                 font=("Roboto", -px(fallback_size), "bold"))

            if tile.get("count", 0) > 1:     # stack size, bottom-right of the square
                self.create_text(left + px(inner_pad + tile_size - 4), top + px(inner_pad + tile_size - 2),
                                 text=str(tile["count"]), anchor="se", fill="#ffffff",
                                 font=("Roboto", -px(12), "bold"))

            if tile.get("badge"):            # small dot, top-right corner  # <<< NEW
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

        self.bind("<Motion>", self.on_motion)
        self.bind("<Leave>", lambda event: self.app.tooltip.close())

    def tile_at(self, x, y):
        for index, (left, top, right, bottom) in enumerate(self.cells):
            if left <= x < right and top <= y < bottom:
                return index
        return None

    def on_motion(self, event):
        index = self.tile_at(event.x, event.y)
        if index is None or self.tiles[index].get("tooltip") is None:
            self.app.tooltip.close()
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


def set_row_color(row, color):  # <<< NEW
    # hover highlight: the row and the light labels sitting straight on it
    row.configure(fg_color=color)
    background = get_background(row)
    for child in row.winfo_children():
        if isinstance(child, FastLabel) and child.follows_background:
            child.configure(bg=background)


# start screen: see startscreen.py (own window + thread, so it animates smoothly)


class SkyblockApp(ctk.CTk):

    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")

        self.title(APP_NAME)  # <<< CHANGED
        self.geometry("1100x760")
        self.minsize(860, 560)

        self.profile_data = None      # filled in after a search
        self.profile_id = None        # profile on screen  # <<< NEW
        self.username = None
        self.item_icons = {}          # gear pictures, made during the search
        self.textures = TextureLoader()
        self.tooltip = ItemTooltip(self)
        self.current_page = "Gear"     # the section shown under the overview
        self.menu_buttons = {}
        self.page_frames = {}          # sections already built, reused when switching  # <<< NEW
        self.page_frame = None         # the section being built right now  # <<< NEW
        self.result_id = 0             # bumps on every new result (stops old pre-builds)  # <<< NEW
        self.slide_id = 0              # bumps on every page switch (stops old animations)  # <<< NEW
        self.visible_page = None       # the page on top right now  # <<< NEW
        self.resize_job = None         # pending "drag stopped" check  # <<< NEW
        self.freeze_label = None       # picture of the page shown while dragging  # <<< NEW

        self.build_sidebar()
        self.build_main_area()
        self.show_page(self.current_page)

        # start screen on top until everything's loaded  # <<< CHANGED
        # window starts see-through, so nothing shows before the start screen is up
        self.start_screen = None
        try:
            self.attributes("-alpha", 0.0)
        except tk.TclError:
            pass
        self.after(10, self.open_start_screen)

    def open_start_screen(self):  # <<< NEW
        self.update_idletasks()           # window needs its real size and position first
        self.start_screen = StartScreen(self, ctk.ScalingTracker.get_widget_scaling(self))
        self.bind("<Configure>", self.on_window_moved, add="+")
        self.after(15000, self.finish_startup)       # never stuck on it, whatever happens
        self.after(100, self.load_saved_search)  # <<< NEW: last player on start
        self.wait_for_start_screen(time.time())

    def wait_for_start_screen(self, since):  # <<< NEW
        # fade in only once the start screen covers the window (max 2 s wait)
        ready = self.start_screen is None or self.start_screen.is_ready()
        if ready or time.time() - since > 2:
            self.fade_in()
        else:
            self.after(10, self.wait_for_start_screen, since)

    def on_window_moved(self, event):  # <<< NEW
        # start screen follows the app window if it's moved or resized while loading
        if event.widget is self and self.start_screen is not None:
            self.start_screen.move(self)

    def fade_in(self, step=0):  # <<< NEW
        # whole window goes from see-through to solid over ~0.3 s
        try:
            self.attributes("-alpha", min(1.0, step / 18))
        except tk.TclError:
            return                     # this system can't do see-through windows
        if step < 18:
            self.after(16, self.fade_in, step + 1)

    def finish_startup(self):  # <<< NEW
        if self.start_screen is not None:
            self.start_screen.close()
            self.start_screen = None

    def startup_status(self, text):  # <<< NEW
        if self.start_screen is not None:
            self.start_screen.set_status(text)

    # ================= layout =================

    def build_sidebar(self):
        sidebar = ctk.CTkFrame(self, width=230, corner_radius=0, fg_color=SIDEBAR)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)   # keep it 230 wide

        # --- search ---
        self.username_entry = ctk.CTkEntry(
            sidebar, placeholder_text="Minecraft username", height=34
        )
        self.username_entry.pack(fill="x", padx=12, pady=(16, 6))
        # Pressing Enter does the same as clicking Search
        self.username_entry.bind("<Return>", lambda event: self.start_search())

        self.search_button = ctk.CTkButton(
            sidebar, text="Search", height=32, fg_color=ACCENT, command=self.start_search
        )
        self.search_button.pack(fill="x", padx=12)

        # --- player card (filled in after a search) ---
        self.player_card = ctk.CTkFrame(sidebar, fg_color=CARD, corner_radius=10)
        self.player_card.pack(fill="x", padx=12, pady=12)
        self.player_name_label = FastLabel(
            self.player_card, text="No player loaded",
            font=ctk.CTkFont(size=14, weight="bold"), anchor="w"
        )
        self.player_name_label.pack(fill="x", padx=12, pady=(8, 0))
        self.player_info_label = FastLabel(
            self.player_card, text="Search for someone above", text_color=MUTED, anchor="w"
        )
        self.player_info_label.pack(fill="x", padx=12, pady=(0, 8))

        # profile switcher: only shown once a player is loaded  # <<< NEW
        self.skyblock_data = None          # raw data of the player on screen, reused when switching
        self.profile_choices = {}          # menu text -> profile id
        self.profile_menu = ctk.CTkOptionMenu(
            self.player_card, values=[""], command=self.on_profile_chosen,
            fg_color="#33333d", button_color="#3d3d49", button_hover_color="#4a4a58",
            dropdown_fg_color=CARD, height=28,
        )

        # --- credit (Hypixel's texture licence: don't claim the art or imply endorsement) ---
        FastLabel(
            sidebar, text="Item textures © Hypixel Inc.\nNot affiliated with Hypixel",
            text_color="#5c5c66", font=ctk.CTkFont(size=10), justify="left", anchor="w",
        ).pack(side="bottom", fill="x", padx=16, pady=10)

        # --- menu ---
        for group_title, pages in MENU:
            FastLabel(
                sidebar, text=group_title, text_color=MUTED,
                font=ctk.CTkFont(size=11, weight="bold"), anchor="w"
            ).pack(fill="x", padx=20, pady=(10, 2))

            for page_name, is_ready in pages:
                button = ctk.CTkButton(
                    sidebar,
                    text=page_name if is_ready else f"{page_name}  (soon)",
                    anchor="w",
                    height=34,
                    fg_color="transparent",
                    hover_color="#2e2e38",
                    text_color="#ffffff" if is_ready else "#5c5c66",
                    state="normal" if is_ready else "disabled",
                    # page=page_name remembers which page THIS button is for
                    command=lambda page=page_name: self.show_page(page),
                )
                button.pack(fill="x", padx=10, pady=1)
                self.menu_buttons[page_name] = button

    def build_main_area(self):
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(side="left", fill="both", expand=True)

        header = ctk.CTkFrame(main, fg_color="transparent")
        header.pack(fill="x", padx=24, pady=(16, 4))
        self.page_title = FastLabel(
            header, text=APP_NAME, font=ctk.CTkFont(size=24, weight="bold")  # <<< CHANGED
        )
        self.page_title.pack(side="left")
        self.status_label = FastLabel(header, text="", text_color=MUTED)
        self.status_label.pack(side="right")

        # Each section gets its own scrolling area, stacked in here.  # <<< CHANGED
        # Switching just swaps which one is on top, so nothing is redrawn.
        self.pages_holder = ctk.CTkFrame(main, fg_color="transparent")
        self.pages_holder.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        # resizing: only the visible page follows, and only once dragging stops  # <<< NEW
        self.pages_holder.bind("<Configure>", self.on_resize)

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

    def search(self, username, saved=None, profile_id=None):  # <<< CHANGED
        # Runs on the background thread: no window changes allowed in here
        # saved: a saved lookup to show first (app start), then refresh it
        # profile_id: keep showing this profile (refresh after switching), None = selected one
        age = None
        profile_id = profile_id or get_profile_choice(username)  # <<< NEW: last profile picked for them
        if saved is not None:
            age = get_saved_age_text(saved.get("saved_at"))
            result = self.build_result(saved["data"], profile_id)
            self.after(0, self.show_result, username, result, f"Saved data ({age}) · refreshing...")

        try:
            skyblock_data = load_skyblock_data(username)
            # same player still on screen: stay on whatever profile they switched to  # <<< NEW
            if profile_id is None and self.username and self.username.lower() == username.lower():
                profile_id = self.profile_id
            result = self.build_result(skyblock_data, profile_id)
            if result[0] == "ok":
                try:
                    save_last_search(username, skyblock_data)  # <<< NEW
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
        self.after(0, self.show_result, username, result)

    def build_result(self, skyblock_data, profile_id=None):  # <<< CHANGED
        # raw API data -> ("ok", (profile_data, icons, skyblock_data, profile id)) or ("error", text)
        try:
            if profile_id:                                         # <<< NEW: a profile picked in the menu
                selected_profile = find_profile(skyblock_data["profiles"], profile_id)
            else:
                selected_profile = get_selected_profile(skyblock_data["profiles"])

            if selected_profile is None:
                result = ("error", "No selected SkyBlock profile found.")
            else:
                profile_data = get_profile_data(
                    selected_profile,
                    skyblock_data["uuid"],
                    skyblock_data["skills_resource"],
                    skyblock_data["prices"],
                    skyblock_data["items_info"],
                    skyblock_data["museum"],
                    skyblock_data["pet_numbers"],
                    skyblock_data.get("accessory_constants"),  # <<< NEW (.get: old saves lack it)
                )
                # Make the item pictures here too: head skins get downloaded,
                # and that's slow, so it belongs on the background thread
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

                # accessory pictures (owned ones from the item, missing ones from Hypixel's list)  # <<< NEW
                icons["accessories"] = {}
                accessories = profile_data["accessories"]
                if accessories:
                    self.show_status_later("Loading accessory pictures...")
                    self.textures.prefetch_skins(  # all head skins at once (first time only)
                        [entry for part in ("active", "inactive", "missing", "missing_upgrades")
                         for entry in accessories[part]])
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

                # slayer boss heads  # <<< NEW
            icons["slayer"] = {
                boss: self.textures.get_item_icon({
                    "item_model": None, "item_id": 397, "damage": 3, "leather_color": None,
                    "skin_url": f"http://textures.minecraft.net/texture/{texture}",
                })
                for boss, texture in SLAYER_HEADS.items()
            }

            result = ("ok", (profile_data, icons, skyblock_data, selected_profile.get("profile_id")))

        except Exception as error:
            result = ("error", f"Something went wrong: {error}")
        return result

    def load_saved_search(self):  # <<< NEW
        # app start: show the last player straight away, then refresh
        saved = load_last_search()
        if saved is None:
            self.finish_startup()          # nothing saved: straight to the search screen  # <<< NEW
            return
        username = saved["username"]
        self.startup_status(f"Loading {username}...")  # <<< NEW
        self.username_entry.insert(0, username)
        self.search_button.configure(state="disabled")
        self.status_label.configure(text=f"Loading saved data for {username}...")
        threading.Thread(target=self.search, args=(username, saved), daemon=True).start()

    def update_profile_menu(self):  # <<< NEW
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
            self.profile_menu.pack_forget()   # one profile: nothing to switch to
            self.player_info_label.pack(fill="x", padx=12, pady=(0, 8))
            return
        self.player_info_label.pack_forget()  # the menu already shows the profile
        self.profile_menu.configure(values=list(self.profile_choices))
        self.profile_menu.set(current or "")
        self.profile_menu.pack(fill="x", padx=10, pady=(4, 10))

    def on_profile_chosen(self, text):  # <<< NEW
        profile_id = self.profile_choices.get(text)
        if not profile_id or profile_id == self.profile_id or self.skyblock_data is None:
            return
        try:
            save_profile_choice(self.username, profile_id)  # <<< NEW: open on it next time
        except OSError:
            pass   # can't save: still switches, just won't remember
        self.profile_menu.configure(state="disabled")
        self.search_button.configure(state="disabled")
        self.status_label.configure(text=f"Switching to {text.split(' · ')[0]}...")
        # the data's already downloaded: just rebuild the pages for the other profile
        threading.Thread(target=self.switch_profile,
                         args=(self.username, self.skyblock_data, profile_id), daemon=True).start()

    def switch_profile(self, username, skyblock_data, profile_id):  # <<< NEW (background thread)
        result = self.build_result(skyblock_data, profile_id)
        self.after(0, self.show_result, username, result)

    def show_status_later(self, text):
        # Safe to call from the background thread: the window updates on the main thread
        self.after(0, lambda: self.status_label.configure(text=text))

    def show_result(self, username, result, note=""):  # <<< CHANGED
        self.search_button.configure(state="normal")
        self.profile_menu.configure(state="normal")  # <<< NEW
        status, data = result

        if status == "error":
            self.status_label.configure(text=data)
            if self.profile_data is None:
                self.finish_startup()      # nothing to show: reveal the error  # <<< NEW
            return

        self.status_label.configure(text=note)  # <<< CHANGED
        self.profile_data, self.item_icons, self.skyblock_data, self.profile_id = data
        self.username = username
        self.update_profile_menu()  # <<< NEW

        overview = self.profile_data["overview"]
        self.page_title.configure(text=f"Stats for {username} on {overview['profile_name']}")
        self.player_name_label.configure(text=username)
        self.player_info_label.configure(
            text=f"{overview['profile_name']} · {overview['profile_type'].title()}"
        )
        self.clear_content()            # new player: old sections go  # <<< NEW
        self.result_id += 1
        self.show_page(self.current_page)

        # build the other sections in the background so their first click is instant too  # <<< NEW
        others = [name for name in self.get_page_builders() if name != self.current_page]
        self.after(150, self.prebuild_pages, others, self.result_id)

    # ================= pages =================

    def show_page(self, page_name):  # <<< CHANGED
        self.current_page = page_name

        # highlight the chosen menu item
        for name, button in self.menu_buttons.items():
            if button.cget("state") == "disabled":
                continue
            button.configure(fg_color=ACCENT if name == page_name else "transparent")

        self.tooltip.close()
        if self.profile_data is None:
            self.clear_content()
            frame = self.new_page_frame()
            FastLabel(frame, text="Search for a player on the left to see their stats.",
                         text_color=MUTED).pack(pady=60)
            self.place_page(frame, x=0, y=0, width=self.get_page_width(), relheight=1)
            self.page_frames["(message)"] = frame
            self.slide_in(frame)
            return

        # build the section the first time (or reuse it); it slides in on top of the old one
        frame = self.build_page(page_name)

        # start each section scrolled to the top
        frame._parent_canvas.yview_moveto(0)
        self.slide_in(frame)

    def get_page_builders(self):  # <<< NEW
        return {
            "Gear": self.show_gear_page,
            "Accessories": self.show_accessories_page,  # <<< NEW
            "Pets": self.show_pets_page,
            "Inventory": self.show_inventory_page,
            "Dungeons": self.show_dungeons_page,
            "Slayer": self.show_slayer_page,
        }

    def build_page(self, page_name):  # <<< NEW
        # first time: build the section into its own frame (hidden), then keep it
        if page_name in self.page_frames:
            return self.page_frames[page_name]

        frame = self.new_page_frame()
        self.page_frame = frame
        # Like SkyCrypt: the overview sits at the top of every section
        self.show_overview(frame)
        self.section_heading = FastLabel(
            frame, text=page_name, font=ctk.CTkFont(size=22, weight="bold")
        )
        self.section_heading.pack(anchor="w", padx=10, pady=(14, 0))
        self.get_page_builders()[page_name]()

        # parked off to the left: Windows doesn't paint it there, slide_in moves it back
        self.place_page(frame, x=OFFSCREEN_X, y=0, width=self.get_page_width(), relheight=1)  # <<< CHANGED
        self.page_frames[page_name] = frame
        return frame

    def prebuild_pages(self, names, result_id):  # <<< NEW
        # one section per tick so the window never freezes
        if result_id != self.result_id:
            return
        if not names:
            self.finish_startup()          # every page built: reveal the app  # <<< NEW
            return
        self.startup_status(f"Building {names[0]}...")  # <<< NEW
        self.build_page(names[0])
        self.after(30, self.prebuild_pages, names[1:], result_id)

    def new_page_frame(self):  # <<< NEW
        return ctk.CTkScrollableFrame(self.pages_holder, fg_color="transparent")

    def get_page_width(self):  # <<< NEW
        width = self.pages_holder.winfo_width()
        return width if width > 1 else 800   # window not drawn yet

    def place_page(self, frame, **options):  # <<< NEW
        # CustomTkinter won't take a width in place(), so plain tkinter's place is used
        # on the scrollable frame's outer box
        tk.Place.place_configure(frame._parent_frame, **options)

    def fit_page(self, frame):  # <<< NEW
        # pages have a fixed width (not "stretch with window"), so hidden ones never redraw
        outer = frame._parent_frame
        width = self.get_page_width()
        if outer.winfo_width() != width:
            self.place_page(frame, width=width)

    def on_resize(self, event):  # <<< CHANGED
        # called for every pixel while dragging: wait until it stops for 150 ms
        if self.resize_job is None:
            self.freeze_page()             # drag just started
        else:
            self.after_cancel(self.resize_job)
        self.resize_job = self.after(150, self.finish_resize)

    def freeze_page(self):  # <<< NEW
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

    def finish_resize(self):  # <<< CHANGED
        # drag stopped: real page back at the new size, picture gone
        self.resize_job = None
        page = self.visible_page
        if page is not None and page.winfo_exists():
            self.fit_page(page)
            self.place_page(page, x=0)
        if self.freeze_label is not None:
            self.freeze_label.destroy()
            self.freeze_label = None

    def slide_in(self, frame):  # <<< NEW
        # section slides up into place; moving it doesn't redraw what's inside
        self.slide_id += 1
        slide_id = self.slide_id

        # park the old page off to the left (still built, just not painted)  # <<< CHANGED
        old_page = self.visible_page
        if old_page is not None and old_page is not frame and old_page.winfo_exists():
            self.place_page(old_page, x=OFFSCREEN_X)

        self.visible_page = frame
        self.fit_page(frame)      # window may have changed size since it was built

        # a scrollable frame sits inside an outer frame: that's the one to move
        outer = frame._parent_frame
        self.place_page(frame, x=0, y=SLIDE_STEPS[0])
        outer.lift()

        def step(index=1):
            if slide_id != self.slide_id or not outer.winfo_exists():
                return   # another page was clicked meanwhile
            self.place_page(frame, y=SLIDE_STEPS[index])
            if index + 1 < len(SLIDE_STEPS):
                self.after(16, step, index + 1)

        self.after(16, step)

    def show_overview(self, parent):  # <<< CHANGED
        overview = self.profile_data["overview"]
        card = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12)  # <<< CHANGED
        card.pack(fill="x", padx=8, pady=(8, 0))
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=12)

        # --- SkyBlock level: every 100 XP is one level ---
        level_xp = overview["level_experience"]
        if level_xp is not None:
            self.add_slim_bar(
                inner,
                left=f"Level {level_xp // 100}",
                right=f"{level_xp % 100} / 100 XP",
                fill=(level_xp % 100) / 100,
                color=GREEN,
            )

        # --- skills, two per row ---
        skills = self.profile_data["skills"]
        if skills:
            grid = ctk.CTkFrame(inner, fg_color="transparent")
            grid.pack(fill="x", pady=(6, 0))
            grid.grid_columnconfigure((0, 1), weight=1, uniform="skills")
            for index, skill in enumerate(skills):
                cell = ctk.CTkFrame(grid, fg_color="transparent")
                cell.grid(row=index // 2, column=index % 2, sticky="ew",
                          padx=(0, 12) if index % 2 == 0 else (12, 0))
                self.add_slim_level_bar(cell, skill)
        else:
            FastLabel(inner, text="Skills unavailable (Skills API may be disabled)",
                         text_color=MUTED).pack(anchor="w", pady=4)

        # --- money and fairy souls in one line ---
        purse = overview["purse"]
        bank = overview["bank"]
        fairy_souls = overview["fairy_souls"]
        networth = self.profile_data["networth"]
        stats = [
            ("Networth", format_money(networth["total"]) + " Coins" if networth else "Unavailable"),
            ("Purse", format_money(purse) + " Coins" if purse is not None else "Unavailable"),
            ("Bank Account", format_money(bank) + " Coins" if bank is not None else "Unavailable"),
            ("Fairy Souls", fairy_souls if fairy_souls is not None else "Unavailable"),
        ]
        line = ctk.CTkFrame(inner, fg_color="transparent")
        line.pack(fill="x", pady=(10, 0))
        for label, value in stats:
            # networth gets its own hover box so the breakdown can pop up
            holder = line
            if label == "Networth" and networth:
                holder = ctk.CTkFrame(line, fg_color="transparent", corner_radius=6)
                holder.pack(side="left", padx=(0, 18))

            FastLabel(holder, text=f"{label}:", text_color=MUTED).pack(side="left")
            FastLabel(holder, text=f" {value}", font=ctk.CTkFont(weight="bold")).pack(
                side="left", padx=(0, 0 if holder is not line else 18))

            if holder is not line:
                FastLabel(holder, text=" ⓘ", text_color=MUTED).pack(side="left", padx=(0, 4))
                self.tooltip.attach(holder, networth, self.tooltip.build_networth_window)

    def add_slim_level_bar(self, parent, level_data):
        # the compact SkyCrypt-style bar: "Farming 60 ........ 785.7M XP"
        if level_data["level"] == level_data["max_level"]:
            self.add_slim_bar(parent, left=f"{level_data['name']} {level_data['level']}",
                              right=f"MAX · {format_money(level_data['overflow_xp'])} XP",
                              fill=1, color=GOLD)
        else:
            needed = level_data["xp_needed"]
            self.add_slim_bar(
                parent,
                left=f"{level_data['name']} {level_data['level']}",
                right=f"{format_money(level_data['current_xp'])} / {format_money(needed)} XP",
                fill=level_data["current_xp"] / needed if needed else 0,
                color=GREEN,
            )

    def add_slim_bar(self, parent, left, right, fill, color):
        labels = ctk.CTkFrame(parent, fg_color="transparent")
        labels.pack(fill="x")
        FastLabel(labels, text=left, height=18,
                     font=ctk.CTkFont(size=12, weight="bold")).pack(side="left")
        FastLabel(labels, text=right, height=18, text_color=MUTED,
                     font=ctk.CTkFont(size=11)).pack(side="right")
        bar = ctk.CTkProgressBar(parent, height=6, progress_color=color)
        bar.pack(fill="x", pady=(0, 6))
        bar.set(fill)

    def show_dungeons_page(self):
        dungeons = self.profile_data["dungeons"]
        if not dungeons:
            self.show_message("No dungeon data available.")
            return

        selected_class = dungeons.get("selected_class")
        secrets = dungeons.get("secrets")

        card = self.add_card("Catacombs")
        self.add_stat_row(card, [
            ("Selected Class", selected_class.title() if selected_class else "None"),
            ("Secrets Found", f"{secrets:,}" if secrets is not None else "Unavailable"),
        ])
        bar_area = ctk.CTkFrame(card, fg_color="transparent")
        bar_area.pack(fill="x", padx=16, pady=(0, 14))
        self.add_level_bar(bar_area, dungeons["catacombs"])

        card = self.add_card("Classes")
        self.add_level_grid(card, dungeons["class_levels"])

        for title, key in (("Floor Completions", "normal_floors"),
                           ("Master Mode Completions", "master_floors")):
            card = self.add_card(title)
            self.add_stat_row(card, [
                (floor["name"], f"{int(floor['completions']):,}") for floor in dungeons[key]
            ])

    def show_slayer_page(self):
        bosses = [boss for boss in self.profile_data["slayer"] if boss["xp"] > 0]
        if not bosses:
            self.show_message("This player hasn't done any slayer yet.")
            return

        total_xp = sum(boss["xp"] for boss in bosses)
        self.section_heading.configure(text=f"Slayer  ·  {total_xp:,} XP")

        grid = ctk.CTkFrame(self.page_frame, fg_color="transparent")  # <<< CHANGED
        grid.pack(fill="x")
        grid.grid_columnconfigure((0, 1), weight=1, uniform="slayer")

        # Two boss cards per row
        for index, boss in enumerate(bosses):
            card = ctk.CTkFrame(grid, fg_color=CARD, corner_radius=12)
            card.grid(row=index // 2, column=index % 2, sticky="nsew", padx=8, pady=8)
            self.add_slayer_card(card, boss)

    def show_gear_page(self):
        gear = self.profile_data["armor_and_equipment"]

        for title, key in (("Armour", "armor"), ("Equipment", "equipment")):
            card = self.add_card(title)
            icons = self.item_icons.get(key) or [None] * len(gear[key])
            for item, icon in zip(gear[key], icons):
                self.add_item_row(card, item, icon)
            ctk.CTkFrame(card, height=8, fg_color="transparent").pack()

        pet = self.profile_data["active_pet"]
        card = self.add_card("Active Pet")
        if pet:
            FastLabel(
                card, text=f"{pet['name']} ({pet['rarity']})",
                text_color=RARITY_COLORS.get(pet["rarity"], "#ffffff"),
                font=ctk.CTkFont(size=15, weight="bold"),
            ).pack(anchor="w", padx=16, pady=(0, 14))
        else:
            self.add_note(card, "No active pet")

    # ---------- accessories ----------  # <<< NEW

    def show_accessories_page(self):
        accessories = self.profile_data["accessories"]
        if accessories is None:
            self.show_message("Accessory data didn't load (needs Hypixel's item list and NEU's data).")
            return

        # --- summary ---
        card = self.add_card("Summary")
        unique, total = accessories["unique"], accessories["total_unique"]
        percent = round(unique / total * 100) if total else 0
        highest = accessories["highest_magical_power"]
        lines = [
            ("Unique Accessories", f"{unique} / {total} ({percent}%)"),
            ("Recombobulated", f"{accessories['recombobulated']} / {accessories['recomb_total']}"),
            ("Selected Power", accessories["selected_power"]),
            ("Magical Power", f"{accessories['magical_power']:,}"
                              + (f"  (highest ever: {highest:,})" if highest else "")),
            ("Enrichments", f"{accessories['enrichments']} applied  //  "
                            f"{accessories['missing_enrichments']} missing"),
        ]
        for label, value in lines:
            line = ctk.CTkFrame(card, fg_color="transparent")
            line.pack(anchor="w", padx=16)
            FastLabel(line, text=f"{label}:", text_color=MUTED).pack(side="left")
            FastLabel(line, text=f" {value}", font=ctk.CTkFont(weight="bold")).pack(side="left")
        ctk.CTkFrame(card, height=8, fg_color="transparent").pack()

        # --- active is always shown ---
        if accessories["active"]:
            card = self.add_card(f"Active Accessories ({len(accessories['active'])})")
            self.add_accessory_grid(card, accessories["active"], False)

        # --- the rest behind toggles (like the pets page) ---  # <<< CHANGED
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
        toggles = ctk.CTkFrame(self.page_frame, fg_color=CARD, corner_radius=12)
        toggles.pack(fill="x", padx=8, pady=8)
        extra_area = ctk.CTkFrame(self.page_frame, fg_color="transparent")
        extra_area.pack(fill="x")

        if not hasattr(self, "accessory_toggles"):
            self.accessory_toggles = {key: False for key, *_ in sections}

        def refresh_extra():
            self.tooltip.close()
            for widget in extra_area.winfo_children():
                widget.destroy()
            for key, _, title, entries, note in sections:
                if not self.accessory_toggles[key]:
                    continue
                if key == "cheapest":
                    card = self.add_card(title, parent=extra_area)
                    if entries:
                        self.add_note(card, note)
                        self.add_cheapest_pages(card, entries)
                    else:
                        self.add_note(card, "No prices loaded.")
                    continue
                card = self.add_card(f"{title} ({len(entries)})", parent=extra_area)
                if entries:
                    self.add_note(card, note)
                    self.add_accessory_grid(card, entries, True)
                else:
                    self.add_note(card, "Nothing here!")

        for key, label, *_ in sections:
            switch = ctk.CTkSwitch(toggles, text=label, progress_color=GREEN,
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
                # missing / inactive: dark tile with a hint of the rarity colour
                "color": blend(colour, CARD, 0.72) if faded else colour,
                "icon": icons.get(id(entry)),
                "fallback": entry["name"][:2], "fallback_color": "#ffffff" if faded else "#000000",
                # owned but only in storage: inactive AND missing  # <<< NEW
                "badge": GOLD if entry.get("missing_too") or entry.get("stored_in") else None,
                "tooltip": self.get_owned_tooltip(entry) if entry.get("lore") else self.get_accessory_tooltip(entry),
            })
        TileGrid(card, self, tiles, columns=15, fallback_size=14).pack(anchor="w", padx=12, pady=(0, 12))

    def get_owned_tooltip(self, entry):  # <<< NEW
        # real lore, plus where it is and why it doesn't count (like SkyCrypt)
        if not entry.get("inactive_reason"):
            return entry
        lore = entry["lore"] + ["", f"§7Inactive: §c{entry['inactive_reason']}"]
        if entry.get("missing_too") or entry.get("stored_in"):     # <<< NEW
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

    CHEAPEST_PER_PAGE = 15  # <<< NEW

    def add_cheapest_pages(self, card, entries):  # <<< NEW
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

    def add_cheapest_list(self, parent, entries, first=0):  # <<< CHANGED
        # drawn on ONE canvas: a tk.Text smeared while the page scrolled
        scale = ctk.ScalingTracker.get_widget_scaling(parent)

        def px(value):
            return round(value * scale)

        icons = self.item_icons.get("accessories", {})
        canvas = tk.Canvas(parent, bg=get_background(parent), highlightthickness=0, bd=0)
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

            if entry["kind"] == "storage":  # <<< NEW: owned, just not in the bag
                parts = [(entry["name"], RARITY_COLORS.get(entry["rarity"], "#ffffff"), normal),
                         ("  -  ", MUTED, normal), ("Free", GREEN, bold),
                         (f": move it from your {entry['stored_in']} to your bag", MUTED, normal),
                         (f"  (+{entry['magical_power']} MP)", MUTED, normal)]
                for text, colour, font in parts:
                    canvas.create_text(x, middle, text=text, fill=colour, font=font, anchor="w")
                    x += font.measure(text)
                widest = max(widest, x)
                continue
            if entry["kind"] == "recomb":
                parts = [(f"Recombobulate {entry['count']} ", "#dce4ee", normal),
                         (entry["rarity"], RARITY_COLORS.get(entry["rarity"], "#ffffff"), normal),
                         (" accessories", "#dce4ee", normal)]
            else:
                parts = [(entry["name"], RARITY_COLORS.get(entry["rarity"], "#ffffff"), normal)]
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
        card = self.add_card("Summary")
        total = pets["total_unique_pets"] or "?"
        lines = [
            ("Unique Pets", f"{pets['unique_pets']} / {total}"),
            ("Unique Pet Skins", pets["unique_skins"]),
            ("Pet Score", f"{pets['pet_score']} (+{pets['pet_score_magic_find']} MF)"),
            ("Total Candies Used", pets["total_candies"]),
            ("Total Pet XP", format_money(pets["total_exp"])),
        ]
        for label, value in lines:
            line = ctk.CTkFrame(card, fg_color="transparent")
            line.pack(anchor="w", padx=16)
            FastLabel(line, text=f"{label}:", text_color=MUTED).pack(side="left")
            FastLabel(line, text=f" {value}", font=ctk.CTkFont(weight="bold")).pack(side="left")
        ctk.CTkFrame(card, height=8, fg_color="transparent").pack()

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
                         text_color=RARITY_COLORS.get(active["rarity_name"], "#ffffff"),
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
        toggles = ctk.CTkFrame(self.page_frame, fg_color=CARD, corner_radius=12)
        toggles.pack(fill="x", padx=8, pady=8)
        extra_area = ctk.CTkFrame(self.page_frame, fg_color="transparent")
        extra_area.pack(fill="x")

        if not hasattr(self, "pet_toggles"):
            self.pet_toggles = {"more": False, "missing": False}

        def refresh_extra():
            self.tooltip.close()
            for widget in extra_area.winfo_children():
                widget.destroy()
            if self.pet_toggles["more"]:
                more_card = self.add_card(f"More Pets ({len(pets['more_pets'])})", parent=extra_area)
                if pets["more_pets"]:
                    self.add_pet_grid(more_card, pets["more_pets"])
                else:
                    self.add_note(more_card, "No duplicate pets")
            if self.pet_toggles["missing"]:
                missing_card = self.add_card(f"Missing Pets ({len(pets['missing_pets'])})", parent=extra_area)
                if pets["missing_pets"]:
                    self.add_pet_grid(missing_card, pets["missing_pets"], missing=True)
                elif pets["total_unique_pets"] is None:
                    self.add_note(missing_card, "Pet list didn't load")
                else:
                    self.add_note(missing_card, "Every pet collected!")

        for key, label in (("more", "Show More Pets"), ("missing", "Show Missing Pets")):
            switch = ctk.CTkSwitch(toggles, text=label, progress_color=GREEN,
                                   font=ctk.CTkFont(size=14, weight="bold"))
            switch.pack(side="left", padx=16, pady=12)
            if self.pet_toggles[key]:
                switch.select()

            def on_toggle(key=key, switch=switch):
                self.pet_toggles[key] = bool(switch.get())
                refresh_extra()
            switch.configure(command=on_toggle)

        refresh_extra()

    def show_inventory_page(self):
        card = self.add_card("Inventory")

        # Normal / Rift toggle, Normal by default and remembered between pages
        mode = getattr(self, "inventory_mode", "Normal")
        toggle = ctk.CTkSegmentedButton(card, values=["Normal", "Rift"],
                                        command=self.switch_inventory)
        toggle.set(mode)
        toggle.pack(anchor="w", padx=16, pady=(0, 10))

        self.inventory_area = ctk.CTkFrame(card, fg_color="transparent")
        self.inventory_area.pack(fill="x", padx=12, pady=(0, 12))
        self.draw_inventory(mode)

    def switch_inventory(self, mode):
        self.inventory_mode = mode
        self.tooltip.close()
        for child in self.inventory_area.winfo_children():
            child.destroy()
        self.draw_inventory(mode)

    def draw_inventory(self, mode):
        key = mode.lower()
        grid = self.profile_data["inventory"][key]
        if grid is None:
            self.add_note(self.inventory_area, f"{mode} inventory is empty or the Inventory API is off.")
            return

        # 3 rows of 9, a line, then the hotbar (like SkyCrypt), all on one canvas  # <<< CHANGED
        icons = self.item_icons.get("inventory", {}).get(key, {})
        items = grid["main"] + grid["hotbar"]
        pictures = (icons.get("main") or [None] * 27) + (icons.get("hotbar") or [None] * 9)
        tiles = []
        for item, icon in zip(items, pictures):
            filled = item["name"] != "Empty"
            tiles.append({
                "color": "#2a2a33", "icon": icon,
                "fallback": item["name"][:2] if filled else None,   # no picture: first letters
                "fallback_color": RARITY_COLORS.get(item["rarity"], "#ffffff"),
                "count": item.get("count", 0),
                "tooltip": item if filled else None,
            })
        TileGrid(self.inventory_area, self, tiles, columns=9, icon_size=40, radius=8,
                 inner_pad=3, gap=0, breaks={3: 18}).pack(anchor="w")

    def add_pet_grid(self, card, pets, missing=False):  # <<< CHANGED: one canvas, not ~3 widgets per pet
        # SkyCrypt-style: rarity coloured squares with the level underneath
        icons = self.item_icons.get("pets", {})
        tiles = []
        for pet in pets:
            if missing:
                caption, caption_color = pet["name"], MUTED
            else:
                caption = f"LVL {pet['level']}"
                caption_color = GOLD if pet["level"] >= pet["max_level"] else "#ffffff"
            tiles.append({
                "color": "#3a3a46" if missing else RARITY_COLORS.get(pet["rarity_name"], MUTED),
                "icon": icons.get((pet["type"], pet["rarity"], pet.get("skin"))),
                "fallback": pet["name"][:2], "fallback_color": "#000000",
                "caption": caption, "caption_color": caption_color,
                "tooltip": self.get_pet_tooltip(pet, missing),
            })
        TileGrid(card, self, tiles, columns=12, caption_size=11 if missing else 12,
                 fallback_size=16).pack(anchor="w", padx=12, pady=(0, 12))

    def add_pet_tile(self, parent, pet, show_level=True, missing=False):
        colour = "#3a3a46" if missing else RARITY_COLORS.get(pet["rarity_name"], MUTED)
        tile = ctk.CTkFrame(parent, width=56, height=56, fg_color=colour, corner_radius=10)
        tile.pack_propagate(False)

        icon = self.item_icons.get("pets", {}).get((pet["type"], pet["rarity"], pet.get("skin")))
        if icon is not None:
            picture = ctk.CTkImage(light_image=icon, dark_image=icon, size=(44, 44))
            FastLabel(tile, image=picture, text="").place(relx=0.5, rely=0.5, anchor="center")
        else:
            FastLabel(tile, text=pet["name"][:2], text_color="#000000",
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
        for widget in self.pages_holder.winfo_children():  # <<< CHANGED
            widget.destroy()
        self.page_frames = {}
        self.page_frame = None

    def show_message(self, text):
        FastLabel(self.page_frame, text=text, text_color=MUTED).pack(pady=60)  # <<< CHANGED

    def add_card(self, title, parent=None):
        # A rounded box with a bold title, like the sections on SkyCrypt
        card = ctk.CTkFrame(parent or self.page_frame, fg_color=CARD, corner_radius=12)
        card.pack(fill="x", padx=8, pady=8)
        FastLabel(
            card, text=title, font=ctk.CTkFont(size=18, weight="bold")
        ).pack(anchor="w", padx=16, pady=(12, 6))
        return card

    def add_note(self, parent, text):
        FastLabel(parent, text=text, text_color=MUTED).pack(anchor="w", padx=16, pady=(0, 14))

    def add_stat_row(self, card, stats):
        # A row of "small grey label / big value" pairs
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(0, 14))

        for column, (label, value) in enumerate(stats):
            row.grid_columnconfigure(column, weight=1)
            box = ctk.CTkFrame(row, fg_color="transparent")
            box.grid(row=0, column=column, sticky="w")
            FastLabel(box, text=label, text_color=MUTED).pack(anchor="w")
            FastLabel(
                box, text=str(value), font=ctk.CTkFont(size=20, weight="bold")
            ).pack(anchor="w")

    def add_level_grid(self, card, levels):
        # Skills and dungeon classes share this: two progress bars per row
        grid = ctk.CTkFrame(card, fg_color="transparent")
        grid.pack(fill="x", padx=16, pady=(0, 14))
        grid.grid_columnconfigure((0, 1), weight=1, uniform="levels")

        for index, level_data in enumerate(levels):
            cell = ctk.CTkFrame(grid, fg_color="transparent")
            cell.grid(row=index // 2, column=index % 2, sticky="ew", padx=(0, 24), pady=6)
            self.add_level_bar(cell, level_data)

    def add_level_bar(self, parent, level_data):
        # Works for anything with name/level/max_level/current_xp/xp_needed/overflow_xp
        is_maxed = level_data["level"] == level_data["max_level"]

        FastLabel(
            parent,
            text=f"{level_data['name']} {level_data['level']}",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w")

        bar = ctk.CTkProgressBar(parent, height=10, progress_color=GOLD if is_maxed else GREEN)
        bar.pack(fill="x", pady=2)

        if is_maxed:
            bar.set(1)
            xp_text = f"MAX  ·  Overflow {format_money(level_data['overflow_xp'])} XP"
        else:
            needed = level_data["xp_needed"]
            # how full the bar is: 0 = empty, 1 = full
            bar.set(level_data["current_xp"] / needed if needed else 0)
            xp_text = f"{format_money(level_data['current_xp'])} / {format_money(needed)} XP"

        FastLabel(parent, text=xp_text, text_color=MUTED).pack(anchor="w")

    def add_slayer_card(self, card, boss):
        # boss head + name, like SkyCrypt  # <<< CHANGED
        title = ctk.CTkFrame(card, fg_color="transparent")
        title.pack(pady=(12, 6))
        icon = self.item_icons.get("slayer", {}).get(boss["name"])
        if icon is not None:
            picture = ctk.CTkImage(light_image=icon, dark_image=icon, size=(28, 28))
            FastLabel(title, image=picture, text="").pack(side="left", padx=(0, 8))
        FastLabel(
            title, text=boss["display_name"].upper(), font=ctk.CTkFont(size=16, weight="bold")
        ).pack(side="left")

        # TIER I ... TIER V, TOTAL
        tiers = ctk.CTkFrame(card, fg_color="transparent")
        tiers.pack(fill="x", padx=12)
        columns = [(f"TIER {ROMAN_TIERS[i]}", kills) for i, kills in enumerate(boss["tier_kills"])]
        columns.append(("TOTAL", boss["total_kills"]))

        for column, (label, kills) in enumerate(columns):
            tiers.grid_columnconfigure(column, weight=1)
            FastLabel(tiers, text=label, text_color=MUTED,
                         font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=column)
            FastLabel(tiers, text=f"{kills:,}",
                         font=ctk.CTkFont(size=14, weight="bold")).grid(row=1, column=column)

        FastLabel(
            card, text=f"{boss['name'].title()} Level {boss['level']}", text_color=MUTED
        ).pack(pady=(10, 2))

        next_xp = boss["next_level_total_xp"]
        bar = ctk.CTkProgressBar(card, height=12, progress_color=GOLD if next_xp is None else GREEN)
        bar.pack(fill="x", padx=12)

        if next_xp is None:
            bar.set(1)
            xp_text = f"{format_money(boss['xp'])} XP  ·  MAX"
        else:
            bar.set(boss["xp"] / next_xp)
            xp_text = f"{format_money(boss['xp'])} / {format_money(next_xp)} XP"

        FastLabel(card, text=xp_text, text_color=MUTED).pack(pady=(2, 12))

    def add_item_row(self, card, item, icon=None):
        # Each row is a big rounded box: hovering anywhere inside it shows the tooltip
        row = ctk.CTkFrame(card, fg_color="transparent", corner_radius=8)
        row.pack(fill="x", padx=10, pady=2)

        FastLabel(row, text=item["slot"], text_color=MUTED, width=90, anchor="w").pack(
            side="left", padx=(10, 0), pady=8)

        # the item's picture (an empty space of the same size if there isn't one)
        if icon is not None:
            picture = ctk.CTkImage(light_image=icon, dark_image=icon, size=(32, 32))
            FastLabel(row, image=picture, text="", width=40).pack(side="left")
        else:
            FastLabel(row, text="", width=40).pack(side="left")

        colour = RARITY_COLORS.get(item["rarity"], MUTED)
        FastLabel(
            row, text=remove_hidden_icons(item["name"]), text_color=colour,
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(side="left")

        # gold stars, then the master stars in red ("+5"), like the ➎ in game
        if item["stars"]:
            FastLabel(row, text=" " + "★" * item["stars"], text_color=GOLD).pack(side="left")
        if item["master_stars"]:
            FastLabel(row, text=f" +{item['master_stars']}", text_color=RED,
                         font=ctk.CTkFont(weight="bold")).pack(side="left")

        if item["rarity"]:
            FastLabel(row, text=f"  {item['rarity']}", text_color=MUTED).pack(side="left")

        # hover anywhere on the row to see the item's full description
        if item["lore"]:
            self.tooltip.attach(row, item)


if __name__ == "__main__":
    if START_FLAG in sys.argv:
        # the .exe (later) launched itself as the start screen  # <<< NEW
        start_screen_main(sys.argv[sys.argv.index(START_FLAG) + 1:])
    else:
        app = SkyblockApp()
        app.mainloop()
