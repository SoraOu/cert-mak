"""Where things live: the app folder, bundled resources, and per-user data.

User data (settings, imported templates and fonts) goes in the user's AppData
folder so the app works when installed somewhere read-only (e.g. Program Files).
Templates and fonts are also searched next to the app, so files dropped beside
the old script keep working.
"""

import os
import shutil
import sys

APP_ID = "CertificateMaker"
APP_TITLE = "Certificate Maker"


def app_dir():
    """Folder of the .exe when frozen, else the project root."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def bundle_dir():
    """PyInstaller's unpack folder (one-file builds); same as app_dir otherwise."""
    return getattr(sys, "_MEIPASS", app_dir())


def user_data_dir():
    try:
        from platformdirs import user_data_dir as _ud
        d = _ud(APP_ID, appauthor=False)
    except Exception:
        d = os.path.join(os.path.expanduser("~"), ".certificate_maker")
    os.makedirs(d, exist_ok=True)
    return d


def user_dir(kind):
    """Per-user 'templates' or 'fonts' folder (created on demand)."""
    d = os.path.join(user_data_dir(), kind)
    os.makedirs(d, exist_ok=True)
    return d


def ensure_user_folders():
    user_dir("templates")
    user_dir("fonts")


def settings_file():
    return os.path.join(user_data_dir(), "settings.json")


def legacy_settings_file():
    """settings file written by the old single-file script, next to it"""
    return os.path.join(app_dir(), "certificate_settings.json")


def search_dirs(kind):
    """Folders searched for templates/fonts, highest priority first."""
    cands = [os.path.join(user_data_dir(), kind), os.path.join(app_dir(), kind),
             os.path.join(bundle_dir(), kind), user_data_dir(), app_dir(), bundle_dir()]
    out = []
    for d in cands:
        if d not in out and os.path.isdir(d):
            out.append(d)
    return out


def resolve_file(p, kind):
    """Saved value -> real file: an absolute path, or a name found in search_dirs(kind)."""
    if not p:
        return None
    if os.path.isabs(p):
        return p if os.path.exists(p) else None
    for d in search_dirs(kind):
        f = os.path.join(d, p)
        if os.path.exists(f):
            return f
    return None


def import_file(src, kind):
    """Copy a file into the user's templates/fonts folder; returns the stored file name."""
    dest_dir = user_dir(kind)
    name = os.path.basename(src)
    stem, ext = os.path.splitext(name)
    dest = os.path.join(dest_dir, name)
    n = 2
    while os.path.exists(dest) and not _same_file(src, dest):
        dest = os.path.join(dest_dir, "%s_%d%s" % (stem, n, ext))
        n += 1
    if not os.path.exists(dest):
        shutil.copy2(src, dest)
    return os.path.basename(dest)


def _same_file(a, b):
    try:
        return os.path.samefile(a, b) or (os.path.getsize(a) == os.path.getsize(b)
                                          and open(a, "rb").read() == open(b, "rb").read())
    except OSError:
        return False
