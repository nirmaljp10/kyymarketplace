---
name: security
description: Use this skill when the user asks for a security review, security check, vulnerability scan of code, or to look for secrets, injection risks or unsafe patterns in code. Reviews the named files or current git changes with a security focus.
---

# CRISP Security Check

Run a security-focused review of code. This skill never modifies files.

## Step 1: Decide what to check
1. Files, folders or a branch the user named.
2. Otherwise the uncommitted changes (`git diff HEAD` and `git status --short`).
3. If there are none, the last commit (`git show HEAD`).
4. If this is not a git repository and nothing was named, ask the user which files to check.

## Step 2: Look for these problems
- **Secrets**: API keys, passwords, tokens, private keys or connection strings written directly in code, config or comments. Also check for `.env` files that are about to be committed.
- **Injection**: SQL built from strings, shell commands built from user input, unsafe use of `eval` or `exec`, template injection, unsafe deserialization.
- **Web risks**: cross-site scripting (unescaped output), cross-site request forgery, open redirects, missing input validation.
- **Access control**: missing authentication or authorization checks, trusting client-supplied IDs or roles.
- **Data handling**: sensitive data in logs or error messages, weak or home-made cryptography, plain-text password storage, insecure random numbers for security purposes.
- **Files and network**: path traversal, unsafe file uploads, disabled TLS verification, overly open CORS settings.
- **Dependencies**: very old or known-vulnerable packages, if package files are part of the change.

## Step 3: Report
For each finding give:
- **Severity**: Critical, High, Medium or Low
- **Location**: `file:line`
- **Problem**: what is wrong and how it could be abused, in one or two sentences
- **Fix**: a concrete remedy

Order findings from most to least severe. If a real secret is found, say clearly that it must be treated as exposed: revoke or rotate it, and remove it from git history, not just from the current file. Never print a full secret in your report; show only the first few characters.

If nothing is found, say so plainly and list what you checked. Do not invent findings. Note that this check is a review of the code, not a full penetration test.
