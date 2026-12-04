# kyymarketplace

Public Claude Code plugin marketplace by **KyyMarket**.

## Install

In Claude Code, add the marketplace:

```
/plugin marketplace add nirmaljp10/kyymarketplace
```

Then install a plugin:

```
/plugin install CRISP@kyymarketplace
```

## Plugins

| Plugin | What it does |
|--------|--------------|
| CRISP  | Code review agent that reviews changes for bugs, security, performance and readability |

## CRISP without Claude Code

The same reviews are available as a command-line tool for anyone on the team, and for CI. See [crisp-cli/README.md](crisp-cli/README.md).

```
pipx install "git+https://github.com/nirmaljp10/kyymarketplace.git#subdirectory=crisp-cli"
crisp review
```

## Adding a new plugin

1. Create a folder `plugins/<NAME>/` with `.claude-plugin/plugin.json`.
2. Add `skills/<skill-name>/SKILL.md` and/or `agents/<agent-name>.md`.
3. Add an entry for it in `.claude-plugin/marketplace.json`.
4. Commit and push.

## License

MIT
