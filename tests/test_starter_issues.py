import json
from pathlib import Path

SPEC = json.loads(
    (Path(__file__).resolve().parents[1] / "scripts" / "starter_issues.json").read_text()
)
COMPLEXITY = {"complexity: trivial", "complexity: medium", "complexity: high"}


def test_every_issue_is_complete_and_uses_known_labels():
    known = {label["name"] for label in SPEC["labels"]}
    titles = [i["title"] for i in SPEC["issues"]]
    assert len(titles) == len(set(titles))
    assert 6 <= len(titles) <= 12
    for issue in SPEC["issues"]:
        assert set(issue["labels"]) <= known, issue["title"]
        assert "Stellar Wave" in issue["labels"]
        assert len(set(issue["labels"]) & COMPLEXITY) == 1, issue["title"]
        assert issue["summary"] and issue["stack"] and len(issue["criteria"]) >= 3
