"""The Git hook that refuses private files (scripts/git-hooks/pre-commit). Made-up, empty files."""
import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "scripts" / "git-hooks" / "pre-commit"


@pytest.fixture
def commit(tmp_path):
    """Tries to commit one file in a new repository that uses the hook: (it was accepted, what Git said)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *a],
                                    cwd=tmp_path, env=env, capture_output=True, text=True)
    git("init", "-q")
    git("config", "core.hooksPath", str(HOOK.parent))

    def run(name):
        f = tmp_path / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("made up")
        git("add", "-f", name)
        r = git("commit", "-qm", "t")
        return r.returncode == 0, r.stderr
    return run


@pytest.mark.parametrize("name", [
    "data/notes.txt", "demo-data/x.txt", "private_samples/a.txt", "journal.csv", "sub/audit.jsonl", "settings.toml",
    "Individual_XXX123_Transactions_20260101-000000.csv", "export.csv", "statement.pdf", "docs/Statement 2025.PDF",
    "relevé été.pdf", "Benefit History.xlsx", "old.xls", "ACB_backup.zip", "my.acbbackup", "tests/fixtures/real.pdf"])
def test_private_files_are_refused(commit, name):
    ok, said = commit(name)
    assert not ok and "refusing to commit" in said


@pytest.mark.parametrize("name", ["notes.md", "acb/data.py", "docs/a.png", "tests/fixtures/made_up.csv",
                                  "acb/reference/boc_noon_rates.csv"])
def test_other_files_are_accepted(commit, name):
    ok, said = commit(name)
    assert ok, said


def test_the_hook_can_run_and_claude_sessions_turn_it_on():
    assert os.access(HOOK, os.X_OK)            # Git skips a hook that isn't executable
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text())
    assert "core.hooksPath scripts/git-hooks" in settings["hooks"]["SessionStart"][0]["hooks"][0]["command"]
