---
name: review
description: Use this skill when the user asks to review code, review changes, review a pull request or diff, check code quality, or says things like "review my code", "code review", or "CRISP review". Reviews the named files or the current git changes and reports prioritized findings.
---

# CRISP Code Review

Run a structured code review. This skill never modifies files.

## Step 1: Decide what to review
Use the first option that applies:
1. Files, folders or a branch the user named (for example `src/auth.js` or `main..feature`).
2. Uncommitted changes: run `git diff HEAD`. Also run `git status --short` to spot new untracked files and read those too.
3. If there are no uncommitted changes, review the last commit: `git show HEAD`.
4. If this is not a git repository and nothing was named, ask the user which files to review.

If the change is very large (for example more than about 1,000 changed lines), tell the user and review the most important files first, then offer to continue.

## Step 2: Understand the context
Read the changed files in full, not only the changed lines. Look at nearby code, callers and related tests so you understand what the change is meant to do.

## Step 3: Review
Delegate the review to the `crisp-reviewer` agent when it is available, passing it the scope from Step 1. Otherwise do the review yourself, checking:
- Correctness and edge cases
- Security
- Error handling
- Performance
- Readability and maintainability
- Test coverage

## Step 4: Report
Use this format:

**Reviewed:** what was reviewed, in one line, plus a one-sentence summary.

**Critical** - must fix before merging
**Important** - should fix
**Suggestions** - nice to have
**Good** - what was done well

For each finding give the location (`file:line`), the problem, and a concrete fix. Leave out empty groups.

Finish with a verdict: **Approve**, **Approve with minor changes** or **Request changes**.

Then ask whether the user wants help applying any of the fixes. Do not apply them without being asked.
