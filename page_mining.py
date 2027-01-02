# Mining page: HotM, powders, gear, Crystal Hollows, Glacite Tunnels and the forge
import time

import qt_pages as ui
from PySide6.QtWidgets import QScrollArea
from qt_widgets import Panel
from qt_parts import box
from startscreen import blend
from formatting import format_money
from forge import format_duration, load_recipes
from mining import FOSSILS, HOTM_MAX, MILESTONE_MAX, POTM_MAX, get_mining
from sizes import FONT_BODY, FONT_HERO, FONT_MEDIUM, FONT_SMALL, FONT_STAT, FONT_TINY

TILE = 64                   # px, gear tiles, same as the overview
TILE_GAP = 12
CHIP_HEIGHT = 44            # px, one crystal / fossil / corpse chip
CHIP_WIDTH = 170
INFO_LINE = 50              # px per label + value line
GEAR_GROUPS = [("armor", "Armour"), ("equipment", "Equipment"), ("tools", "Tools"), ("misc", "Misc")]
GEAR_ROWS = 4                # one per armour / equipment slot
FORGE_MIN_WIDTH = 420       # px the forge needs to sit beside the gear
EMPTY_GEAR = {"armor": [None] * 4, "equipment": [None] * 4, "tools": [], "misc": []}
FORGE_NAME = 240            # px for the slot's name before its progress bar
FORGE_STATUS = 190          # px on the right for the time left
STATE_TEXT = {"FOUND": "Holding one", "PLACED": "Placed", "NOT_FOUND": "None on you"}


def tip(name, lore):
    return {"name": name, "rarity": None, "lore": lore}


