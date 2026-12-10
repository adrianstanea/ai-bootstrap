# Copyright (c) 2026 Adrian Stanea
# SPDX-License-Identifier: BSD-3-Clause
"""agent-check against throwaway repositories with a small prek config. Needs git and prek."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

AGENT_CHECK = Path(__file__).resolve().parent.parent / "bin" / "agent-check"

# `lint` fails on a line containing BAD; `fix` rewrites "fixme" to "fixed" (a fixer);
# `slow` is excluded on edit; `manual-gate` only runs in the manual stage.
CONFIG = textwrap.dedent(
    r"""
    default_stages: [pre-commit]
    repos:
      - repo: local
        hooks:
          - id: fix
            name: fix
            entry: sed -i s/fixme/fixed/
            language: system
            files: \.txt$
          - id: lint
            name: lint
            entry: sh -c '! grep -n BAD "$@"' --
            language: system
            files: \.txt$
          - id: slow
            name: slow
            entry: sh -c 'echo slow-ran >> "$(git rev-parse --git-dir)/slow.log"' --
            language: system
            files: \.txt$
            groups: [slow]
          - id: manual-gate
            name: manual-gate
            entry: sh -c '! grep -n GATE_FAIL "$@"' --
            language: system
            files: \.txt$
            stages: [manual]
    """
)


@unittest.skipUnless(shutil.which("prek") and shutil.which("git"), "needs prek and git")
class AgentCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        (self.repo / ".pre-commit-config.yaml").write_text(CONFIG)
        (self.repo / "a.txt").write_text("ok\n")
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", "init")
        self.git("switch", "-q", "-c", "topic")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(
            ["git", "-C", str(self.repo), *args], check=True, capture_output=True
        )

    def run_check(self, *args, event=None, cwd=None):
        env = dict(os.environ)
        env.pop("CLAUDE_PROJECT_DIR", None)
        payload = {"cwd": str(cwd or self.repo), **(event or {})}
        return subprocess.run(
            [str(AGENT_CHECK), *args],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            env=env,
        )

    def edit(self, name, text):
        (self.repo / name).write_text(text)
        return {"tool_input": {"file_path": str(self.repo / name)}}

    def slow_runs(self):
        log = self.repo / ".git" / "slow.log"
        return log.read_text().count("slow-ran") if log.exists() else 0

    def test_post_edit_passes_and_skips_the_slow_group(self):
        result = self.run_check("post-edit", event=self.edit("b.txt", "fine\n"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.slow_runs(), 0)

    def test_post_edit_leaves_manual_hooks_to_stop(self):
        result = self.run_check("post-edit", event=self.edit("b.txt", "GATE_FAIL\n"))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_post_edit_feeds_back_a_failure(self):
        result = self.run_check("post-edit", event=self.edit("b.txt", "BAD\n"))
        self.assertEqual(result.returncode, 2)
        self.assertIn("lint", result.stderr)
        self.assertIn("b.txt", result.stderr)

    def test_post_edit_accepts_a_fixed_file(self):
        result = self.run_check("post-edit", event=self.edit("b.txt", "fixme\n"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.repo / "b.txt").read_text(), "fixed\n")

    def test_post_edit_reads_copilot_tool_args(self):
        (self.repo / "b.txt").write_text("BAD\n")
        event = {"toolName": "edit", "toolArgs": json.dumps({"path": "b.txt"})}
        self.assertEqual(self.run_check("post-edit", event=event).returncode, 2)

    def test_stop_runs_every_stage_on_branch_changes(self):
        (self.repo / "b.txt").write_text("GATE_FAIL\n")
        result = self.run_check("stop")
        self.assertEqual(result.returncode, 2)
        self.assertIn("manual", result.stderr)
        self.assertEqual(self.slow_runs(), 1)

    def test_stop_includes_committed_branch_changes(self):
        (self.repo / "c.txt").write_text("BAD\n")
        self.git("add", "c.txt")
        self.git("commit", "-q", "--no-verify", "-m", "c")
        self.assertEqual(self.run_check("stop").returncode, 2)

    def test_stop_does_not_repeat_unchanged_work(self):
        (self.repo / "b.txt").write_text("fine\n")
        self.assertEqual(self.run_check("stop").returncode, 0)
        self.assertEqual(self.run_check("stop").returncode, 0)
        self.assertEqual(self.slow_runs(), 1)

    def test_stop_lets_an_unchanged_failure_stop_inside_the_cycle(self):
        (self.repo / "b.txt").write_text("BAD\n")
        self.assertEqual(self.run_check("stop").returncode, 2)
        retry = self.run_check("stop", event={"stop_hook_active": True})
        self.assertEqual(retry.returncode, 0)
        # A new turn with the failure still present is blocked again.
        self.assertEqual(self.run_check("stop").returncode, 2)

    def test_stop_rechecks_after_a_change(self):
        (self.repo / "b.txt").write_text("BAD\n")
        self.assertEqual(self.run_check("stop").returncode, 2)
        (self.repo / "b.txt").write_text("fine\n")
        self.assertEqual(
            self.run_check("stop", event={"stop_hook_active": True}).returncode, 0
        )

    def test_repo_without_config_is_left_alone(self):
        (self.repo / ".pre-commit-config.yaml").unlink()
        self.assertEqual(self.run_check("stop").returncode, 0)
        self.assertEqual(
            self.run_check("post-edit", event=self.edit("b.txt", "BAD\n")).returncode, 0
        )

    def test_outside_a_repository_is_left_alone(self):
        outside = Path(self.tmp.name) / "plain"
        outside.mkdir()
        self.assertEqual(self.run_check("stop", cwd=outside).returncode, 0)

    def test_context_emits_invariants_only_after_compaction(self):
        (self.repo / ".agents").mkdir()
        (self.repo / ".agents" / "invariants.md").write_text("- Never use std::\n")
        self.assertEqual(
            self.run_check("context", event={"source": "startup"}).stdout, ""
        )
        compact = self.run_check("context", event={"source": "compact"})
        self.assertIn("Never use std::", compact.stdout)

    def test_follows_the_config_the_git_hook_was_installed_with(self):
        nested = self.repo / "sub"
        nested.mkdir()
        (nested / ".pre-commit-config.yaml").write_text(
            "repos:\n  - repo: local\n    hooks:\n      - id: nested-fail\n"
            "        name: nested-fail\n        entry: 'false'\n        language: system\n"
        )
        (nested / "x.txt").write_text("fine\n")
        edit = {"tool_input": {"file_path": str(nested / "x.txt")}}
        # Workspace mode (no -c): the nested project's failing hook runs.
        self.assertEqual(self.run_check("post-edit", event=edit).returncode, 2)
        subprocess.run(
            ["prek", "install", "-c", ".pre-commit-config.yaml"],
            cwd=self.repo,
            check=True,
            capture_output=True,
        )
        # Installed with -c: like `git commit`, only the root config applies.
        self.assertEqual(self.run_check("post-edit", event=edit).returncode, 0)

    def test_unknown_command_is_a_usage_error(self):
        self.assertEqual(self.run_check("bogus").returncode, 64)


if __name__ == "__main__":
    unittest.main()
