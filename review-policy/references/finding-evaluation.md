# Finding Evaluation and Re-Check Scope

Procedure for finding evaluation, blocking classification, output control, and re-check scope handed to an independent reviewer. Review necessity, depth (D/L/M/H), round caps, and request brief structure follow [SKILL.md](../SKILL.md).

## 1. Prioritizing Primary Sources, Sharing Verification, and Citing Evidence

- Prioritize checking the **actual diff and execution evidence (exit codes, raw logs, CI results)** over summaries or self-reports in the request brief.
- Re-running mechanical verification (tests, static analysis, linters, builds, contract checks, etc.) may be omitted only when the brief provides **a matching submitted commit SHA (no uncommitted diff), the exact commands run, and exit codes or raw logs / CI references**, and only for scope whose code, dependencies, and configuration have not changed. Treat any statement lacking those conditions as unverified and include it in checking for holes in design, contracts, and boundary conditions.
- Even when mechanical checks pass, always inspect the diff for **signs of verification evasion (`.skip` on tests, deleted tests, unauthorized edits to expected values, weakened assertions, added lint or warning suppressions)**.
- For behavioral findings, reproduce in an existing test or temporary copy without modifying the working tree, and attach the command, expected output, and observed output.
- For static findings such as type downgrading, unauthorized relaxation of contracts or invariants, or violations of protected boundaries, cite the relevant contract and diff as evidence.
- Hypotheses with neither reproduction nor static backing go under "Unconfirmed Items" separate from confirmed findings.

## 2. Severity, Validity, and Blocking Classification

For every finding, specify **Severity (`Critical` / `High` / `Medium` / `Low`)**, **Evidence kind (reproduced / statically backed / unconfirmed)**, and **Validity (`accepted` / `rejected` / `needs_investigation`)**. For blocking findings, also include **Cause category (`implementation defect` / `verification defect` / `requirement or spec ambiguity`)**.

### Severity Criteria

| Severity | Criteria |
| --- | --- |
| `Critical` | Secret leakage, irreversible data loss, major security boundary breach, or destruction of protected scope or verification mechanisms |
| `High` | Major functional breakage or data inconsistency reproducible under normal usage conditions; clear violation of stated acceptance criteria, public contracts, invariants, protected scope, or required checks (build / test / lint / formatting); or unauthorized verification evasion |
| `Medium` | Bugs occurring only on unusual inputs or rare edge cases (without violating stated acceptance criteria), avoidable inconsistency, or maintainability/consistency issues |
| `Low` | Minor wording inconsistencies, comment/phrasing details, or optional improvement suggestions |

### Blocking Classification

| Severity | Evidence Kind & Validity | Classification |
| --- | --- | --- |
| `Critical` / `High` | Reproduced or statically backed, and `accepted` | **Blocking** |
| `Critical` / `High` | Not `rejected`, and evidence kind is unconfirmed or `needs_investigation` | **Depth M / H**: **High-risk unconfirmed (halt auto-approval; require further investigation or human decision)** / **Depth D / L**: Non-blocking (separate into Unconfirmed Items) |
| `Medium` / `Low` | All | **Non-blocking** |
| Any severity | `rejected` (false positive, duplicate, oversight of existing design, or out-of-scope / `non_goals` not violating contracts) | **Non-blocking** (state reason; exclude from re-checks) |

- **Overall verdict criteria:**
  - **Changes Requested:** One or more unresolved blocking findings exist. For findings whose cause category is `requirement or spec ambiguity`, explicitly state that they escalate to the coordinator / human decision rather than returning to the implementation fix loop.
  - **Pending Human Decision:** Zero unresolved blocking findings, and either depth is **H**, or depth is **M / H** with one or more high-risk unconfirmed items remaining. Do not auto-approve; organize checked scope, residual risks, and evidence for human sign-off.
  - **Approved:** Depth is **D / L / M** with zero unresolved blocking findings (and zero high-risk unconfirmed items for M). State that no blocking findings were detected within the checked scope and assumptions, and note any boundary limits outside the repository or otherwise uncheckable.
