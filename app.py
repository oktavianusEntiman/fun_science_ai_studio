"""Entry point for Fun Science & Explainers AI Studio."""

import sys
from PySide6.QtWidgets import QApplication

from config.settings import load_settings
from gui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Fun Science & Explainers AI Studio")
    app.setOrganizationName("FunScienceStudio")

    settings = load_settings()
    window = MainWindow(settings=settings)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())