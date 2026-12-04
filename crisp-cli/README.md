# CRISP CLI

AI code review from the command line, powered by Claude. Works in any git project, on any machine, and in CI. It does not need Claude Code.

```
crisp review                 # review your uncommitted changes
crisp review --base main     # review everything on your branch since main
crisp security               # security-focused review
crisp pr 123 --comment       # review a GitHub PR and post the result on it
```

## Install

Python 3.11 or newer is required.

```bash
pipx install "git+https://github.com/nirmaljp10/kyymarketplace.git#subdirectory=crisp-cli"
```

No pipx? Use `pip install "git+https://github.com/nirmaljp10/kyymarketplace.git#subdirectory=crisp-cli"`.

If your organization reaches Claude through AWS Bedrock, install the Bedrock extra instead:

```bash
pipx install "crisp-review[bedrock] @ git+https://github.com/nirmaljp10/kyymarketplace.git#subdirectory=crisp-cli"
```

## Sign in

Pick one:

- **Anthropic sign-in:** run `ant auth login` and sign in with your Claude Console account. CRISP picks it up automatically.
- **API key:** set `ANTHROPIC_API_KEY`.
- **AWS Bedrock:** use your normal AWS credentials, and set `provider = "bedrock"` and `aws_region` in `.crisp.toml` (see below).

To review pull requests you also need the GitHub CLI, signed in with `gh auth login`. CRISP uses your own GitHub login, so private and organization repositories work as long as you can open the PR yourself.

## Usage

| Command | What it reviews |
|---|---|
| `crisp review` | Uncommitted changes, including new untracked files. If there are none, the last commit. |
| `crisp review --staged` | Only staged changes. Good for a pre-commit check. |
| `crisp review --base main` | All changes on the current branch since it left `main`. |
| `crisp review src/auth.py src/api/` | The full current contents of these files and folders, not only the changes. |
| `crisp security ...` | The same targets as `review`, checking only for security problems. |
| `crisp pr <url-or-number>` | A GitHub pull request. Add `--security` for a security review, or `--comment` to post the review on the PR. |
| `crisp init` | Creates a `.crisp.toml` settings file in the project. |

Options for every review command:

- `--format text|markdown|json`: how to print the report. The default is `text`.
- `-o FILE`: also save the report to a file.
- `--fail-on critical|important|suggestion|none`: the lowest severity that makes CRISP exit with code 1. The default is `critical`.
- `--effort low|medium|high|xhigh|max`: how thorough the review is. Higher is slower and costs more.
- `--model MODEL_ID`: use a different Claude model. The default is `claude-sonnet-5-5`; use `claude-opus-5-5` for the most thorough reviews.

Exit codes: `0` means no blocking findings, `1` means at least one finding at or above `--fail-on`, `2` means CRISP could not run (no credentials, not a git repo, change too large, and so on).

CRISP sends the code it reviews to Claude. Lock files and minified files are skipped. Very large changes are refused rather than cut off; if that happens, name specific files or folders.

## Per-project settings

Run `crisp init` in a project to create `.crisp.toml`, then commit it so everyone uses the same rules:

```toml
[crisp]
provider = "anthropic"        # or "bedrock"
model = "claude-sonnet-5-5"   # or "claude-opus-5-5" for the most thorough reviews
effort = "high"
# aws_region = "us-east-1"    # Bedrock only
fail_on = "critical"

rules = [
  "All SQL must use parameterized queries.",
  "Public service methods must have unit tests.",
]

exclude = ["generated/*"]
```

`rules` are written in plain English and CRISP checks every review against them. You can also put personal defaults in `~/.crisp.toml`; the project file wins where both set a value.

## Use it in CI

GitHub Actions, posting a review on every pull request:

```yaml
name: CRISP review
on: pull_request

permissions:
  contents: read
  pull-requests: write

jobs:
  crisp:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install "git+https://github.com/nirmaljp10/kyymarketplace.git#subdirectory=crisp-cli"
      - run: crisp pr ${{ github.event.pull_request.number }} --comment
        env:
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
          GH_TOKEN: ${{ github.token }}
          GH_REPO: ${{ github.repository }}
```

The job fails when CRISP finds a critical issue. Add `--fail-on none` to only comment, or `--fail-on important` to be stricter.

## Development

```bash
cd crisp-cli
python -m venv .venv
.venv/bin/pip install -e ".[dev]"      # Windows: .venv\Scripts\pip
.venv/bin/pytest
```

The tests do not call the API.
