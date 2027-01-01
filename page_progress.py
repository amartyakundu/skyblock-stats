# Collections and minions pages
import qt_pages as ui
from qt_widgets import Reveal
from formatting import format_money
from sizes import FONT_BODY, FONT_MEDIUM
from qt_parts import boss_lore, LoadoutPills, Tiles, MinionGrid, box, label, card, action, PageStack, fit_pages


class ProgressPages:
    def minion_upgrades(self, content, entries):
        # paged list like Cheapest MP: minion, cost, what to buy (hover for the breakdown)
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

        total = 0
        for first in range(0, len(entries), 15):
            page = box(None)
            for i, upgrade in enumerate(entries[first:first+15], first+1):
                total += upgrade["cost"]
                needs = [f"{part['count']:,} {part['name']}" for part in upgrade["parts"]]
                lines = [f"§f{part['count']:,}x {part['name']}  §6{format_money(part['total'])}"
                         for part in upgrade["parts"]]
                for part in upgrade["unpriced"]:
                    needs.append(f"+ {part['count']:,} {part['name']}")
                    lines.append(f"§f{part['count']:,}x {part['name']}  §cno coin price")
                lines.append(f"§7Total  §6{format_money(upgrade['cost'])} coins")
                display = {"name": upgrade["name"], "lore": lines}
                upgrade["display"] = display          # keeps the hover item alive
                self.icons[id(display)] = self.icons.get(id(upgrade["minion"]))
                line = box(page, True)
                tile = Tiles(self, [display], 1)
                tile.step = 30
                tile.measure_tiles(30)
                tile.setFixedWidth(30)
                line.addWidget(tile)
                label(line, f"{i}.  {upgrade['name']}", FONT_BODY, "TEXT", True).setFixedWidth(250)
                cost = f"{format_money(upgrade['cost'])} coins" if upgrade["parts"] else "No coin price"
                label(line, cost, FONT_BODY, "GOLD", True).setFixedWidth(120)
                label(line, ", ".join(needs), FONT_BODY, "TEXT", wrap=True)
            page.addStretch()
            pages.addWidget(page.parentWidget())
        if entries:
            label(content, f"All of these together: {format_money(total)} coins", FONT_BODY, "MUTED")
        turn(0)


    def collections(self):
        data = self.p["collections"]
        groups = data["categories"]
        if not groups:
            label(self.page_frame, "Collections unavailable", FONT_MEDIUM, "MUTED")
            return
        stats = [("Collections maxed", f"{data['maxed']} / {data['total']}")]
        for group in groups:
            stats.append((group["name"], f"{group['maxed']} / {group['total']}"))
        self.stats(stats)
        profile = ui.find_profile(self.skyblock_data["profiles"], self.profile_id) or {}
        coop = len(profile.get("members") or {}) > 1
        names = self.skyblock_data.get("names") or {}      # .get: old saves lack it
        me = self.skyblock_data["uuid"]
        hidden = ((profile.get("members") or {}).get(me) or {}).get("collection") is None

        def select(group, fade=True):
            panel = card(None, group["name"])
            for item in group["items"]:
                item["rarity"] = "Legendary" if item["maxed"] else "Rare"
                if "rewards" in item:
                    item["lore"] = boss_lore(item)
                    continue
                target = item["next_amount"]
                lines = [f"Tier §e{item['tier']} / {item['max_tier']}"]
                if coop:
                    # who collected how much, most first
                    lines.append(f"Co-op  §a{item['amount']:,}")
                    for share in item.get("members") or []:
                        who = names.get(share["uuid"]) or share["uuid"][:8]
                        if share["uuid"] == me:
                            lines.append(f"§7· You  §b{share['amount']:,}")
                        else:
                            lines.append(f"§7· {who}{' (left)' if share['left'] else ''}  §a{share['amount']:,}")
                    if hidden:
                        lines.append("§8· You: collection API off")
                else:
                    lines.append(f"You  §b{item['amount']:,}")
                if target:
                    lines.append(f"Next tier at §e{target:,}")
                elif item["maxed"]:
                    lines.append("§6Maxed")
                filled = 16 if item["maxed"] else int(16 * item["amount"] / target) if target else 0
                lines.append("§a" + "▰" * filled + "§8" + "▰" * (16 - filled))
                item["lore"] = lines
            panel.addWidget(Tiles(self, group["items"], collections=True))
            viewer.change(panel.frame, fade=fade)

        self.page_frame.addWidget(LoadoutPills(groups, select))
        viewer = Reveal(self.page_frame)
        viewer.drawer = False
        select(groups[0], False)

    def minions(self):
        data = self.p["minions"]
        if not data["categories"]:
            label(self.page_frame, "Minions unavailable", FONT_MEDIUM, "MUTED")
            return
        plan = data.get("slot_plan")
        stats = [("Unique crafted", f"{data['unique']} / {data['possible']}"),
                 ("Minion slots", f"{data['slots']}  (includes +{data['bonus']})"),
                 ("Crafts to next slot", data["needed"] or "Maxed")]
        if plan:
            stats.append(("Cheapest next slot", f"{format_money(plan['cost'])} coins"))
        self.stats(stats)
        metrics = self.fontMetrics()
        name_width = max(metrics.horizontalAdvance(item["name"].removesuffix(" Minion"))
                         for entries in data["categories"].values() for item in entries)
        for name, entries in sorted(data["categories"].items()):
            card(self.page_frame, name).addWidget(MinionGrid(self, entries, name_width))
        lists = {"upgrades": data.get("upgrades") or [], "slot_plan": plan["crafts"] if plan else []}
        self.options(self.page_frame, lists, [("upgrades", "Cheapest Next Tiers"), ("slot_plan", "Next Slot Plan")])
