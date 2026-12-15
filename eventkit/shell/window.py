"""The one top-level window: a navigation rail on the left, and a home screen
plus one page per tool on the right.

Tool pages are created the first time they are opened, so starting the app
stays quick and a tool that fails to load can't take the others down."""

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QStackedWidget,
                               QToolButton, QVBoxLayout, QWidget)

from .. import paths
from ..prefs import save_prefs
from ..ui import icons, theme
from ..ui.app_icon import make_app_icon
from .home import HomePage

TOOL_NAMES = {"certificates": "Certificates", "watermark": "Photo Watermark"}
PAGES = (("home", "Home", "mdi6.home-outline", "Ctrl+1"),
         ("certificates", "Certificates", "mdi6.certificate-outline", "Ctrl+2"),
         ("watermark", "Watermark", "mdi6.image-frame", "Ctrl+3"))


def _make_tool(key):
    if key == "certificates":
        from ..certificates.ui.window import CertificatesWindow
        return CertificatesWindow()
    if key == "watermark":
        from ..watermark.ui.window import WatermarkWindow
        return WatermarkWindow()
    raise KeyError(key)


def _rail_button(text, icon_name, tip, checkable=True):
    b = QToolButton()
    b.setObjectName("railButton")
    b.setText(text)
    b.setToolTip(tip)
    b.setCheckable(checkable)
    b.setCursor(Qt.PointingHandCursor)
    b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
    b.setIconSize(QSize(22, 22))
    b.setFixedWidth(72)
    icons.bind(b, icon_name, on_accent=True)
    return b


class NavRail(QWidget):
    """Slim vertical bar: page buttons on top, dark mode and data folder at the bottom."""

    def __init__(self, on_page):
        super().__init__()
        self.setObjectName("rail")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedWidth(88)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 14, 8, 12)
        lay.setSpacing(6)

        logo = QLabel()
        logo.setObjectName("railLogo")
        logo.setPixmap(make_app_icon().pixmap(QSize(34, 34)))
        logo.setAlignment(Qt.AlignCenter)
        logo.setToolTip(paths.APP_TITLE)
        lay.addWidget(logo)
        lay.addSpacing(14)

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons = {}
        for key, text, icon_name, shortcut in PAGES:
            b = _rail_button(text, icon_name, "%s (%s)" % (TOOL_NAMES.get(key, text), shortcut))
            b.clicked.connect(lambda _=False, k=key: on_page(k))
            self.group.addButton(b)
            self.buttons[key] = b
            lay.addWidget(b, 0, Qt.AlignHCenter)
        lay.addStretch(1)

        self.dark = _rail_button("Dark", "mdi6.weather-night", "Dark mode")
        self.dark.setChecked(theme.is_dark())
        self.dark.toggled.connect(theme.set_dark)
        lay.addWidget(self.dark, 0, Qt.AlignHCenter)
        data = _rail_button("Data", "mdi6.folder-open-outline",
                            "Open the data folder\n%s" % paths.user_data_dir(), checkable=False)
        data.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(paths.user_data_dir())))
        lay.addWidget(data, 0, Qt.AlignHCenter)

        theme.hub().changed.connect(self._on_theme)

    def select(self, key):
        b = self.buttons.get(key)
        if b and not b.isChecked():
            b.setChecked(True)

    def _on_theme(self, _c):
        self.dark.blockSignals(True)
        self.dark.setChecked(theme.is_dark())
        self.dark.blockSignals(False)


class AppWindow(QMainWindow):
    def __init__(self, prefs):
        super().__init__()
        self.prefs = prefs
        self.tools = {}
        self.stack = QStackedWidget()
        self.home = HomePage(prefs)
        self.home.open_tool.connect(self.open_tool)
        self.stack.addWidget(self.home)
        self.rail = NavRail(self.show_page)

        central = QWidget()
        h = QHBoxLayout(central)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(self.rail)
        h.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        for key, _t, _i, shortcut in PAGES:
            sc = QShortcut(QKeySequence(shortcut), self)
            sc.setContext(Qt.ApplicationShortcut)
            sc.activated.connect(lambda k=key: self.show_page(k))

        self.resize(1440, 880)
        self.setMinimumSize(1100, 680)
        self.stack.currentChanged.connect(lambda _i: self._sync())
        theme.hub().changed.connect(self._on_theme)
        self._sync()

    def show_page(self, key):
        if key == "home":
            self.go_home()
        else:
            self.open_tool(key)

    def open_tool(self, key):
        page = self.tools.get(key)
        if page is None:
            try:
                page = _make_tool(key)
            except Exception as e:  # show it instead of crashing the whole app
                QMessageBox.critical(self, "Couldn't open %s" % TOOL_NAMES.get(key, key), str(e))
                self._sync()
                return
            page.home_requested.connect(self.go_home)
            page.windowTitleChanged.connect(lambda _t: self._sync())
            self.tools[key] = page
            self.stack.addWidget(page)
        self.stack.setCurrentWidget(page)
        self.prefs["last_tool"] = key
        save_prefs(self.prefs)

    def go_home(self):
        self.stack.setCurrentWidget(self.home)

    def _current_key(self):
        page = self.stack.currentWidget()
        if page is self.home:
            return "home"
        return next((k for k, p in self.tools.items() if p is page), "home")

    def _sync(self):
        key = self._current_key()
        self.rail.select(key)
        page = self.stack.currentWidget()
        if key == "home":
            self.setWindowTitle(paths.APP_TITLE)
        else:
            self.setWindowTitle("%s — %s" % (page.windowTitle(), paths.APP_TITLE))

    def _on_theme(self, _c):
        self.prefs["dark"] = theme.is_dark()
        save_prefs(self.prefs)

    def closeEvent(self, e):
        busy = [TOOL_NAMES[k] for k, page in self.tools.items() if page.is_busy()]
        if busy:
            r = QMessageBox.question(self, "Still working",
                                     "%s is still running. Stop it and quit?" % " and ".join(busy),
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                e.ignore()
                return
        for page in self.tools.values():
            page.shutdown()
        e.accept()
