from typing import Literal

import anthropic
from pydantic import BaseModel, ValidationError

from crisp.changes import ChangeSet
from crisp.config import Config

Mode = Literal["review", "security"]

FALLBACK_BETA = "server-side-fallback-2026-07-01"


class Finding(BaseModel):
    severity: Literal["critical", "important", "suggestion"]
    category: str
    file: str
    line: int
    title: str
    problem: str
    fix: str


class Review(BaseModel):
    summary: str
    verdict: Literal["approve", "approve_with_minor_changes", "request_changes"]
    findings: list[Finding]
    strengths: list[str]


# Written by hand (not Review.model_json_schema()) so it stays within what
# structured outputs accepts: no $defs/titles, every object closed and fully required.
REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "verdict": {"type": "string", "enum": ["approve", "approve_with_minor_changes", "request_changes"]},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "severity": {"type": "string", "enum": ["critical", "important", "suggestion"]},
                    "category": {"type": "string"},
                    "file": {"type": "string"},
                    "line": {"type": "integer"},
                    "title": {"type": "string"},
                    "problem": {"type": "string"},
                    "fix": {"type": "string"},
                },
                "required": ["severity", "category", "file", "line", "title", "problem", "fix"],
                "additionalProperties": False,
            },
        },
        "strengths": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["summary", "verdict", "findings", "strengths"],
    "additionalProperties": False,
}

_COMMON = """\
You are CRISP, a senior code reviewer. Your reviews are clear, specific and fair.

How to review:
- Read the full file contents provided as context before judging a changed line. Do not flag something until you understand how it is used.
- Only report real, actionable problems in the code under review. If you are unsure, say so in the problem text instead of overstating it, and use a lower severity.
- Do not report style that a formatter or linter would fix, unless it hurts readability.
- Each finding needs: the file path exactly as given, the line number in the new version of the file (0 if it applies to the whole file), a short title, what is wrong and why it matters in one or two sentences, and a concrete fix (a short code snippet is welcome).
- Severity: "critical" = must fix before merging (bugs, security holes, data loss); "important" = should fix (error handling, performance, missing tests); "suggestion" = nice to have.
- Never repeat a full secret in your output; show at most the first 4 characters.
- "strengths": one or two things done well, or an empty list.
- "summary": one or two sentences on what the change does and its overall quality.
- "verdict": "request_changes" if any critical finding exists, "approve_with_minor_changes" if only important or suggestion findings exist, otherwise "approve".
"""

_FOCUS = {
    "review": """\
Check, in priority order: correctness (logic errors, off-by-one, null/empty handling, wrong conditions, race conditions, edge cases); security (injection, unsafe input handling, hard-coded secrets, missing authorization, sensitive data in logs); error handling (swallowed errors, missing validation, resource cleanup); performance (needless loops, repeated queries, heavy work in hot paths); readability and maintainability; tests (missing tests for new behavior, tests that assert nothing).
Use these categories: correctness, security, error-handling, performance, maintainability, tests.
""",
    "security": """\
This is a security-focused review. Report only security problems; ignore style and general quality.
Check for: hard-coded secrets (API keys, passwords, tokens, private keys, connection strings) and .env files being committed; injection (SQL built from strings, shell commands from user input, eval/exec, template injection, unsafe deserialization); web risks (XSS, CSRF, open redirects, missing input validation); access control (missing authentication or authorization, trusting client-supplied IDs or roles); data handling (sensitive data in logs or errors, weak or home-made cryptography, plain-text passwords, insecure randomness); files and network (path traversal, unsafe uploads, disabled TLS verification, overly open CORS); known-vulnerable or very old dependencies when package files change.
For a real secret, the fix must say it is exposed and must be revoked or rotated and removed from git history.
Use these categories: secrets, injection, web, access-control, data-handling, files-network, dependencies.
""",
}


class ReviewError(Exception):
    pass


def build_prompt(cs: ChangeSet, rules: list[str]) -> str:
    parts = [f"Review target: {cs.label}"]
    if cs.description:
        parts.append(f"<pr_description>\n{cs.description}\n</pr_description>")
    if rules:
        parts.append("Project rules to enforce:\n" + "\n".join(f"- {r}" for r in rules))
    for path, text in cs.files.items():
        parts.append(f'<file path="{path}">\n{text}\n</file>')
    if cs.diff.strip():
        parts.append(f"<diff>\n{cs.diff}\n</diff>")
        parts.append("Review the changes in the diff. The <file> blocks are the current full contents, for context.")
    else:
        parts.append("Review the files above in full.")
    return "\n\n".join(parts)


def _client(cfg: Config):
    if cfg.provider == "bedrock":
        try:
            from anthropic import AnthropicBedrockMantle
        except ImportError as e:
            raise ReviewError("Bedrock support needs: pip install 'crisp-review[bedrock]'") from e
        return AnthropicBedrockMantle(aws_region=cfg.aws_region)
    return anthropic.Anthropic()


def _model_id(cfg: Config) -> str:
    if cfg.provider == "bedrock" and not cfg.model.startswith("anthropic."):
        return f"anthropic.{cfg.model}"
    return cfg.model


def run_review(cs: ChangeSet, cfg: Config, mode: Mode) -> Review:
    client = _client(cfg)
    request = dict(
        model=_model_id(cfg),
        max_tokens=32000,
        system=_COMMON + "\n" + _FOCUS[mode],
        messages=[{"role": "user", "content": build_prompt(cs, cfg.rules)}],
        output_config={"effort": cfg.effort, "format": {"type": "json_schema", "schema": REVIEW_SCHEMA}},
    )

    try:
        if cfg.provider == "anthropic":
            # If the primary model declines (e.g. a security review that looks like
            # exploit work), the API re-runs the request on a fallback model.
            with client.beta.messages.stream(betas=[FALLBACK_BETA], fallbacks="default", **request) as stream:
                message = stream.get_final_message()
        else:
            with client.messages.stream(**request) as stream:
                message = stream.get_final_message()
    except TypeError as e:
        # The SDK raises TypeError (not an API error) when it finds no credentials at all.
        if "authentication method" not in str(e):
            raise
        raise ReviewError(
            "no Claude credentials found. Run `ant auth login`, or set ANTHROPIC_API_KEY. "
            "If your org uses AWS Bedrock, set provider = \"bedrock\" in .crisp.toml."
        ) from e
    except anthropic.AuthenticationError as e:
        raise ReviewError(
            "authentication failed. Run `ant auth login`, or set ANTHROPIC_API_KEY "
            "(for Bedrock, check your AWS credentials)."
        ) from e
    except anthropic.PermissionDeniedError as e:
        raise ReviewError(f"your credentials cannot use this model: {e.message}") from e
    except anthropic.NotFoundError as e:
        raise ReviewError(f"model '{request['model']}' was not found: {e.message}") from e
    except anthropic.RateLimitError as e:
        raise ReviewError("rate limited by the API even after retries; try again in a minute.") from e
    except anthropic.BadRequestError as e:
        raise ReviewError(f"the API rejected the request: {e.message}") from e
    except anthropic.APIStatusError as e:
        raise ReviewError(f"API error {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise ReviewError("could not reach the API; check your network or proxy.") from e

    if message.stop_reason == "refusal":
        raise ReviewError("the model declined to review this content.")
    if message.stop_reason == "max_tokens":
        raise ReviewError("the review was cut off; narrow the scope to fewer files and try again.")

    text = next((b.text for b in message.content if b.type == "text"), "")
    try:
        return Review.model_validate_json(text)
    except ValidationError as e:
        raise ReviewError(f"could not parse the review response: {e}") from e
