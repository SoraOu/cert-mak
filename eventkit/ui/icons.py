"""Icons from qtawesome (Material Design Icons) that re-color with the theme.
If qtawesome isn't installed the app still works, just without icons."""

from PySide6.QtGui import QIcon

try:
    import qtawesome as qta
except Exception:  # pragma: no cover
    qta = None

_color = "#4a5755"
_accent = "#0F766E"
_bound = []  # (object with setIcon, icon name, accent: bool)


def icon(name, accent=False, on_accent=False):
    """accent: the whole icon in the accent color. on_accent: accent only when checked."""
    if qta is None or not name:
        return QIcon()
    try:
        color = _accent if accent else _color
        if on_accent:
            return qta.icon(name, color=color, color_on=_accent, color_on_active=_accent)
        return qta.icon(name, color=color)
    except Exception:
        return QIcon()


def bind(obj, name, accent=False, on_accent=False):
    """Give `obj` (QAction / button) an icon that follows the theme color."""
    _bound.append((obj, name, accent, on_accent))
    obj.setIcon(icon(name, accent, on_accent))


def set_color(color, accent=None):
    global _color, _accent
    _color = color
    if accent:
        _accent = accent
    for entry in list(_bound):
        obj, name, acc, on = entry
        try:
            obj.setIcon(icon(name, acc, on))
        except RuntimeError:  # underlying Qt object already deleted
            _bound.remove(entry)
