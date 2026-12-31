# Farming page: Jacob's contests, crops, the Garden and chips
import qt_pages as ui
from PySide6.QtWidgets import QScrollArea
from qt_widgets import Panel
from qt_parts import box
from startscreen import blend
from formatting import format_money
from sizes import FONT_BODY, FONT_HERO, FONT_MEDIUM, FONT_SMALL, FONT_STAT, FONT_TINY
from farming import (BASE_FARMING_CAP, CROPS, MAX_FORTUNE_PERK, MAX_LEVEL_CAP, MEDAL_SHARE, MEDALS, PLOT_GRID,
                     BARN_SPOT, get_farming, load_garden_info)
from rarity import get_rarity_name

FORTUNE_PER_PERK = 4        # Anita's perk: Farming Fortune per level (since SkyBlock 0.19.3)
CROP_COLUMNS = [            # header, share of the row width
    ("CROP", 0.2), ("MILESTONE", 0.24), ("CROP UPGRADE", 0.14), ("PERSONAL BEST", 0.16),
    ("CONTESTS", 0.11), ("BEST MEDAL", 0.15)]
CROP_ROW = 34               # px per crop row
PLOT_CELL = 34              # px per plot square
PLOT_GAP = 6
STAT_LINE = 56              # px per line in the Garden card


def tip(name, lore):
    return {"name": name, "rarity": None, "lore": lore}


