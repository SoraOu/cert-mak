"""The one top-level window: a home screen plus one page per tool.

Tool pages are created the first time they are opened, so starting the app
stays quick and a tool that fails to load can't take the others down."""

from PySide6.QtWidgets import QMainWindow, QMessageBox, QStackedWidget

from .. import paths
from ..prefs import save_prefs
from ..ui import theme
from .home import HomePage

TOOL_NAMES = {"certificates": "Certificates", "watermark": "Photo Watermark"}


def _make_tool(key):
    if key == "certificates":
        from ..certificates.ui.window import CertificatesWindow
        return CertificatesWindow()
    if key == "watermark":
        from ..watermark.ui.window import WatermarkWindow
        return WatermarkWindow()
    raise KeyError(key)


class AppWindow(QMainWindow):
    def __init__(self, prefs):
        super().__init__()
        self.prefs = prefs
        self.tools = {}
        self.stack = QStackedWidget()
        self.home = HomePage()
        self.home.open_tool.connect(self.open_tool)
        self.stack.addWidget(self.home)
        self.setCentralWidget(self.stack)
        self.resize(1440, 880)
        self.setMinimumSize(1020, 660)
        self.stack.currentChanged.connect(lambda _i: self._sync_title())
        theme.hub().changed.connect(self._on_theme)
        self._sync_title()

    def open_tool(self, key):
        page = self.tools.get(key)
        if page is None:
            try:
                page = _make_tool(key)
            except Exception as e:  # show it instead of crashing the whole app
                QMessageBox.critical(self, "Couldn't open %s" % TOOL_NAMES.get(key, key), str(e))
                return
            page.home_requested.connect(self.go_home)
            page.windowTitleChanged.connect(lambda _t: self._sync_title())
            self.tools[key] = page
            self.stack.addWidget(page)
        self.stack.setCurrentWidget(page)
        self.prefs["last_tool"] = key
        save_prefs(self.prefs)

    def go_home(self):
        self.stack.setCurrentWidget(self.home)

    def _sync_title(self):
        page = self.stack.currentWidget()
        if page is self.home:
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
