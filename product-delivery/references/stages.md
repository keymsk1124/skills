# Delivery Stages: Decisions, Handoffs, Return Points

Enter at the stage the request needs and resume at the first unsettled stage. One person may hold several roles; each decision still has an owner in the short note kept on the existing issue, PR, or conversation. Hand the next stage evidence, not a new document. A short request gets its answer or result directly in the existing record, with no stage or template required.

## 1. Frame: Problem, Outcome, Scope

**Owner:** product or requester owner, with implementers and operators contributing evidence.

Decide and record:

- **Problem and support.** Who has the problem, what they do today, and what observations support it: usage data, support or operations records, interviews, or a prototype. Separate observed facts from assumptions. If no measured baseline exists at planning time, record how the hypothesis will be tested before or during the first slice, such as a clickable prototype with target users, a sample of existing events or sessions, or a short support review. Label provisional numbers as hypotheses.
- **Measurable outcome.** Baseline if measured, target, metric definition, source, window, and owner. State what result means success and what means no useful effect.
- **Options and no-build.** Compare the smallest option that tests the outcome, credible alternatives, and not building. Record why each is kept or rejected and what evidence would change the choice. Browser-only storage, for example, keeps data in one browser profile and fails for returning users on another device or browser, even though a new session in the same browser can still see it.
- **MVP, non-goals, priority.** First scope, what stays out, order by user value and risk. Non-goals stop silent expansion.
- **User experience and acceptance examples.** Concrete before and after scenarios, including empty, error, slow, permission-denied, and large-data states where relevant. Give each example a stable ID such as `AC1` and state how it will be checked.

Handoff: problem and outcome statement; chosen option, MVP, non-goals, priority; acceptance examples with IDs and check methods; open assumptions with validation method and owner.

Return or stop: return to problem research when support, outcome definition, or options are weak. Stop when the request is planning only or the decision is not to build; record the facts, hypotheses, next decision, and what reopens it.

## 2. Design: Contracts and Constraints

**Owner:** design owner with the implementer; affected operators confirm operational and recovery choices. Reuse [fddd](../../fddd/SKILL.md) for domain modeling or formal verification and [ui-guidelines](../../ui-guidelines/SKILL.md) for product UI.

Decide as deep as risk requires:

- **Data:** source of truth, shape and validation, retention and deletion, access, consistency.
- **API and contracts:** inputs, outputs, errors, versioning, idempotency or retry behavior.
- **Permissions:** who reads, writes, operates, and approves; authentication and authorization boundaries; audit needs.
- **Operations:** configuration, deployment, feature flags, capacity, monitoring, alerting, responding owner.
- **Compatibility and migration:** existing users and data, backfill, parallel read/write or cutover, deprecation, rollback.
- **Observability:** logs, metrics, events, traces, dashboards that confirm acceptance and detect harm, with privacy limits.
- **Other constraints:** security, privacy, accessibility, legal, and platform rules from project rules or specialist skills.

Check the review path in [review-policy](../../review-policy/SKILL.md) when the design touches persistent data or migrations, permission boundaries, or other major risks; follow its required depth and human approval. Release permission is separate and recorded at release.

Handoff: decisions with rationale and constraints; risks with owners; acceptance ID mapping; validation plan and failure signals; migration and rollback outline for data or state.

Return or stop: return to Frame when an acceptance example cannot be met, MVP or non-goals change, or a requirement conflict appears. Stop for design-only requests and hand over constraints. Pause for a human decision when a choice would force major rework or major risk.

## 3. Slice and Implement: Vertical Units, Tests, Review, PR

**Owner:** implementer for changes; reviewer for the verdict under [review-policy](../../review-policy/SKILL.md).

- **Vertical slices.** Each slice delivers end-to-end or user-visible behavior, maps to acceptance IDs, includes its tests, and can be reviewed and integrated alone. Keep failures localized.
- **Test floor.** Decide required and mapped tests per [test-scope.md](../../agent-workspace/references/test-scope.md).
- **Review.** Apply [review-policy](../../review-policy/SKILL.md) for whether review is needed, depth, approval, round caps, and its limited exemption. When docs change, [fresh-doc-audit](../../fresh-doc-audit/SKILL.md) can supply the documentation review. Record human approval at depth H separately from release permission.
- **PR and integration.** Update the existing PR or short note with slice, acceptance IDs covered, test and review results, limitations, and rollback notes. Route requirement-caused findings to Frame or Design instead of looping implementation.
- **Evidence.** Attach commands, results, and runtime checks to the candidate commit or build. Reuse the same evidence across PR, review, and release instead of collecting it again.

