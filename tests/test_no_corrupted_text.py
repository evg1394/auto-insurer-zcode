"""Guard: user-facing text must not be replaced by question marks (lost encoding)."""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
PATTERN = re.compile(r"\?{4,}")


def test_no_question_mark_runs_in_source_files():
    offenders = []
    for path in SRC.rglob("*"):
        if path.suffix in {".py", ".js", ".html", ".css"} and path.is_file():
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if PATTERN.search(line):
                    offenders.append(f"{path.relative_to(SRC)}:{number}")
    assert offenders == []
