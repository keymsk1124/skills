# Evidence and delivery checks

`delivery.py` is an optional offline checker for a delivery record and for repeated trial runs. It uses only the Python 3.9+ standard library. It reads local JSON or JSONL files and prints a JSON result to standard output. It never runs commands, uses the network, changes files or services, or grants approvals. It checks the consistency of what is recorded; the truth of approvals, the contents behind evidence references, and whether a reuse claim is justified stay with people and the source systems.

Use the checker when a change needs traceability from the user outcome through acceptance checks, review, release, and observed results. Keep records proportional: a small typo fix uses a minimal record and a limited review exemption, and many small edits need only their normal project checks. The required fields below apply only when you use this optional checker; they are not mandatory for every change.

All problem entries in the JSON output have a `field` path and a readable `message`. Exit codes are `0` when the record or summary meets the requested conditions, `1` when conditions are insufficient (missing, blank, failed, stale, conflicting, or no trials), and `2` for invalid input (bad arguments, unreadable or malformed JSON, wrong types, unknown enum values, or blank or wrongly typed elements inside lists such as `open_major_issues` and acceptance references). A blank scalar field is insufficient conditions (`1`); a blank or wrongly typed list element is invalid input (`2`).

## Check a delivery record

Run these commands from the repository root:

```bash
python3 product-delivery/scripts/delivery.py check product-delivery/assets/release.example.json --stage ready
python3 product-delivery/scripts/delivery.py check product-delivery/assets/release.example.json --stage released
python3 product-delivery/scripts/delivery.py check product-delivery/assets/release.example.json --stage observed
python3 product-delivery/scripts/delivery.py check product-delivery/assets/release.example.ja.json --stage observed
```

Each stage checks its own conditions and all earlier stages. A successful result includes `ok: true`, `stage`, `version`, `target`, and an empty `problems` list. For `observed`, it also includes `result`, `goal_met`, `decision`, and `stop_condition_met`. `goal_met` is `true` only when `result` is `met`; a complete observation with `not_met` or `abnormal` still returns `ok: true` and reports `goal_met: false`. Completing an observation does not mean the goal is achieved.

### Ready conditions

The record names the change and the versions it belongs to:

- `feature`, `version`, `requirements_version`, and `target` are non-empty strings. `target` is the release destination. Each check result records its own actual verification environment in `checks[].target`.
- `goal` states the user outcome.
- `acceptance` is a non-empty list of `{id, criterion}` objects. IDs are unique.
- `required_checks` is a non-empty list of `{id, acceptance}` objects. Each entry references at least one acceptance ID, every acceptance ID is covered by at least one required check, and check IDs are unique.
- `checks` has exactly one result per required check: `{id, version, requirements_version, target, status, evidence}`. `status` is `passed`, `failed`, or `not_run`; only `passed` satisfies the condition. `evidence` is a non-empty reference. `version` and `requirements_version` match the record. `target` records where the check actually ran, such as a CI system or staging environment, and matches the release `target` only when the check ran in that release environment. A missing or mismatched value blocks readiness unless a matching `reuse` link covers the difference. Every required check is present, no result names an unknown check, and duplicate IDs fail.
  - When evidence was produced for an earlier version, requirements version, or another environment (for example, CI or staging) and the difference does not affect the result, keep its actual `version`, `requirements_version`, and `target` and add `reuse: {version, requirements_version, target, reason}`. The reuse fields match the current record, including the release `target`, and `reason` is non-empty and states why the version, requirements, or environment difference does not affect the evidence. Only evidence whose result is confirmed to be unaffected by the environment difference uses reuse. The link records the association and rationale, so unaffected evidence need not be rerun. People confirm that the evidence is truly unaffected.
