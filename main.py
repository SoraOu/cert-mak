"""Certificate Maker - entry point.   Run:  python main.py"""

import sys
import warnings

warnings.filterwarnings("ignore", category=FutureWarning)

from PySide6.QtWidgets import QApplication

from certmaker import paths
from certmaker.ui.app_icon import make_app_icon
from certmaker.ui.main_window import MainWindow


def main():
    paths.ensure_user_folders()
    if sys.platform == "win32":  # own taskbar identity/icon instead of python.exe's
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MNOMogpog." + paths.APP_ID)
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setApplicationName(paths.APP_TITLE)
    app.setOrganizationName("MNO Mogpog")
    app.setWindowIcon(make_app_icon())
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
