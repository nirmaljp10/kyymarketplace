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
| `crisp packs [name]` | Lists the built-in rule packs, or shows the rules in one pack. |
| `crisp export copilot` | Writes CRISP's rules and review prompts as GitHub Copilot files, so Copilot Chat can do CRISP reviews. See below. |

Options for every review command:

- `--format text|markdown|json`: how to print the report. The default is `text`.
- `-o FILE`: also save the report to a file.
- `--fail-on critical|important|suggestion|none`: the lowest severity that makes CRISP exit with code 1. The default is `critical`.
- `--effort low|medium|high|xhigh|max`: how thorough the review is. Higher is slower and costs more.
- `--model MODEL_ID`: use a different Claude model. The default is `claude-sonnet-5-5`; use `claude-opus-5-5` for the most thorough reviews.

Exit codes: `0` means no blocking findings, `1` means at least one finding at or above `--fail-on`, `2` means CRISP could not run (no credentials, not a git repo, change too large, and so on).

CRISP sends the code it reviews to Claude. Lock files and minified files are skipped. Very large changes are refused rather than cut off; if that happens, name specific files or folders.

## What is never sent

- **Sensitive files are withheld.** CRISP never sends the contents of `.env` files, key and certificate files (`*.pem`, `*.key`, `*.p12`, `*.jks`, `id_rsa` and similar), credential files (`.npmrc`, `.pypirc`, `.netrc`, `.git-credentials`, `credentials.json`) or Terraform state. Templates such as `.env.example` are still reviewed. The report lists withheld files, and the review warns if one of them looks risky to commit.
- **Secrets are masked.** Before anything is sent, CRISP masks values that look like secrets: cloud and API keys, GitHub and GitLab tokens, JWTs, private key blocks, and values assigned to names like `password`, `secret`, `token` or `api_key`. Only the first 4 characters are kept, for example `AKIA...[REDACTED]`. Claude still reports each one as a hard-coded secret. Placeholders like `${DB_PASSWORD}` are left alone.

## Project rules files

CRISP automatically enforces the coding standards your repo already has for AI assistants:

- `.clinerules` (a file, or a folder of `.md`/`.txt` files)
- `CLAUDE.md` and `.claude/CLAUDE.md`
- `.github/copilot-instructions.md`

`.clinerules` and `CLAUDE.md` are read from the repo root and from every folder that contains a changed file, so a folder's rules apply to the code inside it. For `crisp pr`, the files are read from the PR's base branch, so a PR cannot change the rules it is reviewed against. Workflow instructions in these files (how to build, which commands to run) are ignored; only coding standards are checked. Findings that break a rule are tagged with their source, for example `[.clinerules] ...`.

Turn this off with `project_rules = false` in `.crisp.toml`.

## Rule packs

CRISP has 88 built-in rule packs. By default it picks them for you from the changed files, so there is nothing to set up. It looks at:

- **File types:** `.java` gets `java`, `.tsx` gets `javascript`, `typescript` and `react`, `.sql` gets `sql`.
- **File names and folders:** `Jenkinsfile`, `.github/workflows/*.yml`, `V3__x.sql`, `db.changelog-master.yaml`, `Chart.yaml`, `*.component.ts`.
- **The code itself:** `org.springframework` gets `spring`, `from django` gets `django`, `mongoose` gets `mongodb`, `NVARCHAR` or `dbo.` gets `sqlserver`, `VARCHAR2` gets `oracle`, `JSONB` gets `postgres`, `apiVersion:` + `kind:` gets `kubernetes`.

