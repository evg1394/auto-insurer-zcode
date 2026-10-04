import sys

from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .db import SessionLocal
from .schemas import ClientCreate
from .services.clients import create_client, list_clients


class ClientDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Новый клиент")
        self.resize(420, 220)

        self.last_name = QLineEdit()
        self.first_name = QLineEdit()
        self.middle_name = QLineEdit()
        self.phone = QLineEdit()

        form = QFormLayout()
        form.addRow("Фамилия", self.last_name)
        form.addRow("Имя", self.first_name)
        form.addRow("Отчество", self.middle_name)
        form.addRow("Телефон", self.phone)

        buttons = QHBoxLayout()
        save = QPushButton("Сохранить")
        cancel = QPushButton("Отмена")
        save.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        buttons.addWidget(save)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addLayout(buttons)

    def data(self) -> ClientCreate:
        contacts = []
        if self.phone.text().strip():
            contacts.append({"contact_type": "phone", "value": self.phone.text().strip()})
        return ClientCreate(
            last_name=self.last_name.text().strip() or None,
            first_name=self.first_name.text().strip() or None,
            middle_name=self.middle_name.text().strip() or None,
            contacts=contacts,
        )


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Auto Insurer CRM")
        self.resize(1100, 700)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Фамилия", "Имя", "Отчество", "Телефон"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)

        add_button = QPushButton("+ Новый клиент")
        add_button.clicked.connect(self.add_client)
        refresh_button = QPushButton("Обновить")
        refresh_button.clicked.connect(self.load_clients)

        toolbar = QHBoxLayout()
        toolbar.addWidget(add_button)
        toolbar.addWidget(refresh_button)
        toolbar.addStretch()

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(toolbar)
        layout.addWidget(self.table)
        self.setCentralWidget(central)
        self.load_clients()

    def load_clients(self) -> None:
        try:
            with SessionLocal() as session:
                clients = list_clients(session)
            self.table.setRowCount(len(clients))
            for row, client in enumerate(clients):
                values = [client.last_name, client.first_name, client.middle_name, self._phone(client)]
                for column, value in enumerate(values):
                    self.table.setItem(row, column, QTableWidgetItem(value or ""))
            self.table.resizeColumnsToContents()
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка базы данных", str(exc))

    def add_client(self) -> None:
        dialog = ClientDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            with SessionLocal() as session:
                create_client(session, dialog.data())
            self.load_clients()
        except Exception as exc:
            QMessageBox.critical(self, "Не удалось сохранить клиента", str(exc))

    @staticmethod
    def _phone(client) -> str:
        for contact in client.contacts:
            if contact.contact_type == "phone" and contact.archived_at is None:
                return contact.value
        return ""


def run_desktop() -> None:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    raise SystemExit(app.exec())
