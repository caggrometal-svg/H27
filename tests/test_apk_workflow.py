from pathlib import Path
import re


def test_apk_build_requires_green_main_ci_without_manual_override():
    workflow = Path(".github/workflows/build-apk.yml").read_text(encoding="utf-8")
    assert not re.search(r"(?m)^  push:", workflow)
    assert 'workflows: ["H27 Tests and Production Verification"]' in workflow
    assert "types: [completed]" in workflow
    assert "branches: [main]" in workflow
    assert "github.event.workflow_run.conclusion == 'success'" in workflow
    assert "gh run list --workflow=tests.yml --branch=main --limit=1" in workflow
    assert "workflow_dispatch" not in workflow
    assert "needs: [verify-ci]" in workflow