- `review` records the review verdict for the current `version` and `requirements_version`. Record those fields directly on `review` and on `review.human_approval` when present; `reuse` does not substitute for this match. Earlier review content remains usable as evidence, and `reuse: {version, requirements_version, reason}` with matching current fields and a non-empty `reason` can record why it still applies.
  - For depth `D`, `L`, `M`, or `H`: `depth`, `independent: true`, `conclusion: "pass"` (`changes_requested` and `blocked` block readiness), a non-empty `evidence` reference, and a non-empty `reason` explaining the depth and scope. For depth `H`, `review.human_approval` is also present with `approved: true`, a non-empty `approver`, and a non-empty `evidence` reference; record `pass` and `human_approval` after the human approval described next.
  - At depth `H`, `review-policy` returns Pending Human Decision even when the independent review finds zero issues; the change is not ready for release while that decision is pending. Record `conclusion: "blocked"` with a non-empty `reason` naming the pending human decision. After the independent review has zero unresolved blocking findings and a person approves the current version, record `conclusion: "pass"` and `review.human_approval` with `approved: true`, the current `version` and `requirements_version`, a non-empty `approver`, and a non-empty `evidence` reference. Review approval does not grant release permission; obtain release permission separately through the project's authority path and record it in `readiness.authority`.
  - For a limited exemption: `review.exempt` has `category` of `typo`, `format`, or `link` and a non-empty `reason`. Exemptions apply only to edits that leave meaning, procedures, contracts, rationale, and verification conditions unchanged. Use `review.exempt` alone within the review entry; `depth`, `independent`, `conclusion`, `evidence`, and `human_approval` stay absent.
- `open_major_issues` is explicitly recorded as an empty list. A missing field or a non-empty list blocks readiness.
- `readiness` contains an `authority` object, `environment` matching `target`, `environment_ready: true`, `recovery` (how to restore the previous state), and `stop` (how to stop or disable the change).
  - `authority` records explicit permission for the current scope as an object with `version`, `requirements_version`, and `target` matching the record and non-empty `approved_by` and `evidence` references. The tool checks the recorded fields only; people judge actual authority and truth.
  - `recovery` and `stop` are non-empty strings.

### Released conditions

`release` records the actual release to the named version and target:

- `version` and `target` match the record, `released_at` and `evidence` are non-empty, and `smoke` records a post-release check.
- `smoke` has matching `version`, `target` matching `release.target`, `status: "passed"`, and a non-empty `evidence` reference. The smoke check runs against the actual released version and target. `failed` or `not_run` does not pass, and a CI or staging check, or any smoke check from another environment, cannot substitute for the post-release smoke check on the released target.

### Observed conditions

`observation` records what happened after release:

- `version` and `target` match the record.
- `metric` names the measured outcome, `direction` is `at_least` or `at_most`, `target_value` and `measured_value` are finite numbers, optional `unit` is a non-empty string, and `measured_at` and `evidence` are non-empty.
- `result` is `met`, `not_met`, or `abnormal`, and `stop_condition_met` is a boolean.
- `met` and `not_met` agree with the numbers in both directions. `met` is accepted only when the measured value satisfies the direction and target value; `not_met` is accepted only when it does not. A contradiction returns exit code `1`.
- `abnormal` requires `stop_condition_met: true` and `decision` of `fix` or `stop`; `continue` is insufficient. Even when the measured value exceeds the target, an abnormal result is not recorded as `met` and does not continue or expand the rollout. For `met` and `not_met`, `stop_condition_met` is `false`.
- `decision` is `continue`, `fix`, or `stop`, with non-empty `decision_reason` and `decision_evidence`. The decision remains a human judgment; the tool checks that it is recorded with its reason and evidence reference.

### Fictional example

Both `assets/release.example.json` and `assets/release.example.ja.json` describe an invented saved-search restore feature with acceptance ID `AC1`, version `1.4.0`, requirements version `req-1.4`, and release target `production web` (`本番Webアプリ`). They have the same keys and enum values. The `unit-tests` check records its actual environment, `CI`, and the `browser-flow` check records `staging web` (`ステージングWebアプリ`). Each check links its unaffected evidence to the release target with `reuse` metadata and a reason, while the post-release `smoke` check runs against `production web`, matching the release target. The feature reads existing saved search settings only; it changes no permissions and writes no persistent data, so the review uses depth `M` and records that reason. A change that alters permissions or persistent data uses depth `H` with human approval. The observation measures 34% against a target of at least 70%, records `result: "not_met"`, `stop_condition_met: false`, and chooses `decision: "fix"`.

