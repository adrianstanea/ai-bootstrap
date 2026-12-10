# 2. Standard tools instead of a custom engine

Status: accepted, 2026-12-10. Supersedes the "run from a checkout" and installer parts of
[0001](0001-layering.md); the layering itself stands.

## Context

The repository had grown its own versions of tools that already exist:

- the `ai-hooks` engine: checks, stages, globs, modes, docker exec and a staged view
- `core.hooksPath` shims and a pre-commit indirection
- a symlink farm with a manifest and a migrate list
- a settings merger and an installer
- a marketplace generator
- several eval runners

Each needed its own tests and documentation, and the checks hardcoded project commands where
neither people nor CI could run them.

## Decision

| Concern | Before | Now |
| --- | --- | --- |
| Git hooks, file selection, stages | `ai-hooks` + `githooks/` | prek and `.pre-commit-config.yaml`; installs config-based hooks (`hook.<name>.command`), so a repo's own `.git/hooks` keep running |
| Named tasks | none | just |
| Agent hooks | `ai-hooks hook <event>` | `agent-hooks` plugin; `agent-check` calls prek |
| Commit policy, secret scan | `ai-hooks` checks | the dotfiles' global config-based hooks |
| PR and push policy | regex guard on PreToolUse | `permissions.ask` rules |
| User install, settings merge | `bin/ai-bootstrap`, `merge_settings.py` | chezmoi (an external file and a `modify_` script) |
| External skills | `external-skills.json` | `gh skill install`, listed in the dotfiles |
| Linking a config repo into a project | `sync/` | GNU Stow (`--no-folding`), driven by the config repo's `justfile` |
| Marketplace | `build_marketplace.py` | hand-written manifests + `claude plugin validate` |
| Evals | `eval-headless.py`, `run-evals.sh`, `summarize-evals.py` | `claude plugin eval` |
| Hook benchmarks | `bench-hooks.py` | hyperfine |

Two pieces of custom code remain because no standard tool covers them. `agent-check` (about
200 lines) translates harness events into prek calls. `tools/check_skills.py` enforces the
combined description budget, which `claude plugin validate` does not check.

## Consequences

- A repository's checks are its prek hooks. The same hooks run on commit, from the agent
  loop, and in CI through `just ci`.
- Devcontainer support (`docker exec`) is gone. Hooks run where the agent and git run, which
  for the projects in use is already the devcontainer shell.
- The project-side research, including tests of prek, Stow and gitlint, is in
  `datax-rt-framework-ai-config/docs/adr/0001-standard-tooling.md`.
