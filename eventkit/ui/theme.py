"""Light / dark theme (Fusion style + palette + a little stylesheet).

The theme is app-wide: call set_dark() and every tool hears about it through
hub().changed, so panels that paint their own colors can follow along."""

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from . import icons

ACCENT = "#0F766E"   # teal-700: white text on it passes WCAG AA

LIGHT = dict(window="#f3f6f5", panel="#ffffff", base="#ffffff", text="#16201f", muted="#5f6d6b",
             border="#dce3e1", hover="#ebf1ef", canvas="#e1e7e5", icon="#4a5755", accent=ACCENT,
             accent_hover="#115E59", accent_fg="#ffffff", accent_soft="#d4f1ec", accent_text="#0F766E",
             btn="#ffffff", rail="#ffffff", warn_bg="#fff4d6", warn_fg="#5c4712", warn_border="#efd58a")
DARK = dict(window="#111716", panel="#182120", base="#141b1a", text="#e3ebe9", muted="#8d9b99",
            border="#283432", hover="#212c2a", canvas="#1c2524", icon="#a9b8b5", accent="#2DD4BF",
            accent_hover="#5EEAD4", accent_fg="#042f2b", accent_soft="#163b37", accent_text="#5EEAD4",
            btn="#1e2827", rail="#141b1a", warn_bg="#3a3115", warn_fg="#f3dc9b", warn_border="#5c4c1d")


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
    p.setColor(QPalette.HighlightedText, q(c["accent_fg"]))
    p.setColor(QPalette.Link, q(c["accent_text"]))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, q(c["muted"]))
    return p


