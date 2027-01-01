# Stats, accessories, pets, loadouts and inventory pages
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QFrame, QPushButton, QHBoxLayout
import qt_pages as ui
from qt_widgets import Panel, Switch, Reveal, pix, square_icon
from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon
from formatting import format_money
from sizes import FONT_BODY, FONT_LARGE, FONT_MEDIUM, FONT_SMALL, FONT_STAT, FONT_TITLE
from qt_parts import (
    tint, Grid, LoadoutPills, Tiles, box, themed, label, POWDER_COLOURS, card, action, PageStack, fit_pages,
    get_recomb_text
)

from inventory import ENDER_CHEST_PAGE

# one screen of a big section holds one inventory's worth (same as an ender chest page)
PAGE_SLOTS = ENDER_CHEST_PAGE
# wardrobe sets on one screen, same as one wardrobe page in-game
WARDROBE_PER_PAGE = 9


class ItemPages:
    def active(self, parent):
        pet = self.p["pets"]["active"]
        row = box(parent, True)
        if pet:
            picture = Tiles(self, [pet], 1)
            picture.setFixedWidth(62)
            row.addWidget(picture)
            detail = box(row)
            row.parentWidget().hover_item = self.get_pet_tooltip(pet)
            label(detail, "ACTIVE PET", FONT_SMALL, "MUTED", True)
            label(detail, f"{pet['rarity_name']} {pet['name']}  ·  LVL {pet['level']}", FONT_TITLE, lambda pet=pet: tint(pet), True)
            label(detail, pet.get("held_item_name") or "No held item", FONT_BODY, "MUTED")
        else:
            label(row, "No active pet")


    def cheapest(self, content, entries):
        controls = box(content, True)
        pages = PageStack()
        content.addWidget(pages)
        controls.addStretch()
        previous = action(controls, "‹ Previous", lambda: turn(-1))
        number = label(controls, "")
        following = action(controls, "Next ›", lambda: turn(1))
        controls.addStretch()

        def turn(step):
            pages.setCurrentIndex(pages.currentIndex()+step)
            number.setText(f"Page {pages.currentIndex()+1} / {pages.count()}")
            previous.setEnabled(pages.currentIndex() > 0)
            following.setEnabled(pages.currentIndex()+1 < pages.count())
            fit_pages(pages)

        for first in range(0, len(entries), 15):
            page = box(None)
            for i, item in enumerate(entries[first:first+15], first+1):
                name = item["name"]
                if item["kind"] == "recomb":
                    name = f"Recombobulate {item['count']} {item['rarity']} accessories"
                # gold: what you compare by, white: the details
                if item["kind"] == "storage":
                    cost = "Free"
                    details = f"+{item['magical_power']} MP   ·   move it from {item['stored_in']}"
                else:
                    cost = f"{format_money(item['per_power'])} / MP"
                    details = f"+{item['magical_power']} MP   ·   {format_money(item['cost'])} coins"
                if item.get("sold"):
                    details += " after selling " + item["sold"]
                if item.get("crafted_from"):
                    details += f" crafting up from your {item['crafted_from']}"
                    if item.get("buy_cost") is not None:
                        details += f" (buying: {format_money(item['buy_cost'])})"
                    if item["craft"]["unknown"]:
                        details += " · check " + ", ".join(item["craft"]["unknown"])
                hint = item.get("craft_hint")
                if hint:
                    details += f"   ·   {format_money(hint['cost'])} by crafting, needs " + ", ".join(hint["needs"])
                details += get_recomb_text(item.get("recomb_note"))
                line = box(page, True)
                display = item.get("display")
                if display:
                    tile = Tiles(self, [display], 1)
                    tile.step = 30
                    tile.measure_tiles(30)
                    tile.setFixedWidth(30)
                    line.addWidget(tile)
                else:
                    line.addSpacing(30)             # recombs have no picture: keep the names lined up
                label(line, f"{i}.  {name}", FONT_BODY, lambda item=item: tint(item), True).setFixedWidth(320)
                label(line, cost, FONT_BODY, "GOLD", True).setFixedWidth(120)
                label(line, details, FONT_BODY, "TEXT", wrap=True)
            page.addStretch()
            pages.addWidget(page.parentWidget())
        turn(0)

    def options(self, parent, data, choices, pets=False):
        switches = Grid(parent, 215).grid
        for key, title in choices:
            switch = Switch("Show " + title)
            switches.addWidget(switch)
            panel = Reveal(parent)
            switch.toggled.connect(lambda on, r=panel, k=key, t=title: self.open_option(r, data[k], k, t, pets, on))

    def open_option(self, panel, entries, key, title, pets, on):
        # drawer filled on its first opening: most searches never open them
        content = panel.content
        if content is None:
            if not on:
                return
            content = self.option_card(panel, entries, key, title, pets)
        panel.change(content, on)

    def option_card(self, panel, entries, key, title, pets):
        content = card(None, owner=panel)
        content.parentWidget().hide()
        label(content, f"{title}  ·  {len(entries)}", FONT_LARGE, "ACCENT", True)
        notes = {"inactive": "Accessories you own that give no MP right now: lower tiers, copies, or ones sitting "
                             "in storage. Gold means nothing from that family is in your bag yet.",
                 "missing": "Accessories you don't have yet, shown at the tier with the best coins per MP. "
                            "Gold means you already own one in storage: move it to your bag for free MP.",
                 "missing_upgrades": "The next tier up for accessories in your bag, cheapest per MP first. "
                                     "Prices take off selling the one you have, or craft it from yours when that's cheaper (hover for both). "
                                     "MP is tier against tier: if yours is recombobulated, the row says what a straight swap gives "
                                     "and what you get once the new one is recombed too.",
                 "cheapest": "Every way to get more MP in one list, cheapest per MP first: each family straight to "
                             "its top tier (after selling yours, or crafted up from yours when that's cheaper and you meet "
                             "the recipe's requirements), recombobulators and free ones from storage. "
                             "The best list for spending coins on MP.",
                 "upgrades": "Each minion's next tier and any tier you skipped, cheapest first. "
                             "The minion you already have isn't counted. "
                              "Prices: bazaar and lowest BIN.",
                 "slot_plan": "The cheapest crafts that get you the next minion slot, in order. "
                               "The same minion can show up more than once (tier V, then VI...)."}
        if key in notes:
            label(content, notes[key], FONT_BODY, "MUTED", wrap=True)
        if not entries:
            label(content, "No prices loaded" if key == "cheapest" else "Nothing here")
        elif key == "cheapest":
            self.cheapest(content, entries)
        elif key in ("upgrades", "slot_plan"):
            self.minion_upgrades(content, entries)
        else:
            content.addWidget(Tiles(self, entries, pets=pets))
        return content.parentWidget()


    def stats(self, entries):
        row = Grid(self.page_frame, 160).grid
        for name, value in entries:
            panel = card(row)
            label(panel, name, FONT_BODY, "MUTED", wrap=True)
            label(panel, value, FONT_TITLE, "ACCENT", True, True)

    def accessories(self):
        parent = self.page_frame
        a = self.p["accessories"]
        if not a:
            label(parent, "Accessory data unavailable")
            return

        self.stats([("Magical Power", f"{a['magical_power']}  (best {a['highest_magical_power'] or a['magical_power']})"),
                    ("Power", a["selected_power"]), ("Unique", f"{a['unique']} / {a['total_unique']}"),
                    ("Recombobulated", f"{a['recombobulated']} / {a['recomb_total']}"),
                    ("Enrichments", f"{a['enrichments']} / {a['enrichments']+a['missing_enrichments']}")])
        card(parent, "Active accessories").addWidget(Tiles(self, a["active"]))
        self.options(parent, a, [("inactive", "Inactive"), ("missing", "Missing"),
                                 ("missing_upgrades", "Missing Upgrades"), ("cheapest", "Cheapest MP")])


    def pets(self):
        parent = self.page_frame
        pets = self.p["pets"]
        self.stats([("Unique Pets", f"{pets['unique_pets']} / {pets['total_unique_pets'] or '?'}"),
                    ("Pet Score", f"{pets['pet_score']} (+{pets['pet_score_magic_find']} MF)"),
                    ("Pet Skins", pets["unique_skins"]), ("Candies Used", pets["total_candies"]),
                    ("Total Pet XP", format_money(pets["total_exp"]))])
        active = card(parent)
        self.active(active)
        if pets["active"] and pets["active"]["stats"]:
            label(active, "Bonus   " + "   //   ".join(f"+{ui.format_stat(v)} {k.replace('_',' ').title()}"
                  for k, v in pets["active"]["stats"].items()), FONT_MEDIUM, "ACCENT", True, True)
        card(parent, "Collection").addWidget(Tiles(self, pets["pets"], pets=True))
        self.options(parent, pets, [("more_pets", "More Pets"), ("missing_pets", "Missing Pets")], True)

    def loadouts(self):
        entries = self.p["loadouts"]
        if not entries:
            label(self.page_frame, "No loadouts", FONT_MEDIUM, "MUTED")
            return

        def select(entry, opened=None, fade=True):
            # opened: "hotm" / "hotf" tree shown under the card, the same arrow again closes it
            def toggle(key):
                select(entry, None if key == opened else key)
            panel.change(self.loadout_card(entry, opened, toggle), fade=fade)

        self.page_frame.addWidget(LoadoutPills(entries, select))
        panel = Reveal(self.page_frame)
        panel.drawer = False
        select(entries[0], fade=False)

    def loadout_card(self, entry, opened=None, toggle=None):
        def divider(layout):
            line = QFrame()
            themed(line, lambda: f"background:{ui.CARD_OUTLINE}")
            line.setFixedHeight(1)
            layout.addWidget(line)

        outer = box(None, True)
        outer.addStretch(1)                 # equal space both sides keeps the card centred
        body = card(outer)
        body.frame.setMaximumWidth(1030)
        outer.addStretch(1)
        outer.setStretch(1, 100)            # the card grows first, up to its max width
        body.setSpacing(16)
        gear = box(body, True)
        gear.setSpacing(16)
        for title, items in (("Armor", entry["armor"]), ("Equip.", entry["equipment"]),
                             ("Pet", [entry["pet"]])):

            group = box(gear)
            gear.setStretch(gear.count() - 1, len(items))
            label(group, title, FONT_LARGE, "TEXT", True)
            tiles = Tiles(self, items, len(items))
            tiles.show_recomb = title != "Pet"
            tiles.step = 104
            group.addWidget(tiles)

        divider(body)
        presets = box(body, True)
        trees = entry.get("trees") or {}
        for title in ("Power", "HotM", "HotF"):
            field = box(presets, True, "preset", 12)
            themed(field.frame, lambda: f"#preset {{background:{ui.BUTTON}; border-radius:9px;}}")
            label(field, title, FONT_MEDIUM, "MUTED", True)
            field.addStretch()
            label(field, entry[title.lower()], FONT_MEDIUM, "TEXT", True)
            if toggle and trees.get(title.lower()):
                arrow = QPushButton("▾" if opened == title.lower() else "▸")
                arrow.setCursor(Qt.PointingHandCursor)
                arrow.setFocusPolicy(Qt.NoFocus)
                arrow.setFixedSize(24, 24)
                themed(arrow, lambda: f"QPushButton {{background:transparent; border:none; padding:0; color:{ui.ACCENT};"
                                      f"font-size:{FONT_STAT}px; font-weight:700}} QPushButton:hover {{color:{ui.TEXT}}}")
                arrow.clicked.connect(lambda checked=False, key=title.lower(): toggle(key))
                field.addWidget(arrow)
        divider(body)
        label(body, "Tuning Points", FONT_LARGE, "TEXT", True)
        if not entry["tuning"]:
            label(body, "None", FONT_MEDIUM, "MUTED")
        else:
            rows = box(body)
            for i, stat in enumerate(entry["tuning"]):
                if i % 2 == 0:
                    row = box(rows, True)
                    row.setSpacing(48)
                pair = box(row, True)
                row.setStretch(row.count() - 1, 1)
                label(pair, stat["name"], FONT_MEDIUM, lambda stat=stat: ui.card_color(stat["colour"]), True)
                pair.addStretch()
                label(pair, stat["value"], FONT_MEDIUM, "TEXT", True)
            if len(entry["tuning"]) % 2:
                row.addWidget(QWidget(), 1)
        tree = trees.get(opened)
        if tree:
            divider(body)
            label(body, f"{'HotM' if opened == 'hotm' else 'HotF'}  ·  {tree['name']}", FONT_LARGE, "TEXT", True)
            label(body, "Green maxed, gold still levelling, grey not unlocked. Hover a perk for its level.", FONT_BODY, "MUTED", wrap=True)
            Panel(body, lambda panel, width: self.draw_skill_tree(panel, width, tree))
            self.tree_powders(body, tree)
        outer.frame.groups = (gear, presets)
        return outer.frame

    def tree_powders(self, parent, tree):
        # earned, used and left for each powder on this preset
        for powder in tree.get("powders") or []:
            row = box(parent, True)
            row.setSpacing(14)
            row.frame.setFixedWidth(520)
            parent.setAlignment(row.frame, Qt.AlignHCenter)
            code = POWDER_COLOURS.get(powder["name"], "f")
            label(row, powder["name"], FONT_MEDIUM, lambda code=code: ui.card_color(code), True)
            row.addStretch()
            for word, key, tone in (("earned", "earned", "TEXT"), ("used", "spent", "MUTED"), ("left", "left", "GREEN")):
                label(row, f"{format_money(powder[key])} {word}", FONT_BODY, tone, True)

    def inventory(self):
        parent = self.page_frame
        storage = self.p["storage"]
        self.pages = {}
        for mode, name in (("normal", "Inventory"), ("rift", "Rift Inventory")):
            grid = self.p["inventory"][mode]
            self.pages[name] = [("", grid["main"]), ("Hotbar", grid["hotbar"])] if grid else []
        self.pages["Backpack"] = [(f"{b['number']} · {b['name']} ({b['used']} / {len(b['slots'])})", b["slots"]) for b in storage["backpacks"]]
        for key in ("ender_chest", "rift_ender_chest"):
            self.pages[key.replace("_", " ").title()] = [
                (f"Page {i}   ({sum(slot['name'] != 'Empty' for slot in slots)} / {len(slots)})", slots) for i, slots in enumerate(storage[key], 1)]
        self.pages["Personal Vault"] = [("", storage["personal_vault"] or [])]
        self.pages["Wardrobe"] = [(str(i), pieces) for i, pieces in enumerate(storage["wardrobe"], 1)]
        for bag in storage["bags"]:
            self.pages[bag["name"]] = [("", bag["slots"])]
        sacks = []
        for item in storage["sacks"]:

            key = item["id"]
            display = self.item_icons["sack_items"].get(key)
            entry = dict(display or {}, count=item["count"], name=self.get_sack_name(key, display))
            self.icons[id(entry)] = self.item_icons["sacks"].get(key)
            sacks.append(entry)
        self.pages["Sacks"] = []
        if "Sacks Bag" in self.pages:
            self.pages["Sacks"].append(("Sacks Bag   " + self.get_section_note("Sacks Bag"), self.pages["Sacks Bag"][0][1]))
        self.pages["Sacks"].append(("In your sacks", sacks))
        row = box(parent, True)
        self.inventory_row = row
        menu = Grid(row, 166, 1)
        row.setAlignment(menu, Qt.AlignTop)
        menu.setFixedWidth(175)
        self.menu = menu
        right = box(row)
        self.viewer = Reveal(right)
        self.viewer.drawer = False
        right.addStretch()
        self.choices = {}
        names = ["Inventory", "Backpack", "Ender Chest", "Personal Vault", "Accessory Bag",
                 "Potion Bag", "Quiver", "Sacks Bag", "Sacks", "Wardrobe",
                 "Rift Inventory", "Rift Ender Chest"]
        for name in dict.fromkeys(names + list(self.pages)):
            button = QPushButton(name)
            button.setCheckable(True)

            icon = self.item_icons["inventory_menu"].get(dict(ui.INVENTORY_SECTIONS).get(name))
            if icon:
                button.icon_image = icon
                button.icon_fit = True
                button.setIcon(QIcon(pix(square_icon(icon))))
            button.setIconSize(QSize(18, 18))
            button.setEnabled(any(slots for title, slots in self.pages.get(name, [])))
            button.clicked.connect(lambda checked, n=name: self.select(n))
            self.choices[name] = button
            menu.grid.addWidget(button)
        self.viewer.least = menu      # card at least as tall as this list
        self.select("Inventory", False)


    def reflow_inventory(self):
        narrow = self.inventory_row.frame.width() < 770
        if narrow != (self.menu.limit == 0):
            self.menu.limit = 0 if narrow else 1
            self.menu.setMinimumWidth(0 if narrow else 175)
            self.menu.setMaximumWidth(16777215 if narrow else 175)
            self.inventory_row.setDirection(QHBoxLayout.TopToBottom if narrow else QHBoxLayout.LeftToRight)
            self.viewer.least = None if narrow else self.menu
            self.inventory_row.activate()
        if self.viewer.width() != self.inventory_width:
            self.select(self.inventory_name, False, self.bag_index)

    def get_tile_step(self, width):
        # tile size of the Inventory section, shared by every section so they all match
        pages = self.pages.get("Inventory", [])
        rows = sum((len(slots) + 8) // 9 for title, slots in pages if slots) or 4
        headings = sum(1 for title, slots in pages if title)
        tall = self.viewer.least.sizeHint().height() if self.viewer.least else 0
        room = tall - 70 - headings * 28 - len(pages) * 12
        return max(62, min(100, room // rows if room > 0 else 100, width // 9))

    def get_view_pages(self, name, pages):
        # sections cut into screens of one inventory each (45 slots, or 9 wardrobe sets)
        if name == "Backpack" or name.endswith("Ender Chest"):
            return [[page] for page in pages]
        if name == "Wardrobe":
            return [pages[i:i + WARDROBE_PER_PAGE] for i in range(0, len(pages), WARDROBE_PER_PAGE)] or [[]]
        if sum(len(slots) for title, slots in pages) <= PAGE_SLOTS:
            return [pages]
        screens = []
        for title, slots in pages:
            parts = [slots[i:i + PAGE_SLOTS] for i in range(0, len(slots), PAGE_SLOTS)] or [[]]
            for number, part in enumerate(parts):
                heading = f"{title}   ({number + 1} / {len(parts)})" if len(parts) > 1 and title else title
                screens.append([(heading, part)])
        return screens

    def page_controls(self, content, name, total):
        # Previous / Page x of y / Next, plus the numbered bag buttons on Backpack
        row = box(content, True)
        row.addStretch()
        previous = action(row, "Previous", lambda: self.select(name, True, self.bag_index - 1))
        previous.setEnabled(self.bag_index > 0)
        label(row, f"{'Backpack' if name == 'Backpack' else 'Page'} {self.bag_index + 1} of {total}")
        forward = action(row, "Next", lambda: self.select(name, True, self.bag_index + 1))
        forward.setEnabled(self.bag_index < total - 1)
        row.addStretch()
        if name != "Backpack":
            return
        numbers = box(content, True)
        numbers.addStretch()
        for i, bag in enumerate(self.p["storage"]["backpacks"]):
            button = action(numbers, str(bag["number"]), lambda n=i: self.select("Backpack", True, n))
            button.setCheckable(True)
            button.setChecked(i == self.bag_index)
            icon = self.icons.get(id(bag["icon"]))
            if icon:
                button.icon_image = icon
                button.setIcon(QIcon(pix(icon)))
            if bag["icon"]["name"] != "Empty":
                button.hover_item = bag["icon"]
            else:
                button.setToolTip(bag["name"])
        numbers.addStretch()
        numbers.frame.setVisible(numbers.minimumSize().width() <= self.inventory_width - 38)

    def select(self, name, fade=True, chosen=0):
        self.pinned = False
        self.tip(None)
        self.inventory_name = name
        self.inventory_width = self.viewer.width()
        width = max(90, self.inventory_width - 38)
        for key, button in self.choices.items():
            button.setChecked(key == name)
        content = card(None, name, owner=self.viewer)
        note = self.get_section_note(name)
        if note:
            label(content, note, FONT_BODY, "MUTED", wrap=True)
        pages = self.pages.get(name, [])
        columns = 9
        if name == "Wardrobe":
            equipped = self.p["storage"]["equipped"]
            if equipped:
                label(content, f"Equipped set: {equipped}", FONT_BODY, "ACCENT")
            columns = 1
        if not any(slots for title, slots in pages):
            label(content, "No items available", FONT_MEDIUM, "MUTED")
        step = self.get_tile_step(width)
        screens = self.get_view_pages(name, pages)
        self.bag_index = max(0, min(chosen, len(screens) - 1))
        if len(screens) > 1:
            self.page_controls(content, name, len(screens))
        group = screens[self.bag_index]
        # wardrobe sets side by side, every other page on its own row
        lines = [group] if name == "Wardrobe" else [[page] for page in group]
        for line in lines:
            row = box(content, True)
            row.addStretch()
            self.draw_section_row(row, name, line, columns, step, width)
            row.addStretch()
        self.viewer.change(content.frame, fade=fade)

    def draw_section_row(self, row, name, group, columns, step, width):
        for title, slots in group:
            block = box(row)
            size = columns * step
            if name == "Wardrobe":
                size = min(size, (width + 10) // max(1, len(group)) - 10)
            block.frame.setFixedWidth(size)
            color = "MUTED"
            if name == "Wardrobe" and title == str(self.p["storage"]["equipped"]):
                title += " *"
                color = "ACCENT"
            if title:
                heading = label(block, title, FONT_BODY, color, True, True)
                heading.setAlignment(Qt.AlignCenter)
            if slots:
                tiles = Tiles(self, slots, columns)
                tiles.step = step
                tiles.measure_tiles(size)
                block.addWidget(tiles)
            block.addStretch()

