"""Keeps docs/test-matrix.md honest: every referenced test must still exist."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MATRIX = (ROOT / "docs" / "test-matrix.md").read_text(encoding="utf-8")
REFS = re.findall(r"`((?:backend|frontend)/[^`:]+)::([^`]+)`", MATRIX)


def test_matrix_references_a_meaningful_number_of_tests():
    assert len(REFS) >= 60


def test_every_referenced_test_exists():
    missing = []
    for path, name in REFS:
        f = ROOT / path
        if not f.exists():
            missing.append(f"{path} (file missing)")
            continue
        text = f.read_text(encoding="utf-8")
        if path.startswith("backend/"):
            if not re.search(rf"^def {re.escape(name)}\b", text, re.M):
                missing.append(f"{path}::{name}")
        else:
            title = name.strip('"')
            if title not in text:
                missing.append(f"{path}::{name}")
    assert missing == []


def test_every_checklist_row_has_at_least_one_reference():
    rows = [l for l in MATRIX.splitlines() if l.startswith("| ") and not l.startswith("| ---") and not l.startswith("|---")
            and "Checklist item" not in l and "| Area |" not in l]
    assert len(rows) >= 28
    assert [r[:60] for r in rows if "::" not in r] == []
