import base64
import fnmatch
import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote, urlparse

# Roughly 150K tokens of input; keeps a review well inside the model's context
# and its cost predictable. Larger changes must be narrowed by the user.
MAX_DIFF_CHARS = 400_000
MAX_CONTEXT_CHARS = 200_000
MAX_FILE_CHARS = 60_000

# Never sent to the model, whatever the config says; the review only learns that they changed.
SENSITIVE = [
    ".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "*.jks", "*.keystore", "*.kdbx",
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", ".git-credentials", ".netrc", ".npmrc",
    ".pypirc", "credentials", "credentials.json", "*.tfstate", "*.tfstate.*",
]
_SAFE_SUFFIXES = (".example", ".sample", ".template", ".dist")


class ChangeError(Exception):
    pass


@dataclass
class ChangeSet:
    label: str
    diff: str = ""
    files: dict[str, str] = field(default_factory=dict)
    description: str = ""
    skipped: list[str] = field(default_factory=list)
    withheld: list[str] = field(default_factory=list)
    rules: dict[str, str] = field(default_factory=dict)
    packs: list[str] = field(default_factory=list)
    redactions: int = 0
    pr: dict | None = None

    @property
    def empty(self) -> bool:
        return not self.diff.strip() and not self.files and not self.withheld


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


def _matches(path: str, patterns: list[str]) -> bool:
    name = path.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatch(path, p) or fnmatch.fnmatch(name, p) for p in patterns)


def is_sensitive(path: str) -> bool:
    return _matches(path, SENSITIVE) and not path.endswith(_SAFE_SUFFIXES)


def is_excluded(path: str, patterns: list[str]) -> bool:
    return _matches(path, patterns)


def classify(path: str, exclude: list[str]) -> str | None:
    """'withheld' for sensitive files, 'skipped' for excluded ones, None if the file can be sent."""
    if is_sensitive(path):
        return "withheld"
    if is_excluded(path, exclude):
        return "skipped"
    return None


_DIFF_HEADER = re.compile(r"^diff --git a/(.+?) b/(.+)$", re.MULTILINE)


def filter_diff(diff: str, exclude: list[str]) -> tuple[str, list[str], list[str]]:
    """Drop per-file sections of a unified diff for excluded or sensitive paths."""
    starts = [m.start() for m in _DIFF_HEADER.finditer(diff)]
    if not starts:
        return diff, [], []
    kept, skipped, withheld = [diff[: starts[0]]], [], []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(diff)
        section = diff[start:end]
        path = _DIFF_HEADER.match(section).group(2)
        kind = classify(path, exclude)
        if kind == "withheld":
            withheld.append(path)
        elif kind == "skipped":
            skipped.append(path)
        else:
            kept.append(section)
    return "".join(kept), skipped, withheld


def changed_paths(cs: ChangeSet) -> list[str]:
    paths = set(cs.files) | set(cs.withheld)
    paths.update(m.group(2) for m in _DIFF_HEADER.finditer(cs.diff))
    return sorted(p for p in paths if ":" not in p and not p.startswith("/"))


def changed_texts(cs: ChangeSet) -> dict[str, str]:
    """Each changed path's full contents (when known) plus its diff section."""
    texts = dict(cs.files)
    starts = [m.start() for m in _DIFF_HEADER.finditer(cs.diff)]
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(cs.diff)
        section = cs.diff[start:end]
        path = _DIFF_HEADER.match(section).group(2)
        # Drop the +/-/space column so patterns anchored at line start still match.
        code = "\n".join(
            line[1:] for line in section.splitlines()
            if line[:1] in "+- " and not line.startswith(("+++ ", "--- "))
        )
        texts[path] = texts.get(path, "") + "\n" + code
    return texts


def read_text(path: Path) -> str | None:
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
        text = read_text(root / rel)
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
    extra_skipped: list[str] = []
    extra_withheld: list[str] = []

    if not base and not staged:
        untracked = git("ls-files", "--others", "--exclude-standard", cwd=root).splitlines()
        for rel in untracked:
            kind = classify(rel, exclude)
            if kind == "withheld":
                extra_withheld.append(rel)
                continue
            if kind == "skipped":
                extra_skipped.append(rel)
                continue
            text = read_text(root / rel)
            if text is not None:
                diff += f"\ndiff --git a/{rel} b/{rel}\nnew file (untracked)\n--- /dev/null\n+++ b/{rel}\n"
                diff += "".join(f"+{line}\n" for line in text.splitlines())

    if not diff.strip() and not extra_withheld and not base and not staged:
        sha = git("rev-parse", "--short", "HEAD", cwd=root).strip()
        diff = git("show", "HEAD", "--format=commit %H%n%n%s%n%n%b", cwd=root)
        names = git("show", "HEAD", "--name-only", "--diff-filter=d", "--format=", cwd=root).splitlines()
        label = f"last commit ({sha})"

    diff, skipped, withheld = filter_diff(diff, exclude)
    cs = ChangeSet(label=label, diff=diff, skipped=skipped + extra_skipped, withheld=withheld + extra_withheld)
    _check_size(cs)
    _add_context(cs, root, [n for n in names if n and classify(n, exclude) is None])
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
        kind = classify(rel, exclude)
        if kind == "withheld":
            cs.withheld.append(rel)
            continue
        if kind == "skipped":
            cs.skipped.append(rel)
            continue
        text = read_text(path)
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
    diff, skipped, withheld = filter_diff(diff, exclude)
    url = urlparse(meta["url"])
    owner, repo = url.path.strip("/").split("/")[:2]
    cs = ChangeSet(
        label=f"PR #{meta['number']}: {meta['title']} ({meta['headRefName']} -> {meta['baseRefName']})",
        diff=diff,
        description=(meta.get("body") or "").strip(),
        skipped=skipped,
        withheld=withheld,
        pr={"host": url.hostname, "owner": owner, "repo": repo, "base": meta["baseRefName"]},
    )
    _check_size(cs)
    return cs


def gh_contents_fetcher(pr: dict):
    """Read files from the PR's base branch, so a PR cannot change the rules it is reviewed against."""

    def fetch(path: str) -> str | list[str] | None:
        cmd = ["gh", "api"]
        if pr["host"] != "github.com":
            cmd += ["--hostname", pr["host"]]
        cmd.append(f"repos/{pr['owner']}/{pr['repo']}/contents/{quote(path)}?ref={quote(pr['base'], safe='')}")
        try:
            data = json.loads(_run(cmd))
        except ChangeError as e:
            if "404" in str(e):
                return None
            raise
        if isinstance(data, list):
            return [item["path"] for item in data if item.get("type") == "file"]
        if data.get("encoding") == "base64" and data.get("content"):
            return base64.b64decode(data["content"]).decode("utf-8", errors="replace")
        return None

    return fetch


def post_pr_comment(ref: str, body: str) -> None:
    _run(["gh", "pr", "comment", ref, "--body-file", "-"], stdin=body)