The four `check` commands above run from the repository root and return exit code `0`. The `observed` output reports `goal_met: false` because measuring an unmet result is not the same as achieving the goal.

## Summarize repeated trials

Run these commands from the repository root:

```bash
python3 product-delivery/scripts/delivery.py summarize product-delivery/assets/runs.example.jsonl
python3 product-delivery/scripts/delivery.py summarize product-delivery/assets/runs.example.ja.jsonl
```

Each line is one trial. Count parent and child agent consumption together, including failed attempts and retries, and record the final acceptance result. The required fields below apply only when you use this optional checker. Required fields are:

- `trial_id` (unique across the file), `task`, `condition`, `evaluation_set`, `model`, and `procedure_version`, all non-empty strings.
- `passed` (final acceptance, true or false).
- `tokens` (non-negative integer total) and `elapsed_seconds` (non-negative finite number total).
- Optional `cost`: `{amount, currency}` with a non-negative finite amount and a non-empty currency string. Omit `cost` or use `null` when cost is not recorded.

Trials are grouped by `task`, `evaluation_set`, `condition`, `model`, and `procedure_version`. Totals are never pooled across groups, so incomparable trials stay separate. Duplicate `trial_id` values are rejected with exit code `2`, as are mixed currencies within one group. Empty files return exit code `1`; missing, blank, or malformed required fields return exit code `2`.

Each group reports:

- `trials`, `passed`, `failed`, `pass_rate`, and `trial_results` so reproducibility and quality are visible.
- `spread` with minimum and maximum `tokens` and `elapsed_seconds`, plus `totals` for tokens, elapsed time, and cost.
- `cost_per_passed` for tokens, elapsed time, and cost. It uses the total for all trials, including failures and retries, divided by the number of passed trials. When no trial passed, these values are `null` and `reason` is `no_passed_trials`. When cost is missing for any trial (or all trials), total cost and cost per pass are `null` and `missing_cost_trials` lists the trials without cost; missing values are never treated as zero.
- `small_sample: true` and a `caveat` when a group has fewer than five trials. Treat few trials as an indication, not a definitive result. Do not lower required acceptance checks for budget reasons.

The fictional `assets/runs.example.jsonl` and `assets/runs.example.ja.jsonl` contain two comparison groups with three trials each. The baseline passes 2 of 3 trials and includes its failed trial in cost totals; the candidate passes 3 of 3 trials. Both groups show the small-sample caveat.

## Working sequence

1. Agree the user outcome, acceptance IDs, and required checks once; keep the IDs stable.
2. Run the required checks in their actual environments, such as CI and staging, and record each actual version, requirements version, target, status, and evidence reference. When evidence from a different version or environment still applies, record the matching `reuse` scope and the reason why the difference does not affect it.
3. Record the independent review conclusion, depth, reason, approval when required, or a limited exemption reason.
4. Confirm the recorded release authority for the current version, requirements version, and target, target environment readiness, recovery, and stop means; keep open major issues empty.
5. Check `ready` before release, record the deployment and passed smoke check for the same target, then check `released`.
6. Measure the outcome after release, compare it with the target and evidence, choose the decision, and check `observed`.
7. For repeated trials, fix the task and evaluation set, record every trial including failures and retries, and run `summarize` to compare cost and reproducibility per group.

## Limits

The checker reports recorded consistency and gaps only. It does not verify that evidence links exist or are true, confirm that an approval happened, judge whether a reuse rationale is valid, judge whether an outcome is good, or decide that a release is safe. It performs no external actions and replaces no required review, approval, or project test. Unknown extra JSON fields are ignored, so documentation and ownership of the source records remain with the team. The tool checks the numeric target comparison for `observed`; qualitative goals need a human reading of the recorded metric and reason.
