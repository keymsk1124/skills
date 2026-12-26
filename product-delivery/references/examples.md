# Worked Examples: One Acceptance ID Through Delivery

All names, versions, numbers, and evidence references in these examples are fictional. The saved-search walkthrough includes a persistent data migration and a permission boundary change, so it stays at review depth H; never lower that depth to satisfy a checker. The standalone JSON sample under `assets/` has fewer premises and a narrower target and is an independent schema example, not this walkthrough's review depth. Both use acceptance ID `AC1` and the same observed numbers: target at least 70%, measured 34%, result `not_met`, decision `fix`. The examples illustrate outcomes; they do not prescribe this note format or level of detail for real work.

## Saved-Search Walkthrough

### 1. Frame

- **Problem.** Returning users open a saved search and re-enter date range, category, and sort order because only the name is kept. At planning time the signal is qualitative and fictional: support notes and a few observed sessions. No measured baseline exists yet.
- **Validate the hypothesis.** Before or during the first slice, measure the current re-entry and restore behavior from existing events or a session sample, ask five returning users to open a saved search in a clickable prototype and check whether they expect the same filters, and instrument restore attempts and successes before wider rollout. Provisional numbers are hypotheses, not results.
- **Outcome hypothesis.** At least 70% of returning sessions restore a saved search within the agreed window; confirm the baseline and whether the measure reflects the user goal before rollout.
- **Options.**
  - A: persist the normalized filter set with the saved search and restore it for the owner. Includes a backfill migration and an owner-only permission boundary.
  - B: keep filters in browser local storage only. It survives a new session in the same browser profile, but fails for a returning user on another device or browser profile and when storage is cleared. Rejected because returning across devices is part of the user situation.
  - C: do not build. Keep it as the fallback if measurement shows high current success or the prototype shows users do not expect filters to return.
- **MVP, non-goals, priority.** MVP: restore saved-search filters for signed-in returning users on the existing search surface. Non-goals: sharing saved searches, cross-account sync, saved result snapshots. Priority: P1 because it removes repeated work on an existing path.
- **UX and acceptance example.** `AC1`: a returning user opens a saved search and sees the same filters and result set. Related states: show the saved name while loading; on restore failure keep the current query and offer retry; on an empty result show the applied filters and a clear action.

Record on the existing issue: problem, outcome hypothesis, option choice, MVP and non-goals, and `AC1`.

### 2. Design

- **Data.** The saved-search record stores owner, name, a schema-versioned normalized filter payload, and timestamps. Existing rows receive schema version 1 by backfill; account deletion removes owned rows. This is a persistent data migration.
- **API and contracts.** Read and write endpoints validate the payload, return the schema version and validation errors, reject unknown newer fields on write, and let older clients ignore them on read.
- **Permissions.** Only the owner reads or writes filter payloads; support sees metadata unless an audited access path applies. This changes who can see filter contents and is a permission boundary change.
- **Operations.** Feature flag `saved_search_restore` gates the read and restore path; turning it off restores previous behavior.
- **Compatibility and migration.** The additive payload keeps old saved searches readable; rollback leaves stored payloads harmless.
- **Observability.** Record restore attempt, success, and failure without raw query text; dashboard restore success, result-view rate, and errors against `AC1`.
- **Review path.** Persistent migration and the permission boundary change put this design at [review-policy](../../review-policy/SKILL.md) depth H: independent review plus human approval. Release permission is a separate record held by an authorized release role.

Handoff: decisions and constraints, risks, mapping to `AC1`, validation plan, migration and rollback outline.

### 3. Slice and Implement

- **Slice 1:** persist, read, and backfill the normalized payload behind the flag, with tests mapped to `AC1` and validation error cases. Small PR, no UI change yet.
- **Slice 2:** restore filters into the search surface with loading, empty, and error states, a browser flow, and event checks for `AC1`.
- **Tests floor:** decide required and mapped tests per [test-scope.md](../../agent-workspace/references/test-scope.md); this small suite needs no optional `test-selection`. Checks are recorded as `unit-tests` (`ci/run-1042/unit`) and `browser-flow` (`ci/run-1042/browser-flow`) for requirement version `req-1.4` and build `1.4.0`.
- **Review:** independent review at depth H under [review-policy](../../review-policy/SKILL.md), with human approval recorded separately from release permission (`review/ticket-18` and the approval reference in the fictional record). If docs change, [fresh-doc-audit](../../fresh-doc-audit/SKILL.md) can serve as the documentation review.
- **PR:** one short note on the existing PR cites `AC1`, tests, review status, limitations, and rollback notes. Findings caused by requirements return to Frame or Design, not to an implementation loop.

Handoff: changed behavior, verified `AC1`, test and review evidence, limitations, PR and build `1.4.0`.

### 4. Release

