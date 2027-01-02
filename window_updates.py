# App updates, data files and mayor bar
import time
from PySide6.QtCore import QTimer
from html import escape
import textwrap

MAYOR_HEAD = 20    # px, about the height of the top bar's text
NOTES_WIDTH = 520    # px, update notes wrap here instead of running across the screen
from api import FRESH_FOR, load_mayor, update_data_files
from mayor import get_head_ids, time_left
from resets import get_next_daily_reset
from crafting import get_skin_url
from textures import HEAD_ICON_SIZE
from qt_widgets import pix
import updater
from units import MINUTE_MS
from version import VERSION


def get_version_key(text):
    # "1.1.6" -> (1, 1, 6); None when it isn't a version number
    parts = text.split(".")
    key = []
    for part in parts:
        if not part.isdigit():
            return None
        key.append(int(part))
    return tuple(key)


def format_note_line(text):
    # **bold** and `code` from the release notes, the rest as plain text
    pieces = escape(text.replace("`", "")).split("**")
    html = ""
    for index, piece in enumerate(pieces):
        if index % 2 == 1 and index < len(pieces) - 1:
            html += f"<b>{piece}</b>"
        else:
            html += piece
    return html


def get_new_notes(markdown, current=VERSION):
    # only the sections for versions newer than this one, the install guide and older versions left out
    current_key = get_version_key(current) or ()
    lines = []
    keep = False
    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            words = stripped[3:].split()
            version = words[-1].lstrip("v") if words else ""
            key = get_version_key(version)
            keep = key is not None and key > current_key
            if keep:
                if lines:
                    lines.append("")
                lines.append(f"<b>v{escape(version)}</b>")
            continue
        if not keep or not stripped or stripped.startswith("Found a bug"):
            continue
        if stripped.startswith("- "):
            lines.append("• " + format_note_line(stripped[2:]))
        else:
            lines.append(format_note_line(stripped))
    return "<br>".join(lines)


