import os
# numpy's maths library starts a helper thread per CPU core, each holding memory;
# the skin's maths is tiny, so one thread is just as fast (must be set before numpy loads)
for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(name, "1")
import sys
from pathlib import Path
from PySide6.QtCore import Qt, QRect, QPoint, QEvent, QPropertyAnimation, Signal, Slot
from PySide6.QtGui import QColor, QPainter, QPen, QFont, QFontDatabase, QPixmap
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QToolTip, QScrollArea, QVBoxLayout, QHBoxLayout, QProgressBar,
    QSizePolicy, QLayout, QSpacerItem
)
import time
import startscreen
import qt_pages as ui
from PIL import Image

NAV_ICON = 18    # px, sidebar pictures, same as the Inventory list
RESET_GAP = 14   # px between the mayor / election text and the daily reset countdown
MAX_WIDGET_SIZE = 16777215    # Qt's "no limit" for widget sizes
import themes
from qt_widgets import Panel, Switch, Reveal, pix, lore, fade_out, play, square_icon
from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtCore import QSize
from PySide6.QtWidgets import QStackedWidget, QComboBox, QLineEdit, QMenu
from build_heads import start_in_background
from textures import TextureLoader, render_head, HEAD_ICON_SIZE
from crafting import get_skin_url
from paths import FROZEN, get_path
from settings import load_settings, get_setting, get_page_settings, save_setting
import build_heads
import updater
from units import HOUR_MS, MINUTE_MS
from sizes import FONT_BODY, FONT_HEADING, FONT_TINY
from qt_parts import (
    SIZES, AUTO_SIZE, LocalTextures, Tiles, MinionGrid, animation, Backdrop, box, colour, themed, label, card,
    progress, Task, Skin, Banner, action, Splash, ThemeButton, head_holder
)
from page_settings import SettingsPage, picture_usage  # picture_usage: read by old test scripts
from page_items import ItemPages
from page_progress import ProgressPages
from page_compare import ComparePage
from page_farming import FarmingPage
from page_mining import MiningPage
from page_auctions import AuctionPage
from page_money import MoneyPages
from window_updates import UpdateBar

DESIGN_HEIGHT = 1080             # screen height (after Windows scaling) the layout was drawn for
MAX_PAGE_WIDTH = 1600           # wider windows centre the page instead of stretching it
SHORT_WINDOW = 700              # below this height the banner shrinks
BANNER_HEIGHT = 132
BANNER_HEIGHT_SHORT = 112
BANNER_MARGIN = 11
BANNER_MARGIN_SHORT = 4
HEAD_SIZE = 94
HEAD_SIZE_SHORT = 68
NAV_GAP = 10                    # space above each menu group
NAV_GAP_COMPACT = 3
NAV_PADDING_COMPACT = "padding:2px 10px"
SKIN_MIN_HEIGHT = 70            # less spare room than this and the skin hides
STOP_WAIT_MS = 3000             # longest wait for each background job on quit
# event kinds eventFilter acts on, every other event passes straight through
FILTERED_EVENTS = frozenset((QEvent.Resize, QEvent.Enter, QEvent.Leave, QEvent.MouseButtonPress,
                             QEvent.KeyPress, QEvent.ContextMenu, QEvent.Wheel))


def screen_height():
    # main screen height after Windows display scaling, 0 when unknown
    if os.name != "nt":
        return 0
    try:
        import ctypes
        user32 = ctypes.windll.user32
        return user32.GetSystemMetrics(1) * 96 // user32.GetDpiForSystem()
    except (AttributeError, OSError, ZeroDivisionError):
        return 0


def pick_auto_size():
    # biggest size that keeps the layout in proportion: 1080 tall -> 100%, 1440 -> 125%, 2160 -> 150%
    height = screen_height()
    if not height:
        return 100
    target = height * 100 / DESIGN_HEIGHT
    chosen = SIZES[0]
    for size in SIZES:
        if size <= target:
            chosen = size
    return chosen


def configure_size(settings):
    size = get_setting(settings, "ui_size")
    if size == AUTO_SIZE:
        scale = pick_auto_size()
    elif size in SIZES:
        scale = size
    else:
        size = scale = 100
    # Qt reads this once, before it creates any screens.
    os.environ["QT_SCALE_FACTOR"] = str(scale / 100)
    return size


