# Cleanup After Work

## Worker at merge or stop

When work ends, review what you created at that point. Keep in-use items and items whose owner or state cannot be confirmed, and report them to the parent. In local work without simulators, pull requests, or tool-managed worktrees, only the steps for items you created apply. Do not run cleanup against a workspace another worker is using.

1. Save test results and evidence in the required location. For each simulator you created, match its name and UDID, confirm it is stopped, and delete it with the project's simulator procedure. Exclude names in `simulators.protected`. The cleanup script never starts or stops simulators.
2. Worktrees managed by another tool (for example, T3 under `~/.t3/worktrees` or the configured `worktrees.t3` path) are cleaned up through that tool.
3. For each ordinary worktree you created, confirm there are no uncommitted changes with `git -C <path> status --short --untracked-files=normal`, then remove it with `git worktree remove <path>`. Check `git worktree list --porcelain` for other registered worktrees inside the path: confirm the ownership, status, and end of use of each inner worktree independently first, and keep the outer worktree while any inner registered worktree remains, even if the inner one is ignored, locked, or managed by another tool. Removing a worktree also deletes ignored files inside it (for example `.env`); back up anything you need first. Build outputs inside the worktree go with it. A locked or in-use worktree stays in place and is reported.
4. Delete merged local branches with `git branch -d <branch>`. When a squash merge makes `-d` refuse, confirm through the project's forge interface or CLI that the pull request is `MERGED` from the same repository, targets the configured base branch, and its head commit equals `git rev-parse <branch>`; then `git branch -D <branch>` is safe. Without a matching merged PR, leave the branch for manual checking.
5. Remove scratch and build outputs outside worktrees that you created and do not need. Keep shared caches and user artifacts.

## After the parent closes the parent issue

Run the skill's cleanup script from the main checkout, or pass a repository or worktree path. The script lists items by default and changes nothing. Removal requires `--delete` with one or more explicit targets: `--worktree <absolute path>` or `--simulator <UDID>`. `--delete` without a target is rejected. `--repo` selects the repository scope and the worktree root whose `.agents/workspace.yml` is read (default: current directory); it is not proof of ownership.

```bash
# List worktrees, simulators, and build leftovers with decisions
"<skill-dir>/scripts/cleanup.sh" --repo <main-checkout>

# Remove one confirmed worktree (absolute path)
"<skill-dir>/scripts/cleanup.sh" --repo <main-checkout> --delete --worktree /abs/path/to/worktree

# Remove one confirmed simulator (exact UDID)
"<skill-dir>/scripts/cleanup.sh" --repo <main-checkout> --delete --simulator <UDID>
```

The script reads `.agents/workspace.yml` from the worktree root selected by `--repo` when present. `<base>` is the integration target branch name (`base`, default `main`). Without a config file, it checks only Git worktrees and branches and protects the default tool-managed worktree root. For solo work with no config, list the items, confirm the worktree you created is finished with, and pass its absolute path with `--delete --worktree`. Simulators are read only when `simulators` is configured.

The dry-run listing shows every item. Items that pass the safety checks are shown as needing confirmation of ownership and end of use, not as ready for deletion. Explicit selection is that confirmation. Even a selected item stays in place when it fails a safety check, and the script exits nonzero when a selected target is preserved.

The script never removes these items, even when selected:

- the main worktree, or a worktree checked out on the integration target branch (`base`)
- worktrees whose path contains another registered worktree, even if the nested worktree is ignored, locked, or managed by another tool
- tool-managed worktrees, unregistered folders under `worktrees.parent`, and build leftovers under `artifacts.directory` or `artifacts.external`
- worktrees with uncommitted changes, a lock, a missing path, or no local branch
- worktrees with an open pull request, an unconfirmed pull request state in a GitHub repository, or a branch that is neither merged by a matching pull request nor contained in the base under the PR and ancestor rules below
- simulators with a protected name, a booted or non-shutdown state, an invalid UDID, an open or unknown issue, or a name without an issue number

Pull request lookup runs only when the main checkout has a GitHub `origin`. A repository without a GitHub origin has no pull request lookup: a branch contained in the local `<base>` branch can be removed after explicit selection, using the existing ancestor check. With a GitHub origin, an unknown pull request state is preserved; an open pull request is preserved; a merged pull request proves the merge only when it is from the same repository (`isCrossRepository: false`), its `baseRefName` equals the configured `base`, and its `headRefOid` equals the worktree HEAD. When the pull request state is known (including when no pull request exists) and no open pull request exists, a branch contained in `origin/<base>` or the local `<base>` branch is eligible.

Branch deletion uses `git branch -D` when the branch tip equals the head commit of a verified merged pull request from the same repository targeting the configured base. Otherwise it tries `git branch -d`, and when `-d` refuses it falls back to `git branch -D` only if the branch commit is contained in the base. If the branch moved after the worktree was removed, the script leaves it in place. The script never starts or stops simulators; it only deletes a device already in `Shutdown` state with a valid UUID. Tests use stubs for simulator commands.

Deletion is limited to the two explicitly selected kinds:

- **Ordinary worktrees and their branches:** selected with `--worktree <absolute path>`; no uncommitted changes, not locked, not managed by another tool, not containing another registered worktree, not on the integration target branch; with a GitHub origin, either the branch tip equals the head commit of a merged same-repository pull request targeting `base`, or the pull request state is known with no open pull request and the commit is contained in `origin/<base>` or the local `<base>` branch; without a GitHub origin, the commit is contained in the local `<base>` branch.
- **Simulators:** selected with `--simulator <UDID>`; the name starts with `simulators.prefix` followed by a number that identifies a closed issue in the main checkout's GitHub repository (`simulators.number: issue`), the state is `Shutdown`, the UDID is a valid UUID, and the name is not in `simulators.protected`.

Removing a worktree also deletes ignored files inside it (for example `.env`); back up anything you need first. Worktrees that contain another registered worktree are preserved; tool-managed worktrees, unregistered folders, and build leftovers are listed only.
