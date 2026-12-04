import json
import subprocess
from pathlib import Path

import pytest

from crisp import cli, config
from crisp.changes import ChangeError, ChangeSet, collect_local, collect_paths, filter_diff, is_excluded
from crisp.config import ConfigError, load_config
from crisp.report import at_or_above, render_json, render_markdown, render_text
from crisp.reviewer import REVIEW_SCHEMA, Finding, Review, build_prompt

SAMPLE_REVIEW = Review(
    summary="Adds a login handler.",
    verdict="request_changes",
    findings=[
        Finding(severity="critical", category="security", file="app.py", line=3,
                title="SQL injection", problem="Query built from user input.", fix="Use a parameterized query."),
        Finding(severity="suggestion", category="maintainability", file="app.py", line=0,
                title="Module docstring", problem="Purpose is unclear.", fix="Add a one-line docstring."),
    ],
    strengths=["Clear function names."],
)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "USER_FILE", tmp_path / "no-user-config.toml")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "app.py").write_text("def add(a, b):\n    return a + b\n")
    (tmp_path / "yarn.lock").write_text("lock v1\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "initial")
    return tmp_path


def test_is_excluded_matches_name_and_path():
    assert is_excluded("web/yarn.lock", ["yarn.lock"])
    assert is_excluded("dist/app.min.js", ["*.min.js"])
    assert is_excluded("generated/x.py", ["generated/*"])
    assert not is_excluded("src/app.py", ["*.lock"])


def test_filter_diff_drops_excluded_sections():
    diff = (
        "diff --git a/app.py b/app.py\n+ok\n"
        "diff --git a/yarn.lock b/yarn.lock\n+noise\n"
    )
    kept, skipped = filter_diff(diff, ["*.lock"])
    assert "app.py" in kept and "noise" not in kept
    assert skipped == ["yarn.lock"]


def test_collect_local_uncommitted_and_untracked(repo):
    (repo / "app.py").write_text("def add(a, b):\n    return a - b\n")
    (repo / "new file.py").write_text("print('hi')\n")
    (repo / "yarn.lock").write_text("lock v2\n")
    cs = collect_local(repo, config.DEFAULT_EXCLUDE)
    assert cs.label == "uncommitted changes"
    assert "-    return a + b" in cs.diff
    assert "new file.py" in cs.diff
    assert "yarn.lock" in cs.skipped
    assert "app.py" in cs.files


def test_collect_local_falls_back_to_last_commit(repo):
    cs = collect_local(repo, config.DEFAULT_EXCLUDE)
    assert cs.label.startswith("last commit")
    assert "return a + b" in cs.diff


def test_collect_local_base_branch(repo):
    _git(repo, "branch", "-M", "main")
    _git(repo, "checkout", "-q", "-b", "feature")
    (repo / "app.py").write_text("def add(a, b):\n    return a + b + 1\n")
    _git(repo, "commit", "-q", "-am", "change")
    cs = collect_local(repo, config.DEFAULT_EXCLUDE, base="main")
    assert "since main" in cs.label
    assert "+    return a + b + 1" in cs.diff


def test_collect_paths_reads_folder_and_skips_excluded(repo):
    (repo / "src").mkdir()
    (repo / "src" / "util.py").write_text("X = 1\n")
    cs = collect_paths(repo, repo, ["."], config.DEFAULT_EXCLUDE)
    assert set(cs.files) == {"app.py", "src/util.py"}
    assert "yarn.lock" in cs.skipped


def test_collect_paths_missing_file(repo):
    with pytest.raises(ChangeError):
        collect_paths(repo, repo, ["nope.py"], [])


def test_load_config_project_overrides_and_extends_exclude(repo):
    (repo / ".crisp.toml").write_text('[crisp]\neffort = "max"\nexclude = ["gen/*"]\nrules = ["No print()"]\n')
    cfg = load_config(repo)
    assert cfg.effort == "max"
    assert "gen/*" in cfg.exclude and "*.lock" in cfg.exclude
    assert cfg.rules == ["No print()"]


def test_load_config_rejects_bad_values(repo):
    (repo / ".crisp.toml").write_text('[crisp]\neffort = "extreme"\n')
    with pytest.raises(ConfigError):
        load_config(repo)
    (repo / ".crisp.toml").write_text('[crisp]\nmodle = "x"\n')
    with pytest.raises(ConfigError, match="modle"):
        load_config(repo)


def test_sample_config_is_valid(repo):
    (repo / ".crisp.toml").write_text(config.SAMPLE)
    load_config(repo)


def test_schema_matches_model_fields():
    assert set(REVIEW_SCHEMA["required"]) == set(Review.model_fields)
    item = REVIEW_SCHEMA["properties"]["findings"]["items"]
    assert set(item["required"]) == set(Finding.model_fields)


def test_build_prompt_includes_rules_files_and_diff():
    cs = ChangeSet(label="x", diff="diff --git a/a b/a\n+1\n", files={"a": "1\n"}, description="Fixes bug")
    prompt = build_prompt(cs, ["No print()"])
    assert "No print()" in prompt and '<file path="a">' in prompt and "<diff>" in prompt and "Fixes bug" in prompt


def test_at_or_above():
    assert at_or_above("critical", "important")
    assert not at_or_above("suggestion", "important")
    assert not at_or_above("critical", "none")


def test_renderers():
    cs = ChangeSet(label="uncommitted changes", skipped=["yarn.lock"])
    text = render_text(SAMPLE_REVIEW, cs, color=False)
    assert "app.py:3" in text and "Verdict: Request changes" in text and "Skipped: yarn.lock" in text
    md = render_markdown(SAMPLE_REVIEW, cs)
    assert "### Critical" in md and "`app.py:3`" in md and "`app.py`" in md
    data = json.loads(render_json(SAMPLE_REVIEW, cs))
    assert data["counts"] == {"critical": 1, "important": 0, "suggestion": 1}


def test_cli_end_to_end_exit_codes(repo, monkeypatch, capsys):
    monkeypatch.chdir(repo)
    (repo / "app.py").write_text("def add(a, b):\n    return a - b\n")
    seen = {}

    def fake_review(cs, cfg, mode):
        seen["mode"], seen["label"] = mode, cs.label
        return SAMPLE_REVIEW

    monkeypatch.setattr(cli, "run_review", fake_review)
    assert cli.main(["review"]) == cli.EXIT_FINDINGS
    assert seen == {"mode": "review", "label": "uncommitted changes"}
    assert "SQL injection" in capsys.readouterr().out
    assert cli.main(["security", "--fail-on", "none", "--format", "json"]) == cli.EXIT_OK
    assert seen["mode"] == "security"


def test_cli_init_and_errors(repo, monkeypatch, capsys):
    monkeypatch.chdir(repo)
    assert cli.main(["init"]) == cli.EXIT_OK
    assert (repo / ".crisp.toml").exists()
    assert cli.main(["init"]) == cli.EXIT_ERROR
    assert cli.main(["review", "app.py", "--base", "main"]) == cli.EXIT_ERROR
    assert "not both" in capsys.readouterr().err
