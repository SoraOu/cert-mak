"""App-wide preferences (theme, last tool) in <data folder>/app.json."""

import json
import os

from . import paths


def load_prefs():
    try:
        with open(paths.prefs_file(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_prefs(prefs):
    """Atomic write: a crash mid-save never leaves a half-written file."""
    path = paths.prefs_file()
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(prefs, f, indent=2)
        os.replace(tmp, path)
    except OSError:
        pass


def legacy_dark():
    """Dark-mode choice saved by Certificate Maker before prefs existed."""
    try:
        with open(paths.settings_file(), encoding="utf-8") as f:
            return bool(json.load(f).get("ui", {}).get("dark", False))
    except (OSError, ValueError, AttributeError):
        return False
