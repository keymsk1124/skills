---
name: product-delivery
license: MIT
description: Carries a user problem, measurable outcome, and acceptance examples from planning through release and post-release confirmation; enter at any stage and stop where the request ends. Triggers on "product delivery", "delivery plan", "release decision", "企画から公開まで", "リリース判断". Do not use for standalone review, test selection, workspace setup, or domain modeling.
---

# Product Delivery

Name the requested endpoint and current state, read only what the request needs, and stop there. Keep one short note in the existing issue, PR, or conversation; update it when a decision, evidence, or owner changes. Record the answer or result of a short request directly, without requiring extra stages, templates, or a new document.

Details and return conditions: [stages.md](references/stages.md). Walkthrough and short cases: [examples.md](references/examples.md).

| Request | Stop at |
| --- | --- |
| Planning only | Facts and hypotheses found, next decision, problem/outcome, options with no-build, MVP, non-goals, acceptance examples. Do not proceed to design or code unless asked |
| Design | Decisions, constraints, risks, validation plan handed off |
| Implementation, PR, minor fix | Acceptance verified, required tests and review done; include the design and verification the implementation needs |
| Release or post-release | Within explicit permission, environment, staged rollout, stop/rollback, communication, monitoring; then result, decision, learning. High-risk starts at the first unsettled stage |

## One short handoff note

```markdown
- Outcome: returning users re-enter saved-search filters; target ≥70% restore (baseline measured before rollout). AC1: same filters and results on reopen.
- Decision / owner: persist normalized filters, req-1.4 / v1.4.0 — design owner.
- Evidence: production web; checks passed (refs); review H + human approval (ref); reuse: same requirement/build.
- Next / owner: release — release manager, separate release permission. Stop/return on AC1 failure, threshold breach, scope/permission change.
```

Keep the same acceptance ID through design, tests, PR, release checks, and results. Mark unknown values as hypotheses, never results.

## Evidence reuse and invalidation

Evidence holds for its requirement version, acceptance IDs, build, environment, and checked behavior. Reuse evidence that still holds and re-obtain only what changed requirements, acceptance, checked code or environment, or failed results invalidate. A version bump alone reruns only affected and required release checks; record the reuse basis. Schema: [evidence.md](references/evidence.md).

## Partners, precedence, permission

User instructions, then project rules (`AGENTS.md`), then this skill; record conflicts. Read only the linked part needed.

- [agent-workspace](../agent-workspace/SKILL.md): workspace, briefs, and cleanup. Decide required and mapped tests per [test-scope.md](../agent-workspace/references/test-scope.md). Handle unexpected findings per [brief-common.md](../agent-workspace/references/brief-common.md#handling-findings).
- [review-policy](../review-policy/SKILL.md): whether independent review is needed, depth, approval, and rounds, including its limited exemption. [fresh-doc-audit](../fresh-doc-audit/SKILL.md) can supply the documentation review. Human approval at depth H is separate from release permission.
- [model-routing](../model-routing/SKILL.md): chooses the delegate target only.
- [fddd](../fddd/SKILL.md), [ui-guidelines](../ui-guidelines/SKILL.md): domain/formal work or product UI when applicable.

Act within the scope explicitly permitted by the user or project rules, including permitted release and shared-environment changes. A plan, review, or passing check never adds authority. Do not ask again for confirmation already granted for that scope. `assets/AGENTS.example.md` is a sample for project `AGENTS.md`, not auto-applied.

## Optional offline check

The optional offline checker and trial summary, with schema, stage rules, and commands, are in [evidence.md](references/evidence.md) and the README. It checks recorded consistency and summarizes trials; it reads records only and never replaces tests, review, approval, or a human release decision.
