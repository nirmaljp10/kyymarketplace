from pathlib import Path
from typing import Callable

from crisp.changes import read_text

# Looked up in the repo root and in every folder that contains a changed file.
RULE_NAMES = (".clinerules", "CLAUDE.md")
# Looked up in the repo root only.
ROOT_ONLY = (".claude/CLAUDE.md", ".github/copilot-instructions.md")
RULE_EXTENSIONS = (".md", ".txt")
MAX_RULES_CHARS = 60_000
# PR reviews read rules over the API, so they only check the root and top-level folders.
REMOTE_DEPTH = 1
REMOTE_MAX_DIRS = 10

# Returns file text, a list of file paths (for a folder such as .clinerules/), or None.
Fetcher = Callable[[str], "str | list[str] | None"]


def candidate_dirs(paths: list[str], max_depth: int | None = None) -> list[str]:
    dirs = {""}
    for p in paths:
        parts = p.split("/")[:-1]
        if max_depth is not None:
            parts = parts[:max_depth]
        for i in range(1, len(parts) + 1):
            dirs.add("/".join(parts[:i]))
    # Root first, then shallow to deep, so more specific rules come later.
    return sorted(dirs, key=lambda d: (0 if not d else d.count("/") + 1, d))


def collect_rules(
    fetch: Fetcher, paths: list[str], max_depth: int | None = None, max_dirs: int | None = None
) -> tuple[dict[str, str], list[str]]:
    dirs = candidate_dirs(paths, max_depth)
    if max_dirs is not None:
        dirs = dirs[: max_dirs + 1]
    found: dict[str, str] = {}
    notes: list[str] = []
    budget = MAX_RULES_CHARS
    for d in dirs:
        for name in RULE_NAMES + (ROOT_ONLY if not d else ()):
            path = f"{d}/{name}" if d else name
            result = fetch(path)
            if result is None:
                continue
            if isinstance(result, str):
                items = [(path, result)]
            else:
                items = [(p, fetch(p)) for p in sorted(result) if p.endswith(RULE_EXTENSIONS)]
            for p, text in items:
                if not isinstance(text, str) or not text.strip():
                    continue
                if len(text) > budget:
                    notes.append(f"{p} (rules file too large, not used)")
                    continue
                found[p] = text
                budget -= len(text)
    return found, notes


def local_fetcher(root: Path) -> Fetcher:
    def fetch(path: str) -> str | list[str] | None:
        p = root / path
        if p.is_file():
            return read_text(p)
        if p.is_dir():
            return [f"{path}/{c.name}" for c in p.iterdir() if c.is_file()]
        return None

    return fetch
