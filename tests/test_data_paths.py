"""Private files follow AUTO_INSURER_DATA_DIR instead of a junction in the program folder."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_data_dir_environment_moves_all_private_paths(tmp_path):
    env = os.environ.copy()
    env["AUTO_INSURER_DATA_DIR"] = str(tmp_path)
    code = (
        "from auto_insurer.services import backup, document_files, imports, maintenance, updates\n"
        "paths = (imports.IMPORT_DIR, backup.DEFAULT_SAFETY_DIR, document_files.DEFAULT_DIR, "
        "maintenance.DOCUMENT_FILES_DIR, maintenance.IMPORT_TEMP_DIR, updates.CACHE_FILE)\n"
        "print('|'.join(str(path) for path in paths))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], check=False, cwd=ROOT, env=env, capture_output=True, text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, result.stderr
    paths = [Path(item) for item in result.stdout.strip().split("|")]
    assert all(path.is_absolute() for path in paths)
    assert all(path.is_relative_to(tmp_path) for path in paths), paths


def test_upload_is_saved_inside_the_configured_data_folder(tmp_path):
    env = os.environ.copy()
    env["AUTO_INSURER_DATA_DIR"] = str(tmp_path)
    code = (
        "from auto_insurer.services import imports\n"
        "token = imports.save_upload('contacts.csv', b'a,b\\n1,2\\n', 'clients', 'auto', 'auto')\n"
        "print((imports.IMPORT_DIR / (token + '.bin')).is_file())\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], check=False, cwd=ROOT, env=env, capture_output=True, text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "True"
    assert (tmp_path / "imports").is_dir()
