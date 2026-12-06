import argparse
import os
import sys
from pathlib import Path

from crisp import __version__
from crisp.changes import (
    ChangeError,
    changed_paths,
    changed_texts,
    collect_local,
    collect_paths,
    collect_pr,
    gh_contents_fetcher,
    post_pr_comment,
    repo_root,
)
from crisp.config import EFFORTS, PROJECT_FILE, SAMPLE, SEVERITIES, ConfigError, load_config
from crisp.export import export_copilot
from crisp.packs import DESCRIPTIONS, PACKS, detect_packs
from crisp.redact import redact_changeset
from crisp.report import at_or_above, render_json, render_markdown, render_text
from crisp.reviewer import ReviewError, run_review
from crisp.rules import REMOTE_DEPTH, REMOTE_MAX_DIRS, collect_rules, local_fetcher

EXIT_OK, EXIT_FINDINGS, EXIT_ERROR = 0, 1, 2


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--format", choices=["text", "markdown", "json"], default="text", help="output format (default: text)")
    p.add_argument("--output", "-o", metavar="FILE", help="also write the report to FILE")
    p.add_argument("--fail-on", choices=[*SEVERITIES, "none"], help="exit 1 if a finding at or above this severity is found")
    p.add_argument("--effort", choices=EFFORTS, help="review depth; overrides .crisp.toml")
    p.add_argument("--model", help="model ID; overrides .crisp.toml")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="crisp", description="CRISP: AI code review from the command line.")
    parser.add_argument("--version", action="version", version=f"crisp {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    for name, help_text in (
        ("review", "review code for bugs, security, performance and readability"),
        ("security", "security-focused review"),
    ):
        p = sub.add_parser(name, help=help_text, description=help_text)
        p.add_argument("paths", nargs="*", help="files or folders to review in full (default: your git changes)")
        p.add_argument("--base", metavar="REF", help="review this branch's changes since REF, e.g. main")
        p.add_argument("--staged", action="store_true", help="review only staged changes")
        _common(p)

    p = sub.add_parser("pr", help="review a GitHub pull request (uses the gh CLI)")
    p.add_argument("ref", help="PR URL or number, e.g. https://github.com/org/repo/pull/123 or 123")
    p.add_argument("--security", action="store_true", help="security-focused review")
    p.add_argument("--comment", action="store_true", help="post the review as a comment on the PR")
    _common(p)

    sub.add_parser("init", help=f"create a {PROJECT_FILE} for this project")

    p = sub.add_parser("packs", help="list the built-in rule packs, or show the rules in one pack")
    p.add_argument("name", nargs="?", help="pack to show, e.g. java")

    p = sub.add_parser(
        "export",
        help="write CRISP rules and review prompts for another AI assistant (GitHub Copilot)",
        description="Write CRISP's rule packs and review prompts as GitHub Copilot instruction and prompt files "
        "in this repository, so Copilot Chat can do CRISP reviews (type /crisp-review).",
    )
    p.add_argument("target", choices=["copilot"], help="assistant to export for")
    p.add_argument("--packs", metavar="LIST", help="comma-separated packs to export (default: detected from the repo)")
    return parser


def _export(cwd: Path, packs_arg: str | None) -> int:
    root = repo_root(cwd) or cwd
    cfg = load_config(root)
    packs = None
    if packs_arg:
        packs = [p.strip() for p in packs_arg.split(",") if p.strip()]
        unknown = [p for p in packs if p not in PACKS]
        if unknown:
            raise ConfigError(f"unknown packs: {', '.join(unknown)} (run `crisp packs` to list them)")
    used, written, removed = export_copilot(root, cfg, packs)
    print(f"Rule packs: {', '.join(used) or 'none detected'}")
    for rel in written:
        print(f"  wrote   {rel}")
    for rel in removed:
        print(f"  removed {rel}")
    print(
        "\nCommit these files. In VS Code, open Copilot Chat (Agent mode) and type /crisp-review "
        "or /crisp-security.\nRerun `crisp export copilot` when the project starts using new languages or tools."
    )
    return EXIT_OK


