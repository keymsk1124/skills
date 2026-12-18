---
name: review-policy
license: MIT
description: Before integrating changes, decide whether an independent review is needed, its depth (D/L/M/H), and round cap, request review with a lightweight brief, pre-check whether prior blocking findings are fixed before a re-review, and evaluate returned findings and re-review eligibility. Triggers before requesting an independent review, when deciding whether to re-review after addressing findings, or when organizing blocking criteria and non_goals. Do not use for code editing, ordinary implementation, or standalone copyediting.
---

# Independent Review Policy (Depth, Round Cap, and Re-Check Scope)

Covers whether an independent pre-integration review is required, its depth, round cap, request brief, and when to stop re-checks. The coordinator (requester) fixes the scope, depth, assumptions, and verified evidence and passes them to a read-only independent reviewer; the reviewer returns a verdict following [Finding Evaluation and Re-Check Scope](references/finding-evaluation.md). When a project-specific review or audit skill exists, combine its review angles with this policy's depth, round cap, and blocking criteria.

## Review Depth and Round Cap

Determine review necessity and depth by "what the change can break," not by file type. Evaluate in order and adopt the first matching depth:

1. Touches persistent data writes, migrations, deletions, or compatibility breaks; authentication, permissions, outbound transmission, or security boundaries; protected invariants or formal verification targets; or changes to verification mechanisms or rules (CI, lint, hooks, permission settings, evaluation criteria, protected tests) → **H**
2. Changes documented defaults, output contracts, or public API/CLI contracts; requires alignment across multiple modules or screens; or impact scope cannot be explained → **M**
3. Adds additive features, read-only features, or prototypes without altering existing contracts, default behavior, or existing state transitions; or localized bug fixes where existing or added tests can detect regressions in both the changed part and the default behavior → **L**
4. Wording or structure changes only in evergreen documentation without changing meaning, contracts, or acceptance criteria → **D**

| Depth | Independent Review Conducted | Round Cap (Initial + Re-Check) | Final Integration Sign-Off |
| --- | --- | --- | --- |
| **D** | Independent doc review | Initial + 1 fix check (**max 2 rounds**) | Complete upon independent review approval |
| **L** | Independent code review (paired with doc check if docs changed) | Initial + 1 fix check (**max 2 rounds**) | Complete upon independent review approval |
| **M** | Independent code review (paired with doc check if docs changed) | Initial + 2 fix checks (**max 3 rounds**) | Complete upon independent review approval (human decision if high-risk unconfirmed items remain) |
| **H** | Independent code review (paired with doc check if docs changed) | Initial + 2 fix checks (**max 3 rounds**; round 4 requires human approval) | **Human sign-off required** (reviewer returns summarized risks, evidence, and checked scope) |

Additional rules:
- Read-only additive features over persistent data do not fall under H in step 1 (assign H only if they touch permissions, security boundaries, or compatibility breaks).
- Even for doc-only changes, assign M or higher if meaning, contracts, or acceptance criteria change, and assign H for changes to verification rules or operating standards.
- Even for a localized bug fix, assign M if tests cannot detect both the modified behavior and default behavior.
- Record the depth, selection rationale—and when omitting review, the omission rationale—in the request brief or the project's task/decision record destination.

## Round Caps, Stall Detection, and Escalation

- Count rounds by the number of candidate revisions submitted for review. Keep counting in the same sequence even if finding IDs or commit SHAs change.
- When escalating depth upward, carry over rounds already consumed and update only the cap to the new depth's cap. Never raise depth solely because rounds are running out, and never lower depth after a review starts.
- The unit of stall detection is **"target commit SHA + requirement version."** Do not re-request review on the same candidate or without new fix evidence (such as a commit diff or test results).
- When the same blocking finding persists, do not repeatedly re-request review; gather the root cause and reproduction evidence first. When the cause is ambiguity or contradiction in requirements or specs, do not send it back to an implementation fix loop—finalize the requirement or escalate to a human decision.
- Enforce mechanically checkable constraints (required checks, round logging, protected-path change detection, etc.) together with the project's CI, hooks, and recording mechanisms.
- When unresolved blocking findings remain upon reaching the cap:
  - **H**: Request human approval for a 4th round or a policy decision.
  - **D / L / M**: Either raise depth if a higher-depth condition applies, or stop with unresolved items intact and escalate to a human decision.
- Once the overall verdict is "Approved" or "Pending Human Decision" ([Finding Evaluation and Re-Check Scope](references/finding-evaluation.md) Section 2), close the review fix loop; if Pending Human Decision, hand off the checked scope, residual risks, and evidence to the human.

## Request Brief

For depth D, pass the list of target files to the independent reviewer (and for round 2, the prior findings and modified locations). For depths L / M / H, summarize the following items in a lightweight text brief:

