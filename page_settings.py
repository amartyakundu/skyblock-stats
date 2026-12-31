# Settings page: size, theme, pictures and restart
import os
import stat
import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication, QScrollArea
import qt_pages as ui
from qt_widgets import Switch
from PySide6.QtCore import QTimer, QProcess, QVariantAnimation
from PySide6.QtWidgets import QButtonGroup
from paths import DATA_FOLDER
from settings import get_setting
import updater
import version
from sizes import FONT_BODY, FONT_HEADING, FONT_MEDIUM
from qt_parts import SIZES, AUTO_SIZE, box, label, card, ChipButton, action


def picture_usage(clear=False):
    project = Path(DATA_FOLDER).resolve()
    sizes = {"Hypixel pack": 0, "Minecraft pictures": 0, "Skins": 0, "Heads": 0}

    def scan(folder, root):
        with os.scandir(folder) as entries:
            for entry in entries:
                path = Path(entry.path)
                info = entry.stat(follow_symlinks=False)
                # Never follow links or Windows junctions outside the cache.
                if entry.is_symlink() or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    raise OSError("Unexpected link in picture folder")
                if clear and not path.resolve(strict=True).is_relative_to(root):
                    raise OSError("Unexpected picture path")
                if entry.is_dir(follow_symlinks=False):
                    scan(path, root)
                    if clear:
                        path.rmdir()
                elif clear:
                    path.unlink()
                else:
                    if root.name == "heads":
                        group = "Heads"
                    elif entry.name.startswith("hypixel_skyblock_"):
                        group = "Hypixel pack"
                    elif entry.name.startswith("minecraft_"):
                        group = "Minecraft pictures"
                    else:
                        group = "Skins"
                    sizes[group] += info.st_size

    for name in ("texture_cache", "heads"):
        root = project / name
        if root.is_symlink() or root.resolve() != root:
            raise OSError("Unexpected picture folder")
        if root.exists():
            scan(root, root)
    return sizes


