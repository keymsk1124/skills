---
name: product-delivery
license: MIT
description: Carries a user problem, measurable outcome, and acceptance examples from planning through release and post-release confirmation; enter at any stage and stop where the request ends. Triggers on "product delivery", "delivery plan", "release decision", "handoff record", "企画から公開まで", "リリース判断". Do not use for standalone review, test selection, workspace setup, or domain modeling.
---

# Product Delivery

Name the requested endpoint and current state, read only what the request needs, and stop there. For work with handoffs, keep one local UTF-8 JSON record (default `.agents/delivery/<id>.json` in the consuming project) as the source of truth, recording only the stages the work needs. One coordinator owns updates; concurrent workers return structured deltas with the same `id` and base version. Update the record when a decision, evidence, or owner changes, and regenerate Markdown or HTML views from the same data when a human needs a snapshot; a generated view is never an editable second source. Record a short reply with no handoff directly, with no extra record, stages, templates, or document.

Details and return conditions: [stages.md](references/stages.md). Walkthrough and short cases: [examples.md](references/examples.md).

| Request | Stop at |
| --- | --- |
| Planning only | Facts and hypotheses found, next decision, problem/outcome, options with no-build, MVP, non-goals, acceptance examples. Do not proceed to design or code unless asked |
| Design | Decisions, constraints, risks, validation plan handed off |
| Implementation, PR, minor fix | Acceptance verified, required tests and review done; include the design and verification the implementation needs |
| Release or post-release | Within explicit permission, environment, staged rollout, stop/rollback, communication, monitoring; then result, decision, learning. High-risk starts at the first unsettled stage |

## One structured handoff record

```json
{"schema_version":1,"id":"T1","feature":"Label","goal":"Fix typo","result":{"change":"Title fixed"},"handoffs":[{"id":"h1","stage":"implement","owner":"Editor","status":"done","inputs":["/goal"],"outputs":["/result"]}]}
```

- The record has `schema_version: 1`, a stable `id`, nonempty `feature` and `goal`, and a nonempty ordered `handoffs` list. Use `acceptance: [{id, criterion}]` and release fields such as `version`, `requirements_version`, `required_checks`, `checks`, `review`, `readiness.authority`, `release`, and `observation` at top level only as the work applies; add named payloads for other facts such as `result`, scope, design, verification, risks, recovery, measurements, and artifacts. Store facts once and refer to code, logs, approvals, and artifacts; never put secrets in the record or its views. A release record's `target` is the release environment, not the goal.
- Each handoff event has a unique `id`, `stage` (`plan`, `design`, `implement`, `verify`, `release`, or `observe`), `owner`, `status` (`done`, `pending`, or `blocked`), and `inputs` and `outputs` arrays of local JSON Pointers to actual facts in this record. A done event has at least one output; pending or blocked events may have none. Optional fields are `decision`, `skills` really used, `acceptance_ids`, `evidence` references, and `next` (`owner`, `action`, optional `stage`) for an open handover.
- A small handoff can use a single stage; no full lifecycle is forced. Add new events with new ids for revisits and returns, and keep pointers meaningful when facts change. The record carries no separate overall status or editable prose shadow; generated views show the latest event's `next` and the history in order.

Keep the same acceptance ID through design, tests, PR, release checks, and results. Mark unknown values as hypotheses, never results. Handoffs at any scale, including delegation, use this record: a small example is `assets/handoff.minimal.json` and the full saved-search walkthrough is `assets/handoff.example.json`.

## Evidence reuse and invalidation

Evidence holds for its requirement version, acceptance IDs, build, environment, and checked behavior. Reuse evidence that still holds and re-obtain only what changed requirements, acceptance, checked code or environment, or failed results invalidate. A version bump alone reruns only affected and required release checks; record the reuse basis. Schema: [evidence.md](references/evidence.md).

## Partners, precedence, permission

User instructions, then project rules (`AGENTS.md`), then this skill; record conflicts. Read only the linked part needed.

- [agent-workspace](../agent-workspace/SKILL.md): workspace, structured briefs and handoffs, and cleanup; it also works standalone. Decide required and mapped tests per [test-scope.md](../agent-workspace/references/test-scope.md). Handle unexpected findings per [brief-common.md](../agent-workspace/references/brief-common.md#handling-findings).
- [review-policy](../review-policy/SKILL.md): whether independent review is needed, depth, approval, and rounds, including its limited exemption. [fresh-doc-audit](../fresh-doc-audit/SKILL.md) can supply the documentation review. Human approval at depth H is separate from release permission.
- [model-routing](../model-routing/SKILL.md): chooses the delegate target only.
- [fddd](../fddd/SKILL.md), [ui-guidelines](../ui-guidelines/SKILL.md): domain/formal work or product UI when applicable.

Act within the scope explicitly permitted by the user or project rules, including permitted release and shared-environment changes. A plan, review, or passing check never adds authority. Do not ask again for confirmation already granted for that scope. `assets/AGENTS.example.md` is a sample for project `AGENTS.md`, not auto-applied.

## Optional offline check

The optional offline checker, view renderer, and trial summary, with schema, stage rules, examples, and commands, are in [evidence.md](references/evidence.md) and the README. `check FILE --stage handoff` validates handoffs; new-format `ready`, `released`, and `observed` checks also validate them. Release-only JSON without `schema_version` or `handoffs` keeps the existing check behavior, and `summarize` handles the separate trial JSONL stream only. `view FILE --format html|markdown --lang ja|en` prints a view to stdout for redirection to a separate file. These tools read local records only and never replace tests, review, approval, or a human release decision, grant permission, or publish anything.
