"""Home screen: a short dashboard with one big card per tool and a few live counts."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout,
                               QWidget)

from .. import __version__, paths
from ..ui import icons, theme
from ..ui.widgets import scrolled, section_label

TOOLS = {
    "certificates": dict(
        icon="mdi6.certificate-outline", title="Certificates", key="Ctrl+2",
        text="Bulk certificates from a PDF template and a list of names.",
        bullets=("Paste names from Excel or import .csv / .xlsx",
                 "Per-person training, dates and venue",
                 "One combined PDF, or one PDF per person")),
    "watermark": dict(
        icon="mdi6.image-frame", title="Photo Watermark", key="Ctrl+3",
        text="An office header and the event banner on a whole folder of photos.",
        bullets=("Profiles with landscape and portrait artwork",
                 "Several captions that shrink to fit",
                 "Originals are never changed")),
}


def _plain(widget):
    """Child labels must not eat clicks meant for the card."""
    widget.setAttribute(Qt.WA_TransparentForMouseEvents)
    return widget


class Tile(QPushButton):
    def __init__(self, icon_name, title, text, bullets, key):
        super().__init__()
        self.setObjectName("tile")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(360, 290)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip("Open %s (%s)" % (title, key))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 24, 26, 22)
        lay.setSpacing(10)

        top = QHBoxLayout()
        self.icon_label = _plain(QLabel())
        self.icon_label.setObjectName("tileIcon")
        self.icon_label.setFixedSize(56, 56)
        self.icon_label.setAlignment(Qt.AlignCenter)
        self._icon_name = icon_name
        top.addWidget(self.icon_label)
        top.addStretch(1)
        self.badge = _plain(QLabel("Last used"))
        self.badge.setObjectName("badge")
        self.badge.hide()
        top.addWidget(self.badge, 0, Qt.AlignTop)
        lay.addLayout(top)
        lay.addSpacing(4)

        t = _plain(QLabel(title))
        t.setObjectName("tiletitle")
        lay.addWidget(t)
        d = _plain(QLabel(text))
        d.setObjectName("tiletext")
        d.setWordWrap(True)
        lay.addWidget(d)
        lay.addSpacing(2)
        for b in bullets:
            row = QHBoxLayout()
            row.setSpacing(8)
            tick = _plain(QLabel())
            tick.setFixedSize(16, 16)
            row.addWidget(tick, 0, Qt.AlignTop)
            lab = _plain(QLabel(b))
            lab.setObjectName("tilebullet")
            lab.setWordWrap(True)
            row.addWidget(lab, 1)
            lay.addLayout(row)
            tick.setProperty("tick", True)
        lay.addStretch(1)

        foot = QHBoxLayout()
        go = _plain(QLabel("Open  →"))
        go.setObjectName("tileopen")
        foot.addWidget(go)
        foot.addStretch(1)
        k = _plain(QLabel(key))
        k.setObjectName("tilekey")
        foot.addWidget(k)
        lay.addLayout(foot)
        self.repaint_icon()

    def repaint_icon(self):
        self.icon_label.setPixmap(icons.icon(self._icon_name, accent=True).pixmap(QSize(30, 30)))
        tick = icons.icon("mdi6.check", accent=True).pixmap(QSize(16, 16))
        for lab in self.findChildren(QLabel):
            if lab.property("tick"):
                lab.setPixmap(tick)


class Stat(QFrame):
    def __init__(self, label):
        super().__init__()
        self.setObjectName("stat")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(2)
        self.value = QLabel("–")
        self.value.setObjectName("statValue")
        lay.addWidget(self.value)
        self.label = QLabel(label)
        self.label.setObjectName("statLabel")
        self.label.setWordWrap(True)
        lay.addWidget(self.label)

    def set(self, value, label=None):
        self.value.setText(str(value))
        if label:
            self.label.setText(label)


class HomePage(QWidget):
    open_tool = Signal(str)   # "certificates" | "watermark"

    def __init__(self, prefs=None):
        super().__init__()
        self.prefs = prefs if prefs is not None else {}
        self.setObjectName("home")
        self.setAttribute(Qt.WA_StyledBackground, True)

        body = QWidget()
        body.setMaximumWidth(1000)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(8, 44, 8, 24)
        lay.setSpacing(0)

        title = QLabel(paths.APP_TITLE)
        title.setObjectName("hometitle")
        lay.addWidget(title)
        lay.addSpacing(4)
        sub = QLabel("Certificates and photo watermarks for your events. What would you like to make?")
        sub.setObjectName("homesub")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        lay.addSpacing(28)

        grid = QGridLayout()
        grid.setSpacing(20)
        self.tiles = {}
        for col, (key, t) in enumerate(TOOLS.items()):
            tile = Tile(t["icon"], t["title"], t["text"], t["bullets"], t["key"])
            tile.clicked.connect(lambda _=False, k=key: self.open_tool.emit(k))
            grid.addWidget(tile, 0, col)
            self.tiles[key] = tile
        lay.addLayout(grid)
        lay.addSpacing(32)

        lay.addWidget(section_label("At a glance"))
        lay.addSpacing(10)
        stats = QHBoxLayout()
        stats.setSpacing(14)
        self.stat_types = Stat("certificate types")
        self.stat_people = Stat("people on the current certificate")
        self.stat_profiles = Stat("watermark profiles")
        for s in (self.stat_types, self.stat_people, self.stat_profiles):
            stats.addWidget(s, 1)
        lay.addLayout(stats)
        lay.addStretch(1)
        lay.addSpacing(24)
        ver = QLabel("Version %s" % __version__)
        ver.setObjectName("muted")
        lay.addWidget(ver)

        centered = QWidget()
        h = QHBoxLayout(centered)
        h.setContentsMargins(40, 0, 40, 0)
        h.addStretch(1)
        h.addWidget(body, 100)
        h.addStretch(1)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrolled(centered))

        theme.hub().changed.connect(self._on_theme)

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()

    def refresh(self):
        """Live counts and the "Last used" badge. Never lets a bad file break the home screen."""
        last = self.prefs.get("last_tool")
        for key, tile in self.tiles.items():
            tile.badge.setVisible(key == last)
        try:
            from ..certificates.settings import load_settings
            certs, people, active, _ui = load_settings()
            self.stat_types.set(len(certs))
            rows = [r for r in people.get(active, {}).get("rows", []) if str(r.get("name", "")).strip()]
            self.stat_people.set(len(rows), "people on “%s”" % active)
        except Exception:
            self.stat_types.set("–")
            self.stat_people.set("–")
        try:
            from ..watermark import core
            self.stat_profiles.set(len(core.list_profiles()))
        except Exception:
            self.stat_profiles.set("–")

    def _on_theme(self, _c):
        for t in self.tiles.values():
            t.repaint_icon()