```markdown
- Target: <task_id or change name> / <base>..<candidate SHA> (no uncommitted diff)
- Depth / Round: <L | M | H> (reason: <matching criterion>) / Round <index> of <cap> / Requirement version: <spec/brief version>
- Acceptance criteria & impact boundary: <contracts, invariants, and boundaries to preserve>
- Assumptions & non_goals: <assumptions, inputs, and paths excluded from modification>
- Executed mechanical checks: <target commit SHA, commands run, exit codes and raw logs or CI link; state any unexecuted checks>
- Runtime evidence (on behavior / UI changes): <scenario execution results, command output, visual checks, etc.>
- Applicable rules: <actual repo path to `references/finding-evaluation.md` (or inline text if an isolated context cannot read it)>
- (Round 2+) Response to prior blocking findings:
  - <finding summary>: <Fixed (fix commit / evidence) | Deferred / Disputed (evidence / relevant contract)>[; Decision pre-check: <resolved | partial | unresolved> (<confidence>)]
```

## Pre-Check Before a Re-Review

Before requesting round 2 or later, the coordinator asks Decision whether the fix diff resolves each prior blocking finding reported as fixed. Findings recorded as deferred or disputed, and findings settled by a decision or an explanation rather than a change in the diff, stay in the brief's response list and are not sent: the diff has nothing to confirm for them. [Finding Evaluation and Re-Check Scope](references/finding-evaluation.md) Section 6 defines the verdicts and how each role treats them.

1. Write the findings to a JSON file outside the repository: a list of `{"id", "summary", "location", "fix"}`, where `location` (`path:line`, several allowed) and `fix` are optional but let the script narrow a large diff to the right hunks.
2. Run the script from `scripts/` in this skill's directory (it calls the sibling `decision-check` skill, so keep both skills in the same parent directory):

   ```bash
   python3 <skill dir>/scripts/check_prior_findings.py --findings findings.json --repo <repository> --base <previously reviewed SHA> --head <candidate SHA>
   ```

   `--diff FILE` replaces `--base` and `--head` for a prepared diff. `--threshold` (default 0.9) sets the confidence a verdict needs, and `--max-wait` (default 30 seconds) limits each request's wait for quota.
3. Read `findings[].verdict`. `resolved`, `partial` and `unresolved` are Decision's answers at or above the threshold. `undetermined` carries no verdict, and `reason` says why: `low_confidence`, `cannot_tell`, `diff_too_large`, `no_location`, `location_not_in_diff`, `omitted_file`, `empty_diff`, or a Decision code such as `missing_key` or `busy`.
4. Return every id in `send_back` (confident `unresolved`) to the implementer before requesting the review, with the finding and the verdict. A candidate sent back is not submitted for review and uses no round. Run the pre-check again on the corrected candidate.
5. Append each `resolved`, `partial` and `unresolved` verdict to the brief's response line for that finding. Leave `undetermined` findings without the suffix.
6. Exit status 1 with `status: unavailable` means no finding has a verdict (missing key, quota or service failure, empty diff). Request the review as usual.

The pre-check never replaces the reviewer's judgment. Request the re-review at the same depth and round cap even when every finding is `resolved`. Stall detection, escalation, and the depth-H human sign-off apply unchanged.

The finding text and the diff go to Gemini Decision's free tier, which Google may use to improve its products. Run the pre-check only for repositories whose diffs are approved for that service. The script withholds files that look like secrets and omits binary and generated files, and it reports findings on those files as `omitted_file`. Skip the pre-check for a change that contains private material.

## Division of Roles

- **Coordinator (Requester):**
  - Split oversized changes into reviewable units before submitting.
  - Before round 2 or later, run the pre-check (Pre-Check Before a Re-Review) and return findings it marks `send_back`.
  - Lock in the target commit before requesting review, run the project's mechanical checks (tests, static analysis, linters, builds, contract checks, etc.), and attach execution evidence matching the submitted commit SHA (exit codes, raw logs, or CI references) plus runtime evidence for behavior/UI changes in the brief.
  - For the independent reviewer, use a **different model family** from the implementer whenever possible.
  - Triage returned findings by blocking status and cause category. Do not send requirement/spec-caused returns back to the implementation loop; route them to requirement finalization or human decision. For non-blocking findings (`Medium` / `Low`), either fix them or record the deferral reason (opening a follow-up task if needed) and finish—never add extra review rounds solely for non-blocking fixes.
- **Independent Reviewer:**
  - Read the target scope and brief in a read-only isolated context that does not inherit the implementation session's conversation history, and apply verdict, output-control, and re-check rules per [Finding Evaluation and Re-Check Scope](references/finding-evaluation.md).
  - Prioritize checking the actual diff and execution evidence over summaries in the request brief; at depth H, never auto-approve—organize the checked scope, residual risks, and evidence for human sign-off.
  - At depth D when the project has a dedicated documentation audit procedure, follow its output format, and on round 2 re-check only the locations edited for prior findings and their references.

## Feedback Loop and Pruning

- When the same kind of blocking finding recurs repeatedly, do not stop at ad-hoc fixes; record it as a candidate for promotion into static checks, tests, or contracts (changes to rules or skills require human approval).
- When `rejected` findings (false positives, duplicates, out-of-scope, etc.) or unnecessary escalations accumulate on a given angle, revise severity, output-control, and blocking criteria in [Finding Evaluation and Re-Check Scope](references/finding-evaluation.md), or depth criteria and project-specific review angles.
- At model updates or periodic reviews, examine round counts, false-positive rates, cap-hit rates, and misses, and prune overly burdensome review steps by human decision.
- Measure the pre-check against recorded re-review verdicts with `scripts/eval_prior_findings.py` (its docstring defines the cases file), and change the default confidence threshold by human decision.
