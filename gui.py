"""Desktop window for SkyBlock Stats, built with CustomTkinter.

This file only DISPLAYS data. All the stats come from the same functions
Main.py uses (get_profile_data and friends), so nothing here does maths.

Layout: a menu on the left (like AlecaFrame), and the chosen page on the right.
"""

import threading
import tkinter as tk

import customtkinter as ctk
import httpx

from api import InvalidUsernameError, load_skyblock_data
from formatting import format_money, format_level
from Main import get_selected_profile, get_profile_data
from textures import TextureLoader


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
}

ROMAN_TIERS = ["I", "II", "III", "IV", "V"]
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
    ("ITEMS", [("Gear", True), ("Accessories", False), ("Pets", False), ("Inventory", False)]),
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
        row.configure(fg_color=ROW_HOVER)   # highlight the hovered row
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
        tk.Label(box, text="Basic networth (no upgrades yet). Prices by SkyHelper.", bg=bg,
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
        tk.Label(box, text="Total Networth:", bg=bg, fg="white",
                 font=("Segoe UI", 10)).grid(row=bottom + 1, column=0, columnspan=4, sticky="w")
        tk.Label(box, text=f"{networth['total']:,.0f} ({format_money(networth['total'])})",
                 bg=bg, fg="white", font=("Segoe UI", 10, "bold")).grid(
                     row=bottom + 2, column=0, columnspan=4, sticky="w")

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
            self.row.configure(fg_color="transparent")
        self.row = None
        if self.window:
            self.window.destroy()
            self.window = None


def all_children(widget):
    # every widget inside this one, including widgets inside widgets
    children = []
    for child in widget.winfo_children():
        children.append(child)
        children.extend(all_children(child))
    return children


def remove_codes(text):
    return "".join(piece for piece, _, _ in split_color_codes(text))


class SkyblockApp(ctk.CTk):

    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")

        self.title("SkyBlock Stats")
        self.geometry("1100x760")
        self.minsize(860, 560)

        self.profile_data = None      # filled in after a search
        self.item_icons = {}          # gear pictures, made during the search
        self.textures = TextureLoader()
        self.tooltip = ItemTooltip(self)
        self.current_page = "Gear"     # the section shown under the overview
        self.menu_buttons = {}

        self.build_sidebar()
        self.build_main_area()
        self.show_page(self.current_page)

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
        self.player_name_label = ctk.CTkLabel(
            self.player_card, text="No player loaded",
            font=ctk.CTkFont(size=14, weight="bold"), anchor="w"
        )
        self.player_name_label.pack(fill="x", padx=12, pady=(8, 0))
        self.player_info_label = ctk.CTkLabel(
            self.player_card, text="Search for someone above", text_color=MUTED, anchor="w"
        )
        self.player_info_label.pack(fill="x", padx=12, pady=(0, 8))

        # --- credit (Hypixel's texture licence: don't claim the art or imply endorsement) ---
        ctk.CTkLabel(
            sidebar, text="Item textures © Hypixel Inc.\nNot affiliated with Hypixel",
            text_color="#5c5c66", font=ctk.CTkFont(size=10), justify="left", anchor="w",
        ).pack(side="bottom", fill="x", padx=16, pady=10)

        # --- menu ---
        for group_title, pages in MENU:
            ctk.CTkLabel(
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
        self.page_title = ctk.CTkLabel(
            header, text="SkyBlock Stats", font=ctk.CTkFont(size=24, weight="bold")
        )
        self.page_title.pack(side="left")
        self.status_label = ctk.CTkLabel(header, text="", text_color=MUTED)
        self.status_label.pack(side="right")

        # Everything on a page goes inside this scrolling area
        self.content = ctk.CTkScrollableFrame(main, fg_color="transparent")
        self.content.pack(fill="both", expand=True, padx=12, pady=(0, 12))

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

    def search(self, username):
        # Runs on the background thread: no window changes allowed in here
        try:
            skyblock_data = load_skyblock_data(username)
            selected_profile = get_selected_profile(skyblock_data["profiles"])

            if selected_profile is None:
                result = ("error", "No selected SkyBlock profile found.")
            else:
                profile_data = get_profile_data(
                    selected_profile,
                    skyblock_data["uuid"],
                    skyblock_data["skills_resource"],
                    skyblock_data["prices"],
                )
                # Make the item pictures here too: head skins get downloaded,
                # and that's slow, so it belongs on the background thread
                self.textures.prepare(on_status=self.show_status_later)
                icons = {}
                gear = profile_data["armor_and_equipment"]
                for section in ("armor", "equipment"):
                    icons[section] = [self.textures.get_item_icon(item) for item in gear[section]]

                result = ("ok", (profile_data, icons))

        except InvalidUsernameError as error:
            result = ("error", str(error))
        except (RuntimeError, httpx.RequestError) as error:
            result = ("error", f"Couldn't load data: {error}")
        except Exception as error:
            result = ("error", f"Something went wrong: {error}")

        # Hand the result back to the main thread, which is allowed to update the window
        self.after(0, self.show_result, username, result)

    def show_status_later(self, text):
        # Safe to call from the background thread: the window updates on the main thread
        self.after(0, lambda: self.status_label.configure(text=text))

    def show_result(self, username, result):
        self.search_button.configure(state="normal")
        status, data = result

        if status == "error":
            self.status_label.configure(text=data)
            return

        self.status_label.configure(text="")
        self.profile_data, self.item_icons = data

        overview = self.profile_data["overview"]
        self.page_title.configure(text=f"Stats for {username} on {overview['profile_name']}")
        self.player_name_label.configure(text=username)
        self.player_info_label.configure(
            text=f"{overview['profile_name']} · {overview['profile_type'].title()}"
        )
        self.show_page(self.current_page)

    # ================= pages =================

    def show_page(self, page_name):
        self.current_page = page_name

        # highlight the chosen menu item
        for name, button in self.menu_buttons.items():
            if button.cget("state") == "disabled":
                continue
            button.configure(fg_color=ACCENT if name == page_name else "transparent")

        self.clear_content()

        if self.profile_data is None:
            self.show_message("Search for a player on the left to see their stats.")
            return

        # Like SkyCrypt: the overview always sits at the top,
        # and the chosen section appears underneath it
        self.show_overview()
        self.section_heading = ctk.CTkLabel(
            self.content, text=page_name, font=ctk.CTkFont(size=22, weight="bold")
        )
        self.section_heading.pack(anchor="w", padx=10, pady=(14, 0))

        pages = {
            "Dungeons": self.show_dungeons_page,
            "Slayer": self.show_slayer_page,
            "Gear": self.show_gear_page,
        }
        pages[page_name]()

        # start each section scrolled to the top
        self.content._parent_canvas.yview_moveto(0)

    def show_overview(self):
        overview = self.profile_data["overview"]
        card = ctk.CTkFrame(self.content, fg_color=CARD, corner_radius=12)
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
            ctk.CTkLabel(inner, text="Skills unavailable (Skills API may be disabled)",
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

            ctk.CTkLabel(holder, text=f"{label}:", text_color=MUTED).pack(side="left")
            ctk.CTkLabel(holder, text=f" {value}", font=ctk.CTkFont(weight="bold")).pack(
                side="left", padx=(0, 0 if holder is not line else 18))

            if holder is not line:
                ctk.CTkLabel(holder, text=" ⓘ", text_color=MUTED).pack(side="left", padx=(0, 4))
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
        ctk.CTkLabel(labels, text=left, height=18,
                     font=ctk.CTkFont(size=12, weight="bold")).pack(side="left")
        ctk.CTkLabel(labels, text=right, height=18, text_color=MUTED,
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

        grid = ctk.CTkFrame(self.content, fg_color="transparent")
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
            ctk.CTkLabel(
                card, text=f"{pet['name']} ({pet['rarity']})",
                text_color=RARITY_COLORS.get(pet["rarity"], "#ffffff"),
                font=ctk.CTkFont(size=15, weight="bold"),
            ).pack(anchor="w", padx=16, pady=(0, 14))
        else:
            self.add_note(card, "No active pet")

    # ================= building blocks =================

    def clear_content(self):
        self.tooltip.close()
        for widget in self.content.winfo_children():
            widget.destroy()

    def show_message(self, text):
        ctk.CTkLabel(self.content, text=text, text_color=MUTED).pack(pady=60)

    def add_card(self, title):
        # A rounded box with a bold title, like the sections on SkyCrypt
        card = ctk.CTkFrame(self.content, fg_color=CARD, corner_radius=12)
        card.pack(fill="x", padx=8, pady=8)
        ctk.CTkLabel(
            card, text=title, font=ctk.CTkFont(size=18, weight="bold")
        ).pack(anchor="w", padx=16, pady=(12, 6))
        return card

    def add_note(self, parent, text):
        ctk.CTkLabel(parent, text=text, text_color=MUTED).pack(anchor="w", padx=16, pady=(0, 14))

    def add_stat_row(self, card, stats):
        # A row of "small grey label / big value" pairs
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(0, 14))

        for column, (label, value) in enumerate(stats):
            row.grid_columnconfigure(column, weight=1)
            box = ctk.CTkFrame(row, fg_color="transparent")
            box.grid(row=0, column=column, sticky="w")
            ctk.CTkLabel(box, text=label, text_color=MUTED).pack(anchor="w")
            ctk.CTkLabel(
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

        ctk.CTkLabel(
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

        ctk.CTkLabel(parent, text=xp_text, text_color=MUTED).pack(anchor="w")

    def add_slayer_card(self, card, boss):
        ctk.CTkLabel(
            card, text=boss["display_name"].upper(), font=ctk.CTkFont(size=16, weight="bold")
        ).pack(pady=(12, 6))

        # TIER I ... TIER V, TOTAL
        tiers = ctk.CTkFrame(card, fg_color="transparent")
        tiers.pack(fill="x", padx=12)
        columns = [(f"TIER {ROMAN_TIERS[i]}", kills) for i, kills in enumerate(boss["tier_kills"])]
        columns.append(("TOTAL", boss["total_kills"]))

        for column, (label, kills) in enumerate(columns):
            tiers.grid_columnconfigure(column, weight=1)
            ctk.CTkLabel(tiers, text=label, text_color=MUTED,
                         font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=column)
            ctk.CTkLabel(tiers, text=f"{kills:,}",
                         font=ctk.CTkFont(size=14, weight="bold")).grid(row=1, column=column)

        ctk.CTkLabel(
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

        ctk.CTkLabel(card, text=xp_text, text_color=MUTED).pack(pady=(2, 12))

    def add_item_row(self, card, item, icon=None):
        # Each row is a big rounded box: hovering anywhere inside it shows the tooltip
        row = ctk.CTkFrame(card, fg_color="transparent", corner_radius=8)
        row.pack(fill="x", padx=10, pady=2)

        ctk.CTkLabel(row, text=item["slot"], text_color=MUTED, width=90, anchor="w").pack(
            side="left", padx=(10, 0), pady=8)

        # the item's picture (an empty space of the same size if there isn't one)
        if icon is not None:
            picture = ctk.CTkImage(light_image=icon, dark_image=icon, size=(32, 32))
            ctk.CTkLabel(row, image=picture, text="", width=40).pack(side="left")
        else:
            ctk.CTkLabel(row, text="", width=40).pack(side="left")

        colour = RARITY_COLORS.get(item["rarity"], MUTED)
        ctk.CTkLabel(
            row, text=remove_hidden_icons(item["name"]), text_color=colour,
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(side="left")

        # gold stars, then the master stars in red ("+5"), like the ➎ in game
        if item["stars"]:
            ctk.CTkLabel(row, text=" " + "★" * item["stars"], text_color=GOLD).pack(side="left")
        if item["master_stars"]:
            ctk.CTkLabel(row, text=f" +{item['master_stars']}", text_color=RED,
                         font=ctk.CTkFont(weight="bold")).pack(side="left")

        if item["rarity"]:
            ctk.CTkLabel(row, text=f"  {item['rarity']}", text_color=MUTED).pack(side="left")

        # hover anywhere on the row to see the item's full description
        if item["lore"]:
            self.tooltip.attach(row, item)


if __name__ == "__main__":
    app = SkyblockApp()
    app.mainloop()
