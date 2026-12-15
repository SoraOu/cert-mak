"""Light / dark theme (Fusion style + palette + a little stylesheet).

The theme is app-wide: call set_dark() and every tool hears about it through
hub().changed, so panels that paint their own colors can follow along."""

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from . import icons

ACCENT = "#3B6FED"

LIGHT = dict(window="#f3f4f7", panel="#ffffff", base="#ffffff", text="#1f2328", muted="#6b7280",
             border="#d9dce3", hover="#e8ebf1", canvas="#d5d8df", icon="#4b5563", accent=ACCENT,
             accent_soft="#dbe6ff", btn="#ffffff")
DARK = dict(window="#1b1e24", panel="#22262d", base="#1f2329", text="#e6e8eb", muted="#8e96a3",
            border="#343a45", hover="#2d333d", canvas="#2a2e36", icon="#b6bdc9", accent="#5b8cff",
            accent_soft="#2c3c66", btn="#2a2f38")


def colors(dark):
    return DARK if dark else LIGHT


def _palette(c):
    p = QPalette()
    q = QColor
    p.setColor(QPalette.Window, q(c["window"]))
    p.setColor(QPalette.WindowText, q(c["text"]))
    p.setColor(QPalette.Base, q(c["base"]))
    p.setColor(QPalette.AlternateBase, q(c["panel"]))
    p.setColor(QPalette.Text, q(c["text"]))
    p.setColor(QPalette.Button, q(c["btn"]))
    p.setColor(QPalette.ButtonText, q(c["text"]))
    p.setColor(QPalette.ToolTipBase, q(c["panel"]))
    p.setColor(QPalette.ToolTipText, q(c["text"]))
    p.setColor(QPalette.PlaceholderText, q(c["muted"]))
    p.setColor(QPalette.Highlight, q(c["accent"]))
    p.setColor(QPalette.HighlightedText, q("#ffffff"))
    p.setColor(QPalette.Link, q(c["accent"]))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, q(c["muted"]))
    return p


