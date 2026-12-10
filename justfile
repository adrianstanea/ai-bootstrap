# Repository tasks. Run `just` to list them.
claude := env("CLAUDE_BIN", "claude")

default:
    @just --list

# Validate the marketplace and every plugin with Claude Code's own validator
validate:
    {{claude}} plugin validate .
    for plugin in plugins/*/; do {{claude}} plugin validate "$plugin"; done

# Agent Skills spec and the combined description budget (no standard tool covers the budget)
check-skills:
    python3 tools/check_skills.py plugins --strict-budget

# Static skill quality with skillevaluator, using the overlay in eval/
quality:
    for skill in plugins/*/skills/*/; do skillevaluator tier1 "$skill" --quality-config eval/skillevaluator-quality.yaml; done

# Model-backed eval cases of one plugin (spends tokens; never in CI), e.g. `just eval git-workflow`
eval plugin *args:
    {{claude}} plugin eval plugins/{{plugin}} {{args}}

# The agent-hooks adapter tests (need git and prek)
test:
    python3 -m unittest discover -s plugins/agent-hooks/tests

# Everything CI runs
ci: validate check-skills test
    prek run --all-files
