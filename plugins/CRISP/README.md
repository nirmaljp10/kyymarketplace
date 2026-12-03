# CRISP - Code Review and Inspection for Secure Programming

CRISP is a professional code review plugin for Claude Code by kyybainc. It provides automated code reviews with a focus on correctness, security, performance, and maintainability.

## Features

- **Comprehensive Code Reviews** - Checks for bugs, edge cases, error handling, performance issues, and readability
- **Security-Focused Reviews** - Dedicated security scanning for vulnerabilities, secrets, injection risks, and unsafe patterns
- **Expert Agent** - Leverages the `crisp-reviewer` agent for thorough, context-aware reviews
- **Flexible Scope** - Review uncommitted changes, specific commits, files, folders, or branches
- **Clear Reporting** - Prioritized findings with severity levels and actionable fixes

## Installation

Add the kyybamarketplace to Claude Code:

```bash
/plugin marketplace add nirmaljp10/kyybamarketplace
```

Install CRISP:

```bash
/plugin install CRISP@kyybamarketplace
```

## Usage

### Code Review Skill

Use `/review` to perform a comprehensive code review:

```bash
# Review current uncommitted changes
/review

# Review specific files
/review src/auth.js src/api/user.js

# Review a folder
/review src/components/

# Review a commit range
/review main..feature-branch

# Review the last commit
/review HEAD
```

You can also trigger the review by asking naturally:
- "Review my code"
- "Code review please"
- "CRISP review"
- "Check code quality"
- "Review changes"

### Security Check Skill

Use `/security` for a security-focused review:

```bash
# Security check on current changes
/security

# Check specific files for vulnerabilities
/security src/api/auth.js

# Scan entire directory
/security src/
```

Trigger with natural language:
- "Security review"
- "Check for vulnerabilities"
- "Security scan"
- "Look for secrets"
- "Find injection risks"

### CRISP Reviewer Agent

The `crisp-reviewer` agent can be invoked directly for specialized reviews:

```bash
# In Claude Code, the agent is available as:
# - crisp-reviewer@CRISP
```

The agent is automatically used by the `/review` skill when available.

## What CRISP Checks

### Code Review (`/review`)

1. **Correctness**
   - Logic errors and off-by-one mistakes
   - Unhandled null/empty values
   - Wrong conditions and broken edge cases
   - Race conditions

2. **Security**
   - Injection vulnerabilities
   - Unsafe input handling
   - Hard-coded secrets
   - Missing authentication/authorization
   - Sensitive data in logs

3. **Error Handling**
   - Swallowed errors
   - Missing validation
   - Unclear failure behavior
   - Resource cleanup issues

4. **Performance**
   - Needless loops or repeated queries
   - Heavy work in hot paths
   - Missing indexes or caching

5. **Maintainability**
   - Unclear names
   - Long functions
   - Duplicated code
   - Missing comments for non-obvious intent

6. **Testing**
   - Missing tests for new behavior
   - Tests that don't validate correctly

### Security Check (`/security`)

- **Secrets**: API keys, passwords, tokens, private keys
- **Injection**: SQL, shell, XSS, template injection
- **Access Control**: Missing auth/authz checks
- **Data Handling**: Weak crypto, plain-text passwords
- **Files & Network**: Path traversal, unsafe uploads, disabled TLS
- **Dependencies**: Vulnerable packages

## Review Output Format

CRISP provides structured output with:

1. **Reviewed Scope**: What was reviewed (one-line summary)
2. **Findings by Severity**:
   - **Critical** - Must fix before merging
   - **Important** - Should fix
   - **Suggestions** - Nice to have
   - **Good** - What was done well
3. **Location**: `file:line` reference for each finding
4. **Problem**: Clear explanation of the issue
5. **Fix**: Concrete suggestion with code snippets
6. **Verdict**: Approve / Approve with minor changes / Request changes

## Examples

### Example 1: Review Uncommitted Changes

```bash
/review
```

Output:
```
Reviewed: Uncommitted changes in src/api/user.js (3 files, 45 lines changed)

**Critical**
- src/api/user.js:23 - SQL injection vulnerability: User input concatenated directly into query
  Fix: Use parameterized queries: `db.query('SELECT * FROM users WHERE id = ?', [userId])`

**Important**
- src/api/user.js:45 - Missing error handling for database connection failure
  Fix: Wrap in try-catch and return appropriate error response

**Suggestions**
- src/api/user.js:67 - Function is 150 lines long and handles multiple concerns
  Fix: Extract validation logic into separate validateUser() function

**Good**
- Proper input validation on email format
- Comprehensive unit tests cover happy path and edge cases

Verdict: Request changes (Critical issue must be fixed)
```

### Example 2: Security-Focused Review

```bash
/security src/auth/
```

Output:
```
Security Check: src/auth/ (5 files reviewed)

**Critical - Hard-coded Secret**
- src/auth/config.js:12 - API key hard-coded in source
  Fix: Move to environment variable and add .env to .gitignore
  Note: This secret must be rotated as it's now exposed in git history

**High - SQL Injection**
- src/auth/login.js:34 - User input concatenated into SQL query
  Fix: Use parameterized query: `SELECT * FROM users WHERE email = ? AND password = ?`

**Medium - Weak Password Hashing**
- src/auth/password.js:19 - Using MD5 for password hashing
  Fix: Use bcrypt with salt: `bcrypt.hash(password, 10)`

Checked for: secrets, injection, XSS, CSRF, access control, insecure crypto, path traversal
```

## Best Practices

1. **Review Often**: Run CRISP reviews before committing code
2. **Fix Criticals First**: Always address critical findings before merging
3. **Context Matters**: CRISP reads surrounding code for better accuracy
4. **Ask Questions**: CRISP marks uncertain findings as questions, not facts
5. **Complement with Tests**: CRISP checks test coverage but doesn't replace testing

## Plugin Structure

```
plugins/CRISP/
├── .claude-plugin/
│   └── plugin.json          # Plugin metadata
├── agents/
│   └── crisp-reviewer.md    # Expert reviewer agent definition
├── skills/
│   ├── review/
│   │   └── SKILL.md         # Code review skill
│   └── security/
│       └── SKILL.md         # Security check skill
└── README.md                # This file
```

## Limitations

- CRISP is a code review tool, not a full penetration test
- It does not modify files (read-only operation)
- Large changes (>1000 lines) are reviewed in batches
- Best used in combination with automated testing and linters

## Contributing

This plugin is maintained by kyybainc. For issues or suggestions, please contact via the marketplace repository.

## License

MIT

---

**Made with ❤️ by kyybainc**