def _packs(name: str | None) -> int:
    if name is None:
        width = max(map(len, PACKS))
        for pack, rules in PACKS.items():
            print(f"{pack:<{width}}  {DESCRIPTIONS[pack]} ({len(rules)} rules)")
        print("\nShow one pack's rules with: crisp packs <name>")
        return EXIT_OK
    if name not in PACKS:
        print(f"unknown pack {name!r}; run `crisp packs` to list them", file=sys.stderr)
        return EXIT_ERROR
    print(f"{name}: {DESCRIPTIONS[name]}")
    for rule in PACKS[name]:
        print(f"  - {rule}")
    return EXIT_OK


def _init(cwd: Path) -> int:
    target = (repo_root(cwd) or cwd) / PROJECT_FILE
    if target.exists():
        print(f"{target} already exists; edit it directly.", file=sys.stderr)
        return EXIT_ERROR
    target.write_text(SAMPLE, encoding="utf-8")
    print(f"Created {target}")
    return EXIT_OK


def run(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cwd = Path.cwd()

    if args.command == "init":
        return _init(cwd)
    if args.command == "packs":
        return _packs(args.name)
    if args.command == "export":
        return _export(cwd, args.packs)

    root = repo_root(cwd)
    cfg = load_config(root)
    if args.effort:
        cfg.effort = args.effort
    if args.model:
        cfg.model = args.model
    fail_on = args.fail_on or cfg.fail_on

    if args.command == "pr":
        mode = "security" if args.security else "review"
        cs = collect_pr(args.ref, cfg.exclude)
    else:
        mode = args.command
        if args.paths:
            if args.base or args.staged:
                raise ChangeError("give either paths or --base/--staged, not both")
            cs = collect_paths(cwd, root, args.paths, cfg.exclude)
        elif root is None:
            raise ChangeError("not a git repository; name the files or folders to review")
        else:
            cs = collect_local(root, cfg.exclude, base=args.base, staged=args.staged)

    if cs.empty:
        print(f"Nothing to review ({cs.label}).", file=sys.stderr)
        return EXIT_OK

    detected = detect_packs(changed_paths(cs), changed_texts(cs)) if cfg.auto_packs else []
    cs.packs = list(dict.fromkeys([*cfg.packs, *detected]))
    if cfg.project_rules:
        if cs.pr:
            found, notes = collect_rules(
                gh_contents_fetcher(cs.pr), changed_paths(cs), max_depth=REMOTE_DEPTH, max_dirs=REMOTE_MAX_DIRS
            )
        else:
            found, notes = collect_rules(local_fetcher(root or cwd), changed_paths(cs))
        cs.rules, cs.skipped = found, cs.skipped + notes
    # Last step before sending, so rules files and PR descriptions are masked too.
    redact_changeset(cs)

    print(f"CRISP {mode}: {cs.label} - {cfg.model}, effort {cfg.effort}...", file=sys.stderr)
    review = run_review(cs, cfg, mode)

    color = args.format == "text" and sys.stdout.isatty() and "NO_COLOR" not in os.environ
    render = {
        "text": lambda: render_text(review, cs, color),
        "markdown": lambda: render_markdown(review, cs),
        "json": lambda: render_json(review, cs),
    }[args.format]
    print(render())

    if args.output:
        plain = render_text(review, cs, False) if args.format == "text" else render()
        Path(args.output).write_text(plain + "\n", encoding="utf-8")

    if args.command == "pr" and args.comment:
        post_pr_comment(args.ref, render_markdown(review, cs))
        print("Posted the review as a PR comment.", file=sys.stderr)

    blocking = [f for f in review.findings if at_or_above(f.severity, fail_on)]
    return EXIT_FINDINGS if blocking else EXIT_OK


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        return run(argv)
    except (ChangeError, ConfigError, ReviewError) as e:
        print(f"crisp: {e}", file=sys.stderr)
        return EXIT_ERROR
    except KeyboardInterrupt:
        return 130
