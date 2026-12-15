"""Silent launcher for the installed AutoInsurer CRM.

Run by pythonw.exe from the desktop shortcut: applies migrations in the chosen data folder
(a local SQLite database plus scans and backups), starts the web app. No console window is created.
"""
from __future__ import annotations

import ctypes
import os
import secrets
import socket
import string
import subprocess
import sys
import time
from pathlib import Path

INSTALL = Path(__file__).resolve().parent
APP_PORT = 8898
DATA_FILE = INSTALL / "data-dir.txt"
DATABASE_FILE = "auto_insurer.db"
LOG_FILE: Path | None = None
CREATE_NO_WINDOW = 0x08000000
MESSAGE_ERROR = 0x10


def message(text: str) -> None:
    try:
        ctypes.windll.user32.MessageBoxW(0, text, "AutoInsurer CRM", MESSAGE_ERROR)
    except Exception:
        pass


def log(text: str) -> None:
    if LOG_FILE is None:
        return
    try:
        with LOG_FILE.open("a", encoding="utf-8") as handle:
            handle.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
    except OSError:
        pass


def data_dir(args: list[str]) -> Path:
    value = None
    if "--data" in args:
        index = args.index("--data")
        if index + 1 < len(args):
            value = args[index + 1]
    if not value and DATA_FILE.exists():
        value = DATA_FILE.read_text(encoding="utf-8").strip()
    path = Path(value or Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "AutoInsurer" / "data")
    path = path.expanduser().resolve()
    path.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(str(path), encoding="utf-8")
    return path


def database_path(data: Path) -> Path:
    return data / DATABASE_FILE


def database_url(data: Path) -> str:
    return "sqlite:///" + database_path(data).as_posix()


def run(args: list[str], timeout: int = 180, env: dict[str, str] | None = None) -> tuple[int, str]:
    try:
        completed = subprocess.run(
            args,
            cwd=INSTALL,
            env=env,
            creationflags=CREATE_NO_WINDOW,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return completed.returncode, (completed.stdout or "") + (completed.stderr or "")
    except subprocess.TimeoutExpired as error:
        return -1, f"Таймаут выполнения: {error}"
    except OSError as error:
        return -1, str(error)


def port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.7):
            return True
    except OSError:
        return False


def random_password(length: int = 24) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def remove_legacy_data_link() -> None:
    """Remove the `data` junction created by older versions; the app now uses the absolute data path."""
    link = INSTALL / "data"
    try:
        if link.is_junction():
            os.rmdir(link)
    except OSError:
        pass


def write_env(data: Path) -> None:
    env_file = INSTALL / ".env"
    values = {
        "AUTO_INSURER_DATABASE_URL": database_url(data),
        "AUTO_INSURER_DATA_DIR": str(data),
    }
    if env_file.exists():
        lines = env_file.read_text(encoding="utf-8").splitlines()
        seen = set()
        for index, line in enumerate(lines):
            for key, value in values.items():
                if line.startswith(key + "="):
                    lines[index] = key + "=" + value
                    seen.add(key)
        for key, value in values.items():
            if key not in seen:
                lines.append(key + "=" + value)
        env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return
    env_file.write_text(
        f"AUTO_INSURER_DATABASE_URL={values['AUTO_INSURER_DATABASE_URL']}\n"
        f"AUTO_INSURER_DATA_DIR={values['AUTO_INSURER_DATA_DIR']}\n"
        f"AUTO_INSURER_API_PORT={APP_PORT}\n"
        f"AUTO_INSURER_SECRET_KEY={random_password(40)}\n"
        "AUTO_INSURER_OCR_ENABLED=true\n",
        encoding="utf-8",
    )


def python_env(data: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(INSTALL / "app") + ";" + str(INSTALL / "site-packages")
    env["PYTHONUTF8"] = "1"
    env["AUTO_INSURER_API_PORT"] = str(APP_PORT)
    env["AUTO_INSURER_DATABASE_URL"] = database_url(data)
    env["AUTO_INSURER_DATA_DIR"] = str(data)
    return env


def migrations(data: Path) -> None:
    log("Applying migrations")
    code, output = run(
        [str(INSTALL / "python" / "python.exe"), "-m", "alembic", "upgrade", "head"],
        timeout=300,
        env=python_env(data),
    )
    if code != 0:
        raise RuntimeError("Не удалось обновить схему базы данных:\n" + output.strip())


def start_app(data: Path) -> None:
    if port_open(APP_PORT):
        open_browser()
        return
    log("Starting application")
    app_log = (data / "logs" / "app.log").open("a", encoding="utf-8", errors="replace")
    try:
        process = subprocess.Popen(
            [str(INSTALL / "python" / "pythonw.exe"), "-m", "auto_insurer.main"],
            cwd=INSTALL,
            env=python_env(data),
            stdout=app_log,
            stderr=subprocess.STDOUT,
            creationflags=CREATE_NO_WINDOW,
        )
        code = process.wait()
    finally:
        app_log.close()
    log(f"Application exited with code {code}")
    if code != 0:
        raise RuntimeError("Приложение завершилось с ошибкой. Подробности в logs\\app.log.")


def open_browser() -> None:
    try:
        os.startfile(f"http://127.0.0.1:{APP_PORT}/")
    except OSError as error:
        log("Could not open browser: " + str(error))


def main() -> None:
    global LOG_FILE
    args = sys.argv[1:]
    install = "--install" in args
    mutex = None
    try:
        data = data_dir(args)
        (data / "logs").mkdir(parents=True, exist_ok=True)
        LOG_FILE = data / "logs" / "launcher.log"
        log("Start; install=" + str(install))
        if not install:
            mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "AutoInsurerCRM.Launcher")
            if ctypes.windll.kernel32.GetLastError() == 183:
                for _ in range(80):
                    if port_open(APP_PORT):
                        break
                    time.sleep(0.25)
                open_browser()
                return
        remove_legacy_data_link()
        write_env(data)
        if install:
            migrations(data)
            return
        migrations(data)
        start_app(data)
    except Exception as error:  # noqa: BLE001 - the launcher must show a readable message to a non-programmer
        log("ERROR: " + repr(error))
        message("Не удалось запустить AutoInsurer CRM.\n\n" + str(error))
    finally:
        if mutex:
            ctypes.windll.kernel32.CloseHandle(mutex)


if __name__ == "__main__":
    main()
