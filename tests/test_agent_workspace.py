"""Layout and safety tests for the agent-workspace skill."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "agent-workspace"
CLEANUP = SKILL / "scripts" / "cleanup.sh"

FAKE_GH = r'''#!{python}
import json
import os
import sys

args = sys.argv[1:]
log = os.environ.get("FAKE_GH_LOG")
if log:
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(" ".join(args) + "\n")
with open(os.environ["FAKE_GH_DATA"], encoding="utf-8") as handle:
    data = json.load(handle)
if args[:2] == ["pr", "list"]:
    head = args[args.index("--head") + 1]
    if head in data.get("fail_heads", []):
        sys.exit(1)
    print(json.dumps(data.get("prs", {{}}).get(head, [])))
    sys.exit(0)
if args[:2] == ["issue", "view"]:
    number = args[2]
    if number in data.get("fail_issues", []) or number not in data.get("issues", {{}}):
        sys.exit(1)
    print(json.dumps({{"state": data["issues"][number]}}))
    sys.exit(0)
sys.exit(2)
'''

FAKE_XCRUN = r'''#!{python}
import json
import os
import sys

args = sys.argv[1:]
if args[:3] == ["simctl", "list", "devices"]:
    with open(os.environ["FAKE_XCRUN_DATA"], encoding="utf-8") as handle:
        print(json.dumps(json.load(handle)))
    sys.exit(0)
if args[:2] == ["simctl", "delete"]:
    with open(os.environ["FAKE_XCRUN_LOG"], "a", encoding="utf-8") as handle:
        handle.write(args[2] + "\n")
    sys.exit(0)
sys.exit(2)
'''


class Layout(unittest.TestCase):
    def test_license_frontmatter_and_required_files(self):
        license_text = (SKILL / "LICENSE.txt").read_text(encoding="utf-8")
        self.assertIn("MIT License", license_text)
        repository_license = ROOT / "LICENSE"
        if repository_license.is_file():
            self.assertEqual(license_text, repository_license.read_text(encoding="utf-8"))
        skill_md = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        frontmatter = re.match(r"---\n(.*?)\n---\n", skill_md, re.S)
        self.assertIsNotNone(frontmatter)
        self.assertRegex(frontmatter.group(1), r"(?m)^name: agent-workspace$")
        self.assertRegex(frontmatter.group(1), r"(?m)^license: MIT$")
        self.assertRegex(frontmatter.group(1), r"(?m)^description: .{40,}$")
        self.assertFalse((SKILL / "SKILL.ja.md").read_text(encoding="utf-8").startswith("---"))
        for relative in (
            "references/brief-common.md",
            "references/cleanup.md",
            "references/concurrency.md",
            "references/parallel-sessions.md",
            "references/test-scope.md",
            "assets/workspace.example.yml",
            "assets/ui-tests.example.md",
            "scripts/cleanup.sh",
        ):
            self.assertTrue((SKILL / relative).is_file(), relative)

    def test_documents_and_assets_have_japanese_siblings(self):
        files = []
        for path in sorted(SKILL.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(SKILL)
            if path.suffix == ".md" or (len(relative.parts) >= 2 and relative.parts[0] == "assets"):
                files.append(path)
        self.assertTrue(files)
        for path in files:
            with self.subTest(path=str(path.relative_to(SKILL))):
                if path.stem.endswith(".ja"):
                    sibling = path.with_name(path.stem[:-3] + path.suffix)
                else:
                    sibling = path.with_name(path.stem + ".ja" + path.suffix)
                self.assertTrue(sibling.is_file(), f"missing sibling: {sibling}")

    def test_relative_markdown_links_resolve(self):
        markdown = list(SKILL.rglob("*.md"))
        self.assertTrue(markdown)
        for path in markdown:
            text = path.read_text(encoding="utf-8")
            for target in re.findall(r"\[[^\]]*\]\(([^)]+)\)", text):
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                relative = target.split("#", 1)[0]
                if not relative:
                    continue
                with self.subTest(path=str(path.relative_to(SKILL)), target=target):
                    resolved = (path.parent / relative).resolve()
                    if relative.startswith("../../"):
                        if (SKILL.parent / "test-selection").exists():
                            self.assertTrue(resolved.exists(), target)
                        continue
                    self.assertTrue(resolved.exists(), target)

    def test_cleanup_script_is_executable(self):
        self.assertTrue(os.access(CLEANUP, os.X_OK))
        self.assertTrue((SKILL / "scripts" / "cleanup.sh").read_text(encoding="utf-8").startswith(
            "#!/usr/bin/env bash\n"
        ))

    def test_example_config_keeps_the_configured_sections(self):
        for name in ("workspace.example.yml", "workspace.example.ja.yml"):
            text = (SKILL / "assets" / name).read_text(encoding="utf-8")
            for key in ("base:", "brief:", "worktrees:", "simulators:", "nightly:", "tests:", "artifacts:"):
                self.assertIn(key, text, f"{name}: {key}")


class CleanupScript(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.home = self.root / "home"
        self.home.mkdir()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.gh_data = self.root / "gh.json"
        self.gh_log = self.root / "gh.log"
        self.xcrun_data = self.root / "xcrun.json"
        self.xcrun_log = self.root / "xcrun.log"
        self.gh_data.write_text(json.dumps({"prs": {}, "issues": {}, "fail_heads": [], "fail_issues": []}))
        self.xcrun_data.write_text(json.dumps({"devices": {}}))
        self.install_fake("gh", FAKE_GH)
        self.install_fake("xcrun", FAKE_XCRUN)
        self.env = {
            **os.environ,
            "HOME": str(self.home),
            "PATH": f"{self.bin}:{os.environ.get('PATH', '')}",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_SYSTEM": "/dev/null",
            "GIT_TERMINAL_PROMPT": "0",
            "FAKE_GH_DATA": str(self.gh_data),
            "FAKE_GH_LOG": str(self.gh_log),
            "FAKE_XCRUN_DATA": str(self.xcrun_data),
            "FAKE_XCRUN_LOG": str(self.xcrun_log),
        }
        self.git_exe = shutil.which("git")
        self.assertIsNotNone(self.git_exe)
        self.assertIsNotNone(shutil.which("ruby"))

    def install_fake(self, name, template):
        path = self.bin / name
        path.write_text(template.format(python=sys.executable), encoding="utf-8")
        path.chmod(0o755)

    def git(self, *args, cwd=None, check=True):
        proc = subprocess.run(
            [self.git_exe, *args], cwd=cwd or self.repo, env=self.env, capture_output=True, text=True
        )
        if check:
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return proc

    def init_repo(self):
        self.git("init", "-q")
        self.git("symbolic-ref", "HEAD", "refs/heads/main")
        self.git("config", "user.name", "Test User")
        self.git("config", "user.email", "test@example.invalid")
        (self.repo / "base.txt").write_text("base\n", encoding="utf-8")
        self.git("add", "base.txt")
        self.git("commit", "-qm", "init")

    def worktree_at(self, path, branch, start="main"):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.git("worktree", "add", "-q", "-b", branch, str(path), start)
        return Path(path)

    def worktree(self, name, branch, start="main"):
        return self.worktree_at(self.root / name, branch, start)

    def commit(self, cwd, name, content):
        (Path(cwd) / name).write_text(content, encoding="utf-8")
        self.git("add", name, cwd=cwd)
        self.git("commit", "-qm", f"add {name}", cwd=cwd)
        return self.git("rev-parse", "HEAD", cwd=cwd).stdout.strip()

    def merge_main(self, branch):
        self.git("merge", "-q", "--ff-only", branch)

    def branch_exists(self, branch):
        return self.git("show-ref", "--verify", "--quiet", f"refs/heads/{branch}", check=False).returncode == 0

    def worktree_registered(self, path):
        listing = self.git("worktree", "list", "--porcelain").stdout
        return f"worktree {path}" in listing.splitlines()

    def write_config(self, text):
        config = self.repo / ".agents" / "workspace.yml"
        config.parent.mkdir(exist_ok=True)
        config.write_text(text, encoding="utf-8")

    def set_gh(self, prs=None, issues=None, fail_heads=None, fail_issues=None):
        self.gh_data.write_text(json.dumps({
            "prs": prs or {},
            "issues": issues or {},
            "fail_heads": fail_heads or [],
            "fail_issues": fail_issues or [],
        }), encoding="utf-8")

    def set_xcrun(self, devices):
        self.xcrun_data.write_text(json.dumps({"devices": {"TestRuntime": devices}}), encoding="utf-8")

    def run_cleanup(self, *args, repo=True):
        command = [str(CLEANUP)]
        if repo:
            command += ["--repo", str(self.repo)]
        command += list(args)
        return subprocess.run(
            command, cwd=self.root, env=self.env, capture_output=True, text=True
        )

    def block_for(self, output, marker):
        needle = f"\n- {marker}\n"
        self.assertIn(needle, output)
        return output.split(needle, 1)[1].split("\n- ", 1)[0]

    def assert_preserved(self, path, branch):
        self.assertTrue(Path(path).is_dir(), path)
        self.assertTrue(self.worktree_registered(path), path)
        self.assertTrue(self.branch_exists(branch), branch)

    def test_help_usage_and_non_git_directory(self):
        help_result = self.run_cleanup("--help", repo=False)
        self.assertEqual(help_result.returncode, 0)
        self.assertIn("Usage: cleanup.sh", help_result.stdout)
        self.assertIn("--worktree", help_result.stdout)
        self.assertIn("--simulator", help_result.stdout)
        missing = subprocess.run([str(CLEANUP), "--repo"], env=self.env, capture_output=True, text=True)
        self.assertEqual(missing.returncode, 2)
        unknown = subprocess.run([str(CLEANUP), "--unknown"], env=self.env, capture_output=True, text=True)
        self.assertEqual(unknown.returncode, 2)
        plain = self.root / "not-a-repository"
        plain.mkdir()
        non_git = subprocess.run([str(CLEANUP), "--repo", str(plain)], env=self.env,
                                 capture_output=True, text=True)
        self.assertNotEqual(non_git.returncode, 0)
        self.assertIn("Git repository", non_git.stderr)

    def test_config_free_local_worktree_dry_run_and_explicit_delete(self):
        self.init_repo()
        merged = self.worktree("wt-merged", "merged")
        self.commit(merged, "merged.txt", "merged\n")
        self.merge_main("merged")

        locked = self.worktree("wt-locked", "locked")
        self.commit(locked, "locked.txt", "locked\n")
        self.merge_main("locked")
        self.git("worktree", "lock", "--reason", "in use", str(locked))

        other = self.worktree("wt-other", "other")
        self.commit(other, "other.txt", "other\n")
        self.merge_main("other")

        dirty = self.worktree("wt-dirty", "dirty")
        (dirty / "scratch.txt").write_text("untracked\n", encoding="utf-8")

        unmerged = self.worktree("wt-unmerged", "unmerged")
        self.commit(unmerged, "unmerged.txt", "unmerged\n")

        dry = self.run_cleanup()
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        output = dry.stdout
        self.assertNotIn("decision: safe to remove", output)
        self.assertIn("confirm ownership and end of use", self.block_for(output, merged))
        self.assertIn("confirm ownership and end of use", self.block_for(output, other))
        self.assertIn("ignored files", output)
        self.assertIn(".env", output)
        self.assertIn("locked (in use or marked to keep)", self.block_for(output, locked))
        self.assertIn("uncommitted changes present", self.block_for(output, dirty))
        self.assertIn("PR: not applicable (no GitHub origin)", self.block_for(output, unmerged))
        self.assertIn("branch not contained in base (no PR lookup)",
                      self.block_for(output, unmerged))
        self.assertIn("Eligible when explicitly selected: 2", output)
        self.assertIn("Check manually: 3", output)
        self.assertIn("List only. To remove a confirmed item", output)
        for path, branch in ((merged, "merged"), (other, "other"), (locked, "locked"),
                             (dirty, "dirty"), (unmerged, "unmerged")):
            self.assert_preserved(path, branch)
        self.assertFalse(self.xcrun_log.exists())
        self.assertFalse(self.gh_log.exists())

        bulk = self.run_cleanup("--delete")
        self.assertEqual(bulk.returncode, 2)
        self.assertIn("--worktree", bulk.stderr)
        for path, branch in ((merged, "merged"), (other, "other"), (locked, "locked"),
                             (dirty, "dirty"), (unmerged, "unmerged")):
            self.assert_preserved(path, branch)

        relative = self.run_cleanup("--delete", "--worktree", "relative/path")
        self.assertEqual(relative.returncode, 2)
        self.assertIn("absolute path", relative.stderr)

        deleted = self.run_cleanup("--delete", "--worktree", str(merged))
        self.assertEqual(deleted.returncode, 0, deleted.stdout + deleted.stderr)
        self.assertFalse(merged.exists())
        self.assertFalse(self.branch_exists("merged"))
        self.assertFalse(self.worktree_registered(merged))
        for path, branch in ((other, "other"), (locked, "locked"), (dirty, "dirty"),
                             (unmerged, "unmerged")):
            self.assert_preserved(path, branch)
        self.assertIn("Removed: 1", deleted.stdout)
        self.assertIn("Not selected (preserved): 1", deleted.stdout)
        self.assertIn("git branch -d", deleted.stdout)
        self.assertTrue((self.repo / "base.txt").is_file())
        self.assertEqual(self.git("symbolic-ref", "HEAD").stdout.strip(), "refs/heads/main")

        deleted_other = self.run_cleanup("--delete", "--worktree", str(other))
        self.assertEqual(deleted_other.returncode, 0, deleted_other.stdout + deleted_other.stderr)
        self.assertFalse(other.exists())
        self.assertFalse(self.branch_exists("other"))
        self.assertIn("Removed: 1", deleted_other.stdout)

        refused = self.run_cleanup(
            "--delete", "--worktree", str(locked), "--worktree", str(dirty),
            "--worktree", str(unmerged),
        )
        self.assertEqual(refused.returncode, 1, refused.stdout + refused.stderr)
        for path, branch in ((locked, "locked"), (dirty, "dirty"), (unmerged, "unmerged")):
            self.assert_preserved(path, branch)
        self.assertIn("Removed: 0", refused.stdout)
        self.assertIn("Selected but preserved: 3", refused.stdout)

    def test_pr_and_origin_base_rules_preserve_unsafe_worktrees(self):
        self.init_repo()
        self.git("remote", "add", "origin", "git@github.com:owner/repo.git")

        def make(name, branch):
            path = self.worktree(name, branch)
            sha = self.commit(path, f"{branch}.txt", f"{branch}\n")
            return path, sha

        pr_merged, sha_merged = make("wt-pr-merged", "pr-merged")
        pr_base_mismatch, sha_base_mismatch = make("wt-pr-base", "pr-base-mismatch")
        pr_mismatch, _ = make("wt-pr-mismatch", "pr-mismatch")
        pr_open, sha_open = make("wt-pr-open", "pr-open")
        pr_foreign, sha_foreign = make("wt-pr-foreign", "pr-foreign")
        pr_unknown, _ = make("wt-pr-unknown", "pr-unknown")
        remote_contained, sha_remote = make("wt-remote", "remote-contained")
        self.git("update-ref", "refs/remotes/origin/main", sha_remote)
        unknown_in_base, sha_unknown_in_base = make("wt-unknown-base", "unknown-in-base")
        self.merge_main("unknown-in-base")
        open_in_base, sha_open_in_base = make("wt-open-base", "open-in-base")
        self.merge_main("open-in-base")
        self.set_gh(
            prs={
                "pr-merged": [{"number": 1, "state": "MERGED", "headRefOid": sha_merged,
                               "isCrossRepository": False, "baseRefName": "main"}],
                "pr-base-mismatch": [{"number": 5, "state": "MERGED",
                                      "headRefOid": sha_base_mismatch,
                                      "isCrossRepository": False, "baseRefName": "release"}],
                "pr-mismatch": [{"number": 2, "state": "MERGED", "headRefOid": "0" * 40,
                                 "isCrossRepository": False, "baseRefName": "main"}],
                "pr-open": [{"number": 3, "state": "OPEN", "headRefOid": sha_open,
                             "isCrossRepository": False, "baseRefName": "main"}],
                "pr-foreign": [{"number": 4, "state": "MERGED", "headRefOid": sha_foreign,
                                "isCrossRepository": True, "baseRefName": "main"}],
                "open-in-base": [{"number": 6, "state": "OPEN",
                                  "headRefOid": sha_open_in_base,
                                  "isCrossRepository": False, "baseRefName": "main"}],
                "remote-contained": [],
            },
            fail_heads=["pr-unknown", "unknown-in-base"],
        )

        dry = self.run_cleanup()
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        output = dry.stdout
        self.assertNotIn("decision: safe to remove", output)
        self.assertIn("confirm ownership and end of use", self.block_for(output, pr_merged))
        self.assertIn("contained in base: no", self.block_for(output, pr_merged))
        self.assertIn("confirm ownership and end of use", self.block_for(output, remote_contained))
        self.assertIn("contained in base: yes (origin/main)", self.block_for(output, remote_contained))
        self.assertIn("PR not merged and branch not contained in base",
                      self.block_for(output, pr_base_mismatch))
        self.assertIn("PR not merged and branch not contained in base",
                      self.block_for(output, pr_mismatch))
        self.assertIn("open PR exists", self.block_for(output, pr_open))
        self.assertIn("PR not merged and branch not contained in base", self.block_for(output, pr_foreign))
        self.assertIn("PR status unknown", self.block_for(output, pr_unknown))
        self.assertIn("contained in base: yes (main)", self.block_for(output, unknown_in_base))
        self.assertIn("PR status unknown", self.block_for(output, unknown_in_base))
        self.assertIn("contained in base: yes (main)", self.block_for(output, open_in_base))
        self.assertIn("open PR exists", self.block_for(output, open_in_base))
        self.assertIn("Eligible when explicitly selected: 2", output)
        self.assertIn("Check manually: 7", output)
        self.assertIn("-R owner/repo", self.gh_log.read_text(encoding="utf-8"))
        self.assertFalse(self.xcrun_log.exists())

        bulk = self.run_cleanup("--delete")
        self.assertEqual(bulk.returncode, 2)
        for path, branch in ((pr_merged, "pr-merged"), (remote_contained, "remote-contained"),
                             (pr_base_mismatch, "pr-base-mismatch"), (pr_mismatch, "pr-mismatch"),
                             (pr_open, "pr-open"), (pr_foreign, "pr-foreign"),
                             (pr_unknown, "pr-unknown"), (unknown_in_base, "unknown-in-base"),
                             (open_in_base, "open-in-base")):
            self.assert_preserved(path, branch)

        deleted = self.run_cleanup(
            "--delete", "--worktree", str(pr_merged), "--worktree", str(remote_contained)
        )
        self.assertEqual(deleted.returncode, 0, deleted.stdout + deleted.stderr)
        for path, branch in ((pr_merged, "pr-merged"), (remote_contained, "remote-contained")):
            self.assertFalse(path.exists())
            self.assertFalse(self.branch_exists(branch))
            self.assertFalse(self.worktree_registered(path))
        for path, branch in ((pr_base_mismatch, "pr-base-mismatch"), (pr_mismatch, "pr-mismatch"),
                             (pr_open, "pr-open"), (pr_foreign, "pr-foreign"),
                             (pr_unknown, "pr-unknown"), (unknown_in_base, "unknown-in-base"),
                             (open_in_base, "open-in-base")):
            self.assert_preserved(path, branch)
        self.assertIn("Removed: 2", deleted.stdout)
        self.assertIn("git branch -D", deleted.stdout)

        refused = self.run_cleanup("--delete", "--worktree", str(pr_open))
        self.assertEqual(refused.returncode, 1, refused.stdout + refused.stderr)
        self.assert_preserved(pr_open, "pr-open")
        self.assertIn("Selected but preserved: 1", refused.stdout)

    def test_tool_managed_worktrees_unregistered_folders_and_artifacts_are_preserved(self):
        self.init_repo()
        self.write_config(
            "base: main\n"
            "worktrees:\n"
            "  parent: ../sandboxes\n"
            "  t3: ../tool-worktrees\n"
            "artifacts:\n"
            "  directory: build/\n"
            "  external:\n"
            "    - ~/cache/example-build\n"
        )
        managed = self.worktree_at(self.root / "tool-worktrees" / "managed", "managed")
        self.commit(managed, "managed.txt", "managed\n")
        self.merge_main("managed")
        normal = self.worktree("wt-normal", "normal")
        self.commit(normal, "normal.txt", "normal\n")
        self.merge_main("normal")

        orphan = self.root / "sandboxes" / "orphan"
        orphan.mkdir(parents=True)
        (orphan / "keep.txt").write_text("keep\n", encoding="utf-8")
        internal_build = self.repo / "build"
        internal_build.mkdir()
        (internal_build / "out.txt").write_text("build\n", encoding="utf-8")
        external_build = self.home / "cache" / "example-build"
        external_build.mkdir(parents=True)
        (external_build / "cache.txt").write_text("cache\n", encoding="utf-8")

        dry = self.run_cleanup()
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        output = dry.stdout
        self.assertIn("clean up with the managing tool", self.block_for(output, managed))
        self.assertNotIn("decision: safe to remove", output)
        self.assertIn("confirm ownership and end of use", self.block_for(output, normal))
        self.assertIn("unregistered folder", self.block_for(output, orphan))
        self.assertIn(str(internal_build), output)
        self.assertIn(str(external_build), output)
        self.assertIn("Eligible when explicitly selected: 1", output)
        self.assertIn("Managed by another tool: 1", output)
        self.assertIn("Build leftovers: 2", output)
        self.assert_preserved(managed, "managed")
        self.assertTrue(orphan.is_dir())
        self.assertTrue((internal_build / "out.txt").is_file())
        self.assertTrue((external_build / "cache.txt").is_file())

        bulk = self.run_cleanup("--delete")
        self.assertEqual(bulk.returncode, 2)
        self.assert_preserved(normal, "normal")

        deleted = self.run_cleanup("--delete", "--worktree", str(normal))
        self.assertEqual(deleted.returncode, 0, deleted.stdout + deleted.stderr)
        self.assertFalse(normal.exists())
        self.assertFalse(self.branch_exists("normal"))
        self.assert_preserved(managed, "managed")
        self.assertTrue(orphan.is_dir())
        self.assertTrue((orphan / "keep.txt").is_file())
        self.assertTrue((internal_build / "out.txt").is_file())
        self.assertTrue((external_build / "cache.txt").is_file())
        self.assertIn("Removed: 1", deleted.stdout)

        refused = self.run_cleanup("--delete", "--worktree", str(managed))
        self.assertEqual(refused.returncode, 1, refused.stdout + refused.stderr)
        self.assert_preserved(managed, "managed")
        self.assertIn("Selected but preserved: 1", refused.stdout)

        orphan_target = self.run_cleanup("--delete", "--worktree", str(orphan))
        self.assertEqual(orphan_target.returncode, 1, orphan_target.stdout + orphan_target.stderr)
        self.assertTrue(orphan.is_dir())
        self.assertIn("selected worktree not found", orphan_target.stdout)

    def test_default_tool_managed_root_is_protected_without_config(self):
        self.init_repo()
        managed = self.worktree_at(self.home / ".t3" / "worktrees" / "wt", "default-managed")
        self.commit(managed, "managed.txt", "managed\n")
        self.merge_main("default-managed")
        dry = self.run_cleanup()
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        self.assertIn("clean up with the managing tool", self.block_for(dry.stdout, managed))
        self.assertIn("Managed by another tool: 1", dry.stdout)
        deleted = self.run_cleanup("--delete", "--worktree", str(managed))
        self.assertEqual(deleted.returncode, 1, deleted.stdout + deleted.stderr)
        self.assert_preserved(managed, "default-managed")
        self.assertIn("Removed: 0", deleted.stdout)
        self.assertIn("Selected but preserved: 1", deleted.stdout)

    def test_simulators_keep_protected_in_use_open_and_unknown_devices(self):
        self.init_repo()
        self.git("remote", "add", "origin", "https://github.com/owner/repo.git")
        self.write_config(
            "base: main\n"
            "simulators:\n"
            "  prefix: \"Example \"\n"
            "  number: issue\n"
            "  protected: [\"Example CI\"]\n"
        )
        devices = [
            {"name": "Example CI", "udid": "11111111-1111-1111-1111-111111111111", "state": "Shutdown"},
            {"name": "Example 25", "udid": "22222222-2222-2222-2222-222222222222", "state": "Shutdown"},
            {"name": "Example 26", "udid": "33333333-3333-3333-3333-333333333333", "state": "Shutdown"},
            {"name": "Example 27", "udid": "44444444-4444-4444-4444-444444444444", "state": "Booted"},
            {"name": "Example 28", "udid": "55555555-5555-5555-5555-555555555555", "state": "Shutdown"},
            {"name": "Example staging", "udid": "66666666-6666-6666-6666-666666666666", "state": "Shutdown"},
            {"name": "Other 25", "udid": "77777777-7777-7777-7777-777777777777", "state": "Shutdown"},
        ]
        self.set_xcrun(devices)
        self.set_gh(issues={"25": "CLOSED", "26": "OPEN", "27": "CLOSED"})

        dry = self.run_cleanup()
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        output = dry.stdout
        self.assertNotIn("decision: safe to remove", output)
        self.assertIn("confirm ownership and end of use", self.block_for(output, "Example 25"))
        self.assertIn("protected name", self.block_for(output, "Example CI"))
        self.assertIn("issue is not CLOSED (OPEN)", self.block_for(output, "Example 26"))
        self.assertIn("in use (Booted)", self.block_for(output, "Example 27"))
        self.assertIn("issue state unknown", self.block_for(output, "Example 28"))
        self.assertIn("cannot read issue number from name", self.block_for(output, "Example staging"))
        self.assertNotIn("Other 25", output)
        self.assertIn("Eligible when explicitly selected: 1", output)
        self.assertIn("Check manually: 5", output)
        self.assertFalse(self.xcrun_log.exists())

        bulk = self.run_cleanup("--delete")
        self.assertEqual(bulk.returncode, 2)
        self.assertFalse(self.xcrun_log.exists())

        deleted = self.run_cleanup(
            "--delete", "--simulator", "22222222-2222-2222-2222-222222222222"
        )
        self.assertEqual(deleted.returncode, 0, deleted.stdout + deleted.stderr)
        self.assertEqual(self.xcrun_log.read_text(encoding="utf-8").splitlines(),
                         ["22222222-2222-2222-2222-222222222222"])
        self.assertIn("Removed: 1", deleted.stdout)
        self.assertIn("-R owner/repo", self.gh_log.read_text(encoding="utf-8"))

        refused = self.run_cleanup(
            "--delete", "--simulator", "11111111-1111-1111-1111-111111111111",
            "--simulator", "44444444-4444-4444-4444-444444444444",
        )
        self.assertEqual(refused.returncode, 1, refused.stdout + refused.stderr)
        self.assertEqual(self.xcrun_log.read_text(encoding="utf-8").splitlines(),
                         ["22222222-2222-2222-2222-222222222222"])
        self.assertIn("Selected but preserved: 2", refused.stdout)

        partial = self.run_cleanup("--delete", "--simulator", "2222")
        self.assertEqual(partial.returncode, 1, partial.stdout + partial.stderr)
        self.assertIn("selected simulator not found", partial.stdout)
        self.assertEqual(self.xcrun_log.read_text(encoding="utf-8").splitlines(),
                         ["22222222-2222-2222-2222-222222222222"])

    def test_probe_scenario_requires_explicit_target_and_protects_base_and_main(self):
        self.init_repo()
        self.git("switch", "-qc", "side")
        base_worktree = self.root / "base"
        base_worktree.parent.mkdir(parents=True, exist_ok=True)
        self.git("worktree", "add", "-q", str(base_worktree), "main")
        concurrent = self.worktree("concurrent", "concurrent")

        dry = self.run_cleanup()
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        output = dry.stdout
        self.assertNotIn("decision: safe to remove", output)
        self.assertIn("integration target branch (main)", self.block_for(output, base_worktree))
        self.assertIn("confirm ownership and end of use", self.block_for(output, concurrent))
        self.assertIn("Eligible when explicitly selected: 1", output)
        self.assertIn("Check manually: 1", output)
        self.assert_preserved(base_worktree, "main")
        self.assert_preserved(concurrent, "concurrent")

        bulk = self.run_cleanup("--delete")
        self.assertEqual(bulk.returncode, 2)
        self.assert_preserved(base_worktree, "main")
        self.assert_preserved(concurrent, "concurrent")

        base_refused = self.run_cleanup("--delete", "--worktree", str(base_worktree))
        self.assertEqual(base_refused.returncode, 1, base_refused.stdout + base_refused.stderr)
        self.assert_preserved(base_worktree, "main")
        self.assertIn("Selected but preserved: 1", base_refused.stdout)

        main_refused = self.run_cleanup("--delete", "--worktree", str(self.repo))
        self.assertEqual(main_refused.returncode, 1, main_refused.stdout + main_refused.stderr)
        self.assertTrue((self.repo / "base.txt").is_file())
        self.assertIn("main worktree", main_refused.stdout)
        self.assertIn("Selected but preserved: 1", main_refused.stdout)

        deleted = self.run_cleanup("--delete", "--worktree", str(concurrent))
        self.assertEqual(deleted.returncode, 0, deleted.stdout + deleted.stderr)
        self.assertFalse(concurrent.exists())
        self.assertFalse(self.branch_exists("concurrent"))
        self.assert_preserved(base_worktree, "main")
        self.assertIn("Removed: 1", deleted.stdout)
        self.assertEqual(self.git("symbolic-ref", "HEAD").stdout.strip(), "refs/heads/side")

    def test_ignored_files_are_warned_and_removed_with_selected_worktree(self):
        self.init_repo()
        ignored = self.worktree("wt-ignored", "ignored")
        (ignored / ".gitignore").write_text(".env\n", encoding="utf-8")
        self.git("add", ".gitignore", cwd=ignored)
        self.git("commit", "-qm", "ignore env", cwd=ignored)
        self.merge_main("ignored")
        (ignored / ".env").write_text("SECRET=value\n", encoding="utf-8")
        self.assertEqual(self.git("status", "--porcelain", cwd=ignored).stdout, "")

        dry = self.run_cleanup()
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        self.assertIn("ignored files", dry.stdout)
        self.assertIn(".env", dry.stdout)
        self.assertIn("confirm ownership and end of use", self.block_for(dry.stdout, ignored))
        self.assertTrue((ignored / ".env").is_file())

        deleted = self.run_cleanup("--delete", "--worktree", str(ignored))
        self.assertEqual(deleted.returncode, 0, deleted.stdout + deleted.stderr)
        self.assertFalse(ignored.exists())
        self.assertFalse(self.branch_exists("ignored"))
        self.assertIn("Removed: 1", deleted.stdout)

    def test_invalid_configuration_stops_before_listing_or_deletion(self):
        self.init_repo()
        self.write_config("base: bad..name\n")
        result = self.run_cleanup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("base", result.stderr)
        self.write_config(
            "base: main\n"
            "simulators:\n"
            "  prefix: \"Example \"\n"
            "  number: branch\n"
            "  protected: []\n"
        )
        result = self.run_cleanup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("simulators.number", result.stderr)
        self.assertFalse(self.xcrun_log.exists())
        self.assertFalse(self.gh_log.exists())


if __name__ == "__main__":
    unittest.main()
