import json

from crisp.changes import ChangeSet
from crisp.config import SEVERITIES
from crisp.reviewer import Finding, Review

HEADINGS = {
    "critical": "Critical - must fix before merging",
    "important": "Important - should fix",
    "suggestion": "Suggestions - nice to have",
}
VERDICTS = {
    "approve": "Approve",
    "approve_with_minor_changes": "Approve with minor changes",
    "request_changes": "Request changes",
}
_COLORS = {"critical": "31", "important": "33", "suggestion": "36", "dim": "2", "bold": "1"}


def at_or_above(severity: str, threshold: str) -> bool:
    if threshold == "none":
        return False
    return SEVERITIES.index(severity) <= SEVERITIES.index(threshold)


def _by_severity(review: Review) -> dict[str, list[Finding]]:
    groups: dict[str, list[Finding]] = {s: [] for s in SEVERITIES}
    for f in review.findings:
        groups[f.severity].append(f)
    return groups


def _location(f: Finding) -> str:
    return f"{f.file}:{f.line}" if f.line > 0 else f.file


def render_text(review: Review, cs: ChangeSet, color: bool) -> str:
    def c(text: str, key: str) -> str:
        return f"\033[{_COLORS[key]}m{text}\033[0m" if color else text

    out = [c("CRISP review", "bold") + f" - {cs.label}", review.summary, ""]
    for severity, items in _by_severity(review).items():
        if not items:
            continue
        out.append(c(f"{HEADINGS[severity]} ({len(items)})", severity))
        for i, f in enumerate(items, 1):
            out.append(f"  {i}. {c(_location(f), 'bold')}  {f.title}  {c('[' + f.category + ']', 'dim')}")
            out.append(f"     Problem: {f.problem}")
            out.extend(f"     {line}" if n else f"     Fix: {line}" for n, line in enumerate(f.fix.splitlines()))
        out.append("")
    if review.strengths:
        out.append(c("Good", "bold"))
        out.extend(f"  - {s}" for s in review.strengths)
        out.append("")
    if cs.skipped:
        out.append(c(f"Skipped: {', '.join(cs.skipped)}", "dim"))
    out.append(c("Verdict: ", "bold") + VERDICTS[review.verdict])
    return "\n".join(out)


def render_markdown(review: Review, cs: ChangeSet) -> str:
    out = ["## CRISP code review", "", f"**Reviewed:** {cs.label}", "", review.summary, ""]
    for severity, items in _by_severity(review).items():
        if not items:
            continue
        out += [f"### {HEADINGS[severity]} ({len(items)})", ""]
        for f in items:
            out += [
                f"- **`{_location(f)}`** - {f.title} _({f.category})_",
                f"  - **Problem:** {f.problem}",
                "  - **Fix:**",
                "",
                *(f"    {line}" for line in f.fix.splitlines()),
                "",
            ]
    if review.strengths:
        out += ["### Good", "", *(f"- {s}" for s in review.strengths), ""]
    if cs.skipped:
        out += [f"<sub>Skipped: {', '.join(cs.skipped)}</sub>", ""]
    out.append(f"**Verdict:** {VERDICTS[review.verdict]}")
    return "\n".join(out)


def render_json(review: Review, cs: ChangeSet) -> str:
    data = review.model_dump()
    data["target"] = cs.label
    data["skipped"] = cs.skipped
    data["counts"] = {s: len(v) for s, v in _by_severity(review).items()}
    return json.dumps(data, indent=2)
