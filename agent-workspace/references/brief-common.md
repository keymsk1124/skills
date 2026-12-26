# Worker Brief and Handoff Record

The parent adds the worker steps below after the issue or request. Fill each `<...>` from `.agents/workspace.yml`, the project's workflow rules, and the documents those rules reference. Replace `<base>` with the integration target branch name (`base`, default `main`). Include the execution steps referenced by `brief`. Pass only the items this task needs; a task with no matching config omits the related items and follows the project's existing documents.

## Handoff record

Use this same short record in the issue or conversation for the brief, progress notes, and the final report. A separate document is optional.

```markdown
- Goal and acceptance IDs: <required outcome and acceptance criteria>
- Scope and non-goals: <files or areas in scope; what stays unchanged>
- Target version: <base branch and commit or diff under change>
- Verification and evidence: <commands, scope, results, artifact paths or links; state anything not run or unverified>
- Risks: <known failures, unresolved items, out-of-scope concerns>
- Next owner or decision: <parent, another worker, requester, or decision needed>
```

## Worker steps

Use the items that match the repository and task. In a repository without pull requests, nightly CI, simulators, or remote branches, the related items are simply absent.

- Before starting and before merging, when the repository has an `origin` remote and a configured base, run `git fetch origin` and check new commits with `git log HEAD..origin/<base>`. Take in changes that touch your scope and rerun the affected verification. In a local-only repository, confirm the base branch and current commit before starting and before integrating.
- Run the verification floor: the project's required tests (`<tests.required>` or the commands in `brief`), the classes or targets that `<tests.map>` selects for changed files in `<tests.ui>`, and every test in each changed test file. Add optional selection results only as extra tests, per [Verification Scope and Result Acceptance](test-scope.md). Report commands, scope, results, and artifact locations in the handoff record.
- When the project configures simulators, name each device `<simulators.prefix>` followed by the issue number from `<simulators.number>`. Leave names in `<simulators.protected>` untouched. Stop the devices you used after tests, whether tests pass or fail, using the project's procedure in `brief`.
- When the project configures `artifacts.directory`, place build outputs and test results under `<artifacts.directory>` in your worktree.
- When `fork: Resource temporarily unavailable` appears, stop starting new commands and workers, and report it to the parent.
- When the work merges or you stop the task, follow the skill's cleanup procedure (`references/cleanup.md`) for the worktrees, local branches, simulators, and scratch files you created. Leave in-use items and items whose owner or state is unknown, and report them. Worktrees managed by another tool (for example, T3) are cleaned up through that tool.

## Handling Findings

Workers, parents, and direct execution use the same criteria.

- Follow the request and existing acceptance criteria and contracts. Keep required verification and approvals intact.
- Decide whether to fix or defer an additional problem from the path that produces it during normal human or AI operation, the actual harm, and the cost of the fix, tests, and maintenance. Rare or hypothetical conditions with little actual harm are deferred by default.
- Address major harm such as data loss, permission breaches, or unintended billing even when it is infrequent. For a major out-of-scope risk, do not fix it inside the current task: a delegated worker reports it to the parent, and direct execution and the top-level parent report it to the requester and ask before widening scope.
- Do not add specifications or agreements just to fix an exception.
- Once the requirements and required verification are met with no major problem, do not repeat extra checks or returns solely for minor findings.
