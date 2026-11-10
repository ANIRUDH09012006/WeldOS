"""WeldOS — Part 1 entry point.

Run:  python main.py
"""
import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from ui.main_window import MainWindow


def _set_windows_app_id():
    """Windows taskbar: show the WeldOS icon, not the generic Python
    icon, and group WeldOS windows under one taskbar entry.
    Windows only — guarded so Linux/macOS are unaffected."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("WeldOS")
    except Exception:
        pass


def main() -> int:
    _set_windows_app_id()
    app = QApplication(sys.argv)
    app.setApplicationName("WeldOS")
    # App icon (feedback fix, item 6), resolved relative to this file
    # — not the current working directory, which VS Code does not
    # guarantee to be the repo root.
    icon_path = Path(__file__).resolve().parent / "ui" / "icons" / "weldos.ico"
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