class MiningPage:
    def build_mining_page(self):
        self.mining = None              # (key, get_mining result) so a redraw doesn't work it out again
        area = QScrollArea()
        area.setWidgetResizable(True)
        layout = box(None, name="page", margin=12)
        self.mining_panel = Panel(layout, self.draw_mining)
        self.centre(area, layout, 12, 12)
        layout.addStretch()
        area.setWidget(layout.parentWidget())
        self.deck.addWidget(area)

    def show_mining(self):
        if self.mining_panel.isVisible():
            self.mining_panel.redraw()

    def get_mining_data(self):
        key = (self.profile_id, id(self.p))
        if not self.mining or self.mining[0] != key:
            profile = ui.find_profile(self.skyblock_data["profiles"], self.profile_id) or {}
            member = (profile.get("members") or {}).get(self.skyblock_data["uuid"]) or {}
            self.mining = (key, get_mining(member, load_recipes(), self.skyblock_data.get("items_info") or {},
                                           ui.load_data_once("skill_trees", ui.load_trees)))
        return self.mining[1]

    def mining_icon(self, key):
        return (self.item_icons.get("mining") or {}).get(key)

    # ---------- drawing ----------

    def draw_mining(self, panel, width):
        if not self.skyblock_data:
            return 0
        px = panel.px
        gap = px(16)
        left, right = px(8), width - px(8)
        data = self.get_mining_data()
        top = self.draw_mining_stats(panel, left, right, data)
        top = self.draw_hotm_card(panel, left, top + gap, right - left, data)
        gear = self.p.get("mining_gear") or EMPTY_GEAR
        gear_width = self.get_gear_width(panel, gear)
        side_by_side = right - left - gear_width - gap >= px(FORGE_MIN_WIDTH)
        if side_by_side:
            # gear is narrow: the forge sits next to it, same height
            height = max(self.get_gear_height(panel), self.get_mining_forge_height(panel, data))
            self.draw_mining_gear(panel, left, top + gap, gear_width, gear, height)
            self.draw_mining_forge(panel, left + gear_width + gap, top + gap, right - left - gear_width - gap,
                                   data, height)
            top += gap + height
        else:
            top = self.draw_mining_gear(panel, left, top + gap, right - left, gear)
        top = self.draw_hollows_card(panel, left, top + gap, right - left, data["hollows"])
        top = self.draw_glacite_card(panel, left, top + gap, right - left, data["glacite"])
        if not side_by_side:
            top = self.draw_mining_forge(panel, left, top + gap, right - left, data)
        return top + px(8)

    def draw_mining_stats(self, panel, left, right, data):
        # four small cards like the overview: Mining level, HotM tier, commissions, Sky Mall
        px = panel.px
        gap = px(16)
        skill = next((s for s in self.p["skills"] if s["name"] == "Mining"), None)
        level = str(skill["level"]) if skill else "?"
        hotm = data["hotm"]
        sky_mall = data["sky_mall"]
        stats = [
            ("Mining", level, tip("Mining", [f"§7Mining level §a{level}§7.",
                                             "§7Goes up by breaking ores, gemstones and stone."])),
            ("HotM Tier", f"{hotm['level']['level']}/{HOTM_MAX}", tip("Heart of the Mountain", [
                "§7HotM tier, from HotM XP (commissions give most of it).",
                "§7Each tier opens more perks and gives Tokens of the Mountain.",
                f"§7HotM XP: §e{hotm['xp']:,.0f}"])),
            ("Commission Milestone", f"{data['milestone']}/{MILESTONE_MAX}", tip("Commission Milestones", [
                "§7Commissions are small mining jobs from the Dwarven",
                "§7Mines and Crystal Hollows boards. Doing enough of them",
                "§7reaches a milestone: more commission slots, rewards",
                "§7and XP."])),
            ("Sky Mall Today", sky_mall["name"] if sky_mall else "None", tip("Sky Mall", [
                "§7A HotM perk: a random mining buff each SkyBlock day",
                "§7(20 minutes) while you're on a mining island.",
                ("§7Right now: §a" + sky_mall["text"]) if sky_mall and sky_mall["text"] else "§7No buff saved."])),
        ]
        inner = right - left
        per_row = 4 if inner >= px(800) else 2 if inner >= px(540) else 1
        box_width = (inner - gap * (per_row - 1)) / per_row
        box_height = px(96)
        for index, (title, value, hover) in enumerate(stats):
            x = left + (index % per_row) * (box_width + gap)
            y = (index // per_row) * (box_height + gap)
            panel.outlined_box(x, y, x + box_width, y + box_height, ui.CARD, ui.CARD_OUTLINE, radius=14, thickness=1)
            panel.text(x + px(20), y + px(28), title, ui.MUTED, size=FONT_BODY)
            size = FONT_HERO if panel.measure(value, FONT_HERO, True) <= box_width - px(40) else FONT_STAT
            panel.text(x + px(20), y + px(62), value, size=size, bold=True)
            panel.hover_box(x, y, x + box_width, y + box_height, hover)
        rows = (len(stats) + per_row - 1) // per_row
        return rows * (box_height + gap) - gap

    def draw_info_lines(self, panel, x, y, width, lines, columns=1):
        # label over value, hover for what it means; returns the y under the last row
        px = panel.px
        column = width / columns
        for index, (title, value, colour, lore) in enumerate(lines):
            lx = x + (index % columns) * column
            ly = y + (index // columns) * px(INFO_LINE)
            panel.text(lx, ly, title, ui.MUTED, size=FONT_SMALL)
            panel.text(lx, ly + px(22), value, colour or ui.TEXT, size=FONT_BODY, bold=True)
            panel.hover_box(lx - px(8), ly - px(12), lx + column - px(8), ly + px(34), tip(title, lore))
        rows = (len(lines) + columns - 1) // columns
        return y + rows * px(INFO_LINE)

    def draw_hotm_card(self, panel, left, top, width, data):
        px = panel.px
        hotm, tree = data["hotm"], data["tree"]
        step = px(50)
        tree_width = tree["width"] * step - px(10) if tree else 0
        tree_height = tree["height"] * step + px(4) if tree else 0
        two = tree is not None and width > tree_width + px(520)
        text_width = width - px(44) - (tree_width + px(36) if two else 0)
        x = left + px(22)

        tokens_colour = ui.ACCENT if hotm["tokens_spent"] >= hotm["tokens"] else ui.GOLD
        lines = [
            ("Tokens of the Mountain", f"{hotm['tokens_spent']}/{hotm['tokens']} used", tokens_colour, [
                "§7Spent on perks. Every HotM tier and some Peak of",
                "§7the Mountain levels give more (25 at most)."]),
            ("Peak of the Mountain", f"{hotm['potm']}/{POTM_MAX}",
             ui.ACCENT if hotm["potm"] >= POTM_MAX else ui.TEXT, [
                 "§7The middle perk of the tree, upgraded with powder.",
                 "§7Its levels give extra tokens and powder."]),
            ("Pickaxe Ability", hotm["ability"] or "None", None, [
                "§7The ability your pickaxe or drill uses (right-click).",
                "§7Picked in the HotM tree."]),
            ("Preset", tree["name"] if tree else f"Preset {hotm['slot']}", None, [
                "§7HotM has 5 presets; this is the one you have on.",
                "§7Loadouts show the others."]),
        ]
        powders = hotm["powders"]
        progress = self.get_tree_progress(tree)
        presets = hotm["presets"]
        text_height = px(60) + px(58) + px(8) + ((len(lines) + 1) // 2) * px(INFO_LINE) + \
            (px(12) + px(80) if powders else 0)
        if progress:
            text_height += px(24) + px(INFO_LINE)
        if presets:
            text_height += px(26) + self.chips_height(panel, text_width, len(presets)) + px(12)
        height = max(text_height, px(60) + tree_height + px(12)) if two else text_height + tree_height + px(18)
        panel.outlined_box(left, top, left + width, top + height, ui.CARD, ui.CARD_OUTLINE, radius=14, thickness=1)
        self.draw_card_title(panel, left, top, width, "Heart of the Mountain")
        level = hotm["level"]
        maxed = level["level"] >= HOTM_MAX
        colour = ui.ACCENT if maxed else ui.BLUE
        bar_top = top + px(60)
        panel.text(x, bar_top + px(10), f"Tier {level['level']}", size=FONT_MEDIUM, bold=True)
        panel.text(x + text_width, bar_top + px(10), f"{level['level']}/{HOTM_MAX}", colour, size=FONT_MEDIUM,
                   bold=True, anchor="e")
        fill = 1 if maxed else (level["current_xp"] / level["xp_needed"] if level["xp_needed"] else 0)
        panel.bar(x, bar_top + px(24), text_width, px(12), fill, colour)
        if maxed:
            xp_text = f"MAX  ·  {hotm['xp']:,.0f} HotM XP"
        else:
            xp_text = (f"{format_money(level['current_xp'])} / {format_money(level['xp_needed'])} XP"
                       f" to tier {level['level'] + 1}")
        panel.text(x, bar_top + px(48), xp_text, ui.MUTED, size=FONT_SMALL)
        y = bar_top + px(58)
        panel.hover_box(x - px(8), top + px(54), x + text_width + px(8), y, tip("Heart of the Mountain", [
            f"§7Tier §a{hotm['level']['level']}§7/§a{HOTM_MAX}§7. HotM XP comes from commissions,",
            "§7mining in the Dwarven Mines / Crystal Hollows and more."]))
        y = self.draw_info_lines(panel, x, y + px(20), text_width, lines, 2)

        # powders: what you've got and what this preset's perks use
        if powders:
            y += px(4)
            column = text_width / len(powders)
            for index, powder in enumerate(powders):
                bx = x + index * column
                colour = {"Mithril Powder": ui.GREEN, "Gemstone Powder": ui.PINK}.get(powder["name"], ui.BLUE)
                panel.outlined_box(bx, y, bx + column - px(10), y + px(76), None, colour)
                panel.text(bx + px(12), y + px(18), powder["name"], colour, size=FONT_SMALL, bold=True)
                panel.text(bx + px(12), y + px(44), format_money(powder["earned"]), size=FONT_STAT, bold=True)
                panel.text(bx + px(12), y + px(64), f"{format_money(powder['left'])} not in perks", ui.MUTED,
                           size=FONT_TINY)
                panel.hover_box(bx, y, bx + column - px(10), y + px(76), tip(powder["name"], [
                    f"§7Total: §f{powder['earned']:,}",
                    f"§7Used by this preset's perks: §f{powder['spent']:,}",
                    f"§7Not used by it: §f{powder['left']:,}",
                    "", "§8Each preset spends from the same total."]))
            y += px(76)

        # how far along the tree is, then every preset: fills the room beside the tree
        if progress:
            y = self.draw_info_lines(panel, x, y + px(28), text_width, progress, 3)
        if presets:
            panel.text(x, y + px(4), "Presets", ui.MUTED, size=FONT_TINY, bold=True)
            chips = []
            for preset in presets:
                value = f"{preset['tokens']} tokens" + ("  ·  on now" if preset["selected"] else "")
                chips.append((None, preset["name"], value, ui.ACCENT if preset["selected"] else ui.MUTED, [
                    f"§7Preset §f{preset['slot']}§7, §f{preset['tokens']}§7 tokens spent.",
                    "§aThe one you have on" if preset["selected"] else "§7Switch presets at the HotM menu.",
                    "§8Loadouts show each preset's tree."], False))
            self.draw_chips(panel, x, y + px(20), text_width, chips)

        if tree:
            if two:
                tree_left, tree_top = left + width - px(22) - tree_width, top + px(54)
                self.draw_skill_tree(panel, tree_width, tree, origin=(tree_left, tree_top))
            else:
                self.draw_skill_tree(panel, width, tree, origin=(left, top + text_height + px(6)))
        return top + height

    def get_tree_progress(self, tree):
        # perks maxed / unlocked and levels put in, as info lines
        if not tree or not tree["perks"]:
            return []
        maxed, unlocked, levels, top_levels = 0, 0, 0, 0
        for perk in tree["perks"]:
            maxed += perk["level"] >= perk["max"]
            unlocked += perk["level"] > 0
            levels += min(perk["level"], perk["max"])
            top_levels += perk["max"]
        total = len(tree["perks"])
        return [
            ("Perks Maxed", f"{maxed}/{total}", ui.ACCENT if maxed >= total else None,
             ["§7Perks at their top level (green squares)."]),
            ("Perks Unlocked", f"{unlocked}/{total}", None, ["§7Perks with at least one level."]),
            ("Levels Put In", f"{levels:,}/{top_levels:,}", None,
             ["§7Every perk level in this preset added up,", "§7out of the most the tree can take."]),
        ]

    def get_gear_columns(self, gear):
        # (key, title, columns) for each group that has something to show
        columns = []
        for key, title in GEAR_GROUPS:
            items = gear.get(key) or []
            if key in ("tools", "misc") and not items:
                continue
            columns.append((key, title, 2 if len(items) > GEAR_ROWS else 1))
        return columns

    def get_gear_width(self, panel, gear):
        px = panel.px
        width = px(22)
        for _, _, columns in self.get_gear_columns(gear):
            width += columns * px(TILE + TILE_GAP) + px(22)
        return max(width, px(320))

    def get_gear_height(self, panel):
        px = panel.px
        return px(60) + px(22) + GEAR_ROWS * px(TILE + TILE_GAP) + px(8)

    def get_mining_forge_rows(self, data):
        # every unlocked slot, empty ones too; a slot past the count (old data) still shows
        used = {}
        for slot in data["forge"]:
            used[slot["slot"]] = slot
        count = max([data["forge_slots"]] + list(used))
        rows = []
        for number in range(1, count + 1):
            rows.append(used.get(number) or {"slot": number, "id": None, "name": "Empty", "ends": None})
        return rows

    def get_mining_forge_height(self, panel, data):
        px = panel.px
        return px(60) + max(1, len(self.get_mining_forge_rows(data))) * px(INFO_LINE) + px(8)

    def draw_gear_tile(self, panel, x, y, item, icon):
        px = panel.px
        tile = px(TILE)
        if item is None or item["name"] == "Empty":
            picture = ui.make_gear_tile(tile, px(12), blend(ui.MUTED, ui.CARD, 0.85))
        else:
            recombobulated = any("§k" in line for line in item["lore"][-2:])
            picture = ui.make_gear_tile(tile, px(12), ui.RARITY_COLORS.get(item["rarity"], ui.MUTED),
                                        ui.GOLD if recombobulated else None)
        panel.image(x, y, anchor="nw", image=picture)
        if icon is not None:
            panel.picture(x + tile / 2, y + tile / 2, icon, px(44), anchor="center")
        if item is not None and item["lore"]:
            panel.hover_box(x, y, x + tile, y + tile, item)

    def draw_mining_gear(self, panel, left, top, width, gear, height=None):
        # best mining armour / equipment per slot, the top tools and the rest, a column each
        px = panel.px
        gear = gear or EMPTY_GEAR
        step = px(TILE + TILE_GAP)
        rows = GEAR_ROWS
        height = height or self.get_gear_height(panel)
        panel.outlined_box(left, top, left + width, top + height, ui.CARD, ui.CARD_OUTLINE, radius=14, thickness=1)
        self.draw_card_title(panel, left, top, width, "Mining Gear")
        panel.hover_box(left, top, left + width, top + px(48), tip("Mining Gear", [
            "§7Your best mining armour and equipment for each slot",
            "§7(most mining stats), plus your drills, pickaxes and",
            "§7chisels. Found anywhere: on you, storage, wardrobe."]))
        x = left + px(22)
        for key, title, columns in self.get_gear_columns(gear):
            items = gear.get(key) or []
            panel.text(x, top + px(66), title, ui.MUTED, size=FONT_TINY, bold=True)
            for index, item in enumerate(items[:rows * columns]):
                column, row = divmod(index, rows)
                icon = self.mining_icon(id(item)) if item is not None else None
                self.draw_gear_tile(panel, x + column * step, top + px(82) + row * step, item, icon)
            x += columns * step + px(22)
        if not gear["tools"] and not any(gear["armor"]) and not any(gear["equipment"]):
            panel.text(x, top + px(100), "No mining gear found", ui.MUTED)
        return top + height

    def draw_chips(self, panel, x, y, width, chips):
        # small boxes: picture, name, a value under it; chip = (icon, name, value, colour, lore, dim)
        px = panel.px
        columns = max(1, int(width // px(CHIP_WIDTH)))
        column = width / columns
        for index, (icon, name, value, colour, lore, dim) in enumerate(chips):
            cx = x + (index % columns) * column
            cy = y + (index // columns) * (px(CHIP_HEIGHT) + px(10))
            outline = blend(ui.CARD, colour, 0.35) if dim else colour
            panel.outlined_box(cx, cy, cx + column - px(10), cy + px(CHIP_HEIGHT), None, outline, radius=10)
            text_x = cx + px(12)
            if icon is not None:
                panel.picture(cx + px(10), cy + px(CHIP_HEIGHT) / 2, icon, px(28), anchor="w")
                text_x = cx + px(46)
            panel.text(text_x, cy + px(15), name, ui.FAINT if dim else ui.TEXT, size=FONT_SMALL, bold=True)
            panel.text(text_x, cy + px(32), value, ui.FAINT if dim else colour, size=FONT_TINY, bold=True)
            panel.hover_box(cx, cy, cx + column - px(10), cy + px(CHIP_HEIGHT), tip(name, lore))
        rows = (len(chips) + columns - 1) // columns
        return y + rows * (px(CHIP_HEIGHT) + px(10)) - px(10)

    def chips_height(self, panel, width, count):
        px = panel.px
        columns = max(1, int(width // px(CHIP_WIDTH)))
        rows = (count + columns - 1) // columns
        return rows * (px(CHIP_HEIGHT) + px(10)) - px(10)

    def draw_hollows_card(self, panel, left, top, width, hollows):
        px = panel.px
        inner = width - px(44)
        x = left + px(22)
        if hollows["pass_active"]:
            pass_text, pass_colour = "Active until " + time.strftime("%H:%M", time.localtime(hollows["pass_ends"])), \
                ui.ACCENT
        else:
            pass_text, pass_colour = "Expired" if hollows["last_access"] else "Never bought", ui.MUTED
        statues = ", ".join(name.title() for name in hollows["statues"]) or "None"
        lines = [
            ("Crystal Hollows Pass", pass_text, pass_colour, [
                "§7Lets you into the Crystal Hollows for 5 hours.",
                "§7Bought from Gwendolyn in the Dwarven Mines."]),
            ("Crystal Nucleus", f"Completed {hollows['nucleus_runs']:,} time" +
             ("" if hollows["nucleus_runs"] == 1 else "s"), None, [
                "§7Place the Jade, Amber, Amethyst, Sapphire and Topaz",
                "§7crystals in the Nucleus for a loot run. Counted from",
                "§7how many of each you've placed (the fewest)."]),
            ("Goblin King Quests", f"{hollows['king_quests']:,} done", None, [
                "§7Bring the King Yolkar his quest items in the Goblin",
                "§7Holdout for the Amber crystal."]),
            ("Statues Placed", statues, None, [
                "§7Dwarven Mines statue parts you've handed in."]),
        ]
        crystals = hollows["crystals"]
        parts = hollows["parts"]
        line_rows = (len(lines) + 1) // 2
        height = px(60) + line_rows * px(INFO_LINE) + px(26) + self.chips_height(panel, inner, len(crystals)) + \
            px(44) + self.chips_height(panel, inner, len(parts)) + px(20)
        panel.outlined_box(left, top, left + width, top + height, ui.CARD, ui.CARD_OUTLINE, radius=14, thickness=1)
        self.draw_card_title(panel, left, top, width, "Crystal Hollows")
        y = self.draw_info_lines(panel, x, top + px(68), inner, lines, 2)

        panel.text(x, y + px(4), "Crystals", ui.MUTED, size=FONT_TINY, bold=True)
        chips = []
        for crystal in crystals:
            state = crystal["state"]
            colour = ui.ACCENT if state == "PLACED" else ui.GOLD if state == "FOUND" else ui.MUTED
            value = STATE_TEXT.get(state, state.title())
            lore = [f"§7Right now: §f{STATE_TEXT.get(state, state.title())}",
                    f"§7Found: §f{crystal['found']:,}§7 times"]
            if crystal["nucleus"]:
                lore += [f"§7Placed in the Nucleus: §f{crystal['placed']:,}§7 times", "§8One of the 5 Nucleus crystals"]
            chips.append((self.mining_icon(crystal["id"]), crystal["name"] + " Crystal", value, colour, lore,
                          not crystal["found"]))
        y = self.draw_chips(panel, x, y + px(20), inner, chips)

        panel.text(x, y + px(24), "Precursor parts delivered", ui.MUTED, size=FONT_TINY, bold=True)
        chips = []
        for part in parts:
            chips.append((self.mining_icon(part["id"]), part["name"], "Delivered" if part["delivered"] else "Not yet",
                          ui.ACCENT, ["§7Precursor City part, handed to Professor Robot",
                                      "§7for the Precursor Apparatus."], not part["delivered"]))
        self.draw_chips(panel, x, y + px(40), inner, chips)
        return top + height

    def draw_glacite_card(self, panel, left, top, width, glacite):
        px = panel.px
        inner = width - px(44)
        x = left + px(22)
        lines = [
            ("Mineshafts Entered", f"{glacite['mineshafts']:,}", None, [
                "§7Glacite Mineshafts: short mining dungeons you can",
                "§7find while mining in the Glacite Tunnels."]),
            ("Fossils Donated", f"{glacite['fossils_found']}/{len(FOSSILS)}",
             ui.ACCENT if glacite["fossils_found"] >= len(FOSSILS) else None, [
                 "§7Fossils dug up with the Fossil Excavator and",
                 "§7donated to the Fossil Research Center."]),
            ("Corpses Looted", f"{sum(c['count'] for c in glacite['corpses']):,}", None, [
                "§7Frozen corpses in mineshafts, opened with a key.",
                "§7They drop armour pieces and gear."]),
        ]
        height = px(60) + px(INFO_LINE) + px(26) + self.chips_height(panel, inner, len(glacite["fossils"])) + \
            px(44) + self.chips_height(panel, inner, len(glacite["corpses"])) + px(20)
        panel.outlined_box(left, top, left + width, top + height, ui.CARD, ui.CARD_OUTLINE, radius=14, thickness=1)
        self.draw_card_title(panel, left, top, width, "Glacite Tunnels")
        y = self.draw_info_lines(panel, x, top + px(68), inner, lines, 3)

        panel.text(x, y + px(4), "Fossils", ui.MUTED, size=FONT_TINY, bold=True)
        chips = []
        for fossil in glacite["fossils"]:
            chips.append((self.mining_icon(fossil["icon"]), fossil["name"] + " Fossil",
                          "Donated" if fossil["donated"] else "Not yet", ui.ACCENT,
                          ["§aDonated" if fossil["donated"] else "§cNot donated yet"], not fossil["donated"]))
        y = self.draw_chips(panel, x, y + px(20), inner, chips)

        panel.text(x, y + px(24), "Corpses", ui.MUTED, size=FONT_TINY, bold=True)
        chips = []
        for corpse in glacite["corpses"]:
            chips.append((self.mining_icon(corpse["icon"]), corpse["name"] + " Corpse", f"{corpse['count']:,} looted",
                          ui.GOLD, [f"§7Looted §f{corpse['count']:,}§7 times"], not corpse["count"]))
        self.draw_chips(panel, x, y + px(40), inner, chips)
        return top + height

    def open_forge_page(self):
        self.show_page("Forge")

    def draw_mining_forge(self, panel, left, top, width, data, height=None):
        px = panel.px
        inner = width - px(44)
        x = left + px(22)
        now = time.time()
        slots = self.get_mining_forge_rows(data)
        height = height or self.get_mining_forge_height(panel, data)
        panel.outlined_box(left, top, left + width, top + height, ui.CARD, ui.CARD_OUTLINE, radius=14, thickness=1)
        self.draw_card_title(panel, left, top, width, "Forge")
        if data["quick_forge"]:
            panel.text(left + width - px(22), top + px(32), f"Quick Forge  -{data['quick_forge']:.1%}", ui.MUTED,
                       size=FONT_BODY, bold=True, anchor="e")
            panel.hover_box(left, top, left + width, top + px(48), tip("Quick Forge", [
                f"§7A HotM perk: forging takes §a{data['quick_forge']:.1%}§7 less time.",
                "§7The end times below count it."]))
        if not slots:
            panel.text(x, top + px(80), "Nothing in the forge right now", ui.MUTED)
            return top + height
        y = top + px(68)
        for slot in slots:
            icon = self.mining_icon(slot["id"])
            text_x = x + px(40)              # lined up whether or not the slot has a picture
            if icon is not None:
                panel.picture(x, y + px(11), icon, px(30), anchor="w")
            # name | progress bar | time left, the bar takes whatever room is between
            bar_left = text_x + min(px(FORGE_NAME), inner / 3)
            bar_right = x + inner - px(FORGE_STATUS)
            panel.text(text_x, y, f"Slot {slot['slot']}", ui.MUTED, size=FONT_SMALL)
            if slot["id"] is None:
                panel.text(text_x, y + px(22), "Empty", ui.FAINT, size=FONT_BODY, bold=True)
                panel.bar(bar_left, y + px(8), bar_right - bar_left, px(8), 0, ui.FAINT)
                link_width = panel.text(x + inner, y + px(11), "Find something to forge  ›", ui.ACCENT,
                                        size=FONT_SMALL, bold=True, anchor="e")
                panel.link(x + inner - link_width - px(6), y - px(4), x + inner + px(6), y + px(26),
                           self.open_forge_page)
                y += px(INFO_LINE)
                continue
            name = ui.remove_hidden_icons(slot["name"])
            panel.text(text_x, y + px(22), name, size=FONT_BODY, bold=True)
            done_at = ""
            if slot["ends"] is None:
                status, colour, fill = "Unknown time", ui.MUTED, 0
                lore = ["§7Skyglass doesn't know this recipe's time."]
            elif slot["ends"] <= now:
                status, colour, fill = "Ready to collect", ui.ACCENT, 1
                lore = ["§7Done: pick it up at the forge."]
            else:
                status, colour = "Ends in " + format_duration(slot["ends"] - now), ui.GOLD
                length = slot["ends"] - slot["start"]
                fill = (now - slot["start"]) / length if length > 0 else 0
                done_at = "at " + time.strftime("%H:%M %a", time.localtime(slot["ends"]))
                lore = [f"§7Started: §f{time.strftime('%H:%M on %a %d %b', time.localtime(slot['start']))}",
                        f"§7Done at: §f{time.strftime('%H:%M on %a %d %b', time.localtime(slot['ends']))}§7 your time",
                        f"§7Progress: §e{fill:.0%}", "", "§8Quick Forge (HotM) is counted."]
            panel.bar(bar_left, y + px(8), bar_right - bar_left, px(8), max(0, min(1, fill)), colour)
            if fill and slot["ends"] and slot["ends"] > now:
                panel.text(bar_left, y + px(30), f"{fill:.0%} done", ui.MUTED, size=FONT_TINY)
            panel.text(x + inner, y + px(4), status, colour, size=FONT_BODY, bold=True, anchor="e")
            if done_at:
                panel.text(x + inner, y + px(26), done_at, ui.MUTED, size=FONT_SMALL, anchor="e")
            panel.hover_box(x - px(8), y - px(12), x + inner + px(8), y + px(34), tip(name, lore))
            y += px(INFO_LINE)
        return top + height
