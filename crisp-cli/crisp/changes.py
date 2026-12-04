import fnmatch
import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

# Roughly 150K tokens of input; keeps a review well inside the model's context
# and its cost predictable. Larger changes must be narrowed by the user.
MAX_DIFF_CHARS = 400_000
MAX_CONTEXT_CHARS = 200_000
MAX_FILE_CHARS = 60_000


class ChangeError(Exception):
    pass


@dataclass
class ChangeSet:
    label: str
    diff: str = ""
    files: dict[str, str] = field(default_factory=dict)
    description: str = ""
    skipped: list[str] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not self.diff.strip() and not self.files


def _run(cmd: list[str], cwd: Path | None = None, stdin: str | None = None) -> str:
    try:
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            input=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except FileNotFoundError as e:
        raise ChangeError(f"'{cmd[0]}' is not installed or not on PATH") from e
    if proc.returncode != 0:
        raise ChangeError(f"{' '.join(cmd[:3])} failed: {proc.stderr.strip()}")
    return proc.stdout


def git(*args: str, cwd: Path) -> str:
    return _run(["git", "-c", "core.quotepath=false", *args], cwd=cwd)


def repo_root(cwd: Path) -> Path | None:
    try:
        return Path(git("rev-parse", "--show-toplevel", cwd=cwd).strip())
    except ChangeError:
        return None


def is_excluded(path: str, patterns: list[str]) -> bool:
    name = path.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatch(path, p) or fnmatch.fnmatch(name, p) for p in patterns)


_DIFF_HEADER = re.compile(r"^diff --git a/(.+?) b/(.+)$", re.MULTILINE)


def filter_diff(diff: str, exclude: list[str]) -> tuple[str, list[str]]:
    """Drop per-file sections of a unified diff whose path matches an exclude pattern."""
    starts = [m.start() for m in _DIFF_HEADER.finditer(diff)]
    if not starts:
        return diff, []
    kept, skipped = [diff[: starts[0]]], []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(diff)
        section = diff[start:end]
        path = _DIFF_HEADER.match(section).group(2)
        if is_excluded(path, exclude):
            skipped.append(path)
        else:
            kept.append(section)
    return "".join(kept), skipped


def _read_text(path: Path) -> str | None:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:8192]:
        return None
    return data.decode("utf-8", errors="replace")


def _add_context(cs: ChangeSet, root: Path, paths: list[str]) -> None:
    """Attach full contents of changed files so the reviewer sees surrounding code."""
    budget = MAX_CONTEXT_CHARS
    for rel in paths:
        text = _read_text(root / rel)
        if text is None:
            continue
        if len(text) > MAX_FILE_CHARS or len(text) > budget:
            cs.skipped.append(f"{rel} (context only: too large, diff still reviewed)")
            continue
        cs.files[rel] = text
        budget -= len(text)


def _check_size(cs: ChangeSet) -> None:
    if len(cs.diff) > MAX_DIFF_CHARS:
        raise ChangeError(
            f"the change is too large to review in one pass ({len(cs.diff):,} characters). "
            "Name specific files or folders, e.g. `crisp review src/payments`."
        )


def collect_local(root: Path, exclude: list[str], base: str | None = None, staged: bool = False) -> ChangeSet:
    if base:
        rng = [f"{base}...HEAD"]
        label = f"changes on this branch since {base}"
    elif staged:
        rng = ["--cached"]
        label = "staged changes"
    else:
        rng = ["HEAD"]
        label = "uncommitted changes"

    diff = git("diff", *rng, cwd=root)
    names = git("diff", "--name-only", "--diff-filter=d", *rng, cwd=root).splitlines()

    if not base and not staged:
        untracked = git("ls-files", "--others", "--exclude-standard", cwd=root).splitlines()
        for rel in untracked:
            text = _read_text(root / rel)
            if text is not None and not is_excluded(rel, exclude):
                diff += f"\ndiff --git a/{rel} b/{rel}\nnew file (untracked)\n--- /dev/null\n+++ b/{rel}\n"
                diff += "".join(f"+{line}\n" for line in text.splitlines())

    if not diff.strip() and not base and not staged:
        sha = git("rev-parse", "--short", "HEAD", cwd=root).strip()
        diff = git("show", "HEAD", "--format=commit %H%n%n%s%n%n%b", cwd=root)
        names = git("show", "HEAD", "--name-only", "--diff-filter=d", "--format=", cwd=root).splitlines()
        label = f"last commit ({sha})"

    diff, skipped = filter_diff(diff, exclude)
    cs = ChangeSet(label=label, diff=diff, skipped=skipped)
    _check_size(cs)
    _add_context(cs, root, [n for n in names if n and not is_excluded(n, exclude)])
    return cs


def collect_paths(cwd: Path, root: Path | None, targets: list[str], exclude: list[str]) -> ChangeSet:
    """Review the current contents of named files or folders (not just their changes)."""
    found: list[Path] = []
    for t in targets:
        p = (cwd / t).resolve()
        if p.is_file():
            found.append(p)
        elif p.is_dir():
            if root:
                listed = git("ls-files", "--cached", "--others", "--exclude-standard", "--", str(p), cwd=root)
                found.extend(root / line for line in listed.splitlines())
            else:
                for dirpath, dirnames, filenames in os.walk(p):
                    dirnames[:] = [d for d in dirnames if not d.startswith(".")]
                    found.extend(Path(dirpath) / f for f in filenames)
        else:
            raise ChangeError(f"no such file or folder: {t}")

    base = root or cwd
    cs = ChangeSet(label=", ".join(targets))
    total = 0
    for path in found:
        rel = path.relative_to(base).as_posix() if path.is_relative_to(base) else str(path)
        if is_excluded(rel, exclude):
            cs.skipped.append(rel)
            continue
        text = _read_text(path)
        if text is None:
            cs.skipped.append(f"{rel} (binary)")
            continue
        total += len(text)
        if total > MAX_DIFF_CHARS:
            raise ChangeError(
                f"the selected files are too large to review in one pass (over {MAX_DIFF_CHARS:,} characters). "
                "Pick a smaller folder or fewer files."
            )
        cs.files[rel] = text
    return cs


def collect_pr(ref: str, exclude: list[str]) -> ChangeSet:
    """Fetch a pull request with the GitHub CLI, so private and org repos use the user's own gh login."""
    meta = json.loads(_run(["gh", "pr", "view", ref, "--json", "number,title,body,url,baseRefName,headRefName"]))
    diff = _run(["gh", "pr", "diff", ref])
    diff, skipped = filter_diff(diff, exclude)
    cs = ChangeSet(
        label=f"PR #{meta['number']}: {meta['title']} ({meta['headRefName']} -> {meta['baseRefName']})",
        diff=diff,
        description=(meta.get("body") or "").strip(),
        skipped=skipped,
    )
    _check_size(cs)
    return cs


def post_pr_comment(ref: str, body: str) -> None:
    _run(["gh", "pr", "comment", ref, "--body-file", "-"], stdin=body)
