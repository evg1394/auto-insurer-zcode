"""Silent launcher for the installed AutoInsurer CRM.

Run by pythonw.exe from the desktop shortcut: starts the bundled PostgreSQL, applies migrations,
starts the web app and stops PostgreSQL when the app exits. No console window is created.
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
PG_PORT = 5433
APP_PORT = 8898
DATA_FILE = INSTALL / "data-dir.txt"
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


def run_quiet(args: list[str], timeout: int = 90) -> int:
    try:
        completed = subprocess.run(
            args,
            cwd=INSTALL,
            creationflags=CREATE_NO_WINDOW,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
        )
        return completed.returncode
    except subprocess.TimeoutExpired:
        return -1
    except OSError:
        return -1


def port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.7):
            return True
    except OSError:
        return False


def wait_port(port: int, seconds: int) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if port_open(port):
            return True
        time.sleep(0.25)
    return False


def pg(name: str) -> str:
    return str(INSTALL / "pgsql" / "bin" / name)


def psql(sql: str) -> tuple[int, str]:
    return run(
        [pg("psql.exe"), "-h", "127.0.0.1", "-p", str(PG_PORT), "-U", "postgres", "-d", "postgres", "-tAc", sql],
        timeout=60,
    )


def random_password(length: int = 24) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def link_data(data: Path) -> None:
    link = INSTALL / "data"
    if os.path.lexists(link):
        return
    code, output = run(["cmd.exe", "/c", "mklink", "/J", str(link), str(data)], timeout=30)
    if code != 0:
        # A concurrent first start can create the junction between the check and mklink.
        if os.path.lexists(link):
            return
        log("mklink failed: " + output.strip())
        raise RuntimeError(
            "Не удалось связать папку данных. Проверьте, что папка программы доступна для записи, "
            "и повторите запуск."
        )


def ensure_database(data: Path) -> None:
    pg_data = data / "pgdata"
    if not (pg_data / "PG_VERSION").exists():
        log("Initializing PostgreSQL cluster")
        code, output = run(
            [pg("initdb.exe"), "-D", str(pg_data), "-U", "postgres", "--auth=trust", "--encoding=UTF8", "--locale=C"],
            timeout=300,
        )
        if code != 0:
            raise RuntimeError("initdb: " + output.strip())
        with (pg_data / "postgresql.conf").open("a", encoding="utf-8") as handle:
            handle.write(f"\nport = {PG_PORT}\nlisten_addresses = '127.0.0.1'\n")
    password = write_env()
    start_database(pg_data, data)
    ensure_role_and_database(password)


def write_env() -> str:
    env_file = INSTALL / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("AUTO_INSURER_DATABASE_URL="):
                url = line.split("=", 1)[1]
                if "@" in url and ":" in url.rsplit("@", 1)[0]:
                    return url.rsplit("@", 1)[0].rsplit(":", 1)[1]
        return random_password()
    password = random_password()
    env_file.write_text(
        "AUTO_INSURER_DATABASE_URL=postgresql+psycopg://auto_insurer:"
        f"{password}@127.0.0.1:{PG_PORT}/auto_insurer\n"
        f"AUTO_INSURER_API_PORT={APP_PORT}\n"
        f"AUTO_INSURER_SECRET_KEY={random_password(40)}\n"
        "AUTO_INSURER_OCR_ENABLED=true\n",
        encoding="utf-8",
    )
    return password


def start_database(pg_data: Path, data: Path) -> None:
    if port_open(PG_PORT):
        code, _ = run([pg("pg_ctl.exe"), "status", "-D", str(pg_data)], timeout=15)
        if code != 0:
            raise RuntimeError(f"Порт {PG_PORT} занят другой программой. Освободите его и запустите CRM снова.")
        return
    log("Starting PostgreSQL")
    code = run_quiet(
        [pg("pg_ctl.exe"), "start", "-D", str(pg_data), "-l", str(data / "logs" / "postgres.log"),
         "-w", "-o", f"-p {PG_PORT}"],
        timeout=90,
    )
    if code != 0:
        raise RuntimeError("PostgreSQL не запустился. Подробности в logs\\postgres.log.")
    if not wait_port(PG_PORT, 30):
        raise RuntimeError(f"PostgreSQL не открыл порт {PG_PORT}.")


def stop_database(pg_data: Path) -> None:
    if (pg_data / "PG_VERSION").exists():
        run([pg("pg_ctl.exe"), "stop", "-D", str(pg_data), "-m", "fast", "-w"], timeout=60)


def ensure_role_and_database(password: str) -> None:
    code, output = psql("SELECT 1 FROM pg_roles WHERE rolname='auto_insurer'")
    if code != 0:
        raise RuntimeError("Не удалось проверить роль БД: " + output.strip())
    if output.strip() != "1":
        code, output = psql(f"CREATE ROLE auto_insurer LOGIN PASSWORD '{password}'")
        if code != 0:
            raise RuntimeError("Не удалось создать роль БД: " + output.strip())
    code, output = psql(f"ALTER ROLE auto_insurer PASSWORD '{password}'")
    if code != 0:
        raise RuntimeError("Не удалось задать пароль БД: " + output.strip())
    code, output = psql("SELECT 1 FROM pg_database WHERE datname='auto_insurer'")
    if code != 0:
        raise RuntimeError("Не удалось проверить базу: " + output.strip())
    if output.strip() != "1":
        code, output = psql("CREATE DATABASE auto_insurer OWNER auto_insurer")
        if code != 0:
            raise RuntimeError("Не удалось создать базу: " + output.strip())


def python_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(INSTALL / "app") + ";" + str(INSTALL / "site-packages")
    env["PYTHONUTF8"] = "1"
    env["AUTO_INSURER_API_PORT"] = str(APP_PORT)
    return env


def migrations() -> None:
    log("Applying migrations")
    code, output = run(
        [str(INSTALL / "python" / "python.exe"), "-m", "alembic", "upgrade", "head"],
        timeout=300,
        env=python_env(),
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
            env=python_env(),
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
        link_data(data)
        pg_data = data / "pgdata"
        ensure_database(data)
        if install:
            try:
                migrations()
            finally:
                stop_database(pg_data)
            return
        start_database(pg_data, data)
        try:
            migrations()
            start_app(data)
        finally:
            stop_database(pg_data)
    except Exception as error:  # noqa: BLE001 - the launcher must show a readable message to a non-programmer
        log("ERROR: " + repr(error))
        message("Не удалось запустить AutoInsurer CRM.\n\n" + str(error))
    finally:
        if mutex:
            ctypes.windll.kernel32.CloseHandle(mutex)


if __name__ == "__main__":
    main()