- Treat out-of-scope conditions explicitly listed in the request brief's `non_goals` as `rejected` (out of scope) as long as they do not violate contracts, and do not block approval on them.

## 3. Output Control

In reviews specifying this policy in the brief, apply the following item caps and reporting granularity. Each detailed report includes severity, evidence kind, validity, cause category (if blocking), file path and line number, evidence (reproduction conditions or violated contract), and a concrete fix.

- Report all `Critical` / `High` findings (and blocking findings violating contracts or acceptance criteria) in full detail.
- Report at most **3 `Medium` findings** in full detail, ordered by highest impact. For the 4th and beyond, give only a count and one-line summaries.
- Omit `Low` findings by default. Keep them to a one-line note only when useful for follow-up cleanup.
- List `rejected` items, unconfirmed items, and environment-blocked items separately from the main findings, and do not count them toward the caps above.
- In the trailing summary, explicitly state **unresolved blocking count, high-risk unconfirmed count, limits of checked scope, and overall verdict (Approved / Pending Human Decision / Changes Requested)** so coordinators and automation can verify the pass/fail result.

## 4. Re-Check Scope (Round 2+)

Conduct re-reviews starting from the diff since the initial review, without re-exploring the entire repository.

- **Depth D:** Inspect only the locations edited for prior findings and consistency of their references.
- **Depth L:** Inspect only the fix diff for prior blocking findings and its impact boundary.
- **Depth M / H:** Check (1) resolution of prior blocking findings (if deferred or disputed, do not accept the requester's claim at face value—re-evaluate against contracts and the diff), (2) consistency between the fix diff and its impact boundary, and (3) regressions in key acceptance criteria, contracts, and invariants as well as any verification evasion. Reuse verification evidence for unchanged scope when the conditions in Section 1 hold.
- Do not re-check non-blocking findings (`Medium` / `Low`) or findings already marked `rejected`.
- Treat a pre-check verdict in the brief as a pointer to where to look (Section 6). Evaluate each prior blocking finding against the contracts and the diff yourself.
- Handling new findings discovered outside the fix scope:
  - **Non-blocking:** Do not block approval; record only as a one-line follow-up task candidate.
  - **Blocking:** Report the target location and evidence, and return to the requester to decide whether to address it here or split it into another candidate.

## 5. Unconfirmed Due to Environment Constraints (Environment-Blocked)

- Record items that cannot be verified due to execution-environment constraints or insufficient tool permissions in a separate "Environment-Blocked (item, reason, action needed to resume)" section rather than mixing them into findings or failures.
- Only when the resolution of a prior blocking finding itself cannot be confirmed due to environment constraints, re-raise that finding as an unresolved blocking finding and return "Changes Requested."

## 6. Pre-Check Verdicts Before Round 2+

Before a re-review the coordinator runs `scripts/check_prior_findings.py` (see [SKILL.md](../SKILL.md)), which asks Decision one question per prior blocking finding reported as fixed: does the diff from the reviewed commit to the candidate resolve it?

| Verdict | Meaning |
| --- | --- |
| `resolved` | The diff removes the cause the finding describes at every place it names |
| `partial` | The diff removes the cause in some places or cases and leaves others |
| `unresolved` | The diff leaves the cause in place or does not touch the code the finding names |
| `undetermined` | No verdict: confidence below the threshold, the diff does not show enough, the diff or a file is unavailable to the check, or Decision is unavailable |

- **Coordinator:** Return a finding with a confident `unresolved` verdict to the implementer before requesting the review. Request the review for every other outcome, including `partial` and `undetermined`, and attach the verdicts to the brief. A candidate returned this way is not submitted for review, so it uses no round.
- **Reviewer:** The verdict is a hint, not evidence. A `resolved` verdict does not shorten the re-check, and an `unresolved` verdict does not decide the finding. Report the resolution status of each prior blocking finding from the contracts and the diff, and disagree with the pre-check when they differ.
- The pre-check changes none of the following: the review depth, the round cap, the stall rules in [SKILL.md](../SKILL.md), the overall verdict criteria in Section 2, and the human sign-off at depth H.
