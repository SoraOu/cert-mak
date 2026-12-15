"""Home screen: one big tile per tool."""

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QToolButton,
                               QVBoxLayout, QWidget)

from .. import __version__, paths
from ..ui import icons, theme


class Tile(QPushButton):
    def __init__(self, icon_name, title, text):
        super().__init__()
        self.setObjectName("tile")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(340, 200)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.MinimumExpanding)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 22)
        lay.setSpacing(8)
        self.icon_label = QLabel()
        self.icon_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._icon_name = icon_name
        lay.addWidget(self.icon_label)
        t = QLabel(title)
        t.setObjectName("tiletitle")
        t.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay.addWidget(t)
        d = QLabel(text)
        d.setObjectName("tiletext")
        d.setWordWrap(True)
        d.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay.addWidget(d)
        lay.addStretch(1)
        self.repaint_icon()

    def repaint_icon(self):
        self.icon_label.setPixmap(icons.icon(self._icon_name).pixmap(QSize(40, 40)))


class HomePage(QWidget):
    open_tool = Signal(str)   # "certificates" | "watermark"

    def __init__(self):
        super().__init__()
        self.setObjectName("home")
        self.setAttribute(Qt.WA_StyledBackground, True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(40, 20, 40, 24)

        top = QHBoxLayout()
        top.addStretch(1)
        self.dark_btn = QToolButton()
        self.dark_btn.setCheckable(True)
        self.dark_btn.setChecked(theme.is_dark())
        self.dark_btn.setToolTip("Dark mode")
        icons.bind(self.dark_btn, "mdi6.weather-night")
        self.dark_btn.toggled.connect(theme.set_dark)
        top.addWidget(self.dark_btn)
        outer.addLayout(top)
        outer.addStretch(1)

        title = QLabel(paths.APP_TITLE)
        title.setObjectName("hometitle")
        title.setAlignment(Qt.AlignCenter)
        outer.addWidget(title)
        sub = QLabel("What would you like to make?")
        sub.setObjectName("muted")
        sub.setAlignment(Qt.AlignCenter)
        outer.addWidget(sub)
        outer.addSpacing(26)

        grid = QGridLayout()
        grid.setSpacing(20)
        self.tiles = {
            "certificates": Tile("mdi6.certificate-outline", "Certificates",
                                 "Pick a certificate type, add people, preview, and export one combined PDF "
                                 "or one PDF per person."),
            "watermark": Tile("mdi6.image-frame", "Photo Watermark",
                              "Add an office header and the event title banner to a whole folder of event "
                              "photos at once."),
        }
        for col, (key, tile) in enumerate(self.tiles.items()):
            tile.clicked.connect(lambda _=False, k=key: self.open_tool.emit(k))
            grid.addWidget(tile, 0, col)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addLayout(grid)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(2)

        foot = QHBoxLayout()
        ver = QLabel("Version %s" % __version__)
        ver.setObjectName("muted")
        foot.addWidget(ver)
        foot.addStretch(1)
        data = QPushButton("Open data folder")
        data.setFlat(True)
        data.setToolTip(paths.user_data_dir())
        data.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(paths.user_data_dir())))
        foot.addWidget(data)
        outer.addLayout(foot)

        theme.hub().changed.connect(self._on_theme)

    def _on_theme(self, _c):
        for t in self.tiles.values():
            t.repaint_icon()
        self.dark_btn.blockSignals(True)
        self.dark_btn.setChecked(theme.is_dark())
        self.dark_btn.blockSignals(False)
