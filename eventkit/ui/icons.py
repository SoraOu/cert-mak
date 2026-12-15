"""Icons from qtawesome (Material Design Icons) that re-color with the theme.
If qtawesome isn't installed the app still works, just without icons."""

from PySide6.QtGui import QIcon

try:
    import qtawesome as qta
except Exception:  # pragma: no cover
    qta = None

_color = "#4b5563"
_bound = []  # (object with setIcon, icon name)


def icon(name):
    if qta is None or not name:
        return QIcon()
    try:
        return qta.icon(name, color=_color)
    except Exception:
        return QIcon()


def bind(obj, name):
    """Give `obj` (QAction / button) an icon that follows the theme color."""
    _bound.append((obj, name))
    obj.setIcon(icon(name))


def set_color(color):
    global _color
    _color = color
    for obj, name in list(_bound):
        try:
            obj.setIcon(icon(name))
        except RuntimeError:  # underlying Qt object already deleted
            _bound.remove((obj, name))