class UpdateBar:
    def check_for_update(self):
        if not updater.can_update():
            self.update_status.setText("Updates work in the installed app")
            return
        if self.updating:
            return
        self.update_status.setText("Checking...")
        def checked(result, error):
            if self.updating:
                self.update_status.setText("Update in progress")
                return
            if error or not result:
                self.update_status.setText("You're up to date" if not error else "Couldn't check for updates")
            else:
                self.update_status.setText(f"{result['version']} is out")
                self.show_update(result)
        self.background(updater.check_for_update, checked)

    def show_update(self, update):
        if self.updating:
            return
        self.pending_update = update
        self.update_text.setText(f"Skyglass {update['version']} is out")
        notes = get_new_notes(update.get("notes") or "") or "No notes for this one"
        self.update_text.hover_item = {"html": f"<b>What's new</b><br><br>{notes}", "width": NOTES_WIDTH}
        self.update_now.show()
        self.update_later.show()
        self.update_close.hide()
        self.update_progress.hide()
        self.update_bar.show()

    def hide_update_bar(self):
        self.update_bar.hide()

    def poll_update_progress(self):
        self.update_progress.setValue(self.download_value)
        self.update_text.setText(f"Downloading update... {self.download_value}%")

    def download_update(self):
        update = self.pending_update
        if not update or self.updating:
            return
        self.updating = True
        self.update_now.hide()
        self.update_later.hide()
        self.update_text.setText("Downloading update... 0%")
        self.update_progress.setValue(0)
        self.update_progress.show()
        self.download_poll.start(100)
        def work():
            return updater.download_update(update, lambda value: setattr(self, "download_value", value))
        def finished(result, error):
            self.download_poll.stop()
            if error:
                self.update_failed()
                return
            self.update_progress.setValue(100)
            self.update_text.setText("Restarting...")
            # head builder runs from the install folder: stop it so the swap isn't blocked
            if self.head_builder and self.head_builder.poll() is None:
                self.head_builder.kill()
            QTimer.singleShot(300, lambda: self.install_update(update))   # let "Restarting..." paint first
        self.background(work, finished)

    def install_update(self, update):
        try:
            updater.install_and_restart(update)
        except Exception:
            self.update_failed()

    def update_failed(self):
        self.updating = False
        self.update_text.setText("Update failed. Try again later.")
        self.update_progress.hide()
        self.update_close.show()

    def update_data(self):
        # newer recipe files, once a day in the background; used from the next start
        def done(result, error):
            pass
        self.background(update_data_files, done)

    def load_mayor(self):
        if self.mayor_loading:
            return
        self.mayor_loading = True

        def loaded(result, error):
            self.mayor_loading = False
            if result:
                self.mayor = result
                self.mayor_loaded = time.time()
                self.mayor_retry.stop()
                self.show_mayor()
                self.mayor_timer.start(MINUTE_MS)
            else:
                self.mayor_retry.start(10 * MINUTE_MS)     # try again later
        self.background(load_mayor, loaded)

    def show_mayor(self):
        # "Mayor Cole · 4d 14h" with the perks in a hover box
        def perk(name, text):
            # "Name: text" over a few lines so the box stays narrow, name in bold
            parts = [escape(part) for part in textwrap.wrap(f"{name}: {text}", 60)]
            parts[0] = parts[0].replace(escape(name) + ":", f"<b>{escape(name)}</b>:", 1)
            return "<br>&nbsp;&nbsp;".join(parts)

        left = self.mayor["ends"] - time.time()
        if left <= 0:
            self.mayor_timer.stop()
            self.mayor_label.setText("New mayor...")
            self.election_label.hide()
            self.mayor_retry.start(MINUTE_MS)
            return
        self.mayor_label.setText(f"Mayor {self.mayor['name']}  ·  {time_left(left)}")
        self.show_head(self.mayor_head, self.mayor["name"])
        lines = [f"<b>Mayor {escape(self.mayor['name'])}</b>"]
        lines += [perk(name, text) for name, text in self.mayor["perks"]]
        minister = self.mayor["minister"]
        if minister:
            name, text = minister["perk"]
            lines += ["", f"<b>Minister {escape(minister['name'])}</b>", perk(name, text)]
        lines += ["", "Leaves " + time.strftime("%a %d %b, %H:%M", time.localtime(self.mayor["ends"]))]
        self.mayor_label.hover_item = {"html": "<br>".join(lines)}
        self.mayor_label.show()
        self.show_election()

    def show_head(self, holder, name):
        # mayor's face next to their name; skin from item_skins.json, hidden when NEU has none
        if holder.head_name == name:
            return
        holder.head_name = name
        skin = None
        for item_id in get_head_ids(name):
            skin = skin or get_skin_url(item_id)
        if not skin:
            holder.hide()
            return
        def loaded(image, error):
            if image is None or holder.head_name != name:
                return
            ratio = holder.devicePixelRatioF()
            picture = pix(image).scaled(round(MAYOR_HEAD * ratio), round(MAYOR_HEAD * ratio))
            picture.setDevicePixelRatio(ratio)
            holder.setPixmap(picture)
            holder.show()
        # wait=True: draws from the real skin, not a blank that fills in later
        self.background(lambda: self.textures.make_head_icon(skin, wait=True, size=HEAD_ICON_SIZE), loaded)

    def show_reset(self):
        # "Daily reset · 3h 12m": midnight US Eastern, when Hypixel's day rolls over
        reset = get_next_daily_reset()
        self.reset_label.setText(f"Daily reset  ·  {time_left(reset - time.time())}")
        lines = ["<b>Daily reset</b>",
                 "Hypixel's day rolls over at midnight US Eastern time",
                 "(the game servers' clock, moves an hour with US summer time).",
                 "That's " + time.strftime("%H:%M on %a %d %b", time.localtime(reset)) + " your time.",
                 "",
                 "Fetchur's wanted item changes then."]
        self.reset_label.hover_item = {"html": "<br>".join(lines)}

    def show_election(self):
        # "Election: Aatrox 62%" with every candidate's votes and perks in a hover box
        election = self.mayor.get("election")
        if not election or not election["candidates"]:
            self.election_label.hide()
            return
        stale = time.time() - self.mayor_loaded > FRESH_FOR["election"]
        if stale and not self.mayor_loading and not self.mayor_retry.isActive():
            self.load_mayor()                # fresh vote counts
        leader = election["candidates"][0]
        self.election_label.setText(f"Election: {leader['name']} {leader['share']:.0%}")
        self.show_head(self.election_head, leader["name"])
        lines = [f"<b>Election, year {election['year']}</b>"]
        for place, candidate in enumerate(election["candidates"], 1):
            lines.append(f"{place}. <b>{escape(candidate['name'])}</b>  {candidate['votes']:,} votes  ({candidate['share']:.1%})")
            for name, minister in candidate["perks"]:
                lines.append("&nbsp;&nbsp;&nbsp;" + escape(name) + ("  (if minister)" if minister else ""))
        lines += ["", "Winner takes over " + time.strftime("%a %d %b, %H:%M", time.localtime(self.mayor["ends"])),
                  "Second place becomes minister with their \"if minister\" perk"]
        self.election_label.hover_item = {"html": "<br>".join(lines)}
        self.election_label.show()
