# Auction House page: search one item, see its BIN listings and auctions
import qt_pages as ui
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QLineEdit, QScrollArea
from qt_widgets import Panel
from qt_parts import box
from formatting import format_money
from sizes import FONT_BODY, FONT_SMALL, FONT_TITLE
from units import MS_PER_SECOND
from auctions import get_listings, get_lowest_bin, get_time_left
from crafting import get_display_name

PROGRESS_MS = 250           # page counter refresh while the AH is being read
COPIED_MS = 2 * MS_PER_SECOND
AUCTION_CARD_HEIGHT = 150
SHOW = (("bin", "BIN"), ("auction", "Auctions"), ("all", "All"))
SORT = (("price_up", "Lowest price"), ("price_down", "Highest price"), ("ending", "Ending soon"))


class AuctionPage:
    def build_auction_page(self):
        self.ah_item = None             # (item id, name) being looked at
        self.ah_result = None           # search_auctions answer for ah_item
        self.ah_loading = False
        self.ah_error = None
        self.ah_progress = (0, 0)       # pages read, pages in total (written by the search thread)
        self.ah_matches, self.ah_message = [], None
        self.ah_show, self.ah_sort = "bin", "price_up"
        self.ah_page_index = 0
        self.ah_copied = None           # uuid just copied, says "Copied" for a moment
        self.ah_timer = QTimer(self)
        self.ah_timer.timeout.connect(self.redraw_auctions)
        area = QScrollArea()
        area.setWidgetResizable(True)
        layout = box(None, name="page", margin=12)
        self.auction_panel = Panel(layout, self.draw_auctions)
        self.centre(area, layout, 12, 12)
        layout.addStretch()
        area.setWidget(layout.parentWidget())
        self.deck.addWidget(area)

    def redraw_auctions(self):
        if self.auction_panel.isVisible():
            self.auction_panel.redraw()

    def auction_lookup(self, text):
        item_id, self.ah_matches, self.ah_message = self.find_item(text)
        if item_id:
            self.pick_auction_item(item_id)
            return
        self.redraw_auctions()

    def pick_auction_item(self, item_id):
        items_info = (self.skyblock_data or {}).get("items_info") or {}
        self.ah_matches, self.ah_message = [], None
        self.ah_item = (item_id, get_display_name(item_id, items_info))
        self.ah_result = None
        self.ah_page_index = 0
        self.load_auctions()

    def load_auctions(self):
        item_id, name = self.ah_item
        self.ah_loading = True
        self.ah_error = None
        self.ah_progress = (0, 0)
        self.ah_timer.start(PROGRESS_MS)

        def progress(done, total):
            self.ah_progress = (done, total)

        def work():
            return ui.search_auctions(item_id, name, progress), self.make_market_icons([item_id])

        def loaded(result, error):
            if not self.ah_item or self.ah_item[0] != item_id:
                return                  # another item was picked meanwhile; its own search draws
            self.ah_loading = False
            self.ah_timer.stop()
            self.ah_error = error
            if result:
                self.ah_result, icons = result
                self.market_icons.update(icons)
            self.redraw_auctions()

        self.redraw_auctions()
        self.background(work, loaded)

    def set_auction_choice(self, key, value):
        setattr(self, key, value)
        self.ah_page_index = 0
        self.redraw_auctions()

    def turn_auction_page(self, step):
        self.ah_page_index += step
        self.redraw_auctions()

    def copy_auction(self, uuid):
        # the in-game command that opens this auction, ready to paste in chat
        QApplication.clipboard().setText(f"/viewauction {uuid}")
        self.ah_copied = uuid
        self.redraw_auctions()

        def clear():
            if self.ah_copied == uuid:
                self.ah_copied = None
                self.redraw_auctions()

        QTimer.singleShot(COPIED_MS, clear)

    # ---------- drawing ----------

    def draw_auctions(self, panel, width):
        px = panel.px
        left, right = px(8), width - px(8)
        top = self.draw_auction_search(panel, left, right)
        result = self.ah_result
        if not result:
            return top
        listings = get_listings(result["auctions"], self.ah_show, self.ah_sort)
        rows = [("Show", [(text, self.ah_show == value, lambda value=value: self.set_auction_choice("ah_show", value))
                           for value, text in SHOW]),
                ("Sort by", [(text, self.ah_sort == value, lambda value=value: self.set_auction_choice("ah_sort", value))
                             for value, text in SORT])]
        top = self.draw_chip_rows(panel, left, right, top, rows) + px(16)
        if not result["auctions"]:
            panel.outlined_box(left, top, right, top + px(90), ui.CARD, ui.CARD_OUTLINE, radius=14, thickness=1)
            panel.text(left + px(22), top + px(32), f"Nobody is selling {result['name']} on the AH right now.", ui.MUTED)
            panel.text(left + px(22), top + px(60), "Enchanted books and materials mostly sell on the Bazaar instead.",
                       ui.MUTED, size=FONT_SMALL)
            return top + px(98)
        top, empty = self.draw_card_pages(panel, left, right, top, listings, px(AUCTION_CARD_HEIGHT), "ah_page_index",
                                          self.turn_auction_page, self.draw_auction_card)
        if empty:
            top += px(70)
        middle = (left + right) / 2
        panel.text(middle, top + px(48), "Auction data from Hypixel, updated once a minute", ui.MUTED,
                   size=FONT_SMALL, anchor="center")
        return top + px(64)

    def draw_auction_search(self, panel, left, right):
        px = panel.px
        height = px(28)
        bottom = px(110)
        matches = []
        if self.ah_message or self.ah_matches:
            bottom += px(44)
        x = left + px(32) + panel.measure("Did you mean:")
        for item_id, name in self.ah_matches:
            chip_width = panel.measure(name, 13, True) + px(24)
            if x + chip_width > right - px(22):
                x = left + px(22)
                bottom += px(36)
            matches.append((item_id, name, x, bottom - px(48), chip_width))
            x += chip_width + px(8)
        if self.ah_item and (self.ah_loading or self.ah_error or self.ah_result):
            bottom += px(30)
        panel.outlined_box(left, 0, right, bottom, ui.CARD, ui.CARD_OUTLINE, radius=14, thickness=1)
        panel.text(left + px(22), px(30), "Auction House", ui.ACCENT, size=FONT_TITLE, bold=True)

        entry = getattr(panel, "ah_entry", None)
        if entry is None:          # made once per panel; every redraw just places it again
            entry = QLineEdit(panel)
            entry.returnPressed.connect(lambda: self.auction_lookup(entry.text()))
            panel.ah_entry = entry
        y = px(62)
        entry_width = px(280)
        panel.place(left + px(22), y, anchor="nw", window=entry, width=entry_width, height=height)
        x = left + px(22) + entry_width + px(8)
        chip_width = panel.measure("Search", 13, True) + px(24)
        panel.box(x, y, x + chip_width, y + height, ui.BUTTON, radius=8)
        panel.text(x + chip_width / 2, y + height / 2, "Search", ui.ACCENT, size=FONT_BODY, bold=True, anchor="center")
        panel.link(x, y, x + chip_width, y + height, lambda: self.auction_lookup(entry.text()))
        if right - x - chip_width > px(240):
            panel.text(x + chip_width + px(12), y + height / 2, "e.g. Hyperion, Golden Dragon", ui.MUTED, size=FONT_SMALL)

        y += height + px(16)
        if self.ah_message:
            panel.text(left + px(22), y + height / 2, self.ah_message, ui.RED, size=FONT_BODY)
            y += px(44)
        elif self.ah_matches:
            panel.text(left + px(22), y + height / 2, "Did you mean:", ui.MUTED, size=FONT_BODY)
            for item_id, name, x, chip_y, chip_width in matches:
                panel.box(x, chip_y, x + chip_width, chip_y + height, ui.BUTTON, radius=8)
                panel.text(x + chip_width / 2, chip_y + height / 2, name, ui.ACCENT, size=FONT_BODY, bold=True, anchor="center")
                panel.link(x, chip_y, x + chip_width, chip_y + height, lambda item_id=item_id: self.pick_auction_item(item_id))
        self.draw_auction_status(panel, left, right, bottom - px(30))
        return bottom + px(16)

    def draw_auction_status(self, panel, left, right, y):
        # what's going on with the item picked: reading pages, failed, or how many listings
        px = panel.px
        if not self.ah_item:
            return
        name = self.ah_item[1]
        x = left + px(22)
        if self.ah_loading:
            done, total = self.ah_progress
            text = f"Reading the auction house for {name}..." + (f"  page {done} / {total}" if total else "")
            width = panel.text(x, y, text, ui.MUTED, size=FONT_BODY)
            if total:
                panel.bar(x + width + px(16), y - px(4), px(160), px(8), done / total, ui.BLUE)
        elif self.ah_error:
            width = panel.text(x, y, f"Couldn't read the auction house: {self.ah_error}", ui.RED, size=FONT_BODY)
            link_width = panel.text(x + width + px(16), y, "Try again  ›", ui.ACCENT, size=FONT_BODY, bold=True)
            panel.link(x + width + px(10), y - px(12), x + width + px(22) + link_width, y + px(12), self.load_auctions)
        elif self.ah_result:
            result = self.ah_result
            auctions = result["auctions"]
            bins = sum(1 for listing in auctions if listing["bin"])
            lowest = get_lowest_bin(auctions)
            parts = [f"{name}: {bins} BIN, {len(auctions) - bins} auctions"]
            if lowest is not None:
                parts.append(f"lowest BIN {format_money(lowest)}")
            parts.append(f"out of {result['total']:,} listings")
            width = panel.text(x, y, "  ·  ".join(parts), ui.TEXT, size=FONT_BODY, bold=True)
            link_width = panel.text(right - px(22), y, "Refresh  ›", ui.ACCENT, size=FONT_BODY, bold=True, anchor="e")
            panel.link(right - px(28) - link_width, y - px(12), right - px(16), y + px(12), self.refresh_auctions)

    def refresh_auctions(self):
        ui.forget_auctions(self.ah_item[0])
        self.load_auctions()

    def draw_auction_card(self, panel, x, y, width, height, row, place):
        name = row["name"] + (f" x{row['count']}" if row["count"] > 1 else "")
        price = format_money(row["starting_bid"] if row["bin"] or not row["bids"] else row["highest_bid"])
        if row["bin"]:
            lines = [("BIN price", price, ui.GOLD)]
        else:
            lines = [("Top bid" if row["bids"] else "Starting bid", price, ui.GOLD),
                     ("Bids", f"{row['bids']:,}", ui.TEXT)]
        lines.append(("Ends in", get_time_left(row["end"]), ui.TEXT))
        copied = self.ah_copied == row["uuid"]
        lines.append(("/viewauction", "Copied  ✓" if copied else "Click to copy", ui.GREEN if copied else ui.ACCENT))
        code = ui.RARITY_CODES.get(row["rarity"], "§f")
        tooltip = {"name": code + row["name"], "rarity": row["rarity"],
                   "lore": row["lore"] + ["", "§eClick to copy /viewauction"]}
        self.draw_item_card(panel, x, y, width, height, self.market_icons.get(self.ah_item[0]), name, row["rarity"],
                            lines, tooltip)
        panel.link(x, y, x + width, y + height, lambda uuid=row["uuid"]: self.copy_auction(uuid))