| Group | Packs |
|---|---|
| Languages | `java`, `kotlin`, `scala`, `groovy`, `dart` (with Flutter), `objc`, `dotnet` (C#), `vbnet`, `fsharp`, `python`, `go`, `rust`, `cpp` (C and C++), `swift`, `php`, `ruby`, `perl`, `r`, `elixir` (with Erlang), `haskell`, `lua`, `cobol`, `vba`, `apex` (Salesforce), `solidity`, `javascript`, `typescript` |
| Frameworks | `nodejs` (Express, NestJS, Fastify, Koa), `react`, `nextjs`, `angular`, `vue`, `svelte`, `jquery`, `spring`, `django`, `flask`, `fastapi`, `rails`, `android` |
| Web and APIs | `html`, `css` (with SCSS and Less), `graphql`, `openapi`, `protobuf` (with gRPC) |
| Databases | `sql` (all databases), `sqlserver`, `oracle`, `postgres`, `mysql` (with MariaDB), `sqlite`, `mongodb`, `redis`, `db2`, `snowflake`, `bigquery`, `cassandra`, `dynamodb`, `elasticsearch` |
| Migrations and ORMs | `flyway`, `liquibase`, `hibernate` (JPA), `entityframework`, `sqlalchemy` (with Alembic), `sequelize`, `typeorm`, `prisma`, `knex`, `mybatis` |
| Data and messaging | `kafka` (with RabbitMQ), `spark` (with PySpark), `airflow`, `dbt` |
| Code quality | `tests` (test files in any language), `dependencies` (pom.xml, package.json, requirements.txt, .csproj, go.mod and others) |
| Build, infrastructure and CI/CD | `gradle`, `shell` (bash, PowerShell), `docker`, `kubernetes`, `helm`, `ansible`, `terraform`, `cloudformation`, `bicep`, `github-actions`, `gitlab-ci`, `azure-pipelines`, `jenkins` |

See every pack and its rules from the command line:

```bash
crisp packs            # list all packs
crisp packs sqlserver  # show the rules in one pack
```

The report lists which packs were used. Claude applies each pack only to the files it is about, so the React rules are not checked against C# code.

To always apply some packs, list them; to use only the ones you list, turn auto-detection off:

```toml
packs = ["sql"]        # always added
auto_packs = false     # optional: do not pick packs automatically
```

## Per-project settings

Run `crisp init` in a project to create `.crisp.toml`, then commit it so everyone uses the same rules:

```toml
[crisp]
provider = "anthropic"        # or "bedrock"
model = "claude-sonnet-5-5"   # or "claude-opus-5-5" for the most thorough reviews
effort = "high"
# aws_region = "us-east-1"    # Bedrock only
fail_on = "critical"

auto_packs = true             # pick rule packs from the changed files, see below
packs = []                    # packs to always apply, e.g. ["sql"]
project_rules = true          # also enforce .clinerules / CLAUDE.md / copilot-instructions

rules = [
  "All SQL must use parameterized queries.",
  "Public service methods must have unit tests.",
]

exclude = ["generated/*"]
```

`rules` are extra project rules written in plain English, and CRISP checks every review against them. You can also put personal defaults in `~/.crisp.toml`; the project file wins where both set a value.

## Use it with GitHub Copilot

People who have GitHub Copilot but no Claude access can still get CRISP reviews. Run this once in a repository:

```bash
crisp export copilot
```

It writes these files into the repo. Commit them:

| File | What it does |
|---|---|
| `.github/instructions/crisp-<pack>.instructions.md` | One file per rule pack the repo uses, for example `crisp-java`, `crisp-spring` or `crisp-sqlserver`. Its `applyTo` setting limits the rules to the right files, so Copilot follows them when it writes and reviews code. |
| `.github/instructions/crisp-project.instructions.md` | The `rules` from `.crisp.toml`, if there are any. |
| `.github/prompts/crisp-review.prompt.md` | The CRISP review method, severities and report format. |
| `.github/prompts/crisp-security.prompt.md` | The same, for security-only reviews. |

Then, in VS Code, open Copilot Chat in **Agent** mode (so it can run `git diff`) and type:

```
/crisp-review
/crisp-review my branch against main
/crisp-security src/payments
```

Notes:

- **Choosing packs:** they are picked by scanning the repository's files, plus any `packs` in `.crisp.toml`. To choose them yourself, use `crisp export copilot --packs java,spring,sqlserver`. Rerun the command when the project starts using a new language or tool; it updates its own files and removes ones for packs that are no longer used.
- **Your own files are safe:** CRISP only touches files it created. It refuses to overwrite a file with the same name that someone wrote by hand, and leaves your other instruction files alone.
- **Model:** Copilot's own model does these reviews, so results can differ from `crisp review`.
- **Secrets:** the secret masking and withheld files of the CLI do not apply. The prompt tells Copilot not to open `.env` and key files, but Copilot can read any file in the workspace.
- **CI:** for exit codes and a review step that can fail a build, use the CLI.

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
