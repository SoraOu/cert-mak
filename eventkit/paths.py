"""Where things live: the app folder, bundled resources, and per-user data.

User data (settings, imported templates and fonts, watermark profiles) goes in
the user's AppData folder so the app works when installed somewhere read-only
(e.g. Program Files). Templates and fonts are also searched next to the app, so
files dropped beside the old script keep working.

The app used to be "Certificate Maker" with its own AppData folder; on first
launch that folder's contents are copied into the new one (the old folder is
left untouched).
"""

import os
import shutil
import sys

APP_ID = "EventToolkit"
APP_TITLE = "Event Toolkit"
LEGACY_APP_ID = "CertificateMaker"
_MIGRATION_MARKER = ".migrated_from_certificate_maker"


def app_dir():
    """Folder of the .exe when frozen, else the project root."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def bundle_dir():
    """PyInstaller's unpack folder (one-file builds); same as app_dir otherwise."""
    return getattr(sys, "_MEIPASS", app_dir())


def _platform_data_dir(app_id, fallback):
    try:
        from platformdirs import user_data_dir as _ud
        return _ud(app_id, appauthor=False)
    except Exception:
        return os.path.join(os.path.expanduser("~"), fallback)


def user_data_dir():
    d = _platform_data_dir(APP_ID, ".event_toolkit")
    os.makedirs(d, exist_ok=True)
    return d


def legacy_user_data_dir():
    """AppData folder used while the app was called Certificate Maker."""
    return _platform_data_dir(LEGACY_APP_ID, ".certificate_maker")


def migrate_legacy_data(old=None, new=None):
    """Copy the old Certificate Maker data folder into the new one, once.

    Files already in the new folder are never overwritten. Returns True if
    anything was copied."""
    old = old or legacy_user_data_dir()
    new = new or user_data_dir()
    marker = os.path.join(new, _MIGRATION_MARKER)
    if os.path.exists(marker):
        return False
    copied = False
    if os.path.isdir(old) and os.path.normcase(os.path.abspath(old)) != os.path.normcase(os.path.abspath(new)):
        for root, _dirs, files in os.walk(old):
            rel = os.path.relpath(root, old)
            dest_root = new if rel == "." else os.path.join(new, rel)
            os.makedirs(dest_root, exist_ok=True)
            for name in files:
                dest = os.path.join(dest_root, name)
                if not os.path.exists(dest):
                    shutil.copy2(os.path.join(root, name), dest)
                    copied = True
    os.makedirs(new, exist_ok=True)
    with open(marker, "w", encoding="utf-8") as f:
        f.write("Certificate Maker data was copied here from: %s\n" % old)
    return copied


def user_dir(kind):
    """Per-user 'templates' or 'fonts' folder (created on demand)."""
    d = os.path.join(user_data_dir(), kind)
    os.makedirs(d, exist_ok=True)
    return d


def ensure_user_folders():
    user_dir("templates")
    user_dir("fonts")
    user_dir("watermark")


def prefs_file():
    """App-wide preferences (theme, last tool) - separate from each tool's settings."""
    return os.path.join(user_data_dir(), "app.json")


def bundled_path(*parts):
    """A file shipped with the app (bundle first, then the app folder), or None."""
    for base in (bundle_dir(), app_dir()):
        p = os.path.join(base, *parts)
        if os.path.exists(p):
            return p
    return None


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
