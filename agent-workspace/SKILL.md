---
name: agent-workspace
license: MIT
description: Use when delegating work or writing a worker brief, aligning concurrent workers and shared resources, judging problems found during work, choosing the verification floor and accepting results, coordinating sessions on one parent issue, or cleaning up worktrees, branches, simulators, and scratch files. Works with or without `.agents/workspace.yml`, pull requests, nightly CI, or simulators.
---

# Agent Workspace

Governs how work is scoped, run, verified, and cleaned up: worker briefs and structured handoff records, concurrent work and shared resources, handling findings discovered during work, verification scope and result acceptance, and cleanup. The project's workflow rules (`AGENTS.md`, `.agents/workspace.yml`, CI, and repository documents) take precedence. Every section works in a repository with no config, in local-only work, and in projects without pull requests, nightly CI, or simulators; use only the parts that apply.

Planning, release, post-release records, and generated views belong to the project's delivery workflow or delivery entry (for example, `product-delivery`), which defines the full record schema and optional checks. This skill owns worker scope, concurrency and resources, mid-work finding judgment, verification scope and result acceptance, and cleanup. Worker briefs, deltas, and reports use the same structured handoff record: one local JSON record per handoff chain (default `.agents/delivery/<id>.json`), with the coordinator reconciling updates. The skill works standalone without a delivery workflow, scripts, or config, using the minimal structure in [Worker Brief and Handoff Record](references/brief-common.md).

Read the project's `AGENTS.md` and, when present, `.agents/workspace.yml`. To add a setting, copy only the sections you need from [the workspace example](assets/workspace.example.yml) into `.agents/workspace.yml` and keep existing entries. The skill's references, assets, and scripts live inside this directory, so the skill works when copied on its own.

## Responsibilities

- **Parent (coordinator):** Fix the goal, acceptance IDs, scope, non-goals, and target version. Split overlapping work, choose delegation by risk and the benefit of splitting rather than workload alone, and respect the concurrency and resource limits. Include required verification and approvals in the brief. Own the single handoff record, reconcile worker deltas with the same record `id` and base version, confirm the returned handoff entry and evidence, accept the result or return concrete gaps, decide escalated out-of-scope risks, and clean up after the parent issue closes. Do not redo delegated work.
- **Worker:** Read the project rules, config, and brief. Confirm the goal, acceptance IDs, scope, non-goals, and target version before starting; ask the parent before widening scope. Apply the handling-findings criteria and run the verification floor. Keep required verification and approvals intact. Return a structured handoff entry or delta with commands, scope, results, evidence, and base version; in parallel work send the delta to the coordinator instead of rewriting the shared record. At merge or when stopping, clean up what you created and report items you left in place.
- **Direct execution:** Apply the same criteria for findings, verification scope, structured records, and cleanup. Choose delegation or splitting according to the project's rules; when the project's delegation conditions apply, hand off with the same brief and record.

## How to use this skill

- **Delegate or write a brief:** check [Concurrent Workers and Resources](references/concurrency.md) and use the structured brief and handoff entry in [Worker Brief and Handoff Record](references/brief-common.md).
- **Judge a problem found during work:** workers, parents, and direct execution all use [Handling Findings](references/brief-common.md#handling-findings).
- **Decide what to verify, check nightly CI, or receive results:** follow [Verification Scope and Result Acceptance](references/test-scope.md).
- **Work with multiple sessions on one parent issue:** follow [Multiple Sessions on One Parent Issue](references/parallel-sessions.md).
- **Merge, stop work, or close a parent issue:** follow [Cleanup After Work](references/cleanup.md).

Templates and examples:

- [Workspace config example](assets/workspace.example.yml)
- [UI test map example](assets/ui-tests.example.md)