def _qss(c):
    return """
    QMainWindow::separator { background: %(border)s; width: 1px; height: 1px; }
    QSplitter::handle { background: transparent; }
    QSplitter::handle:horizontal { width: 6px; }
    QSplitter::handle:vertical { height: 6px; }
    QSplitter::handle:hover { background: %(accent_soft)s; }
    QToolTip { background: %(panel)s; color: %(text)s; border: 1px solid %(border)s; padding: 5px 8px;
               border-radius: 6px; }

    QMenuBar { background: %(panel)s; padding: 3px 6px; border-bottom: 1px solid %(border)s; }
    QMenuBar::item { padding: 5px 10px; border-radius: 6px; background: transparent; }
    QMenuBar::item:selected { background: %(hover)s; }
    QMenu { background: %(panel)s; border: 1px solid %(border)s; border-radius: 8px; padding: 5px; }
    QMenu::item { padding: 7px 24px 7px 12px; border-radius: 6px; }
    QMenu::item:selected { background: %(accent_soft)s; color: %(text)s; }
    QMenu::item:disabled { color: %(muted)s; }
    QMenu::separator { height: 1px; background: %(border)s; margin: 5px 8px; }

    QToolBar { background: %(panel)s; border: 0; border-bottom: 1px solid %(border)s;
               spacing: 6px; padding: 6px 10px; }
    QToolBar::separator { background: %(border)s; width: 1px; margin: 6px 6px; }
    QToolButton { border: 0; border-radius: 8px; padding: 6px 10px; background: transparent; }
    QToolButton:hover { background: %(hover)s; }
    QToolButton:pressed { background: %(accent_soft)s; }
    QToolButton:checked { background: %(accent_soft)s; color: %(accent_text)s; }
    QToolButton:disabled { color: %(muted)s; }
    QToolButton#primaryTool { background: %(accent)s; color: %(accent_fg)s; font-weight: 600; padding: 6px 14px; }
    QToolButton#primaryTool:hover { background: %(accent_hover)s; }
    QToolButton#primaryTool:disabled { background: %(hover)s; color: %(muted)s; }

    QWidget#rail { background: %(rail)s; border-right: 1px solid %(border)s; }
    QToolButton#railButton { border-radius: 10px; padding: 8px 2px 7px 2px; color: %(muted)s;
                             font-size: 11px; font-weight: 600; qproperty-iconSize: 22px 22px; }
    QToolButton#railButton:hover { background: %(hover)s; color: %(text)s; }
    QToolButton#railButton:checked { background: %(accent_soft)s; color: %(accent_text)s; }
    QLabel#railLogo { background: transparent; }

    QDockWidget { font-weight: 600; }
    QDockWidget::title { background: %(panel)s; padding: 10px 12px; border-bottom: 1px solid %(border)s; }
    QDockWidget::close-button, QDockWidget::float-button { border: 0; border-radius: 4px; padding: 2px; }
    QDockWidget::close-button:hover, QDockWidget::float-button:hover { background: %(hover)s; }

    QTabWidget::pane { border: 0; border-top: 1px solid %(border)s; background: %(window)s; }
    QTabBar { background: %(panel)s; }
    QTabBar::tab { padding: 10px 13px; border: 0; border-bottom: 2px solid transparent; color: %(muted)s; }
    QTabBar::tab:hover { color: %(text)s; }
    QTabBar::tab:selected { color: %(text)s; border-bottom: 2px solid %(accent)s; font-weight: 600; }

    QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {
        background: %(base)s; border: 1px solid %(border)s; border-radius: 8px;
        padding: 6px 9px; selection-background-color: %(accent)s; selection-color: %(accent_fg)s; }
    QLineEdit:hover, QPlainTextEdit:hover, QTextEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover,
    QComboBox:hover { border-color: %(muted)s; }
    QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus,
    QComboBox:focus { border: 1px solid %(accent)s; }
    QLineEdit:disabled, QPlainTextEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled,
    QComboBox:disabled { color: %(muted)s; background: %(window)s; }

    QComboBox { padding-right: 28px; }
    QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: center right; width: 26px;
                           border: 0; }
    QComboBox::down-arrow { image: url(%(down_svg)s); width: 12px; height: 12px; margin-right: 8px; }
    QComboBox QAbstractItemView { background: %(panel)s; border: 1px solid %(border)s; border-radius: 8px;
                                  padding: 4px; outline: 0; selection-background-color: %(accent_soft)s;
                                  selection-color: %(text)s; }
    QComboBox QAbstractItemView::item { min-height: 28px; padding: 0 8px; border-radius: 6px; }

    QSpinBox, QDoubleSpinBox { padding-right: 22px; }
    QSpinBox::up-button, QDoubleSpinBox::up-button { subcontrol-origin: border; subcontrol-position: top right;
        width: 20px; border: 0; border-left: 1px solid %(border)s; border-top-right-radius: 8px; }
    QSpinBox::down-button, QDoubleSpinBox::down-button { subcontrol-origin: border;
        subcontrol-position: bottom right; width: 20px; border: 0; border-left: 1px solid %(border)s;
        border-bottom-right-radius: 8px; }
    QSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::up-button:hover,
    QDoubleSpinBox::down-button:hover { background: %(hover)s; }
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image: url(%(up_svg)s); width: 10px; height: 10px; }
    QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image: url(%(down_svg)s); width: 10px; height: 10px; }

    QCheckBox, QRadioButton { spacing: 8px; background: transparent; }
    QCheckBox::indicator, QRadioButton::indicator { width: 16px; height: 16px; border: 1px solid %(muted)s;
                                                    background: %(base)s; }
    QCheckBox::indicator { border-radius: 4px; }
    QRadioButton::indicator { border-radius: 9px; }
    QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: %(accent)s; }
    QCheckBox::indicator:checked { background: %(accent)s; border-color: %(accent)s;
                                   image: url(%(check_svg)s); }
    QRadioButton::indicator:checked { background: %(base)s; border: 5px solid %(accent)s; width: 8px;
                                      height: 8px; }
    QCheckBox:disabled, QRadioButton:disabled { color: %(muted)s; }

    QPushButton { background: %(btn)s; border: 1px solid %(border)s; border-radius: 8px; padding: 7px 14px; }
    QPushButton:hover { background: %(hover)s; border-color: %(muted)s; }
    QPushButton:pressed { background: %(accent_soft)s; }
    QPushButton:disabled { color: %(muted)s; background: %(window)s; border-color: %(border)s; }
    QPushButton:flat { border: 0; background: transparent; }
    QPushButton:flat:hover { background: %(hover)s; }
    QPushButton#primary { background: %(accent)s; color: %(accent_fg)s; border: 1px solid %(accent)s;
                          font-weight: 600; padding: 7px 18px; }
    QPushButton#primary:hover { background: %(accent_hover)s; border-color: %(accent_hover)s; }
    QPushButton#primary:pressed { background: %(accent)s; }
    QPushButton#primary:disabled { background: %(hover)s; color: %(muted)s; border-color: %(border)s; }
    QPushButton#link { border: 0; background: transparent; color: %(accent_text)s; font-weight: 600;
                       padding: 4px 6px; text-align: left; }
    QPushButton#link:hover { text-decoration: underline; }

    QListWidget { background: %(base)s; border: 1px solid %(border)s; border-radius: 10px;
                  padding: 4px; outline: 0; }
    QListWidget::item { padding: 8px 10px; border-radius: 6px; }
    QListWidget::item:hover { background: %(hover)s; }
    QListWidget::item:selected { background: %(accent_soft)s; color: %(accent_text)s; font-weight: 600; }

    QTableView { background: %(base)s; border: 1px solid %(border)s; border-radius: 10px;
                 gridline-color: %(border)s; selection-background-color: %(accent_soft)s;
                 selection-color: %(text)s; outline: 0; }
    QTableView::item { padding: 2px 6px; }
    QHeaderView { background: transparent; }
    QHeaderView::section { background: %(panel)s; color: %(muted)s; border: 0; border-right: 1px solid %(border)s;
                           border-bottom: 1px solid %(border)s; padding: 6px 8px; font-weight: 600; }
    QTableCornerButton::section { background: %(panel)s; border: 0; border-bottom: 1px solid %(border)s; }

    QGroupBox { border: 1px solid %(border)s; border-radius: 10px; margin-top: 12px; padding: 12px 10px 8px 10px; }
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
    QProgressBar { border: 0; border-radius: 4px; text-align: center; max-height: 8px; min-height: 8px;
                   background: %(hover)s; color: transparent; }
    QProgressBar::chunk { background: %(accent)s; border-radius: 4px; }

    QLabel#section { color: %(muted)s; font-size: 11px; font-weight: 700; letter-spacing: 1px; }
    QLabel#muted { color: %(muted)s; }
    QLabel#navname { font-weight: 600; }
    QLabel#fieldLabel { font-weight: 600; }
    QWidget#navbar { background: %(panel)s; border-bottom: 1px solid %(border)s; }

    QFrame#card { background: %(panel)s; border: 1px solid %(border)s; border-radius: 12px; }
    QFrame#card QLabel { background: transparent; }
    QLabel#cardTitle { font-size: 14px; font-weight: 700; }
    QFrame#card QLabel#stepNum { background: %(accent_soft)s; color: %(accent_text)s; border-radius: 12px;
                     font-weight: 700; min-width: 24px; max-width: 24px; min-height: 24px; max-height: 24px; }
    QWidget#actionBar { background: %(panel)s; border-top: 1px solid %(border)s; }

    QWidget#home { background: %(window)s; }
    QLabel#hometitle { font-size: 28px; font-weight: 700; }
    QLabel#homesub { color: %(muted)s; font-size: 14px; }
    QPushButton#tile { background: %(panel)s; border: 1px solid %(border)s; border-radius: 16px;
                       padding: 0; text-align: left; }
    QPushButton#tile:hover { border: 1px solid %(accent)s; }
    QPushButton#tile:pressed { background: %(hover)s; }
    QLabel#tileIcon { background: %(accent_soft)s; border-radius: 14px; }
    QLabel#tiletitle { font-size: 18px; font-weight: 700; background: transparent; }
    QLabel#tiletext { color: %(muted)s; background: transparent; }
    QLabel#tilebullet { background: transparent; }
    QLabel#tileopen { color: %(accent_text)s; font-weight: 700; background: transparent; }
    QLabel#tilekey { color: %(muted)s; background: transparent; }
    QLabel#badge { background: %(accent_soft)s; color: %(accent_text)s; border-radius: 9px; padding: 2px 9px;
                   font-size: 11px; font-weight: 700; }
    QFrame#stat { background: %(panel)s; border: 1px solid %(border)s; border-radius: 12px; }
    QFrame#stat QLabel { background: transparent; }
    QLabel#statValue { font-size: 22px; font-weight: 700; }
    QLabel#statLabel { color: %(muted)s; }

    QPlainTextEdit#log { font-family: Consolas, "Courier New", monospace; font-size: 12px; background: %(window)s; }
    QLabel#banner { background: %(warn_bg)s; color: %(warn_fg)s; border: 1px solid %(warn_border)s;
                    border-radius: 8px; padding: 8px 11px; }
    """ % dict(c, check_svg=_svg("check", "M3.5 8.2l3 3 6-6.4", c["accent_fg"]),
               down_svg=_svg("down", "M4 6.5l4 4 4-4", c["muted"]),
               up_svg=_svg("up", "M4 9.5l4-4 4 4", c["muted"]))


_SVG_PATHS = {}


def _svg(name, path_d, color):
    """A small stroked SVG (tick / chevron) for the stylesheet, written once per color
    into the temp folder, since Qt stylesheets can only load images from files."""
    import os
    import tempfile
    path = os.path.join(tempfile.gettempdir(), "eventkit_%s_%s.svg" % (name, color.strip("#")))
    if path not in _SVG_PATHS:
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">'
                        '<path d="%s" fill="none" stroke="%s" stroke-width="2" '
                        'stroke-linecap="round" stroke-linejoin="round"/></svg>' % (path_d, color))
        except OSError:
            return ""
        _SVG_PATHS[path] = True
    return path.replace("\\", "/")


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
    icons.set_color(c["icon"], c["accent_text"])
    hub().changed.emit(c)
    return c
