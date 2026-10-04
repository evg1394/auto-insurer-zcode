import sys

from PySide6.QtWidgets import QApplication, QLabel, QMainWindow


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Auto Insurer CRM")
        self.resize(1100, 700)
        self.setCentralWidget(QLabel("Auto Insurer CRM — foundation"))


def run_desktop() -> None:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    raise SystemExit(app.exec())
