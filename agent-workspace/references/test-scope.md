# Verification Scope and Result Acceptance

The project's rules define its required checks. The verification floor is the smallest set every worker runs. Optional selection can add tests when it pays off, and a scheduled full run covers the whole suite when the project has one.

## Verification floor

Run these checks for every change before reporting or merging:

1. **Project-required checks and tests:** `tests.required` from `.agents/workspace.yml` or the commands in the project's workflow rules and `brief`. When the project defines no required test command, run the smallest existing check that exercises the changed behavior, plus any build or lint check the project requires.
2. **Tests mapped to changed files or screens:** look up each changed source file or folder in `tests.map` and include the classes or groups listed for the `tests.ui` target or suite. Include changed test classes. Add mapping rows for changed files that have none, then run the affected targets.
3. **Every test in each changed test file:** run the whole file because its helpers, setup, or imports can affect any test in it.

The floor is never reduced by optional selection. Record commands, scope, results, evidence paths, and anything not run as structured verification facts referenced from the handoff outputs. Evidence references identify code, logs, or artifacts and stay reusable while their requirement version, acceptance IDs, checked behavior, environment, and build coverage hold; keep secrets out of records. When a check cannot run, state why and what remains unverified.

Local work without pull requests or nightly CI uses the same floor. Run the floor when the task finishes or at agreed checkpoints; there is no CI run to wait for. When the project has no tests, record the manual verification performed. A project with no map or UI suite skips item 2.

## Optional selection with test-selection

Use the [test-selection skill](../../test-selection/SKILL.md) or a project equivalent only to choose additional tests beyond the floor. It pays off when the full suite is slow or large, the floor covers only a small part of it, and the cost of selecting is lower than running the remaining tests. It also requires permission to send the sanitized diff and test metadata to its external service: follow the project's and user's approval and privacy rules, and remove secrets and private context. Without both a clear cost benefit and permission, run the project's required and mapped checks as its rules define and skip the external call.

When using test-selection, pass the floor explicitly: expand the fixed minimum into `required_ids` and pass the mapping table's groups in `mapped`, or run the floor in its own step and run test-selection separately for additions. Take the union of the floor and the selected tests; selection never removes floor tests. When the service is unavailable, the skill falls back to the project's mapping; keep the floor even when the fallback returns fewer tests.

## Nightly CI

This section applies only when `.agents/workspace.yml` defines `nightly`.

- The parent reads `nightly.workflow` and checks the latest scheduled run in the project's CI interface. Convert its run time to `nightly.timezone` to find the execution date. When the latest run date is older than the previous day, report or open an issue for the stalled schedule according to the project's rules.
- While the latest run is not `completed`, wait and do not start heavy workers. After it completes, check its conclusion. When it failed, the parent opens an issue or reports the cause to the requester and fixes it before work affected by the failure starts.

## Receiving results and merging

- The worker returns a structured handoff entry or parallel delta with commands, scope, results, evidence or artifact locations pointing to actual facts, anything not run, and the base version.
- The parent compares the returned entry with the brief and the verification floor. When the evidence is complete for unchanged code, dependencies, and configuration, the parent does not rerun the same scope. The parent returns concrete missing commands, scope, or evidence to the worker as a structured handoff entry. Local work without pull requests uses the same check.
- When two changes touch the same test file and their merge combines automatically, rerun the affected classes or tests on the integration target branch after the merge. For local branches, rerun the affected tests after merging locally.
- When the project has a scheduled full run, it covers the whole suite. Each change still runs the verification floor before integration.

## Building a mapping table

Copy [the UI test map example](../assets/ui-tests.example.md) and make each change traceable from source to class or group and from class or group to screen and test names.

- For each source file or folder, list the test classes or groups that exercise it. Shared components list every screen that uses them. Out-of-scope changes state the reason and an alternate verification.
- For each class or group, list the screen or area and the main test names matching the implementation. Add execution conditions such as evidence capture or data setup.
- Write the table path in `tests.map`. When a changed screen or file has no row, add the matching row before running tests.
