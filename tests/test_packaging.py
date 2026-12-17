"""The Windows installer: files, version and the silent launcher contract."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"


def test_installer_files_and_version():
    for name in ("installer.iss", "build-portable.ps1", "build-installer.ps1", "launcher.py", "app.ico"):
        assert (PACKAGING / name).exists(), name
    iss = (PACKAGING / "installer.iss").read_text(encoding="utf-8-sig")
    assert '#define MyAppVersion "0.3.2"' in iss
    assert "CreateInputDirPage" in iss and "{param:DATA|}" in iss
    assert "pythonw.exe" in iss and "launcher.py" in iss
    assert "Привилегии" not in iss  # the wizard is Russian, not a half-translated template
    assert "PrivilegesRequired=lowest" in iss
    assert "THIRD_PARTY_NOTICES" not in iss and "PostgreSQL" not in iss


def test_launcher_starts_without_a_console_window():
    launcher = (PACKAGING / "launcher.py").read_text(encoding="utf-8")
    assert "CREATE_NO_WINDOW" in launcher
    assert "pythonw.exe" in launcher
    assert "sqlite" in launcher and "alembic" in launcher
    assert "pg_ctl" not in launcher
    assert "AUTO_INSURER_DATA_DIR" in launcher
    assert "mklink" not in launcher
    assert "data-dir.txt" in launcher
    assert "MessageBoxW" in launcher
    build = (PACKAGING / "build-portable.ps1").read_text(encoding="utf-8-sig")
    assert "PostgreSQL" not in build and "pgsql" not in build
    assert "site-packages" in build
    assert "launcher.py" in build
    assert "LICENSE" in build and "THIRD-PARTY-LICENSES.txt" in build


def test_launcher_passes_the_absolute_data_folder_to_the_app(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("launcher", PACKAGING / "launcher.py")
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    monkeypatch.setattr(launcher, "INSTALL", tmp_path)
    data = tmp_path / "data"
    launcher.write_env(data)
    text = (tmp_path / ".env").read_text(encoding="utf-8")
    assert f"AUTO_INSURER_DATA_DIR={data}" in text
    assert f"AUTO_INSURER_DATABASE_URL=sqlite:///{data.as_posix()}/auto_insurer.db" in text
    env = launcher.python_env(data)
    assert env["AUTO_INSURER_DATA_DIR"] == str(data)
