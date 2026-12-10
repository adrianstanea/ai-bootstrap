# ai-bootstrap

Personal, project-neutral content for AI coding agents (Claude Code, GitHub Copilot): workflow
rules, a plugin marketplace, and one small adapter that lets the agent run a repository's own
git hooks. Installing and wiring it is left to standard tools.

| Concern | Tool | Where |
| --- | --- | --- |
| Install the user layer | chezmoi | [dotfiles](https://github.com/adrianstanea/dotfiles) (`features.aiTooling`) |
| Git hooks, file selection, pinned checkers | [prek](https://prek.j178.dev) | each repository's `.pre-commit-config.yaml` |
| Named tasks | [just](https://just.systems) | each repository's `justfile` |
| Agent hooks | the `agent-hooks` plugin | [plugins/agent-hooks](plugins/agent-hooks) |
| Commit policy and secret scan in every repository | config-based git hooks | dotfiles (`commitPolicy`, `securityTools`) |
| Pull request and push approvals | `permissions.ask` | `~/.claude/settings.json`, merged by the dotfiles |

Project rules override personal ones where they conflict.

## Install

The dotfiles do it on `chezmoi apply`:

- `~/.claude/CLAUDE.md` is fetched from [claude/CLAUDE.md](claude/CLAUDE.md) at a pinned ref.
- `~/.claude/settings.json` gets this repository as the `adrianstanea` marketplace
  (`extraKnownMarketplaces`), its plugins in `enabledPlugins` (Claude Code installs them on
  the next start), and ask rules for pushes and pull request actions.
- Third-party skills are installed with `gh skill install --scope user`.

## Plugins

| Plugin | Skills | Agents | Hooks |
| --- | --- | --- | --- |
| `agent-hooks` | | | PostToolUse, Stop, SessionStart, PreToolUse (graphify) |
| `git-workflow` | `gh`, `git-commit-messages`, `interactive-commit-planning`, `pr-review`, `pull-request-workflow` | `pr-reviewer` | |
| `agent-workflow` | `subagent-driven-development` | `implementer`, `validator` | |
| `ci` | `create-github-action-workflow-specification`, `github-actions-efficiency`, `github-actions-hardening` | | |
| `dev-practices` | `cpp-code-style`, `fuzz-finding-to-regression`, `python-like-rust` | `shell-reviewer` | |
| `diagrams` | `graphviz-diagrams`, `mermaid-diagrams` | | |

Each plugin's `.claude-plugin/plugin.json` and the [marketplace](.claude-plugin/marketplace.json)
are written by hand and checked by `claude plugin validate` (`just validate`).

## agent-hooks

`bin/agent-check` translates agent events into `prek run` calls; everything about what runs is
in the repository's prek config.

| Event | Runs |
| --- | --- |
| PostToolUse (Edit, Write) | `prek run --no-group slow --files <file>`; a fixer's rewrite is accepted on the rerun |
| Stop | `prek run --files <changes>`, then `--hook-stage manual`, on the branch's changes since the merge base plus untracked files |
| SessionStart | the graphify hint when `graphify-out/graph.json` exists; `.agents/invariants.md` after a compaction |
| PreToolUse (Bash, Grep, Read, Glob) | `graphify hook-guard` when the repository has a graph |

A failure is fed back to the model (exit 2). Stop remembers its last verdict per worktree, so
an unchanged tree is not checked twice and a failure already reported is not repeated inside
the same stop cycle. Without prek or a `.pre-commit-config.yaml`, nothing runs.

To shape what the agent runs, a repository tags slow hooks `groups: [slow]` (skipped on edit)
and puts gates that only make sense before stopping, such as a full test suite, in
`stages: [manual]`. Copilot uses the same adapter through [copilot/hooks.json](copilot/hooks.json)
with `agent-check` on PATH.

## Development

```sh
just          # list tasks
just ci       # validate, check-skills, the adapter tests, and every prek hook
prek install  # run the same hooks on commit
```

`just eval <plugin>` runs a plugin's model-backed eval cases with `claude plugin eval`; it
spends tokens and never runs in CI. `just quality` runs skillevaluator with the overlay in
[eval/](eval/).

Design records: [docs/adr/](docs/adr/).

## License

[BSD-3-Clause](LICENSE).
