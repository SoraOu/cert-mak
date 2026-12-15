"""Event Toolkit - entry point.   Run:  python main.py"""

import sys
import warnings

warnings.filterwarnings("ignore", category=FutureWarning)

from PySide6.QtWidgets import QApplication

from eventkit import paths
from eventkit.prefs import legacy_dark, load_prefs
from eventkit.shell.window import AppWindow
from eventkit.ui import theme
from eventkit.ui.app_icon import make_app_icon


def main():
    paths.migrate_legacy_data()      # one-time copy of the old Certificate Maker data
    paths.ensure_user_folders()
    if sys.platform == "win32":  # own taskbar identity/icon instead of python.exe's
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(paths.APP_ID)
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setApplicationName(paths.APP_TITLE)
    app.setWindowIcon(make_app_icon())
    prefs = load_prefs()
    theme.set_dark(prefs.get("dark", legacy_dark()))
    win = AppWindow(prefs)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