- **Target:** `production web`, build `1.4.0`, requirements version `req-1.4`.
- **Permissions and authority.** The release manager records release permission in change ticket `CHG-7`, separate from the depth H human review approval. Within that permission, the release manager deploys and changes the flag, a second approver confirms recovery, and support receives notice.
- **Staged rollout.** 5% of signed-in users for 24 hours, 50% for 24 hours, then 100%, with entry criteria and a decision owner per step. Stop thresholds: restore failures above 2%, search 5xx above 0.5% of requests, or confirmed user harm.
- **Recovery.** Turn off `saved_search_restore` first; redeploy build `1.3.2` if needed. Stored payloads remain harmless. The release owner owns recovery.
- **Communication.** Prepare support and release notes before 5% exposure.
- **Monitoring.** Dashboard and alerts for restore failure, result-view rate, and 5xx, watched by the release owner in each window.
- **Authorization.** The recorded release permission covers these deployment and flag changes. The plan, review approval, and passing checks never add authority, and actions already permitted within this scope are not confirmed again.

Handoff: release record with target, version, `AC1`, evidence references, both approval records, stop thresholds, recovery steps, and communication status.

### 5. Observe

- **Smoke.** Post-release smoke check on `1.4.0` passes and is recorded as `smoke/run-55`.
- **Measured outcome.** Over the watch window, 34% of returning sessions restore a saved search against a target of at least 70% (`analytics/query-9`). These numbers are fictional and illustrate an unmet goal.
- **Result and decision.** `not_met`; decision `fix` with reason and evidence (`review/2025-01-23`): restore is below target and result-set mismatches appear, so keep the flag off and fix the mismatch. This is a post-release failure and recovery loop, not a claim of success.
- **Learning.** Add a contract check that compares restored result sets with the original filters, return to Implement (and Design if the filter contract changed), re-verify `AC1` on the fixed build, and re-obtain only affected evidence. Update the same note with result, decision, owner, and follow-up.

### How `AC1` Stays Connected

`AC1` is defined in Frame, mapped in Design and tests, cited in the PR and review evidence, checked on the released build, and measured in Observe. The 34% result against the 70% target gives `not_met` and decision `fix`, driving the next slice.

## Short Cases

### Planning Only

A team asks whether to add bulk archive to an inbox. The only signal is a few support messages; no baseline exists. Frame records the facts and hypotheses, how to validate them with a small check (sample existing archive behavior, prototype with target users), a smaller option, no-build, and `AC1` as a concrete before/after example, then stops at the next decision. No design, code, PR, or release record is created.

### Minor Fix

The same spelling typo appears in four localized help strings; display text changes only, and meaning, links, procedures, contracts, and verification conditions stay unchanged. The existing documentation check passes, and the repository has no separate delegation or approval rules. One person fixes it and checks the affected strings directly. Four files do not trigger delegation or extra independent review; follow [review-policy](../../review-policy/SKILL.md) for its limited exemption. No design document, rollout, or new record is needed.

### High-Risk Release

Users should be able to share a saved search with another account. Sharing changes permissions, data exposure, and the API contract, and needs migration and audit rules. The thread runs through Frame and Design, [review-policy](../../review-policy/SKILL.md) selects depth H with human approval, and release permission is recorded separately by an authorized release owner. Rollout starts with internal accounts, then a small cohort, with privacy and unauthorized-access stop thresholds. Observe confirms `AC1` and watches access signals before expanding.

### Resume Midstream

Design and `AC1` are approved for `req-1.4` and build `1.4.0`; a request asks for slice 2. Start at Slice and Implement, reuse approved design and unrelated evidence, and add only slice 2 tests, review, and PR evidence. If the target build moves to `1.4.1` with only unrelated documentation changes, confirm from the diff that unaffected checks still cover the change, reuse them with that reason, and rerun affected checks and required release smoke. If the requirement expands to sharing, return to Frame and Design, update `AC1`, and re-obtain only evidence invalidated by permission, contract, or migration changes.

### Failed Release

At 5% exposure, restore failures reach 4% and cross the 2% stop threshold. The release owner, who has permission, stops rollout and turns off `saved_search_restore`; service returns to previous behavior. If the session lacks flag or deployment permission, it contacts the authorized on-call or release owner immediately, records who acted, and keeps evidence instead of assuming authority. The failure, trigger, action, and recovery are recorded in the same note. The thread returns to Implement with failing evidence, reproduces a payload validation mismatch, fixes it, re-verifies `AC1` on the new build, reuses unaffected evidence, and restarts rollout at 5%.

### Requirement or Environment Change

Saved searches must also work for signed-out users on a shared kiosk. Who may see stored filters changes, so return to Frame and Design, revise `AC1`, and re-obtain permission, privacy, migration, and runtime evidence for the new environment. Normalization tests that still match the new requirement version and checked behavior are reused with that basis; checks affected by the kiosk environment or permission change are repeated.
