import json
import subprocess
from pathlib import Path

import pytest

from crisp import cli, config
from crisp.changes import (
    ChangeError,
    ChangeSet,
    changed_paths,
    changed_texts,
    collect_local,
    collect_paths,
    filter_diff,
    is_excluded,
    is_sensitive,
)
from crisp.config import ConfigError, load_config
from crisp.packs import DESCRIPTIONS, PACKS, detect_packs, pack_globs
from crisp.redact import redact
from crisp.rules import candidate_dirs, collect_rules, local_fetcher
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
    kept, skipped, withheld = filter_diff(diff + "diff --git a/.env b/.env\n+SECRET=abc\n", ["*.lock"])
    assert "app.py" in kept and "noise" not in kept and "SECRET" not in kept
    assert skipped == ["yarn.lock"]
    assert withheld == [".env"]


def test_is_sensitive():
    for path in [".env", "config/.env.prod", "certs/server.pem", "keys/app.key", "id_rsa", "infra/terraform.tfstate"]:
        assert is_sensitive(path), path
    for path in [".env.example", "src/KeyStore.java", "docs/environment.md", "key.txt"]:
        assert not is_sensitive(path), path


def test_redact_masks_known_secrets_and_keeps_code():
    text = (
        'aws = "AKIAABCDEFGHIJKLMNOP"\n'
        "token: ghp_" + "a" * 36 + "\n"
        'String password = "hunter2secret";\n'
        "+db.password=SuperSecret99\n"
        "db.user.password=${DB_PASSWORD}\n"
        "String pwd = config.getPassword();\n"
        "-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----\n"
    )
    out, n = redact(text)
    assert n == 5
    assert "AKIAABCDEFGHIJKLMNOP" not in out and "AKIA...[REDACTED]" in out
    assert "hunter2secret" not in out and "SuperSecret99" not in out
    assert "${DB_PASSWORD}" in out and "config.getPassword()" in out
    assert "[REDACTED PRIVATE KEY]" in out


def test_collect_local_withholds_sensitive_untracked(repo):
    (repo / "app.py").write_text("def add(a, b):\n    return a - b\n")
    (repo / ".env").write_text("API_KEY=real-secret-value\n")
    cs = collect_local(repo, config.DEFAULT_EXCLUDE)
    assert cs.withheld == [".env"]
    assert "real-secret-value" not in cs.diff and ".env" not in cs.files


def test_collect_rules_local_root_and_nested(tmp_path):
    (tmp_path / ".clinerules").write_text("Use 4 spaces.\n")
    (tmp_path / "svc" / "api").mkdir(parents=True)
    (tmp_path / "svc" / "CLAUDE.md").write_text("Services must log with SLF4J.\n")
    (tmp_path / "svc" / ".clinerules").mkdir()
    (tmp_path / "svc" / ".clinerules" / "naming.md").write_text("Suffix DAOs with Dao.\n")
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "CLAUDE.md").write_text("Not relevant.\n")
    found, notes = collect_rules(local_fetcher(tmp_path), ["svc/api/Handler.java"])
    assert list(found) == [".clinerules", "svc/.clinerules/naming.md", "svc/CLAUDE.md"]
    assert notes == []


def test_collect_rules_remote_depth_limit():
    files = {".clinerules": "root", "svc/.clinerules": "svc", "svc/api/CLAUDE.md": "too deep"}
    found, _ = collect_rules(files.get, ["svc/api/x.py"], max_depth=1, max_dirs=10)
    assert found == {".clinerules": "root", "svc/.clinerules": "svc"}


def test_candidate_dirs_order():
    assert candidate_dirs(["b/c/x.py", "a/y.py", "z.py"]) == ["", "a", "b", "b/c"]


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
    cs = ChangeSet(
        label="x",
        diff="diff --git a/a b/a\n+1\n",
        files={"a": "1\n"},
        description="Fixes bug",
        rules={".clinerules": "Use tabs.\n"},
        withheld=[".env"],
    )
    prompt = build_prompt(cs, ["No print()"], ["java"])
    for expected in ["No print()", '<file path="a">', "<diff>", "Fixes bug", '<rule_pack name="java">',
                     '<project_rules_file path=".clinerules">', "Withheld files", ".env"]:
        assert expected in prompt, expected


def test_every_pack_rule_has_a_severity():
    for name, rules in PACKS.items():
        assert rules, name
        for rule in rules:
            assert rule.startswith(("(critical) ", "(important) ", "(suggestion) ")), (name, rule)


