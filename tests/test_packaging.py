"""The Windows installer: files, version and the silent launcher contract."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"


def test_installer_files_and_version():
    for name in ("installer.iss", "build-portable.ps1", "build-installer.ps1", "launcher.py", "app.ico"):
        assert (PACKAGING / name).exists(), name
    iss = (PACKAGING / "installer.iss").read_text(encoding="utf-8-sig")
    assert '#define MyAppVersion "0.2.0"' in iss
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
    assert "data-dir.txt" in launcher
    assert "MessageBoxW" in launcher
    build = (PACKAGING / "build-portable.ps1").read_text(encoding="utf-8-sig")
    assert "PostgreSQL" not in build and "pgsql" not in build
    assert "site-packages" in build
    assert "launcher.py" in build
    assert "LICENSE" in build and "THIRD-PARTY-LICENSES.txt" in build
