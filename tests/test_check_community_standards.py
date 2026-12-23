"""Topics and code-of-conduct checks, and their wiring into the portfolio audit."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_community_standards as standards  # noqa: E402

COVENANT = "Contributor Covenant 3.0: https://www.contributor-covenant.org/version/3/0/\n"


def test_a_repository_that_inherits_everything_has_no_gap(tmp_path):
    assert standards.gaps(tmp_path) == []


def test_missing_topics_and_an_old_covenant_are_gaps(tmp_path):
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "repository.toml").write_text('[repository]\ndescription = "d"\n')
    (tmp_path / "CODE_OF_CONDUCT.md").write_text("https://www.contributor-covenant.org/version/2/1/\n")
    assert [line.split(":")[0] for line in standards.gaps(tmp_path)] == ["topics", "code of conduct"]
    assert standards.main(["--repo", str(tmp_path)]) == 1


def test_topics_and_the_current_covenant_pass(tmp_path):
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "repository.toml").write_text('[repository]\ntopics = ["python"]\n')
    (tmp_path / ".github" / "CODE_OF_CONDUCT.md").write_text(COVENANT)
    assert standards.main(["--repo", str(tmp_path)]) == 0


def test_the_daily_audit_runs_the_check():
    assert "check_community_standards.py" in (ROOT / "scripts" / "portfolio-audit.sh").read_text(encoding="utf-8")
