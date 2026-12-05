import re

_KEY_NAMES = r"(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|client[_-]?secret)"

# Well-known credential formats, masked wherever they appear.
_TOKENS = [
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{30,}\b"),
    re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{32,}"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
]
_PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----", re.DOTALL
)
# password = "literal" / "token": 'literal' in code and JSON.
_QUOTED = re.compile(rf"(?i)({_KEY_NAMES}[\w.-]*[\"']?\s*[:=]\s*)([\"'])([^\"'\s]{{6,}})\2")
# password=literal / token: literal lines in properties, YAML and env files (diff prefix allowed).
# Values with (), ;, [] or {{}} are code (getPassword(), someVar;) and are left alone.
_ASSIGN = re.compile(rf"(?im)^([+\- ]?[ \t]*[\w.-]*{_KEY_NAMES}[\w.-]*[ \t]*[:=][ \t]*)([^\s\"'#();,\[\]{{}}]{{6,}})[ \t]*$")

_PLACEHOLDERS = {"changeme", "password", "secret", "example", "dummy", "redacted", "null", "none", "true", "false"}


def _mask(value: str) -> str:
    return f"{value[:4]}...[REDACTED]"


def _is_placeholder(value: str) -> bool:
    return (
        value.startswith(("${", "{{", "%(", "<", "$"))
        or set(value) <= set("*xX.")
        or value.lower() in _PLACEHOLDERS
        or "[REDACTED" in value
    )


def redact(text: str) -> tuple[str, int]:
    """Mask hard-coded secrets, keeping the first 4 characters so the reviewer can still report them."""
    if not text:
        return text, 0
    count = 0

    def whole(m: re.Match) -> str:
        nonlocal count
        count += 1
        return _mask(m.group(0))

    def private_key(m: re.Match) -> str:
        nonlocal count
        count += 1
        return "[REDACTED PRIVATE KEY]"

    def quoted(m: re.Match) -> str:
        nonlocal count
        if _is_placeholder(m.group(3)):
            return m.group(0)
        count += 1
        return f"{m.group(1)}{m.group(2)}{_mask(m.group(3))}{m.group(2)}"

    def assign(m: re.Match) -> str:
        nonlocal count
        if _is_placeholder(m.group(2)):
            return m.group(0)
        count += 1
        return f"{m.group(1)}{_mask(m.group(2))}"

    text = _PRIVATE_KEY.sub(private_key, text)
    for pattern in _TOKENS:
        text = pattern.sub(whole, text)
    text = _QUOTED.sub(quoted, text)
    text = _ASSIGN.sub(assign, text)
    return text, count


def redact_changeset(cs) -> None:
    total = 0
    cs.diff, n = redact(cs.diff)
    total += n
    cs.description, n = redact(cs.description)
    total += n
    for mapping in (cs.files, cs.rules):
        for key, value in mapping.items():
            mapping[key], n = redact(value)
            total += n
    cs.redactions = total
