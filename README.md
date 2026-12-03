# kyybamarketplace

Public Claude Code plugin marketplace by **kyybainc**.

## Install

In Claude Code, add the marketplace (replace `kyybainc` if your GitHub account or org name is different):

```
/plugin marketplace add nirmaljp10/kyybamarketplace
```

Then install a plugin:

```
/plugin install CRISP@kyybamarketplace
```

## Plugins

| Plugin | What it does |
|--------|--------------|
| CRISP  | Code review agent that reviews changes for bugs, security, performance and readability |

## Adding a new plugin

1. Create a folder `plugins/<NAME>/` with `.claude-plugin/plugin.json`.
2. Add `skills/<skill-name>/SKILL.md` and/or `agents/<agent-name>.md`.
3. Add an entry for it in `.claude-plugin/marketplace.json`.
4. Commit and push.

## License

MIT
