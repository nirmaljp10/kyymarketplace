import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path

PROJECT_FILE = ".crisp.toml"
USER_FILE = Path.home() / ".crisp.toml"

SEVERITIES = ("critical", "important", "suggestion")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
PROVIDERS = ("anthropic", "bedrock")

DEFAULT_EXCLUDE = [
    "*.lock",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "*.min.js",
    "*.map",
]


class ConfigError(Exception):
    pass


@dataclass
class Config:
    provider: str = "anthropic"
    model: str = "claude-sonnet-5-5"
    effort: str = "high"
    aws_region: str = "us-east-1"
    fail_on: str = "critical"
    rules: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=lambda: list(DEFAULT_EXCLUDE))

    def validate(self) -> None:
        if self.provider not in PROVIDERS:
            raise ConfigError(f"provider must be one of {PROVIDERS}, got {self.provider!r}")
        if self.effort not in EFFORTS:
            raise ConfigError(f"effort must be one of {EFFORTS}, got {self.effort!r}")
        if self.fail_on not in (*SEVERITIES, "none"):
            raise ConfigError(f"fail_on must be one of {SEVERITIES + ('none',)}, got {self.fail_on!r}")


def _read(path: Path) -> dict:
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: {e}") from e
    return data.get("crisp", {})


def load_config(project_root: Path | None) -> Config:
    """User-level ~/.crisp.toml first, then the project's .crisp.toml overrides it."""
    merged: dict = {}
    if USER_FILE.is_file():
        merged.update(_read(USER_FILE))
    if project_root and (project_root / PROJECT_FILE).is_file():
        project = _read(project_root / PROJECT_FILE)
        # Project exclude patterns add to the defaults rather than replacing them.
        if "exclude" in project:
            project["exclude"] = DEFAULT_EXCLUDE + list(project["exclude"])
        merged.update(project)

    known = {f.name for f in fields(Config)}
    unknown = set(merged) - known
    if unknown:
        raise ConfigError(f"unknown config keys: {', '.join(sorted(unknown))}")

    cfg = Config(**merged)
    cfg.validate()
    return cfg


SAMPLE = """\
# CRISP code review settings for this project.
[crisp]
# "anthropic" (API key or `ant auth login`) or "bedrock" (AWS credentials)
provider = "anthropic"
model = "claude-sonnet-5-5"
# low | medium | high | xhigh | max  (higher = more thorough, more tokens)
effort = "high"
# aws_region = "us-east-1"          # only used when provider = "bedrock"

# Exit with code 1 when a finding at or above this severity is found.
# critical | important | suggestion | none
fail_on = "critical"

# Project-specific rules CRISP should enforce, in plain English.
rules = [
  # "All SQL must use parameterized queries.",
  # "Public service methods must have unit tests.",
]

# Extra glob patterns to skip (lock files and minified files are skipped already).
exclude = [
  # "generated/*",
]
"""
