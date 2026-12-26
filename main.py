import sys
import ctypes
from PySide6.QtWidgets import QApplication, QMessageBox
from ui.main_window import MainWindow


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


if __name__ == "__main__":
    if sys.platform != "win32":
        print("Soundpad сейчас поддерживает только Windows.")
        raise SystemExit(1)

    app = QApplication(sys.argv)
    app.setApplicationName("Soundpad")
    app.setOrganizationName("Rakyshka Team")

    if not is_admin():
        QMessageBox.information(
            None,
            "Глобальные клавиши",
            "Для перехвата клавиш в других приложениях Soundpad может потребоваться запуск от имени администратора."
        )

    window = MainWindow()
    window.show()
    raise SystemExit(app.exec())