class FarmingPage:
    def build_farming_page(self):
        self.garden = None              # (profile id, /garden answer) once loaded
        self.garden_loading = False
        self.garden_error = None
        self.farming = None             # (key, get_farming result) so a redraw doesn't count again
        area = QScrollArea()
        area.setWidgetResizable(True)
        layout = box(None, name="page", margin=12)
        self.farming_panel = Panel(layout, self.draw_farming)
        self.centre(area, layout, 12, 12)
        layout.addStretch()
        area.setWidget(layout.parentWidget())
        self.deck.addWidget(area)

    def show_farming(self):
        # the garden call only happens here, never on start or search
        if (not self.garden or self.garden[0] != self.profile_id) and not self.garden_loading:
            self.load_garden()
        self.redraw_farming()

    def load_garden(self):
        profile_id, data = self.profile_id, self.skyblock_data
        self.garden_loading = True
        self.garden_error = None
        self.redraw_farming()

        def loaded(result, error):
            self.garden_loading = False
            if profile_id != self.profile_id:       # profile changed while it loaded
                if self.current == "Farming":
                    self.load_garden()
                return
            self.garden_error = error
            if not error:
                self.garden = (profile_id, result)
            self.redraw_farming()

        self.background(lambda: ui.load_garden(data, profile_id), loaded)

    def redraw_farming(self):
        if self.farming_panel.isVisible():
            self.farming_panel.redraw()

    def get_farming_data(self):
        garden = self.garden[1] if self.garden and self.garden[0] == self.profile_id else None
        key = (self.profile_id, id(self.p), id(garden))
        if not self.farming or self.farming[0] != key:
            profile = ui.find_profile(self.skyblock_data["profiles"], self.profile_id) or {}
            member = (profile.get("members") or {}).get(self.skyblock_data["uuid"]) or {}
            self.farming = (key, get_farming(member, garden, load_garden_info()))
        return self.farming[1]

    # ---------- drawing ----------

    def draw_farming(self, panel, width):
        if not self.skyblock_data:
            return 0
        px = panel.px
        gap = px(16)
        left, right = px(8), width - px(8)
        data = self.get_farming_data()
        garden = data["garden"]
        top = self.draw_farming_stats(panel, left, right, data, garden)
        top = self.draw_contests_card(panel, left, top + gap, right - left, data["contests"])
        top = self.draw_crops_card(panel, left, top + gap, right - left, data, garden)
        if garden:
            top = self.draw_garden_card(panel, left, top + gap, right - left, garden, data)
        else:
            top = self.draw_garden_waiting(panel, left, top + gap, right)
        if data["chips"]:
            top = self.draw_chips_card(panel, left, top + gap, right - left, data["chips"])
        return top + px(8)

    def draw_farming_stats(self, panel, left, right, data, garden):
        # four small cards like the overview: Farming level, Garden level, copper, visitors
        px = panel.px
        gap = px(16)
        skill = next((s for s in self.p["skills"] if s["name"] == "Farming"), None)
        level = str(skill["level"]) if skill else "?"
        contests = data["contests"]
        stats = [
            ("Farming", level, tip("Farming", [
                f"§7Farming level §a{level}§7, can go up to §a{BASE_FARMING_CAP + contests['level_cap']}§7.",
                f"§7Past {BASE_FARMING_CAP} it needs Anita's level cap perk:",
                f"§7you have §a{contests['level_cap']}§7/§a{MAX_LEVEL_CAP}§7 of it."])),
            ("Garden Level", str(garden["level"]["level"]) if garden else "...", tip("Garden Level", [
                "§7Your Garden's level, from Garden XP.",
                "§7Crop milestones and visitors give Garden XP."])),
            ("Copper", f"{data['copper']:,}", tip("Copper", [
                "§7Earned by serving Garden visitors.",
                "§7Spent at the SkyMart in your Garden."])),
            ("Visitors Served", f"{garden['visitors']['served']:,}" if garden else "...", tip("Visitors", [
                "§7Visitor requests you've completed.",
                "§7Visitors turn up at your Garden and ask for crops."])),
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
            panel.text(x + px(20), y + px(62), value, size=FONT_HERO, bold=True)
            panel.hover_box(x, y, x + box_width, y + box_height, hover)
        rows = (len(stats) + per_row - 1) // per_row
        return rows * (box_height + gap) - gap

    def medal_colour(self, medal):
        return ui.MEDAL_COLORS.get(medal, ui.TEXT) if medal else ui.FAINT

    def draw_contests_card(self, panel, left, top, width, contests):
        px = panel.px
        height = px(206)
        panel.outlined_box(left, top, left + width, top + height, ui.CARD, ui.CARD_OUTLINE, radius=14, thickness=1)
        self.draw_card_title(panel, left, top, width, "Jacob's Contests")
        panel.text(left + width - px(22), top + px(32), f"{contests['count']:,} contests", ui.MUTED,
                   size=FONT_BODY, bold=True, anchor="e")
        panel.hover_box(left, top, left + width, top + px(48), tip("Jacob's Farming Contests", [
            "§7A 20 minute contest for 3 crops, once every in-game",
            "§73 days (about an hour). The more you collect of a",
            "§7crop, the better the medal you get for it."]))

        # medals won, one box each
        column = (width - px(44)) / len(MEDALS)
        y = top + px(62)
        for index, medal in enumerate(MEDALS):
            x = left + px(22) + index * column
            colour = self.medal_colour(medal)
            panel.outlined_box(x, y, x + column - px(10), y + px(64), None, colour)
            panel.text(x + px(12), y + px(18), medal.title(), colour, size=FONT_SMALL, bold=True)
            panel.text(x + px(12), y + px(44), f"{contests['medals'][medal]:,}", size=FONT_STAT, bold=True)
            panel.hover_box(x, y, x + column - px(10), y + px(64), tip(medal.title() + " medal", [
                f"§7The top §a{MEDAL_SHARE[medal]}%§7 of a contest's players get it.",
                f"§7Won §f{contests['medals'][medal]:,}§7 times.",
                f"§7Crops you've got it on at least once: §f{contests['unique'][medal]}§7/§f{len(CROPS)}"]))

        # Anita's perks + medals not spent yet
        y = top + px(150)
        perk = contests["fortune_perk"]
        spend = "  ·  ".join(f"{amount} {medal}" for medal, amount in contests["to_spend"].items())
        rows = [
            ("Anita's Farming Fortune", f"{perk}/{MAX_FORTUNE_PERK}", [
                f"§7Bought from Anita with medals: §6+{FORTUNE_PER_PERK}☘ Farming Fortune",
                f"§7per level. Yours: §6+{perk * FORTUNE_PER_PERK}☘"]),
            ("Level Cap", f"+{contests['level_cap']}/{MAX_LEVEL_CAP}", [
                f"§7Each level lets Farming go one past {BASE_FARMING_CAP},",
                f"§7up to {BASE_FARMING_CAP + MAX_LEVEL_CAP}. Bought from Anita with medals."]),
            ("Medals to spend", spend or "None", [
                "§7Bronze, silver and gold medals you still have.",
                "§7Anita sells perks for them."]),
        ]
        column = (width - px(44)) / len(rows)
        for index, (title, value, lore) in enumerate(rows):
            x = left + px(22) + index * column
            panel.text(x, y, title, ui.MUTED, size=FONT_SMALL)
            panel.text(x, y + px(24), value, size=FONT_MEDIUM, bold=True)
            panel.hover_box(x - px(6), y - px(12), x + column - px(10), y + px(38), tip(title, lore))
        return top + height

    def draw_crops_card(self, panel, left, top, width, data, garden):
        px = panel.px
        contests = data["contests"]
        header_top = top + px(64)
        height = px(64) + px(22) + len(CROPS) * px(CROP_ROW) + px(14)
        panel.outlined_box(left, top, left + width, top + height, ui.CARD, ui.CARD_OUTLINE, radius=14, thickness=1)
        self.draw_card_title(panel, left, top, width, "Crops")
        if not garden:
            panel.text(left + width - px(22), top + px(32), "Milestones + upgrades come with the Garden", ui.MUTED,
                       size=FONT_SMALL, anchor="e")
        inner_left, inner = left + px(22), width - px(44)
        starts = []
        x = inner_left
        for title, share in CROP_COLUMNS:
            starts.append(x)
            panel.text(x, header_top, title, ui.MUTED, size=FONT_TINY, bold=True)
            x += inner * share

        y = header_top + px(14)
        for crop_id, name, _ in CROPS:
            mine = contests["crops"][crop_id]
            grown = garden["crops"][crop_id] if garden else None
            middle = y + px(CROP_ROW) / 2
            panel.text(starts[0], middle, name, size=FONT_BODY, bold=True)
            lore = []
            if grown:
                milestone = grown["milestone"]
                maxed = milestone["level"] >= milestone["max_level"]
                needed = milestone["xp_needed"]
                fill = 1 if maxed else (milestone["current_xp"] / needed if needed else 0)
                colour = ui.ACCENT if maxed else ui.BLUE
                panel.text(starts[1], middle, f"Tier {milestone['level']}", colour, size=FONT_BODY, bold=True)
                bar_left = starts[1] + px(64)
                panel.bar(bar_left, middle - px(4), max(starts[2] - bar_left - px(18), px(20)), px(8), fill, colour)
                upgrade = f"{grown['upgrade']}/{grown['upgrade_max']}"
                upgrade_colour = ui.ACCENT if grown["upgrade"] >= grown["upgrade_max"] else ui.TEXT
                lore += [f"§7Collected on your Garden: §f{grown['collected']:,}",
                         f"§7Milestone tier §a{milestone['level']}§7/§a{milestone['max_level']}§7: goes up as you",
                         "§7farm this crop on your Garden.",
                         "§b§lMAX MILESTONE" if maxed else
                         f"§7Next tier: §e{format_money(milestone['current_xp'])}§7/§e{format_money(needed)}",
                         "",
                         f"§7Crop Upgrade §a{upgrade}§7: bought with Jacob's Tickets",
                         "§7at the Garden Desk, each level adds Farming",
                         "§7Fortune for this crop.", ""]
            else:
                panel.text(starts[1], middle, "...", ui.FAINT)
                upgrade, upgrade_colour = "...", ui.FAINT
            panel.text(starts[2], middle, upgrade, upgrade_colour, size=FONT_BODY, bold=True)
            best = mine["personal_best"]
            panel.text(starts[3], middle, f"{best:,}" if best else "-", size=FONT_BODY)
            panel.text(starts[4], middle, f"{mine['contests']:,}", size=FONT_BODY)
            medal = mine["best"]
            panel.text(starts[5], middle, medal.title() if medal else "None yet", self.medal_colour(medal),
                       size=FONT_BODY, bold=True)
            lore += [f"§7Contests entered: §f{mine['contests']:,}",
                     f"§7Personal best: §f{best:,}" if best else "§7No personal best yet",
                     "§8Most you've collected in one contest",
                     f"§7Best medal: §f{medal.title() if medal else 'none yet'}"]
            panel.hover_box(inner_left - px(8), y, inner_left + inner + px(8), y + px(CROP_ROW), tip(name, lore))
            y += px(CROP_ROW)
        return top + height

    def draw_garden_waiting(self, panel, left, top, right):
        px = panel.px
        panel.outlined_box(left, top, right, top + px(90), ui.CARD, ui.CARD_OUTLINE, radius=14, thickness=1)
        if self.garden_error and not self.garden_loading:
            panel.text(left + px(22), top + px(32), "Couldn't load the Garden: " + self.garden_error, ui.RED)
            link_width = panel.text(left + px(22), top + px(62), "Try again  ›", ui.ACCENT, bold=True)
            panel.link(left + px(16), top + px(48), left + px(28) + link_width, top + px(76), self.load_garden)
        elif self.garden_loading:
            panel.text(left + px(22), top + px(45), "Loading the Garden...", ui.MUTED)
        else:
            panel.text(left + px(22), top + px(45), "No Garden on this profile yet.", ui.MUTED)
        return top + px(90)

    def draw_garden_card(self, panel, left, top, width, garden, data):
        px = panel.px
        cell, gap = px(PLOT_CELL), px(PLOT_GAP)
        grid_size = PLOT_GRID * cell + (PLOT_GRID - 1) * gap
        two = width > px(820)
        text_width = width - px(44) - grid_size - px(36) if two else width - px(44)
        lines_height = px(60) + px(58) + px(16) + px(STAT_LINE) * 4
        grid_height = px(18) + grid_size + px(20)
        height = max(lines_height, px(60) + grid_height) if two else lines_height + grid_height
        panel.outlined_box(left, top, left + width, top + height, ui.CARD, ui.CARD_OUTLINE, radius=14, thickness=1)
        self.draw_card_title(panel, left, top, width, "Garden")
        x = left + px(22)
        y = self.draw_level_bar(panel, x, top + px(60), text_width, garden["level"])
        panel.hover_box(x - px(8), top + px(54), x + text_width + px(8), y, tip("Garden Level", [
            f"§7Level §a{garden['level']['level']}§7/§a{garden['level']['max_level']}§7, from Garden XP.",
            "§7Crop milestones and visitors give Garden XP."]))

        visitors = garden["visitors"]
        rarity_lines = []
        for rarity, counts in visitors["by_rarity"].items():
            name = get_rarity_name(rarity)
            rarity_lines.append(f"{ui.RARITY_CODES.get(name, '§f')}{name}§7: §f{counts['served']}§7/§f{counts['total']}")
        composter = "  ·  ".join(f"{u['name']} {u['level']}/{u['max']}" for u in garden["composter"])
        upgrades = "  ·  ".join(f"{u['name']} {u['level']}" for u in garden["upgrades"])
        stats = [
            ("Visitors", f"{visitors['served']:,} served  ·  {visitors['unique']}/{visitors['total']} different", [
                "§7Requests done, and how many different visitors", "§7you've served out of all of them.",
                f"§7Visits in total: §f{visitors['visits']:,}", ""] + rarity_lines),
            ("Composter", composter, ["§7Composter upgrades, bought with copper", "§7and crops at the Composter."]),
            ("Garden Upgrades", upgrades or "None", ["§7Bought at the SkyMart with copper.",
                                                    "§7Growth Speed: crops grow back faster.",
                                                    "§7Yield: more crops from each harvest."]),
            ("Greenhouse", f"{data['discovered']} crops found  ·  {data['analysed']} analysed", [
                "§7Greenhouse crops (mutations) you've found,", "§7and how many of them you've had analysed."]),
        ]
        y += px(16)
        for title, value, lore in stats:
            panel.text(x, y, title, ui.MUTED, size=FONT_SMALL)
            panel.text(x, y + px(22), value, size=FONT_BODY, bold=True)
            panel.hover_box(x - px(8), y - px(12), x + text_width, y + px(34), tip(title, lore))
            y += px(STAT_LINE)

        # plots: 5 x 5 around the barn
        grid_left = left + width - px(22) - grid_size if two else x
        grid_top = top + px(60) if two else y
        panel.text(grid_left, grid_top, f"Plots  {garden['unlocked_plots']}/{garden['total_plots']}", ui.MUTED,
                   size=FONT_SMALL, bold=True)
        grid_top += px(18)
        for plot in garden["plots"]:
            if plot["x"] is None or plot["y"] is None:
                continue
            cx = grid_left + plot["x"] * (cell + gap)
            cy = grid_top + plot["y"] * (cell + gap)
            if plot["unlocked"]:
                panel.outlined_box(cx, cy, cx + cell, cy + cell, blend(ui.ACCENT, ui.CARD, 0.7), ui.ACCENT,
                                   radius=6, thickness=1)
            else:
                panel.outlined_box(cx, cy, cx + cell, cy + cell, ui.EMPTY_SLOT, ui.EMPTY_OUTLINE, radius=6, thickness=1)
            panel.hover_box(cx, cy, cx + cell, cy + cell, tip(plot["name"], [
                "§aUnlocked" if plot["unlocked"] else "§cLocked: costs Compost at the Garden Desk"]))
        bx = grid_left + BARN_SPOT * (cell + gap)
        by = grid_top + BARN_SPOT * (cell + gap)
        panel.outlined_box(bx, by, bx + cell, by + cell, blend(ui.GOLD, ui.CARD, 0.6), ui.GOLD, radius=6, thickness=1)
        panel.text(bx + cell / 2, by + cell / 2, "B", ui.GOLD, size=FONT_SMALL, bold=True, anchor="center")
        panel.hover_box(bx, by, bx + cell, by + cell, tip("Barn", [f"§7Skin: §f{garden['barn']}"]))
        return top + height

    def draw_chips_card(self, panel, left, top, width, chips):
        px = panel.px
        columns = max(1, min(5, int((width - px(44)) // px(170))))
        column = (width - px(44)) / columns
        rows = (len(chips) + columns - 1) // columns
        height = px(60) + rows * px(52) + px(6)
        panel.outlined_box(left, top, left + width, top + height, ui.CARD, ui.CARD_OUTLINE, radius=14, thickness=1)
        self.draw_card_title(panel, left, top, width, "Garden Chips")
        panel.hover_box(left, top, left + width, top + px(48), tip("Garden Chips", [
            "§7Each chip gives a farming bonus that grows", "§7with its level. Redeem more chips to level them."]))
        for index, chip in enumerate(chips):
            x = left + px(22) + (index % columns) * column
            y = top + px(60) + (index // columns) * px(52)
            panel.text(x, y + px(10), chip["name"], ui.MUTED, size=FONT_SMALL)
            panel.text(x, y + px(32), f"Level {chip['level']}", size=FONT_MEDIUM, bold=True)
        return top + height
