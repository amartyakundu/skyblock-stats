# Forge, craft and bits price loading
import qt_pages as ui
from PySide6.QtCore import QTimer


class MoneyPages:
    def load_forge_prices(self):
        self.prices("forge", ui.load_forge_prices, self.make_forge_icons)

    def load_market_prices(self):
        self.prices("market", ui.load_market_prices,
                    lambda: self.make_market_icons([e["id"] for e in ui.load_bits_shop()]))

    def prices(self, key, fetch, pictures):
        redraw = self.redraw_forge if key == "forge" else self.redraw_market
        if getattr(self, key+"_loading"):
            redraw()
            return
        setattr(self, key+"_error", None)
        setattr(self, key+"_loading", True)
        redraw()

        def loaded(result, error):
            setattr(self, key+"_loading", False)
            setattr(self, key+"_error", error)
            if result:
                prices, icons = result
                setattr(self, key+"_prices", prices)
                getattr(self, key+"_icons").update(icons)
                if not self.offline:
                    self.late_heads()
            if error:
                self.note.setText(error)
            # say how it went for 4 s, then back to the plain link
            setattr(self, key+"_result", "failed" if error else "done")
            QTimer.singleShot(4000, lambda: (setattr(self, key+"_result", None), redraw()))
            redraw()

        self.background(lambda: (fetch(), pictures()), loaded)

    def redraw_forge(self):
        if self.forge_panel.isVisible():
            self.forge_panel.redraw()

    def redraw_market(self):
        for panel in (self.craft_panel, self.bits_panel):
            if panel.isVisible():
                panel.redraw()
