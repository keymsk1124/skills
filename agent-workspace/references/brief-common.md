# Worker Brief and Handoff Record

The parent adds the worker steps below after the issue or request. Fill each `<...>` from `.agents/workspace.yml`, the project's workflow rules, and the documents those rules reference. Replace `<base>` with the integration target branch name (`base`, default `main`). Include the execution steps referenced by `brief`. Pass only the items this task needs; a task with no matching config omits the related items and follows the project's existing documents.

## Structured handoff record

Keep one local UTF-8 JSON record per actual handoff chain in the consuming project, by default `.agents/delivery/<id>.json`; the project may specify another safe location and use a safe filename. The parent or coordinator owns updates. Concurrent workers return structured deltas with the same record `id` and the base version or record revision they started from; the coordinator reconciles them into that one record. Store facts once and refer to code, logs, approvals, and artifacts; never put secrets, credentials, or private data in the record or its views. A short reply with no handoff creates no record, and a small handoff can use a single relevant stage.

Use this structure for the brief, progress handoffs, and the final report. The full contract and optional check and view commands live in `product-delivery` when the project uses that workflow; agent-workspace works standalone with this same minimal structure and needs no scripts or config.

```json
{"schema_version":1,"id":"T1","feature":"Label","goal":"Fix typo; AC1: label reads correctly","acceptance":[{"id":"AC1","criterion":"Label reads correctly"}],"result":{"change":"Title fixed"},"handoffs":[{"id":"h1","stage":"implement","owner":"Editor","status":"done","inputs":["/goal"],"outputs":["/result"],"acceptance_ids":["AC1"]}]}
```

- Top level: `schema_version: 1`, a stable nonempty `id`, nonempty `feature` and `goal`, and a nonempty ordered `handoffs` list. Put work-specific facts in named payloads as needed, such as `scope` (in scope, non-goals, `scope.base` for the base branch, and `scope.commit` for a candidate commit or diff reference), `target` (release environment), `result` (outcome or change), `verification` (commands, scope, results, evidence, and anything not run), `risks`, `decisions`, and `artifacts`. Use `acceptance: [{id, criterion}]` when acceptance IDs are used. Never add a second overall status field.
- Each handoff entry has a unique event `id`, `stage` (`plan`, `design`, `implement`, `verify`, `release`, or `observe`), `owner`, `status` (`done`, `pending`, or `blocked`), and `inputs` and `outputs` as arrays of local JSON Pointers to actual facts in this record. Done entries have at least one output; pending or blocked entries may have none. Optional fields are `decision`, `skills` really used, `acceptance_ids`, `evidence` artifact references, and `next` (`owner`, `action`, optional `stage`).
- Keep a handoff open with `next` until the receiver completes it; a finished request may omit `next`. Add new events with new unique ids for returns, reviews, and rework, and keep pointers resolving to actual facts when revising. Partial flow and a single-stage small handoff are valid. Do not keep an editable prose shadow; if a generated Markdown or HTML view is available, write it to a separate file from the JSON and regenerate it on change. Without a renderer, read the JSON directly. Never publish a view automatically.
- A brief states the goal, acceptance IDs, scope and non-goals, target version, required verification and approvals, and next owner, with a pending handoff entry when delegation is tracked as a handoff. The worker returns a completed or blocked handoff entry or structured delta for the same record `id` and base version, adding commands, scope, results, evidence references, and anything not run, and leaving facts already recorded in place. In parallel work, send the delta for the coordinator to reconcile rather than rewriting the shared record.

## Worker steps

Use the items that match the repository and task. In a repository without pull requests, nightly CI, simulators, or remote branches, the related items are simply absent.

- Before starting and before merging, when the repository has an `origin` remote and a configured base, run `git fetch origin` and check new commits with `git log HEAD..origin/<base>`. Take in changes that touch your scope and rerun the affected verification. In a local-only repository, confirm the base branch and current commit before starting and before integrating.
- Run the verification floor: the project's required tests (`<tests.required>` or the commands in `brief`), the classes or targets that `<tests.map>` selects for changed files in `<tests.ui>`, and every test in each changed test file. Add optional selection results only as extra tests, per [Verification Scope and Result Acceptance](test-scope.md). Record commands, scope, results, artifact locations, and anything not run as structured verification facts referenced from the handoff outputs.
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
