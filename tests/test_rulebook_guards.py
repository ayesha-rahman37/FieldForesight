"""Phase 5 guards:

- Only rulebook_service (plus the startup validator hook in main.py)
  may open rulebook/rules.yaml inside app/.
- Removed hardcoded literals must not reappear in their old files.
- No code path sets verified=True (officer review commits only).
"""

import re
from pathlib import Path

import pytest

def _find_repo_root() -> Path:
    candidates = [
        Path(__file__).resolve().parents[1],
        Path(__file__).resolve().parents[2],
        Path.cwd(),
        Path("/app"),
    ]
    for candidate in candidates:
        if (candidate / "app" / "services").exists() and (
            (candidate / "frontend").exists() or (candidate / "app" / "services").exists()
        ):
            return candidate
    return candidates[0]


REPO_ROOT = _find_repo_root()
APP_DIR = REPO_ROOT / "app"


def _app_py_files():
    return [p for p in APP_DIR.rglob("*.py") if "__pycache__" not in str(p)]


def test_only_rulebook_service_opens_rules_yaml():
    allowed = {
        (APP_DIR / "services" / "rulebook_service.py").resolve(),
        (APP_DIR / "main.py").resolve(),  # startup validator path only
    }
    offenders = []
    for path in _app_py_files():
        if path.resolve() in allowed:
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if "rules.yaml" in line and any(
                token in line for token in ("open(", "read_text", "safe_load", "Path(")
            ):
                offenders.append(f"{path.relative_to(REPO_ROOT)}:{lineno}: {line.strip()}")
    assert offenders == []


def test_removed_literals_do_not_reappear():
    veg_path = REPO_ROOT / "frontend/src/features/forecast/VegetationDriverCard.tsx"
    if not veg_path.exists():
        pytest.skip("frontend tree not present in this environment")
    veg = veg_path.read_text(encoding="utf-8")
    assert "34.6" not in veg       # fabricated driver defaults
    assert "0.26" not in veg       # fabricated NDVI default

    graph = (APP_DIR / "services" / "graph_service.py").read_text(encoding="utf-8")
    assert "ট্রাইসাইক্লাজল" not in graph  # removed chemical treatment seed
    assert "MANAGED_BY" not in graph

    risk = (APP_DIR / "services" / "risk_service.py").read_text(encoding="utf-8")
    assert "else 4.2" not in risk  # defaults now in risk_heuristics.json
    assert "< 0.32" not in risk
    assert "alert-ndvi-stunted" not in risk  # H-R3: invalid fixed NDVI alert
    assert "alert-uncertainty-spread" not in risk  # H-R5/G-U1: no farmer spread alert


def test_no_code_path_sets_verified_true():
    pattern = re.compile(
        r"""\[\s*['"]verified['"]\s*\]\s*=\s*True|['"]verified['"]\s*:\s*True|\.verified\s*=\s*True"""
    )
    offenders = []
    for path in _app_py_files():
        for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{path.relative_to(REPO_ROOT)}:{lineno}: {line.strip()}")
    assert offenders == []