Handoff: changed behavior and verified acceptance IDs; test and review evidence; limitations; PR or commit and build; release notes.

Return or stop: return to Design when a contract, data, permission, compatibility, or migration decision changes; return to Frame when acceptance or scope changes. Stop when the request ends at code or PR and required checks and review are complete.

## 4. Release: Decision, Rollout, Recovery, Communication

**Owner:** release owner or approver with explicit release permission. High-risk releases also need the human sign-off required by [review-policy](../../review-policy/SKILL.md); review approval and release permission are two separate records.

Decide and record:

- **Environment and target:** environment, version or build, differences from staging, acceptance IDs to confirm after release.
- **Permissions:** who deploys, approves, changes flags, and accesses production data, with separation of duties required by project rules.
- **Staged rollout:** internal, canary, percentage, region, or customer stages; entry criteria, watch window, stop thresholds (errors, latency, user harm, support signals), and decision owner per stage.
- **Recovery:** rollback or flag-off steps, data restore or repair, trigger, owner, tested procedure, recovery expectation. Recovery is ready before release starts.
- **Communication:** who tells affected users, support, and operators, when, through which channel, and who answers questions.
- **Monitoring:** dashboards, alerts, and logs tied to acceptance IDs and stop thresholds, plus who watches and how to reach them.
- **Authorization:** Perform deployment, messaging, flag changes, and shared-environment changes only within explicit permission from the user or project rules for this scope. A plan, review, or passing check never adds authority. Do not ask again for actions already permitted within this scope.

Handoff: release record with environment, version, acceptance IDs, evidence pointers, review and release approvals, rollout and stop criteria, recovery owner and steps, and communication status.

Return or stop: hold or return to Design or Implement when recovery, permission, stop thresholds, or monitoring are missing; escalate instead of releasing without them. Stop after the rollout decision and result are recorded, then watch under Observe.

## 5. Observe: Confirm, Stop or Recover, Measure, Learn

**Owner:** product owner with release operator or on-call.

- **Confirm acceptance** on the released target for each acceptance example, and compare the measured outcome with baseline and target over the agreed window.
- **Watch stop thresholds.** On breach or user harm, stop rollout and use recovery. If this session lacks permission to change a flag or deploy, contact the authorized on-call or release owner immediately, record who acted, and keep evidence; do not assume authority.
- **Record side effects:** unexpected effects, support load, cost, incidents, user feedback. Separate defects (return to Implement or Design with evidence) from unmet outcomes (return to Frame).
- **Measure at the agreed window.** If data is missing, record the follow-up owner and date instead of declaring success.
- **Capture learning:** what held, what did not, next scope/design/metric changes, remaining follow-ups. Update the short note.

Handoff: acceptance confirmation per ID; measured outcome against baseline and target; incident or recovery history; decision (continue, fix, stop); learning and follow-ups.

Return or stop: return to Implement, plus Design if contracts changed, for defects; return to Frame for unmet outcome. Stop when the watch window ends and the result and learning are recorded.

## Across Stages

**Requirement, version, or environment changes.** Reuse evidence whose requirement version, acceptance IDs, checked behavior, environment, and build coverage still hold. Re-obtain only evidence invalidated by changed requirements, checked code, data, permissions, configuration, dependencies, environment, build-specific checks, or mismatched review and approval. A target version bump alone reruns only affected checks and required release checks; confirm unaffected coverage from the diff and record the reuse basis. For optional JSON records, follow the version matching rules in [evidence.md](evidence.md).

**Failure and recovery.** A failed check returns to the stage that can change its cause, not automatically to the start. On release failure, stop harm and restore service with the ready recovery path first, keep evidence, communicate per plan, then fix and re-verify affected acceptance IDs. Record the failure and recovery in the same note.

**Unexpected findings.** Apply the scope, harm, and cost criteria in [Handling Findings](../../agent-workspace/references/brief-common.md#handling-findings), and report out-of-scope major harm to the decision owner with options.
