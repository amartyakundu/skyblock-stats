# Compare page: second player, cards and lookups
from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import QWidget, QLabel, QScrollArea, QHBoxLayout, QGridLayout
import qt_pages as ui
from qt_widgets import Panel, Switch, Reveal
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QComboBox, QLineEdit, QCompleter
from formatting import format_money
import compare
from Main import get_museum_member
from sizes import FONT_BIG, FONT_BODY, FONT_HEADING, FONT_MEDIUM, FONT_SMALL, FONT_STAT, FONT_TITLE
from qt_parts import Tiles, box, colour, themed, label, ClickRow, clear_layout, card, action, Arrow


class ComparePage:
    def get_compare_icon(self, item):
        entry = self.compare_icons.get(id(item))
        if entry is not None and entry[0] is item:
            return entry[1]
        return None

    # ---------- compare ----------

    def build_compare_page(self):
        self.compare = None             # the other player: profile data, member, museum, profiles
        self.compare_pick = [0, 0]      # chosen setup each side (0 = wearing now)
        self.compare_lookup = {}        # "weapons" / "pets" -> [left item, right item]
        self.compare_request = 0        # newest compare load: older answers are dropped
        self.compare_dirty = True       # page out of date: rebuilt on the next visit
        self.compare_area = QScrollArea()
        self.compare_area.setWidgetResizable(True)
        self.compare_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        page = box(None, name="page", margin=20)
        page.setSpacing(14)
        self.compare_area.setWidget(page.frame)
        self.centre(self.compare_area, page, 20, 20)
        self.deck.addWidget(self.compare_area)
        header = card(page)
        top = box(header, True)
        label(top, "Compare", FONT_HEADING, "TEXT", True)
        top.addStretch()
        self.compare_input = QLineEdit()
        self.compare_input.setPlaceholderText("Their Minecraft name")
        self.compare_input.setFixedWidth(240)
        self.compare_input.returnPressed.connect(self.start_compare)
        top.addWidget(self.compare_input)
        go = action(top, "Compare", self.start_compare)
        go.setObjectName("solid")
        self.compare_profiles = QComboBox()
        self.compare_profiles.activated.connect(self.choose_compare_profile)
        self.compare_profiles.hide()
        top.addWidget(self.compare_profiles)
        self.compare_status = label(header, "", FONT_BODY, "MUTED", wrap=True)
        self.compare_head = box(header)
        self.compare_body = box(page)
        self.compare_body.setSpacing(14)
        page.addStretch()

    def start_compare(self):
        name = self.compare_input.text().strip()
        if not name or not self.skyblock_data:
            return
        self.compare_status.setText(f"Loading {name}...")
        self.load_compare_later(name)

    def choose_compare_profile(self, index):
        choice = self.compare_profiles.itemData(index)
        if self.compare and choice != self.compare["profile_id"]:
            name = self.compare["name"]
            self.compare_status.setText(f"Loading {name}'s {self.compare_profiles.itemText(index)}...")
            self.load_compare_later(name, choice)

    def load_compare_later(self, name, profile_id=None):
        self.compare_request += 1
        request = self.compare_request
        self.background(lambda: self.load_compare(name, profile_id),
                        lambda result, error: self.compare_loaded(result, error, request))

    def load_compare(self, name, profile_id=None):
        # background: their data, cut down to what Compare needs (2 players in RAM at most)
        data = ui.load_skyblock_data(name, profile_id)
        profiles = data.get("profiles") or []
        profile = ui.find_profile(profiles, profile_id) if profile_id else ui.get_selected_profile(profiles)
        if profile is None:
            raise RuntimeError(f"{name} has no SkyBlock profile")
        uuid = data["uuid"]
        member = profile["members"][uuid]
        profile_data = ui.get_profile_data(profile, uuid, data["skills_resource"], data["prices"],
                                           data["items_info"], data["museum"], data["pet_numbers"],
                                           data.get("accessory_constants"), data.get("collections_resource"))
        profile_data["loadouts"] = ui.get_loadouts(member, data["pet_numbers"], data["items_info"],
                                                   ui.load_data_once("skill_trees", ui.load_trees),
                                                   profile_data["armor_and_equipment"])
        names = ui.get_player_profiles(profiles, uuid)
        profile_name = next((p["name"] for p in names if p["profile_id"] == profile.get("profile_id")), "")
        return {"name": name, "uuid": uuid, "profile_id": profile.get("profile_id"), "profile_name": profile_name,
                "profiles": names, "data": profile_data, "member": member,
                "museum": get_museum_member(data["museum"], profile, uuid)}

    def compare_loaded(self, result, error, request):
        if request != self.compare_request:
            return
        if error:
            self.compare_status.setText(f"Couldn't load that player: {error}")
            return
        if self.compare is None or self.compare["uuid"] != result["uuid"]:
            self.compare_pick[1] = 0
        self.compare_lookup = {}
        self.compare_icons.clear()
        self.compare = result
        self.compare_status.setText("")
        self.compare_profiles.clear()
        for profile in sorted(result["profiles"], key=lambda p: not p["selected"]):
            title = ("★ " if profile["selected"] else "") + profile["name"] + " · " + profile["type"]
            self.compare_profiles.addItem(title, profile["profile_id"])
        self.compare_profiles.setCurrentIndex(self.compare_profiles.findData(result["profile_id"]))
        self.compare_profiles.show()
        self.show_compare()
        self.compare_area.verticalScrollBar().setValue(0)

    def pick_compare(self, side, index):
        scroll = self.compare_area.verticalScrollBar().value()
        self.compare_pick[side] = index
        self.show_compare()
        QTimer.singleShot(0, lambda: self.compare_area.verticalScrollBar().setValue(scroll))

    def show_compare(self):
        self.compare_dirty = False
        clear_layout(self.compare_head)
        clear_layout(self.compare_body)
        if not self.skyblock_data:
            label(self.compare_head, "Search for a player at the top first, then compare them with someone here.", FONT_MEDIUM, "MUTED")
            return
        if not self.compare:
            label(self.compare_head, f"Comparing {self.username}. Type a name above: a friend, a guild member, anyone.",
                  14, "MUTED", wrap=True)
            return
        uuid = self.skyblock_data["uuid"]
        profile = ui.find_profile(self.skyblock_data["profiles"], self.profile_id) or {}
        member = (profile.get("members") or {}).get(uuid) or {}
        museum = get_museum_member(self.skyblock_data.get("museum"), profile, uuid)
        theirs = self.compare
        name = theirs["name"]
        info = self.skyblock_data.get("items_info") or {}
        prices = self.skyblock_data.get("prices") or {}
        trees = ui.load_data_once("skill_trees", ui.load_trees)
        mine_choices = compare.get_choices(self.p, member, trees)
        their_choices = compare.get_choices(theirs["data"], theirs["member"], trees)
        self.compare_pick = [min(self.compare_pick[0], len(mine_choices) - 1),
                             min(self.compare_pick[1], len(their_choices) - 1)]
        setup = compare.compare_setups(mine_choices[self.compare_pick[0]], their_choices[self.compare_pick[1]], info, prices)
        self.compare_lists = {
            "weapons": (compare.get_lookup_items(self.p, info, prices),
                        compare.get_lookup_items(theirs["data"], info, prices)),
            "pets": (compare.get_lookup_pets(self.p), compare.get_lookup_pets(theirs["data"])),
        }
        skills = compare.compare_skills(member, theirs["member"], self.p, theirs["data"],
                                        self.skyblock_data.get("skills_resource"))
        museum = compare.compare_museum(museum, theirs["museum"], info,
                                        ui.load_data_once("museum_sets", compare.load_museum_sets))
        mine_profile = (ui.find_profile(self.skyblock_data["profiles"], self.profile_id) or {}).get("cute_name", "")

        self.compare_names = (self.username, name)
        self.compare_versus(name, mine_profile, theirs.get("profile_name", ""),
                            compare.compare_profile(self.p, theirs["data"]))
        body = self.compare_body
        sections = {}
        sections["Setup"] = self.compare_setup_card(body, mine_choices, their_choices, setup, name)
        sections["Stats"] = self.compare_stats_card(body, setup["stats"], name)
        for key, title in (("hotm", "HotM"), ("hotf", "HotF")):
            frame = self.compare_tree_card(body, title, setup["trees"][key], name)
            if frame:
                sections[title] = frame
        sections["Weapons"] = self.compare_lookup_card(body, "weapons", "Weapons and tools",
                                                       "Pick or type an item each side. Picking on the left finds "
                                                       "the same item on the right, its most upgraded copy.")
        sections["Pets"] = self.compare_lookup_card(body, "pets", "Pets",
                                                    "Pick or type a pet each side. Picking on the left finds "
                                                    "the same pet on the right.")
        sections["Skills"] = self.compare_skills_card(body, skills, name)
        sections["Museum"] = self.compare_museum_card(body, museum, name)
        self.compare_jumps(sections)
        self.load_compare_icons()

    # ---------- compare: building blocks ----------

    def compare_card(self, parent, title, note=""):
        # a card with its title and a short note
        panel = card(parent)
        label(panel, title, FONT_TITLE, "TEXT", True)
        if note:
            label(panel, note, FONT_BODY, "MUTED", wrap=True)
        return panel

    def compare_pill(self, parent, text, tone):
        widget = QLabel(text)
        widget.setTextFormat(Qt.PlainText)
        themed(widget, lambda: f"background:{ui.blend(ui.CARD, colour(tone), 0.16)}; color:{colour(tone)};"
                               f"border-radius:10px; padding:3px 10px; font-size:{FONT_BODY}px; font-weight:700")
        parent.addWidget(widget, 0, Qt.AlignVCenter)
        return widget

    def compare_line(self, parent, index):
        # one table row, every other one shaded
        row = box(parent, True, "cmpline", 7)
        if index % 2:
            themed(row.frame, lambda: f"#cmpline {{background:{ui.BUTTON}; border-radius:8px;}}")
        return row

    def compare_cell(self, row, text, tone="TEXT", bold=False, stretch=1, right=False):
        widget = label(row, text, FONT_MEDIUM, tone, bold)
        widget.setAlignment((Qt.AlignRight if right else Qt.AlignLeft) | Qt.AlignVCenter)
        row.setStretch(row.count() - 1, stretch)
        return widget

    def compare_versus(self, name, mine_profile, their_profile, rows):
        head = self.compare_head
        names = box(head, True)
        for who, profile, align in ((self.username, mine_profile, Qt.AlignLeft), (name, their_profile, Qt.AlignRight)):
            side = box(names)
            side.setSpacing(2)
            label(side, who, FONT_BIG, "TEXT", True).setAlignment(align)
            label(side, profile, FONT_BODY, "MUTED").setAlignment(align)
            if align == Qt.AlignLeft:
                names.addStretch()
                label(names, "VS", FONT_STAT, "FAINT", True)
                names.addStretch()
        tiles = box(head, True)
        tiles.setSpacing(10)
        for row in rows:
            tile = box(tiles, name="cmptile", margin=10)
            tile.setSpacing(2)
            themed(tile.frame, lambda: f"#cmptile {{background:{ui.BUTTON}; border-radius:10px;}}")
            label(tile, row["name"], FONT_SMALL, "MUTED", True)
            pair = box(tile, True)
            mine, theirs = row["mine"], row["theirs"]
            for index, value in enumerate((mine, theirs)):
                text = format_money(value) if value >= 100_000 else ui.format_stat(value) if isinstance(value, float) else f"{value:,}"
                ahead = value == max(mine, theirs) and mine != theirs
                label(pair, text, FONT_MEDIUM, "GREEN" if ahead else "TEXT", True)
                if index == 0:
                    label(pair, "vs", FONT_SMALL, "FAINT")
            pair.addStretch()

    def compare_jumps(self, sections):
        line = box(self.compare_head, True)
        line.setSpacing(6)
        label(line, "Jump to", FONT_BODY, "MUTED", True)
        for title, frame in sections.items():
            button = action(line, title, lambda frame=frame: self.compare_jump(frame))
            button.setObjectName("solid")
        line.addStretch()

    def compare_jump(self, frame):
        page = self.compare_area.widget()
        self.compare_area.verticalScrollBar().setValue(frame.mapTo(page, QPoint(0, 0)).y() - 10)

    def compare_row(self, parent, title, row, pets=False, opened=False):
        # one item against another: a short line, click it for what's different
        holder = box(parent)
        holder.setSpacing(0)
        line = ClickRow()
        line.setObjectName("cmprow")
        themed(line, lambda: f"#cmprow {{background:{ui.BUTTON}; border-radius:10px;}}"
                             f"#cmprow:hover {{background:{ui.BUTTON_HOVER};}}")
        holder.addWidget(line)
        layout = QHBoxLayout(line)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(12)
        label(layout, title, FONT_BODY, "MUTED", True).setFixedWidth(88)
        self.compare_piece(layout, row["mine"], pets, False)
        middle = box(layout, True)
        layout.setStretch(layout.count() - 1, 1)
        middle.addStretch()
        if row["same"]:
            label(middle, "Same", FONT_BODY, "FAINT", True)
        else:
            count = len(row["differences"])
            label(middle, f"{count} difference{'s' if count != 1 else ''}", FONT_BODY, "TEXT", True)
        # arrow right after the count, not at the far edge
        middle.addSpacing(8)
        arrow = Arrow()
        middle.addWidget(arrow, 0, Qt.AlignVCenter)
        middle.addStretch()
        self.compare_piece(layout, row["theirs"], pets, True)
        if row["same"] or opened:
            line.setCursor(Qt.ArrowCursor)
            arrow.hide()
        if row["same"]:
            return
        if opened:
            inner = box(holder, name="cmpdrawer", margin=12)
            themed(inner.frame, lambda: f"#cmpdrawer {{border:1px solid {ui.CARD_OUTLINE}; border-top:none;"
                                        f"border-bottom-left-radius:10px; border-bottom-right-radius:10px;}}")
            inner.setSpacing(0)
            self.compare_diff_table(inner, row["differences"])
            return
        drawer = Reveal(holder)
        inner = box(None, name="cmpdrawer", margin=12, owner=drawer)
        themed(inner.frame, lambda: f"#cmpdrawer {{border:1px solid {ui.CARD_OUTLINE}; border-top:none;"
                                    f"border-bottom-left-radius:10px; border-bottom-right-radius:10px;}}")
        inner.frame.hide()
        inner.setSpacing(0)
        self.compare_diff_table(inner, row["differences"])

        def toggle():
            opening = not drawer.open
            drawer.change(inner.frame, opening)
            arrow.set_open(opening)
        line.clicked = toggle

    def compare_diff_table(self, parent, differences):
        # what | left player | right player, one line each
        header = box(parent, True, margin=7)
        for text, stretch in (("", 2), (self.compare_names[0], 3), (self.compare_names[1], 3)):
            self.compare_cell(header, text, "MUTED", True, stretch)
        for index, (what, mine, theirs) in enumerate(differences):
            row = self.compare_line(parent, index)
            self.compare_cell(row, what, "MUTED", True, 2)
            for value in (mine, theirs):
                text = ui.remove_hidden_icons(str(value)).replace("✦", "").strip()
                self.compare_cell(row, text, "FAINT" if text in ("-", "none", "nothing", "empty") else "TEXT",
                                  False, 3).setWordWrap(True)

    def compare_lookup_card(self, parent, kind, title, note):
        # two searchable pickers and the result under them
        panel = self.compare_card(parent, title, note)
        lists = self.compare_lists[kind]
        if kind not in self.compare_lookup:
            first = lists[0][0] if lists[0] else None
            if kind == "weapons":
                prices = self.skyblock_data.get("prices") or {}
                first = max(lists[0], key=lambda item: compare.get_item_rank(item, prices)) if lists[0] else None
            self.compare_lookup[kind] = [first, self.compare_match(kind, first)]
        menus = []
        if kind == "weapons":
            groups = box(panel, True)
            groups.setSpacing(6)
            label(groups, "Best of", FONT_BODY, "MUTED", True)
            for group in sorted({item["group"] for item in lists[0] + lists[1]}):
                button = action(groups, group, lambda group=group: self.compare_group(kind, group, menus, result))
                button.setObjectName("solid")
            groups.addStretch()
        pick = box(panel, True)
        for side in (0, 1):
            if side == 1:
                pick.addStretch()
            label(pick, self.compare_names[side], FONT_BODY, "MUTED", True)
            menu = QComboBox()
            menu.setEditable(True)
            menu.setInsertPolicy(QComboBox.NoInsert)
            menu.setMinimumWidth(360)
            menu.setMaxVisibleItems(16)
            menu.addItem("Nothing")
            for entry in lists[side]:
                menu.addItem(self.compare_entry_text(kind, entry))
            menu.completer().setFilterMode(Qt.MatchContains)
            menu.completer().setCompletionMode(QCompleter.PopupCompletion)
            pick.addWidget(menu)
            menus.append(menu)
        result = box(panel)
        self.compare_set_menus(kind, menus)
        for side, menu in enumerate(menus):
            menu.currentIndexChanged.connect(
                lambda index, side=side: self.compare_lookup_pick(kind, side, index, menus, result))
        self.compare_lookup_result(kind, result)
        return panel.frame

    def compare_entry_text(self, kind, entry):
        if kind == "pets":
            return f"{entry['name']}  ·  {entry['rarity_name']}  ·  Lvl {entry['level']}"
        text = ui.remove_hidden_icons(entry["name"]).replace("✦", "").strip()
        stars = compare.get_star_level(entry)
        return f"{text}{f'  ·  {stars} stars' if stars else ''}  ·  {entry['group']}"

    def compare_match(self, kind, entry):
        theirs = self.compare_lists[kind][1]
        if kind == "pets":
            return compare.get_pet_match(entry, theirs)
        return compare.get_match(entry, theirs, self.skyblock_data.get("prices") or {})

    def compare_set_menus(self, kind, menus):
        # show the picked entries without firing the pick again
        for side, menu in enumerate(menus):
            entries = self.compare_lists[kind][side]
            picked = self.compare_lookup[kind][side]
            index = next((spot + 1 for spot, entry in enumerate(entries) if entry is picked), 0)
            menu.blockSignals(True)
            menu.setCurrentIndex(index)
            menu.blockSignals(False)

    def compare_lookup_pick(self, kind, side, index, menus, result):
        entries = self.compare_lists[kind][side]
        picked = entries[index - 1] if 0 < index <= len(entries) else None
        self.compare_lookup[kind][side] = picked
        if side == 0:
            self.compare_lookup[kind][1] = self.compare_match(kind, picked)
        self.compare_set_menus(kind, menus)
        self.compare_lookup_result(kind, result)

    def compare_group(self, kind, group, menus, result):
        prices = self.skyblock_data.get("prices") or {}
        lists = self.compare_lists[kind]
        self.compare_lookup[kind] = [compare.get_best_in_group(lists[0], group, prices),
                                     compare.get_best_in_group(lists[1], group, prices)]
        mine = self.compare_lookup[kind][0]
        if mine:
            self.compare_lookup[kind][1] = self.compare_match(kind, mine)
        self.compare_set_menus(kind, menus)
        self.compare_lookup_result(kind, result)

    def compare_lookup_result(self, kind, result):
        clear_layout(result)
        mine, theirs = self.compare_lookup[kind]
        if not mine and not theirs:
            label(result, "Pick something above", FONT_BODY, "FAINT")
            return
        info = self.skyblock_data.get("items_info") or {}
        prices = self.skyblock_data.get("prices") or {}
        if kind == "pets":
            row = compare.compare_pets(mine, theirs, prices)
            self.compare_row(result, "Pet", row, pets=True, opened=True)
        else:
            group = (mine or theirs)["group"]
            row = compare.compare_items(group, mine, theirs, info, prices)
            self.compare_row(result, group, row, opened=True)
        self.load_compare_icons()

    def compare_piece(self, line, item, pets, mirrored):
        holder = box(line, True)
        holder.setSpacing(8)
        holder.frame.setFixedWidth(300)
        if not item or item.get("name") == "Empty":
            if mirrored:
                holder.addStretch()
            label(holder, "Nothing", FONT_BODY, "FAINT")
            if not mirrored:
                holder.addStretch()
            return
        tiles = Tiles(self, [item], 1, pets=pets)
        tiles.show_recomb = not pets
        tiles.setFixedWidth(tiles.step)
        rarity = item.get("rarity_name") if pets else item.get("rarity")
        text = ui.remove_hidden_icons(item["name"]).replace("✦", "").strip()
        if pets:
            sub = f"Lvl {item['level']}" + (f"  ·  {item['held_item_name']}" if item.get("held_item_name") else "")
        else:
            sub = ("✪" * item.get("stars", 0)) + (f" +{item['master_stars']}" if item.get("master_stars") else "")
        words = box(None)
        words.setSpacing(0)
        name_label = label(words, text, FONT_BODY, lambda: ui.RARITY_COLORS.get(rarity, ui.TEXT), True, True)
        sub_label = label(words, sub, FONT_SMALL, "MUTED") if sub else None
        if mirrored:
            holder.addStretch()
            name_label.setAlignment(Qt.AlignRight)
            if sub_label:
                sub_label.setAlignment(Qt.AlignRight)
            holder.addWidget(words.frame, 1)
            holder.addWidget(tiles)
        else:
            holder.addWidget(tiles)
            holder.addWidget(words.frame, 1)
            holder.addStretch()

    def compare_setup_card(self, parent, mine_choices, their_choices, setup, name):
        panel = self.compare_card(parent, "Setup",
                                  "Pick a loadout each side, or what's worn right now. Click a row for details.")
        pick = box(panel, True)
        for side, choices in ((0, mine_choices), (1, their_choices)):
            if side == 1:
                pick.addStretch()
            label(pick, self.compare_names[side], FONT_BODY, "MUTED", True)
            menu = QComboBox()
            menu.setMinimumWidth(180)
            for choice in choices:
                menu.addItem(choice["name"])
            menu.setCurrentIndex(self.compare_pick[side])
            menu.activated.connect(lambda index, side=side: self.pick_compare(side, index))
            pick.addWidget(menu)
        rows = box(panel)
        rows.setSpacing(6)
        for slot in setup["slots"]:
            self.compare_row(rows, slot["slot"], slot)
        self.compare_row(rows, "Pet", setup["pet"], pets=True)
        if setup["extras"]:
            extras = box(panel, True)
            for what, mine, theirs in setup["extras"]:
                self.compare_pill(extras, f"{what}: {mine} vs {theirs}", "MUTED")
            extras.addStretch()
        return panel.frame

    def compare_stats_card(self, parent, stats, name):
        panel = self.compare_card(parent, "Stats from gear and pet",
                                  "Stat lines on the setups above, added up. Buffs, mayor perks and the like "
                                  "aren't in Hypixel's API, so in-game totals are higher.")
        header = box(panel, True, margin=7)
        for text, stretch, right in (("Stat", 2, False), (self.username, 1, True), (name, 1, True), ("Gap", 1, True)):
            self.compare_cell(header, text, "MUTED", True, stretch, right)
        ordered = sorted(stats, key=lambda row: row["gap"] == 0)
        for index, entry in enumerate(ordered):
            row = self.compare_line(panel, index)
            self.compare_cell(row, entry["name"], lambda code=entry["colour"]: ui.card_color(code), True, 2)
            for value in (entry["mine"], entry["theirs"]):
                ahead = value == max(entry["mine"], entry["theirs"]) and entry["gap"]
                self.compare_cell(row, ui.format_stat(value), "GREEN" if ahead else "TEXT", bool(ahead), 1, True)
            gap = entry["gap"]
            holder = box(row, True)
            row.setStretch(row.count() - 1, 1)
            holder.addStretch()
            if gap:
                self.compare_pill(holder, ("+" if gap > 0 else "") + ui.format_stat(gap), "GREEN" if gap > 0 else "RED")
            else:
                label(holder, "same", FONT_BODY, "FAINT")
        return panel.frame

    def compare_tree_card(self, parent, title, pair, name):
        if not pair["mine"] and not pair["theirs"]:
            return None
        names = [(tree or {}).get("name") or "none" for tree in (pair["mine"], pair["theirs"])]
        panel = self.compare_card(parent, f"{title}",
                                  f"{names[0]}  vs  {names[1]}.  Pink outline = a perk that's different.")
        sides = box(panel, True)
        for who, tree in ((self.username, pair["mine"]), (name, pair["theirs"])):
            column = box(sides)
            sides.setStretch(sides.count() - 1, 1)
            label(column, who, FONT_MEDIUM, "MUTED", True).setAlignment(Qt.AlignHCenter)
            if tree:
                Panel(column, lambda panel, width, tree=tree, changed=pair["changed"]:
                      self.draw_skill_tree(panel, width, tree, changed))
                self.tree_powders(column, tree)
            else:
                label(column, "No preset on this setup", FONT_BODY, "FAINT").setAlignment(Qt.AlignHCenter)
            column.addStretch()
        differences = []
        for what, mine, theirs in pair["differences"]:
            differences.append(f"{what}: {mine} vs {theirs}")
        if not pair["mine"] or not pair["theirs"]:
            pass
        elif not differences:
            label(panel, "Same perks", FONT_BODY, "FAINT")
        elif len(differences) <= 2:
            for text in differences:
                label(panel, text, FONT_BODY, "TEXT", wrap=True)
        else:
            switch = Switch(f"Show the {len(differences)} differences")
            panel.addWidget(switch)
            drawer = Reveal(panel)
            inner = box(None, margin=4, owner=drawer)
            inner.frame.hide()
            grid_holder = QWidget()
            grid = QGridLayout(grid_holder)
            grid.setContentsMargins(0, 0, 0, 0)
            for index, text in enumerate(differences):
                cell = QLabel(text)
                themed(cell, lambda: f"color:{ui.TEXT}; font-size:{FONT_BODY}px")
                grid.addWidget(cell, index // 2, index % 2)
            inner.addWidget(grid_holder)
            switch.toggled.connect(lambda on: drawer.change(inner.frame, on))
        return panel.frame

    def compare_skills_card(self, parent, skills, name):
        panel = self.compare_card(parent, "Skills")
        header = box(panel, True, margin=7)
        for text, stretch, right in (("Skill", 2, False), (self.username, 1, True), (name, 1, True), ("XP gap", 1, True)):
            self.compare_cell(header, text, "MUTED", True, stretch, right)
        for index, skill in enumerate(skills):
            row = self.compare_line(panel, index)
            self.compare_cell(row, skill["name"], "TEXT", True, 2)
            for value in (skill["mine"], skill["theirs"]):
                ahead = value == max(skill["mine"], skill["theirs"]) and skill["mine"] != skill["theirs"]
                self.compare_cell(row, value, "GREEN" if ahead else "TEXT", bool(ahead), 1, True)
            gap = skill["xp_gap"]
            holder = box(row, True)
            row.setStretch(row.count() - 1, 1)
            holder.addStretch()
            if gap:
                self.compare_pill(holder, ("+" if gap > 0 else "-") + format_money(abs(gap)), "GREEN" if gap > 0 else "RED")
            else:
                label(holder, "same", FONT_BODY, "FAINT")
        return panel.frame

    def compare_museum_card(self, parent, museum, name):
        panel = self.compare_card(parent, "Museum")
        chips = box(panel, True)
        for who, count in ((self.username, museum["mine"]), (name, museum["theirs"])):
            self.compare_pill(chips, f"{who}: {count} donated", "TEXT")
        chips.addStretch()
        if not museum["mine_loaded"] or not museum["theirs_loaded"]:
            label(panel, "One museum didn't load (museum API off, or nothing donated yet), so this may be off.",
                  13, "MUTED", wrap=True)
        for who, names in ((self.username, museum["only_mine"]), (name, museum["only_theirs"])):
            if not names:
                label(panel, f"Nothing only {who} has", FONT_BODY, "FAINT")
                continue
            switch = Switch(f"Only {who} has: {len(names)}")
            panel.addWidget(switch)
            drawer = Reveal(panel)
            inner = box(None, owner=drawer)
            inner.setSpacing(0)
            inner.frame.hide()
            for index in range(0, len(names), 3):
                row = self.compare_line(inner, index // 3)
                for text in names[index:index + 3]:
                    self.compare_cell(row, ui.remove_hidden_icons(text), "TEXT", False, 1)
                for _ in range(3 - len(names[index:index + 3])):
                    self.compare_cell(row, "", "TEXT", False, 1)
            switch.toggled.connect(lambda on, drawer=drawer, inner=inner: drawer.change(inner.frame, on))
        return panel.frame

    def load_compare_icons(self):
        # pictures for the compare tiles, made in the background like the main pages
        items = []
        pet_keys = []
        pet_icons = self.item_icons.setdefault("pets", {})
        for tiles in self.compare_body.frame.findChildren(Tiles):
            for item in tiles.items:
                if "type" in item:
                    key = (item["type"], item["rarity"], item.get("skin"))
                    if key not in pet_icons and key not in pet_keys:
                        pet_keys.append(key)
                elif id(item) not in self.icons:
                    entry = self.compare_icons.get(id(item))
                    if entry is None or entry[0] is not item:
                        items.append(item)
        if not items and not pet_keys:
            return

        def work():
            icons = {}
            for item in items:
                icons[id(item)] = (item, self.textures.get_item_icon(item, size=ui.HEAD_ICON_SIZE))
            heads = {}
            if pet_keys:
                self.textures.prepare_pet_heads(set(pet_keys))
                for key in pet_keys:
                    heads[key] = self.textures.get_pet_icon(*key)
            return icons, heads

        def done(result, error):
            if error or not result:
                return
            self.compare_icons.update(result[0])
            pet_icons.update(result[1])
            for tiles in self.compare_body.frame.findChildren(Tiles):
                tiles.update()
            if not self.offline and self.textures.late_heads:
                self.late_heads()

        self.background(work, done)