class SettingsPage:
    def build_settings(self, settings):
        area = QScrollArea()
        area.setWidgetResizable(True)
        page = box(None, name="page", margin=20)
        area.setWidget(page.frame)
        self.deck.addWidget(area)
        self.centre(area, page, 20, 20)
        header = box(page, True)
        label(header, "Settings", FONT_HEADING, "TEXT", True)
        header.addStretch()
        action(header, "✕", self.go_back)

        def choices(title, options, selected, change):
            panel = card(page, title)
            row = box(panel, True)
            group = QButtonGroup(panel.frame)
            buttons = {}
            for value, text in options:
                button = ChipButton(text)
                button.clicked.connect(lambda checked=False, value=value: change(value))
                row.addWidget(button)
                button.setCheckable(True)
                group.addButton(button)
                button.setChecked(value == selected)
                buttons[value] = button
            row.addStretch()
            return buttons

        self.themes = choices("Theme", [("dark", "Dark"), ("light", "Light"),
                                         ("windows", "Follow Windows" if os.name == "nt" else "Follow system")], self.theme_mode, self.set_theme)
        self.theme_timer = QTimer(self)
        self.theme_timer.timeout.connect(self.check_theme)
        self.theme_timer.start(4000)

        smooth = Switch("Smooth animations")
        smooth.setChecked(ui.smooth)
        smooth.slide.setCurrentTime(smooth.slide.duration())
        smooth.clicked.connect(self.set_smooth)
        card(page, "Animations").addWidget(smooth)

        choices("Start-up", [(True, "Open the last player"), (False, "Start with an empty search")],
                get_setting(settings, "open_last"), lambda value: self.preference("open_last", value))
        choices("UI size", [(AUTO_SIZE, "Auto")] + [(size, f"{size}%") for size in SIZES], self.start_size, self.set_size)
        restart = box(page, True)
        self.restart_row = restart.frame
        label(restart, "Restart to apply", FONT_MEDIUM, "MUTED")
        restart.addStretch()
        action(restart, "Restart", self.restart)
        self.restart_row.hide()
        self.head_builder = None
        self.pictures_busy = False
        self.pictures_cleared = False
        panel = card(page, "Pictures")
        self.picture_total = label(panel, "Measuring...", wrap=True)
        self.picture_details = label(panel, "", FONT_BODY, "MUTED", wrap=True)
        row = box(panel, True)
        self.picture_button = action(row, "Clear and re-download", self.clear_pictures)
        self.picture_restart = action(row, "Restart now", self.restart)
        for button in (self.picture_button, self.picture_restart):
            button.setObjectName("solid")       # looks like a button, not plain text
        self.picture_restart.hide()
        row.addStretch()
        about = card(page, "About")
        about_row = box(about, True)
        label(about_row, f"Skyglass {version.VERSION}", FONT_MEDIUM, "TEXT", True)
        about_row.addStretch()
        self.check_updates_button = action(about_row, "Check for updates", self.check_for_update)
        self.update_status = label(about, "", FONT_BODY, "MUTED")
        if not updater.can_update():
            self.check_updates_button.setEnabled(False)
            self.update_status.setText("Updates work in the installed app")
        self.confirm_clear = QTimer(self)
        self.confirm_clear.setSingleShot(True)
        self.confirm_clear.timeout.connect(self.reset_clear)
        page.addStretch()

    def reset_clear(self):
        self.confirm_clear.stop()
        self.picture_button.setText("Clear and re-download")

    def measure_pictures(self):
        if self.pictures_busy or self.pictures_cleared:
            return
        self.pictures_busy = True
        self.picture_button.setEnabled(False)
        self.picture_total.setText("Measuring...")
        self.picture_details.hide()

        def measured(sizes, error):
            self.pictures_busy = False
            self.picture_button.setEnabled(True)
            if error:
                self.picture_total.setText("Could not measure pictures.")
                return
            self.picture_total.setText(f"Pictures on disk: {sum(sizes.values()) / 1048576:.1f} MB")
            self.picture_details.setText("  /  ".join(
                f"{name} {size / 1048576:.1f} MB" for name, size in sizes.items()))
            self.picture_details.show()

        self.background(picture_usage, measured)

    def clear_pictures(self):
        if not self.confirm_clear.isActive():
            self.picture_button.setText("Click again to confirm")
            self.confirm_clear.start(5000)
            return
        self.reset_clear()
        if self.jobs:
            self.picture_total.setText("Pictures are still loading. Try again shortly.")
            return
        self.pictures_cleared = True
        self.picture_total.setText("Clearing pictures...")
        self.picture_details.hide()
        self.setEnabled(False)

        def clear():
            if self.head_builder and self.head_builder.poll() is None:
                self.head_builder.kill()
                self.head_builder.wait(timeout=5)
            loader = self.textures
            for archive in (loader.minecraft, loader.hypixel_pack):
                if archive:
                    archive.close()
            loader.minecraft = loader.hypixel_pack = None
            loader.tried_hypixel_pack = True
            loader.icons.clear()
            loader.player_keys.clear()
            loader.late_heads.clear()
            loader.pet_heads = None
            picture_usage(clear=True)

        def cleared(result, error):
            self.setEnabled(True)
            self.pictures_cleared = not error
            for cache in (self.icons, self.pixmaps, self.forge_icons, self.market_icons,
                          ui.TILE_PICTURES, ui.DONUT_PICTURES):
                cache.clear()
            # Keep sack descriptions and the keys used by the active profile.
            for key, pictures in getattr(self, "item_icons", {}).items():
                if key != "sack_items":
                    pictures.clear()
            if error:
                self.picture_total.setText("Could not clear all pictures. Check folder access and try again.")
                return
            self.picture_total.setText("Pictures cleared. They'll download again on the next launch")
            self.picture_button.hide()
            self.picture_restart.show()

        self.background(clear, cleared)

    def set_size(self, size):
        if self.preference("ui_size", size):
            self.restart_row.setVisible(size != self.start_size)

    def restart(self):
        args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
        ok, pid = QProcess.startDetached(sys.executable, args, os.getcwd())
        if ok:
            QApplication.quit()
        else:
            self.note.setText("Could not restart Skyglass")

    def set_smooth(self, enabled):
        ui.smooth = enabled
        if not enabled:
            for anim in self.findChildren(QVariantAnimation):
                if anim.state() == QVariantAnimation.Running:
                    anim.setCurrentTime(anim.duration())
        self.preference("smooth", enabled)