class Window(QWidget, ui.Pages, SettingsPage, ItemPages, ProgressPages, ComparePage, FarmingPage, MiningPage, AuctionPage,
             MoneyPages, UpdateBar):
    start_size = 100
    status = Signal(str)

    def __init__(self, saved=None, offline=False):
        super().__init__()
        if QApplication.platformName() == "offscreen" and not QFontDatabase.families():
            for name in ("segoeui.ttf", "segoeuib.ttf", "seguisym.ttf"):
                QFontDatabase.addApplicationFont(str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / name))
            QApplication.setFont(QFont("Segoe UI", 10))
        self.setWindowTitle(startscreen.APP_NAME)
        self.setObjectName("window")

        self.offline = offline
        self.textures = LocalTextures() if offline else TextureLoader()
        if not offline:
            self.textures.defer_heads = True     # heads not on disk come in blank, late_heads paints them
        self.jobs = []
        self.history = ["Overview"]
        self.future = []
        self.current = "Overview"
        self.sections = []
        self.buttons = []
        self.icons = {}
        self.compare_icons = {}         # id(item) -> (item, picture) for the compare page
        self.pixmaps = {}               # id(picture) -> (picture, pixmap)
        self.username = ""
        self.profile_id = self.skyblock_data = None
        self.forge_prices = self.market_prices = None
        self.forge_loading = self.market_loading = False
        self.forge_error = self.market_error = self.craft_message = None
        self.forge_icons, self.market_icons = {}, {}
        self.forge_page_index = self.bits_page_index = 0
        self.craft_matches = []
        settings = load_settings()
        ui.smooth = get_setting(settings, "smooth")
        self.theme_mode = get_setting(settings, "theme")
        ui.apply_theme(ui.resolve_theme(self.theme_mode))
        self.forge_settings = get_page_settings(settings, "forge")
        self.bits_settings = get_page_settings(settings, "bits")
        self.craft_settings = get_page_settings(settings, "craft")
        self.setMinimumSize(760, 480)
        self.centred = []               # (scroll area, layout, side margin, bottom margin)
        self.anchor = None
        self.settle = QTimer(self)
        self.settle.setSingleShot(True)
        self.settle.timeout.connect(self.finish_resize)
        self.popup = QLabel(self)
        self.popup.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.popup.setTextFormat(Qt.RichText)
        self.popup.setStyleSheet(f"background:{ui.TOOLTIP_BACKGROUND};color:white;border:2px solid {ui.TOOLTIP_BORDER};padding:9px")
        self.popup.hide()
        self.popup_width = 0
        self.pinned = False
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        # sidebar: the menu scrolls on small screens, Settings stays pinned at the bottom
        column = box(root, name="side")
        column.setSpacing(0)
        self.sidebar = column.frame
        menu_area = QScrollArea()
        self.menu_area = menu_area
        menu_area.setWidgetResizable(True)
        menu_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        column.addWidget(menu_area, 1)
        side = box(None, name="side", margin=8)
        self.menu = side.frame
        self.menu_height = None
        self.compact = False
        self.nav_gaps = []
        menu_area.setWidget(side.frame)
        side.setSpacing(3)
        self.sidebar.setFixedWidth(195)
        title = label(side, "✦  Skyglass", FONT_HEADING, "ACCENT", True)
        title.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        side.addSpacing(8)
        self.nav = {}
        for group, entries in ui.MENU:
            gap = QSpacerItem(0, NAV_GAP, QSizePolicy.Minimum, QSizePolicy.Fixed)
            side.addItem(gap)
            self.nav_gaps.append(gap)
            heading = label(side, group, FONT_TINY, "MUTED", True)
            heading.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)     # don't soak up spare height
            for name, enabled in entries:
                button = action(side, name, lambda n=name: self.show_page(n))
                button.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)     # menu rows stay full width
                button.setIconSize(QSize(NAV_ICON, NAV_ICON))
                button.setCheckable(True)
                button.setEnabled(enabled)
                self.nav[name] = button
                if name in ui.SCROLL_PAGES:
                    self.buttons.append(button)
        self.skin = Skin()
        self.skin.reset()
        self.skin.setScaledContents(False)
        self.skin.setAlignment(Qt.AlignCenter)
        self.skin.setMinimumSize(0, 0)
        self.skin.setMaximumHeight(160)
        self.skin.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        side.addStretch(1)                  # spare height goes here, not between groups
        side.addWidget(self.skin, 1)
        footer = box(column, name="side", margin=8)
        self.nav["Settings"] = action(footer, "⚙  Settings", lambda: self.show_page("Settings"))
        self.nav["Settings"].setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
        self.nav["Settings"].setCheckable(True)
        self.nav_icons = False
        self.player_icon = None
        QTimer.singleShot(0, self.load_nav_icons)
        body = box(root)
        self.body = body
        top = box(body, True)
        self.toolbar = top
        self.input = QLineEdit()
        self.input.setMinimumWidth(200)
        self.input.setPlaceholderText("Minecraft username")
        self.input.returnPressed.connect(self.search)
        top.addWidget(self.input)
        action(top, "Search", self.search)
        action(top, "Refresh", lambda: self.search(self.username))
        self.note = label(top, "", FONT_BODY, "MUTED")      # status line only, the box already says what to type
        self.note.setWordWrap(True)
        self.note.setMaximumHeight(42)
        self.note.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        top.addWidget(self.note, 1)
        # current mayor, top right: perks on hover
        self.mayor = None
        self.mayor_head = head_holder(top)
        self.mayor_label = label(top, "", FONT_BODY, "MUTED")
        self.mayor_label.hide()
        # open election next to it: who's winning on hover
        self.election_head = head_holder(top)
        self.election_label = label(top, "", FONT_BODY, "MUTED")
        self.election_label.hide()
        # Hypixel's daily reset countdown next to them, works offline too
        top.addSpacing(RESET_GAP)
        self.reset_label = label(top, "", FONT_BODY, "MUTED")
        self.reset_timer = QTimer(self)
        self.reset_timer.timeout.connect(self.show_reset)
        self.reset_timer.start(MINUTE_MS)
        self.show_reset()
        self.mayor_loaded = 0
        self.mayor_loading = False
        self.mayor_timer = QTimer(self)
        self.mayor_timer.timeout.connect(self.show_mayor)
        self.mayor_retry = QTimer(self)        # one pending reload at most: start() moves it
        self.mayor_retry.setSingleShot(True)
        self.mayor_retry.timeout.connect(self.load_mayor)
        theme_button = ThemeButton()
        theme_button.clicked.connect(self.toggle_theme)
        top.addWidget(theme_button)
        self.status.connect(self.note.setText)
        self.update_bar = QWidget()
        self.update_bar.setObjectName("card")       # same look as the cards, and themes swap it for free
        update_row = QHBoxLayout(self.update_bar)
        update_row.setContentsMargins(12, 5, 12, 5)
        self.update_text = label(update_row, "", FONT_BODY, "TEXT", True)
        self.update_text.setCursor(Qt.PointingHandCursor)
        self.update_text.hover_item = {"html": ""}
        update_row.addStretch()
        self.update_now = action(update_row, "Update now", self.download_update)
        self.update_now.setObjectName("solid")
        self.update_later = action(update_row, "Later", self.hide_update_bar)
        self.update_progress = QProgressBar()
        self.update_progress.setFixedWidth(150)
        self.update_progress.setFixedHeight(8)
        self.update_progress.setTextVisible(False)
        update_row.addWidget(self.update_progress)
        self.update_progress.hide()
        self.update_close = action(update_row, "Close", self.hide_update_bar)
        self.update_close.hide()
        body.addWidget(self.update_bar)
        self.update_bar.hide()
        self.pending_update = None
        self.updating = False           # download or install under way
        self.download_value = 0
        self.download_poll = QTimer(self)
        self.download_poll.timeout.connect(self.poll_update_progress)
        self.banner = Banner()
        body.addWidget(self.banner)
        self.banner.setFixedHeight(BANNER_HEIGHT)
        self.banner.hide()
        row = QHBoxLayout(self.banner)
        self.banner_row = row
        self.head = QLabel()
        self.head.setFixedSize(HEAD_SIZE, HEAD_SIZE)
        self.head.setScaledContents(True)
        row.addWidget(self.head)
        self.rank = box(row)
        self.name = label(self.rank, "", FONT_HEADING, "TEXT", True)
        self.profiles = QComboBox()
        self.profiles.activated.connect(self.choose)
        self.rank.addWidget(self.profiles)
        self.rank.frame.setMaximumWidth(345)
        row.setStretch(1, 1)
        row.addStretch()
        self.deck = QStackedWidget()
        body.addWidget(self.deck, 1)
        self.area = QScrollArea()
        self.deck.addWidget(self.area)
        self.area.setWidgetResizable(True)
        prompt = QLabel("Search for a player at the top to see their stats.")
        prompt.setAlignment(Qt.AlignCenter)
        prompt.setObjectName("page")
        self.area.setWidget(prompt)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.bar = self.area.verticalScrollBar()
        self.scroll = animation(self.bar, b"value")
        self.target = 0
        self.bar.valueChanged.connect(self.highlight)
        self.bar.sliderPressed.connect(self.scroll.stop)
        self.bar.sliderPressed.connect(self.cancel_anchor)
        self.scroll.finished.connect(self.track_section)
        self.bar.sliderReleased.connect(self.track_section)
        self.viewport = self.area.viewport()

        for name, draw in (("Forge", self.draw_forge), ("Craft", self.draw_craft), ("Bits", self.draw_bits)):
            area = QScrollArea()
            area.setWidgetResizable(True)
            layout = box(None, name="page", margin=12)
            panel = Panel(layout, draw)
            setattr(self, name.lower()+"_panel", panel)
            self.centre(area, layout, 12, 12)
            layout.addStretch()
            area.setWidget(layout.parentWidget())
            self.deck.addWidget(area)
        self.build_compare_page()
        self.build_settings(settings)
        self.build_farming_page()
        self.build_auction_page()
        self.build_mining_page()
        self.apply_style()
        QApplication.instance().installEventFilter(self)
        QApplication.instance().aboutToQuit.connect(self.stop)
        if saved:
            self.search(saved["username"], saved)

    def start_heads(self):
        if not self.pictures_cleared:
            self.head_builder = start_in_background()

    def preference(self, key, value):
        if save_setting(key, value):
            return True
        self.note.setText("Could not save settings")
        return False

    def paintEvent(self, event):
        # the top bar sits in the same sky as the page below the banner
        painter = QPainter(self)
        left = self.sidebar.width()
        top = self.banner.y() if self.banner.isVisible() else self.deck.y()
        painter.fillRect(QRect(left, 0, self.width() - left, top), QColor(ui.BACKDROP_TOP))

    def resizeEvent(self, event):
        if self.sections and not self.deck.currentIndex():
            if self.anchor is None:
                self.scroll.stop()
                self.anchor = self.reading
            self.settle.start(150)
        narrow = self.width() < 900
        if narrow != (self.body.indexOf(self.note) >= 0):
            if narrow:
                self.body.insertWidget(1, self.note)
            else:
                self.toolbar.insertWidget(3, self.note, 1)
            self.note.show()
        self.sidebar.setFixedWidth(162 if self.width() < 1000 else 195)
        self.skin.setMaximumHeight(90 if self.width() < 1000 else 160)
        short = self.height() < SHORT_WINDOW
        self.banner.setFixedHeight(BANNER_HEIGHT_SHORT if short else BANNER_HEIGHT)
        size = HEAD_SIZE_SHORT if short else HEAD_SIZE
        self.head.setFixedSize(size, size)
        self.banner_gap = BANNER_MARGIN_SHORT if short else BANNER_MARGIN
        self.fit_banner()
        QTimer.singleShot(0, self.fit_sidebar)

    def fit_sidebar(self):
        # short window: tighter menu and no skin, so every page button still fits
        if self.menu_height is None:
            self.menu_height = self.menu.sizeHint().height()
        spare = self.menu_area.viewport().height() - self.menu_height
        compact = spare < 0
        if compact != self.compact:
            self.compact = compact
            for gap in self.nav_gaps:
                gap.changeSize(0, NAV_GAP_COMPACT if compact else NAV_GAP, QSizePolicy.Minimum, QSizePolicy.Fixed)
            for button in self.nav.values():
                if button is not self.nav["Settings"]:
                    button.setStyleSheet(NAV_PADDING_COMPACT if compact else "")
            self.menu.layout().invalidate()
        self.skin.setVisible(spare >= SKIN_MIN_HEIGHT)

    def fit_banner(self):
        # banner text lines up with the centred page
        side = max(BANNER_MARGIN, (self.area.viewport().width() - MAX_PAGE_WIDTH) // 2)
        gap = getattr(self, "banner_gap", BANNER_MARGIN)
        self.banner_row.setContentsMargins(side, gap, BANNER_MARGIN, gap)

    def centre(self, area, layout, margin, bottom):
        # page stays MAX_PAGE_WIDTH wide at most, centred in the spare room
        self.centred.append((area, layout, margin, bottom))
        area.viewport().installEventFilter(self)
        self.fit_centred(area, layout, margin, bottom)

    def fit_centred(self, area, layout, margin, bottom):
        side = max(margin, (area.viewport().width() - MAX_PAGE_WIDTH) // 2)
        top = layout.contentsMargins().top()
        layout.setContentsMargins(side, top, side, bottom)
        if area is self.area:
            self.fit_banner()

    def finish_resize(self):
        if not self.sections:
            return
        self.reflow_inventory()
        for section in self.sections:
            section.layout().invalidate()
            section.layout().activate()
        self.stack.invalidate()
        self.stack.activate()
        QTimer.singleShot(20, self.restore_section)

    def restore_section(self):
        if self.anchor and not self.settle.isActive():
            index, offset = self.anchor
            self.anchor = None
            self.stack.activate()
            section = self.sections[index]
            self.bar.setValue(section.y() + min(offset, section.height() - 1))
            self.highlight()

    def stop(self):
        # a stuck download mustn't keep the closed app alive
        for task in list(self.jobs):
            task.wait(STOP_WAIT_MS)

    def background(self, work, callback):
        task = Task(self)
        task.work = work
        task.callback = callback
        task.ready.connect(self.deliver, Qt.QueuedConnection)
        task.finished.connect(lambda: self.jobs.remove(task))
        task.finished.connect(task.deleteLater)
        self.jobs.append(task)
        task.start()

    @Slot(object, object)
    def deliver(self, result, error):
        self.sender().callback(result, error)

    def show_status_later(self, message):
        self.status.emit(message)

    def search(self, username=None, saved=None, choice=None):
        name = (username or self.input.text()).strip()
        if not name:
            self.note.setText("Enter a Minecraft username")
            return
        if getattr(self, "busy", False):
            self.pending = name
            return
        self.busy = True
        self.pending = None
        previous = self.profile_id if name.lower() == self.username.lower() else None
        self.note.setText("Loading " + name + "…")
        self.profiles.setEnabled(False)
        self.note.setToolTip("")

        def fetch():
            selected = choice or previous or ui.get_profile_choice(name)
            data = saved["data"] if saved else ui.load_skyblock_data(name, selected)
            # save straight away: a slow first picture download shouldn't lose the search
            try:
                if not saved:
                    ui.save_last_search(name, data)
            except OSError:
                pass
            # profile switched in the menu: its museum wasn't loaded yet
            museum = data.get("museum") or {}
            if choice and museum.get("profile_id") != choice and not self.offline:
                try:
                    data = dict(data, museum=ui.load_museum(data, choice) or data.get("museum"))
                except (RuntimeError, ui.RequestError, ValueError):
                    pass        # no internet: museum counts as 0, same as before
            self.textures.begin_player()
            status = None
            try:
                status, result = self.build_result(data, selected)
            finally:
                self.textures.finish_player(name, status == "ok")
            if status != "ok":
                raise ValueError(result)
            try:
                if choice:
                    ui.save_profile_choice(name, choice)
            except OSError:
                pass
            return result

        def loaded(result, error):
            self.busy = False
            self.profiles.setEnabled(True)
            if error:
                if self.skyblock_data and name == self.username:
                    error = "Showing previous data. " + error
                    self.profiles.setCurrentIndex(self.profiles.findData(self.profile_id))
                self.note.setText(error)
                self.note.setToolTip(error)
            else:
                if name.casefold() != self.username.casefold():
                    ui.DONUT_PICTURES.clear()
                self.username = name
                if not self.pending:
                    self.input.setText(name)
                self.setUpdatesEnabled(False)
                try:
                    self.show_result(result)
                finally:
                    self.setUpdatesEnabled(True)
                message = time.strftime("Updated %H:%M")
                if saved and not choice:
                    message = "Saved data (" + ui.get_saved_age_text(saved.get("saved_at")) + ")"
                elif choice:
                    message = self.profiles.currentText()
                self.note.setText(message)
            if self.pending:
                self.search(self.pending)
            elif saved and not choice and not self.offline:
                self.search(name)

        self.background(fetch, loaded)

    def choose(self, index):
        choice = self.profiles.itemData(index)
        if choice != self.profile_id:
            self.search(self.username, {"data": self.skyblock_data}, choice)

    def load_nav_icons(self):
        # sidebar pictures once the game pictures are there (first run: after the pack download)
        if self.nav_icons:
            return

        def make():
            icons = {}
            for name, item in ui.NAV_ITEMS.items():
                try:
                    if item.isupper():
                        icons[name] = self.textures.make_head_icon(get_skin_url(item), wait=True, size=HEAD_ICON_SIZE)
                    else:
                        icons[name] = self.textures.make_model_icon("minecraft:" + item, {"item_id": 0})
                except Exception:
                    icons[name] = None       # pack missing: text only for now
            return icons

        def loaded(icons, error):
            if not icons:
                return
            for name, image in icons.items():
                if name == "Overview" and self.player_icon is not None:
                    continue                 # player's head already there
                if image is not None and name in self.nav:
                    self.nav[name].setIcon(QIcon(pix(square_icon(image))))
            self.nav_icons = None not in icons.values()
        self.background(make, loaded)

    def show_result(self, result):
        self.load_nav_icons()
        self.pinned = False
        self.tip(None)
        same = self.profile_id == result[3] and self.skyblock_data and self.skyblock_data["uuid"] == result[2]["uuid"]
        expanded = set()
        inventory = "Inventory"
        if same:
            expanded = {switch.text() for switch in self.page.findChildren(Switch) if switch.isChecked()}
            inventory = next((name for name, button in self.choices.items() if button.isChecked()), inventory)
        self.p, self.item_icons, self.skyblock_data, self.profile_id = result
        self.profile_data = self.p
        self.icons.clear()
        self.pixmaps.clear()
        # compare picks point at the old player's items
        self.compare_lookup = {}
        if not same:
            self.compare_pick[0] = 0
        self.compare_icons.clear()
        self.compare_dirty = True
        self.farming = None
        self.garden = None              # asked again next visit: the api keeps it 5 min, so a refresh is free
        if self.current == "Farming":
            self.show_farming()
        self.mining = None
        if self.current == "Mining":
            self.show_mining()
        icons = self.item_icons
        for key in ("storage", "accessories", "progress"):
            self.icons.update(icons[key])
        for mode, grid in self.p["inventory"].items():
            if grid:
                for key in ("main", "hotbar"):
                    self.icons.update(zip(map(id, grid[key]), icons["inventory"][mode][key]))
        self.profiles.clear()
        uuid = self.skyblock_data["uuid"]
        profiles = ui.get_player_profiles(self.skyblock_data["profiles"], uuid)
        for profile in sorted(profiles, key=lambda p: not p["selected"]):
            title = ("★ " if profile["selected"] else "") + profile["name"] + " · " + profile["type"]
            self.profiles.addItem(title, profile["profile_id"])
        self.profiles.setCurrentIndex(self.profiles.findData(self.profile_id))
        self.name.setText(self.username)
        while self.rank.count() > 2:
            old = self.rank.takeAt(2).widget()
            old.hide()
            old.deleteLater()
        number, xp = divmod(self.p["overview"]["level_experience"] or 0, 100)
        progress(self.rank, f"SkyBlock Level {number}", f"{xp} / 100 XP", xp / 100)
        self.banner.show()
        position = self.bar.value() if same else 0
        self.scroll.stop()
        old = self.area.takeWidget()
        if old:
            old.hide()
            old.deleteLater()
        self.anchor = None
        self.reading = (0, 0)
        self.sections.clear()
        self.page = Backdrop()
        self.page.setObjectName("page")
        self.stack = QVBoxLayout(self.page)
        self.stack.setContentsMargins(22, 0, 22, 20)
        kept = []
        for entry in self.centred:
            if entry[0] is not self.area:
                kept.append(entry)
        self.centred = kept
        self.centre(self.area, self.stack, 22, 20)
        self.stack.setSpacing(14)
        self.stack.setSizeConstraint(QLayout.SetMinAndMaxSize)

        builders = (self.show_overview_page, self.loadouts, self.inventory, self.accessories, self.pets,
                    self.show_dungeons_page, self.show_slayer_page, self.collections, self.minions)
        for name, build in zip(ui.SCROLL_PAGES, builders):
            self.page_frame = box(self.stack)
            self.page_frame.setContentsMargins(0, 12, 0, 0)
            self.sections.append(self.page_frame.parentWidget())
            self.section_heading = label(self.page_frame, name, FONT_HEADING, "TEXT", True)
            build()
        self.page_frame.addStretch()
        self.sections[-1].setMinimumHeight(self.area.viewport().height())
        self.area.setWidget(self.page)
        self.page.setAttribute(Qt.WA_StyledBackground)
        for switch in self.page.findChildren(Switch):
            if switch.text() in expanded:
                switch.setChecked(True)
                switch.slide.setCurrentTime(switch.slide.duration())
        for panel in self.page.findChildren(Reveal):
            if panel.open:
                panel.motion.setCurrentTime(panel.motion.duration())
        if inventory != "Inventory" and inventory in self.choices and self.choices[inventory].isEnabled():
            self.select(inventory, False)
        self.stack.activate()
        self.bar.setValue(position)
        self.highlight()
        self.track_section()
        self.redraw_forge()
        self.redraw_market()
        if self.current == "Compare":
            self.show_compare()
        if not self.offline:
            self.late_heads()
            if uuid != getattr(self, "skin_uuid", None):
                self.skin_uuid = uuid
                self.head.clear()
                self.skin.model = None
                self.skin.reset()
                self.load_skin(uuid)

    def load_skin(self, uuid):
        def fetch():
            url, slim = ui.get_skin_info(uuid)
            skin = self.textures.load_skin(url) if url else None
            if skin:
                return ui.SkinModel(skin, slim), render_head(skin, 128)

        def loaded(result, error):
            if result and self.skin_uuid == uuid:
                self.skin.model, head = result
                self.skin.reset()
                self.head.setPixmap(pix(head))
                # Overview's sidebar picture becomes the searched player's own head
                self.player_icon = head.resize((NAV_ICON * 2, NAV_ICON * 2), Image.LANCZOS)
                self.nav["Overview"].setIcon(QIcon(pix(self.player_icon)))

        self.background(fetch, loaded)

    def late_heads(self):
        def loaded(done, error):
            changed = set()
            for blank, head in done or []:
                self.pixmaps.pop(id(blank), None)
                blank.paste(head)
                blank.info.pop("late", None)
                changed.add(id(blank))
            if changed:
                for button in self.findChildren(QPushButton):
                    image = getattr(button, "icon_image", None)
                    if image is not None and id(image) in changed:
                        button.setIcon(QIcon(pix(square_icon(image) if getattr(button, "icon_fit", False) else image)))
                for grid in self.findChildren(Tiles) + self.findChildren(MinionGrid):
                    grid.update()
                for panel in self.findChildren(Panel):
                    if panel.isVisible():
                        panel.redraw()

        self.background(self.textures.load_late_heads, loaded)

    def get_pixmap(self, image):
        # the picture is kept with its pixmap so a reused id can't match
        entry = self.pixmaps.get(id(image))
        if entry is None or entry[0] is not image:
            entry = (image, pix(image))
            self.pixmaps[id(image)] = entry
        return entry[1]

    def add_panel(self, parent, draw):
        Panel(parent, draw)

    def add_card(self, title, outline=True):
        layout = card(self.page_frame, title)
        if outline is not True and outline:
            # a theme name or a function giving the colour
            themed(layout.parentWidget(), lambda: "#card {border-color:" + colour(outline) + "}")
        return layout

    def show_message(self, message):
        label(self.page_frame, message)

    def cover(self, widget):
        if not ui.smooth:
            return
        cover = QLabel(widget)
        cover.setPixmap(widget.grab())
        cover.setGeometry(widget.rect())
        cover.setAttribute(Qt.WA_TransparentForMouseEvents)
        cover.show()
        fade_out(cover)

    def apply_style(self):
        self.setAttribute(Qt.WA_StyledBackground)
        colours = ui.THEMES[ui.THEME]
        self.setStyleSheet(themes.app_style(colours, self.make_arrow(colours["MUTED"]),
                                            self.make_arrow(colours["MUTED"], True)))

    def make_arrow(self, colour, up=False):
        # drop-down arrow in the theme colour, saved once per colour; up = list open
        path = get_path("arrows", f"arrow_{'up_' if up else ''}{colour.strip('#')}.png")
        if not os.path.exists(path):
            picture = QPixmap(20, 12)
            picture.fill(Qt.transparent)
            painter = QPainter(picture)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(QColor(colour), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            if up:
                painter.drawPolyline([QPoint(3, 9), QPoint(10, 3), QPoint(17, 9)])
            else:
                painter.drawPolyline([QPoint(3, 3), QPoint(10, 9), QPoint(17, 3)])
            painter.end()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            picture.save(path)
        return path.replace("\\", "/")

    def toggle_theme(self):
        self.set_theme("light" if ui.THEME == "dark" else "dark")

    def set_theme(self, mode):
        self.theme_mode = mode
        self.themes[mode].setChecked(True)
        self.preference("theme", mode)
        self.check_theme()

    def check_theme(self):
        theme = ui.resolve_theme(self.theme_mode)
        if theme == ui.THEME:
            return
        self.cover(self)
        ui.apply_theme(theme)
        # every widget styled with themed() builds its style again from the new colours
        for widget in self.findChildren(QWidget):
            style = getattr(widget, "theme_style", None)
            if style:
                widget.setStyleSheet(style())
        self.apply_style()
        self.banner.refresh()
        self.compare_dirty = True
        for panel in self.findChildren(Panel):
            if panel.isVisible():
                panel.redraw()
        self.update()

    def show_page(self, name, history=True):
        self.reset_clear()
        if name == "Settings":
            self.measure_pictures()
        if name != "Settings" and not self.skyblock_data:
            self.nav[name].setChecked(False)
            return
        if history and self.current != name:
            self.history.append(name)
            self.future.clear()
        self.pinned = False
        self.tip(None)
        self.current = name
        index = 0 if name in ui.SCROLL_PAGES else ["", "Forge", "Craft", "Bits", "Compare", "Settings", "Farming",
                                                     "Auction House", "Mining"].index(name)
        if index != self.deck.currentIndex():
            self.cover(self.deck)
            self.scroll.stop()
            self.deck.setCurrentIndex(index)
        for key, button in self.nav.items():
            button.setChecked(key == name)
        if index in (1, 2, 3):
            self.deck.currentWidget().verticalScrollBar().setValue(0)
        if not index:
            self.jump(ui.SCROLL_PAGES.index(name))
        if index == 1:
            if ui.is_stale(self.forge_prices):
                self.load_forge_prices()
            else:
                self.redraw_forge()
        elif index in (2, 3):
            if self.market_prices_old():
                self.load_market_prices()
            else:
                self.redraw_market()
        elif name == "Compare" and self.compare_dirty:
            self.show_compare()
        elif name == "Farming":
            self.show_farming()
        elif name == "Auction House":
            self.redraw_auctions()
        elif name == "Mining":
            self.show_mining()

    def go_back(self):
        if len(self.history) > 1:
            self.future.append(self.history.pop())
            self.show_page(self.history[-1], False)
            if not self.skyblock_data:
                self.deck.setCurrentIndex(0)
                self.nav["Settings"].setChecked(False)
                self.current = "Overview"
        elif self.current == "Settings":
            self.deck.setCurrentIndex(0)

    def go_forward(self):
        if self.future:
            self.history.append(self.future.pop())
            self.show_page(self.history[-1], False)
            if not self.skyblock_data:
                self.deck.setCurrentIndex(0)
                self.nav["Settings"].setChecked(False)
                self.current = "Overview"

    def tip(self, item, event=None):
        if self.pinned:
            return
        if not item:
            self.popup.hide()
            return
        text = lore(item)
        width = item.get("width", 0)
        if text != self.popup.text() or width != self.popup_width:
            # long notes wrap at a set width, item lore keeps its own line breaks
            self.popup_width = width
            self.popup.setWordWrap(width > 0)
            if width:
                self.popup.setFixedWidth(width)
            else:
                self.popup.setMinimumWidth(0)
                self.popup.setMaximumWidth(MAX_WIDGET_SIZE)
            self.popup.setText(text)
            self.popup.adjustSize()
        point = self.mapFromGlobal(event.globalPosition().toPoint())
        x = point.x()+16
        if x+self.popup.width() > self.width():
            x = point.x()-self.popup.width()-16
        self.popup.move(max(0, x), max(0, min(point.y(), self.height()-self.popup.height())))
        self.popup.raise_()
        self.popup.show()

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind not in FILTERED_EVENTS:
            return False
        if kind == QEvent.Resize:
            for entry in self.centred:
                if obj is entry[0].viewport():
                    self.fit_centred(*entry)
        if kind == QEvent.Enter and hasattr(obj, "hover_item"):
            self.tip(obj.hover_item, event)
        if kind == QEvent.Leave and hasattr(obj, "hover_item"):
            self.tip(None)
        if kind == QEvent.MouseButtonPress and isinstance(obj, QWidget):
            if event.button() in (Qt.BackButton, Qt.ForwardButton):
                if event.button() == Qt.BackButton:
                    self.go_back()
                else:
                    self.go_forward()
                return True
            if event.button() == Qt.LeftButton and self.popup.isVisible() and obj is not self.popup:
                if self.pinned:
                    self.pinned = False
                    self.tip(None)
                elif isinstance(obj, (QPushButton, QComboBox)):
                    self.tip(None)
                elif not isinstance(obj, Panel) or not obj.hit(obj.links, event):
                    self.pinned = True
                    self.popup.setText(self.popup.text() + "<hr><small>Pinned · Select or right-click to copy · Esc to close</small>")
                    self.popup.adjustSize()
                    self.popup.move(self.popup.x(), max(0, min(self.popup.y(), self.height()-self.popup.height())))
                    return True
        if kind == QEvent.KeyPress and event.key() == Qt.Key_Escape:
            self.pinned = False
            self.tip(None)
            if self.current == "Settings":
                self.go_back()
                return True
        if kind == QEvent.ContextMenu and isinstance(obj, (QLabel, Panel, QPushButton)):
            if isinstance(obj, Panel):
                values = [word for rect, word in obj.words if rect.contains(event.pos())]
                full = "\n".join(word for rect, word in obj.words)
            else:
                full = obj.text()
                if obj is self.popup:
                    from PySide6.QtGui import QTextDocumentFragment
                    full = QTextDocumentFragment.fromHtml(full).toPlainText()
                values = [obj.selectedText() if isinstance(obj, QLabel) and obj.hasSelectedText() else full]
            menu = QMenu(self)
            if values:
                menu.addAction("Copy", lambda: QApplication.clipboard().setText(values[0]))
            menu.addAction("Copy all", lambda: QApplication.clipboard().setText(full))
            menu.exec(event.globalPos())
            menu.deleteLater()
            return True
        if kind == QEvent.Resize and obj is getattr(self, "viewer", None):
            if event.size().width() != event.oldSize().width():
                self.settle.start(150)
        if obj is not self.viewport or not self.sections:
            return False
        if event.type() == QEvent.Wheel:
            delta = event.pixelDelta().y() or event.angleDelta().y() * 1.45
            base = self.bar.value()
            if self.scroll.state() == QPropertyAnimation.Running and (self.target - base) * delta < 0:
                base = self.target
            self.move_to(round(base - delta))
            event.accept()
            return True
        if event.type() == QEvent.Resize:
            self.sections[-1].setMinimumHeight(event.size().height())
        return super().eventFilter(obj, event)

    def cancel_anchor(self):
        self.anchor = None

    def move_to(self, value):
        self.tip(None)
        QToolTip.hideText()
        self.anchor = None
        self.target = max(0, min(value, self.bar.maximum()))
        if ui.smooth:
            play(self.scroll, self.bar.value(), self.target)
        else:
            self.scroll.stop()
            self.bar.setValue(self.target)
            self.track_section()

    def jump(self, index):
        self.highlight()
        self.move_to(self.sections[index].y())

    def track_section(self):
        if not self.deck.currentIndex() and self.sections:
            for button in self.buttons:
                if button.isChecked():
                    self.current = button.text()
                    self.history[-1] = self.current
                    break

    def highlight(self):
        if self.deck.currentIndex():
            return
        current = max([0] + [i for i, section in enumerate(self.sections)
                             if section.y() <= self.bar.value() + 2])
        if self.sections and self.anchor is None:
            self.reading = current, self.bar.value() - self.sections[current].y()
        for i, button in enumerate(self.buttons):
            button.setChecked(i == current)


if __name__ == "__main__":
    if FROZEN:
        # Velopack's install / update / uninstall steps run here and exit by themselves
        import velopack
        velopack.App().run()
    if build_heads.BUILD_FLAG in sys.argv:
        build_heads.main()      # the .exe started itself as the hidden head builder
        sys.exit()
    settings = load_settings()
    Window.start_size = configure_size(settings)
    app = QApplication(sys.argv)
    # Windows' slide-down on drop-down lists shuffles the rows while it plays
    app.setEffectEnabled(Qt.UI_AnimateCombo, False)
    offline = app.platformName() == "offscreen"
    window = Window(ui.load_last_search() if get_setting(settings, "open_last") else None, offline)
    window.showMaximized()
    splash = Splash(window)
    if not offline:
        QTimer.singleShot(5000, window.start_heads)
        QTimer.singleShot(1500, window.load_mayor)
        QTimer.singleShot(5000, window.update_data)
    if updater.can_update():
        QTimer.singleShot(8000, window.check_for_update)
        window.update_check_timer = QTimer(window)
        window.update_check_timer.timeout.connect(window.check_for_update)
        window.update_check_timer.start(6 * HOUR_MS)
    sys.exit(app.exec())