@pytest.mark.parametrize("paths, expected", [
    (["src/Main.java"], ["java"]),
    (["Api/Controllers/OrderController.cs", "Api/Api.csproj"], ["dotnet"]),
    (["web/src/App.tsx"], ["javascript", "typescript", "react"]),
    (["web/src/app/user/user.component.ts", "web/src/app/user/user.component.html"],
     ["javascript", "typescript", "angular", "html"]),
    (["server/routes/orders.js", "package.json"], ["javascript", "nodejs", "dependencies"]),
    (["package.json", "src/App.tsx"], ["javascript", "typescript", "react", "dependencies"]),  # front end: no nodejs
    (["pom.xml", "src/test/java/OrderServiceTest.java"], ["java", "dependencies", "tests"]),
    (["web/src/cart.spec.ts"], ["javascript", "typescript", "tests"]),
    (["force-app/AccountTrigger.trigger", "contracts/Vault.sol"], ["apex", "solidity"]),
    (["app/src/main/AndroidManifest.xml", "dbt_project.yml", "requirements-dev.txt"], ["android", "dbt", "dependencies"]),
    (["db/migration/V3_1__add_index.sql"], ["sql", "flyway"]),
    (["reports/monthly.sql"], ["sql"]),
    (["app/models.py", "Dockerfile", "infra/main.tf"], ["python", "docker", "terraform"]),
    (["README.md", "logo.png"], []),
    (["lib/main.dart", "src/App.scala", "build.gradle"], ["scala", "groovy", "dart", "dependencies", "gradle"]),
    (["Jenkinsfile", ".github/workflows/ci.yml", ".gitlab-ci.yml"], ["groovy", "github-actions", "gitlab-ci", "jenkins"]),
    (["Module1.vb", "Lib.fs"], ["dotnet", "vbnet", "fsharp"]),
    (["web/index.html", "web/site.scss", "api/schema.graphql", "proto/user.proto"], ["html", "css", "graphql", "protobuf"]),
    (["db/changelog/db.changelog-master.yaml"], ["liquibase"]),
    (["prisma/schema.prisma"], ["prisma"]),
])
def test_detect_packs(paths, expected):
    assert detect_packs(paths) == expected


@pytest.mark.parametrize("path, text, expected", [
    ("src/OrderController.java", "import org.springframework.web.bind.annotation.RestController;\n"
                                 "import jakarta.persistence.Entity;", ["java", "spring", "hibernate"]),
    ("app/views.py", "from django.shortcuts import render\nfrom sqlalchemy import text", ["python", "django", "sqlalchemy"]),
    ("api/main.py", "from fastapi import FastAPI\nimport redis\n", ["python", "fastapi", "redis"]),
    ("db/proc.sql", "CREATE PROCEDURE dbo.GetUser @Id INT AS SELECT Name FROM dbo.Users\nGO\n", ["sql", "sqlserver"]),
    ("db/pkg.sql", "CREATE OR REPLACE PACKAGE billing AS v VARCHAR2(10); END;", ["sql", "oracle"]),
    ("db/t.sql", "CREATE TABLE t (id BIGSERIAL PRIMARY KEY, data JSONB);", ["sql", "postgres"]),
    ("db/t2.sql", "CREATE TABLE t (id INT AUTO_INCREMENT) ENGINE=InnoDB;", ["sql", "mysql"]),
    ("src/repo.ts", "import mongoose from 'mongoose';\nimport express from 'express';",
     ["javascript", "typescript", "nodejs", "mongodb"]),
    ("Data/AppDb.cs", "using Microsoft.EntityFrameworkCore;\nclass AppDb : DbContext {}", ["dotnet", "entityframework"]),
    ("k8s/deploy.yaml", "apiVersion: apps/v1\nkind: Deployment\n", ["kubernetes"]),
    ("infra/stack.yaml", "AWSTemplateFormatVersion: '2010-09-09'\nResources:\n  B:\n    Type: AWS::S3::Bucket\n",
     ["cloudformation"]),
    ("api/openapi.yaml", "openapi: 3.0.1\ninfo:\n  title: x\n", ["openapi"]),
    ("docs/notes.md", "We use redis and org.springframework here.", []),
    ("src/main/resources/mapper/UserMapper.xml", '<mapper namespace="com.x.UserMapper">', ["mybatis"]),
    ("src/Listener.java", "import org.springframework.kafka.annotation.KafkaListener;", ["java", "spring", "kafka"]),
    ("jobs/etl.py", "from pyspark.sql import SparkSession", ["python", "spark"]),
    ("dags/daily.py", "from airflow import DAG", ["python", "airflow"]),
    ("models/orders.sql", "select * from {{ ref('stg_orders') }}", ["sql", "dbt"]),
    ("src/MainActivity.kt", "import androidx.appcompat.app.AppCompatActivity", ["kotlin", "android"]),
])
def test_detect_packs_from_contents(path, text, expected):
    assert detect_packs([path], {path: text}) == expected


def test_detect_packs_from_diff_only():
    # PR reviews have only the diff, where every line starts with +, - or a space.
    diff = (
        "diff --git a/app/views.py b/app/views.py\n+++ b/app/views.py\n@@ -0,0 +1 @@\n"
        "+from django.shortcuts import render\n"
        "diff --git a/k8s/d.yaml b/k8s/d.yaml\n+++ b/k8s/d.yaml\n@@ -0,0 +2 @@\n"
        "+apiVersion: apps/v1\n+kind: Deployment\n"
    )
    cs = ChangeSet(label="pr", diff=diff)
    assert detect_packs(changed_paths(cs), changed_texts(cs)) == ["python", "django", "kubernetes"]