def _qss(c):
    return """
    QMainWindow::separator { background: %(border)s; width: 1px; height: 1px; }
    QToolTip { border: 1px solid %(border)s; padding: 4px 6px; }

    QMenuBar { background: %(panel)s; padding: 2px 4px; }
    QMenuBar::item { padding: 5px 10px; border-radius: 6px; background: transparent; }
    QMenuBar::item:selected { background: %(hover)s; }
    QMenu { background: %(panel)s; border: 1px solid %(border)s; padding: 4px; }
    QMenu::item { padding: 6px 22px 6px 12px; border-radius: 5px; }
    QMenu::item:selected { background: %(accent)s; color: white; }
    QMenu::separator { height: 1px; background: %(border)s; margin: 4px 6px; }

    QToolBar { background: %(panel)s; border: 0; border-bottom: 1px solid %(border)s;
               spacing: 4px; padding: 5px 8px; }
    QToolButton { border: 0; border-radius: 6px; padding: 6px 9px; background: transparent; }
    QToolButton:hover { background: %(hover)s; }
    QToolButton:checked { background: %(accent_soft)s; }
    QToolButton:disabled { color: %(muted)s; }

    QDockWidget { font-weight: 600; }
    QDockWidget::title { background: %(panel)s; padding: 9px 12px; border-bottom: 1px solid %(border)s; }

    QTabWidget::pane { border: 0; border-top: 1px solid %(border)s; background: %(window)s; }
    QTabBar { background: %(panel)s; }
    QTabBar::tab { padding: 9px 13px; border: 0; border-bottom: 2px solid transparent; color: %(muted)s; }
    QTabBar::tab:hover { color: %(text)s; }
    QTabBar::tab:selected { color: %(text)s; border-bottom: 2px solid %(accent)s; font-weight: 600; }

    QLineEdit, QPlainTextEdit { background: %(base)s; border: 1px solid %(border)s; border-radius: 6px;
                                padding: 5px 8px; selection-background-color: %(accent)s; }
    QLineEdit:focus, QPlainTextEdit:focus { border: 1px solid %(accent)s; }

    QPushButton { background: %(btn)s; border: 1px solid %(border)s; border-radius: 6px; padding: 6px 12px; }
    QPushButton:hover { background: %(hover)s; }
    QPushButton:pressed { background: %(accent_soft)s; }
    QPushButton:disabled { color: %(muted)s; }
    QPushButton#primary { background: %(accent)s; color: white; border: 0; font-weight: 600; }
    QPushButton#primary:hover { background: %(accent)s; }

    QListWidget { background: %(base)s; border: 1px solid %(border)s; border-radius: 8px;
                  padding: 4px; outline: 0; }
    QListWidget::item { padding: 8px 10px; border-radius: 6px; }
    QListWidget::item:hover { background: %(hover)s; }
    QListWidget::item:selected { background: %(accent)s; color: white; }

    QTableView { background: %(base)s; border: 1px solid %(border)s; border-radius: 8px;
                 gridline-color: %(border)s; selection-background-color: %(accent)s; selection-color: white;
                 outline: 0; }
    QTableView::item { padding: 2px 6px; }
    QHeaderView { background: transparent; }
    QHeaderView::section { background: %(panel)s; color: %(muted)s; border: 0; border-right: 1px solid %(border)s;
                           border-bottom: 1px solid %(border)s; padding: 6px 8px; font-weight: 600; }
    QTableCornerButton::section { background: %(panel)s; border: 0; border-bottom: 1px solid %(border)s; }

    QGroupBox { border: 1px solid %(border)s; border-radius: 8px; margin-top: 12px; padding: 12px 10px 8px 10px; }
    QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; color: %(muted)s; }

    QScrollArea { background: transparent; border: 0; }
    QScrollArea > QWidget > QWidget { background: transparent; }
    QScrollBar:vertical { background: transparent; width: 11px; margin: 2px; }
    QScrollBar::handle:vertical { background: %(border)s; border-radius: 4px; min-height: 28px; }
    QScrollBar::handle:vertical:hover { background: %(muted)s; }
    QScrollBar:horizontal { background: transparent; height: 11px; margin: 2px; }
    QScrollBar::handle:horizontal { background: %(border)s; border-radius: 4px; min-width: 28px; }
    QScrollBar::handle:horizontal:hover { background: %(muted)s; }
    QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
    QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

    QStatusBar { background: %(panel)s; border-top: 1px solid %(border)s; }
    QStatusBar::item { border: 0; }
    QProgressBar { border: 1px solid %(border)s; border-radius: 5px; text-align: center; height: 14px;
                   background: %(base)s; }
    QProgressBar::chunk { background: %(accent)s; border-radius: 4px; }

    QLabel#section { color: %(muted)s; font-size: 11px; font-weight: 700; letter-spacing: 1px; }
    QLabel#muted { color: %(muted)s; }
    QLabel#navname { font-weight: 600; }
    QWidget#navbar { background: %(panel)s; border-bottom: 1px solid %(border)s; }

    QWidget#home { background: %(window)s; }
    QLabel#hometitle { font-size: 26px; font-weight: 700; }
    QPushButton#tile { background: %(panel)s; border: 1px solid %(border)s; border-radius: 14px;
                       padding: 22px; text-align: left; }
    QPushButton#tile:hover { border: 1px solid %(accent)s; background: %(hover)s; }
    QLabel#tiletitle { font-size: 17px; font-weight: 700; background: transparent; }
    QLabel#tiletext { color: %(muted)s; background: transparent; }
    QPlainTextEdit#log { font-family: Consolas, "Courier New", monospace; font-size: 12px; }
    QLabel#banner { background: #fff3cd; color: #5c4a1a; border: 1px solid #f0d98c; border-radius: 6px;
                    padding: 7px 10px; }
    """ % c


def apply(app: QApplication, dark: bool):
    c = colors(dark)
    app.setStyle("Fusion")
    app.setPalette(_palette(c))
    app.setStyleSheet(_qss(c))
    return c


class _Hub(QObject):
    changed = Signal(dict)   # the new color dict


_hub = None
_dark = False


def hub():
    global _hub
    if _hub is None:
        _hub = _Hub()
    return _hub


def is_dark():
    return _dark


def current():
    return colors(_dark)


def set_dark(on):
    """Apply light/dark to the whole app and tell every listener."""
    global _dark
    _dark = bool(on)
    c = apply(QApplication.instance(), _dark)
    icons.set_color(c["icon"])
    hub().changed.emit(c)
    return c
