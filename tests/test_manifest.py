"""The eval freeze: once eval/MANIFEST.sha256 exists, frozen files can't change."""

from __future__ import annotations

import pytest

from eval import manifest


def test_frozen_files_match_the_manifest():
    if not manifest.MANIFEST.exists():
        pytest.skip("eval not frozen yet (no eval/MANIFEST.sha256)")
    assert manifest.check() == [], "frozen eval files changed: a change needs a new eval version"


def test_check_reports_changed_missing_and_new_files(tmp_path):
    (tmp_path / "eval" / "questions").mkdir(parents=True)
    (tmp_path / "eval" / "gold_sql").mkdir()
    (tmp_path / "eval" / "questions" / "draft.yaml").write_text("questions: []\n")
    (tmp_path / "eval" / "gold_sql" / "q001.sql").write_text("select 1\n")
    m = tmp_path / "eval" / "MANIFEST.sha256"
    m.write_text(manifest.render(tmp_path))
    assert manifest.check(tmp_path, m) == []
    (tmp_path / "eval" / "gold_sql" / "q001.sql").write_text("select 2\n")
    (tmp_path / "eval" / "gold_sql" / "q002.sql").write_text("select 3\n")
    (tmp_path / "eval" / "questions" / "draft.yaml").unlink()
    assert manifest.check(tmp_path, m) == [
        "changed: eval/gold_sql/q001.sql",
        "missing: eval/questions/draft.yaml",
        "not in manifest: eval/gold_sql/q002.sql",
    ]