def test_every_pack_has_a_description():
    assert set(DESCRIPTIONS) == set(PACKS)


def test_cli_packs_command(capsys):
    assert cli.main(["packs"]) == cli.EXIT_OK
    out = capsys.readouterr().out
    assert "sqlserver" in out and "github-actions" in out
    assert cli.main(["packs", "react"]) == cli.EXIT_OK
    assert "dangerouslySetInnerHTML" in capsys.readouterr().out
    assert cli.main(["packs", "cobolx"]) == cli.EXIT_ERROR


def test_auto_packs_can_be_turned_off(repo, monkeypatch):
    monkeypatch.chdir(repo)
    (repo / ".crisp.toml").write_text("[crisp]\nauto_packs = false\n")
    (repo / "app.py").write_text("x = 1\n")
    seen = {}
    monkeypatch.setattr(cli, "run_review", lambda cs, cfg, mode: seen.setdefault("cs", cs) and SAMPLE_REVIEW)
    cli.main(["review", "--fail-on", "none"])
    assert seen["cs"].packs == []


def test_unknown_pack_rejected(repo):
    (repo / ".crisp.toml").write_text('[crisp]\npacks = ["klingon"]\n')
    with pytest.raises(ConfigError, match="klingon"):
        load_config(repo)


def test_cli_uses_project_rules_and_masks(repo, monkeypatch):
    monkeypatch.chdir(repo)
    (repo / ".clinerules").write_text("Always use 4 spaces.\n")
    (repo / ".crisp.toml").write_text('[crisp]\npacks = ["java"]\n')
    (repo / "app.py").write_text('API_TOKEN = "abcdef123456"\n')
    seen = {}

    def fake_review(cs, cfg, mode):
        seen["cs"] = cs
        return SAMPLE_REVIEW

    monkeypatch.setattr(cli, "run_review", fake_review)
    cli.main(["review", "--fail-on", "none"])
    cs = seen["cs"]
    assert ".clinerules" in cs.rules and cs.packs == ["java", "python"]  # java from config, python detected
    assert "abcdef123456" not in cs.diff and "abcd...[REDACTED]" in cs.diff
    assert cs.redactions >= 1


def test_export_copilot(repo, monkeypatch, capsys):
    monkeypatch.chdir(repo)
    (repo / "src").mkdir()
    (repo / "src" / "OrderController.java").write_text("import org.springframework.web.bind.annotation.RestController;\n")
    (repo / "pom.xml").write_text("<project/>\n")
    (repo / ".env").write_text("DB_PASSWORD=x\n")
    (repo / ".crisp.toml").write_text('[crisp]\nrules = ["Services must log with SLF4J."]\n')
    inst = repo / ".github" / "instructions"
    inst.mkdir(parents=True)
    (inst / "team.instructions.md").write_text("Our own file.\n")

    assert cli.main(["export", "copilot"]) == cli.EXIT_OK
    out = capsys.readouterr().out
    assert "java" in out and "spring" in out and "dependencies" in out and "python" in out  # app.py in the fixture

    java = (inst / "crisp-java.instructions.md").read_text()
    assert java.startswith("---\napplyTo: '**/*.java")
    assert "(critical) Never build SQL" in java and "[java]" in java
    assert "**/*.java" in (inst / "crisp-spring.instructions.md").read_text()
    assert "Services must log with SLF4J." in (inst / "crisp-project.instructions.md").read_text()
    prompt = (repo / ".github" / "prompts" / "crisp-review.prompt.md").read_text()
    assert prompt.startswith("---\ndescription:") and "git diff HEAD" in prompt and "crisp-*.instructions.md" in prompt
    assert (repo / ".github" / "prompts" / "crisp-security.prompt.md").exists()

    # A rerun with fewer packs removes stale CRISP files but never the team's own files.
    assert cli.main(["export", "copilot", "--packs", "java"]) == cli.EXIT_OK
    assert not (inst / "crisp-spring.instructions.md").exists()
    assert (inst / "crisp-java.instructions.md").exists() and (inst / "team.instructions.md").exists()

    # Files CRISP did not create are never overwritten.
    (inst / "crisp-java.instructions.md").write_text("hand written\n")
    assert cli.main(["export", "copilot", "--packs", "java"]) == cli.EXIT_ERROR
    assert cli.main(["export", "copilot", "--packs", "nope"]) == cli.EXIT_ERROR


def test_pack_globs():
    assert pack_globs("java") == ["**/*.java"]
    assert "**/*.tsx" in pack_globs("react") and "**/*.jsx" in pack_globs("react")
    assert "**/pom.xml" in pack_globs("dependencies")
    assert pack_globs("mongodb") == ["**"]
    for name in PACKS:
        assert pack_globs(name), name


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
