---
name: model-routing
description: Assign work to an agent, model, effort, and account from a declarative routing table, with explicit fallback when a subscription usage limit is hit. Use when choosing a model or subagent, delegating across Codex, Claude Code, Pi, or DSH, handling a quota or usage-limit error, editing model assignments, or on /model-routing. モデル割当、サブスク上限、フォールバックの設計や変更にも使う。
license: MIT
---

# Model routing

Use the routing table to choose an agent, model, effort and account for each task. Follow the project's workflow rules (`AGENTS.md`, etc.) and the current harness's delegation rules. Use only confirmed models and accounts. Keep secrets out of the config, state and briefs.

## 1. Load the routing table

Read `~/.agents/model-routing.yml` (`MODEL_ROUTING_CONFIG` overrides it). Run **Setup** if the file is missing or invalid. Read `references/policy.md` before selecting a target and `references/dispatch.md` for the agent's transport and error signals.

## 2. Choose the route

Respect the external delegation rules—the user's directions, the project's workflow rules (`AGENTS.md`, etc.), and the current harness's delegation rules—and the confirmed request scope. Split independent deliverables by type of work. Give the user's explicit role, target or model priority over any Decision suggestion. Within those external rules, decide whether to do the work directly or split it, then route the resulting work to the role or worker that fits. Decision's `delegate` result and the number of files alone do not make delegation or splitting mandatory, and routing leaves every other required approval in place. Apply the steps below to the choices the user leaves open.

When a design decision can be made before coding, settle it first as its own deliverable with a decision role (`judgment` in the example). Record the outcome in the issue or brief, then choose the role for the code from what remains undecided. A decision that only implementation work can settle stays with the code (`hard-problem` in the example). A defect starts in the defect role (`bug-fix` in the example) even while its cause or fix is open, and moves to `hard-problem` after two failed attempts. A settled change across many files is ordinary implementation.

Check `assist.mode` for each deliverable (`off`, `shadow` or `on`; `references/config.md` defines each and its relation to `assist.enabled`). With `shadow` or `on`, pipe a short task description to `python3 ~/.agents/skills/model-routing/scripts/assist.py route` before choosing a role. Use only text approved for the [decision-check](../decision-check/SKILL.md) service. Remove secrets and unrelated details.

Describe one task in your own words in one to three sentences. State the change or review scope, the expected number of files to edit and any open design decisions. For a review, say whether it is the final check. For example, “Review the parser diff for incorrect handling of empty input before integration. This is a read-only review of two files. The input format is fixed.”

- With `decided_by=decision` (mode `on`), use `role` and apply `effort_delta` once within the policy limits. `delegate` reports whether a routing-policy delegation condition matches; apply it within the external delegation rules and confirmed scope rather than as a standalone mandate. Resolve each `null` field yourself. The user's directions, the project's workflow rules, and the harness's rules govern delegation.
- With mode `off`, unsuitable input, an unavailable tool or `decided_by=agent`, take the first `roles` entry whose `when` matches the dominant work, or `defaults.role` if none match. Evaluate effort and delegation yourself under the same external rules.
- In mode `shadow`, `route` returns `decided_by=agent`, `assist=shadow` and usually a `record` ID. Decision's answers go only to a private log. Choose the role as with `decided_by=agent`, then run `python3 ~/.agents/skills/model-routing/scripts/assist.py record <record> <role>` with the role you chose when you write the `route:` line. Skip that step when `route` returned no `record`. A failed `record` never blocks the task.
- Append `decided_by=decision p=<p>` or `decided_by=agent` to the `route:` line to identify who chose the role, and add `assist=shadow` when `route` returned `assist`. See `references/config.md` for the confidence rules, the shadow log and evaluation.

Read `~/.agents/model-routing.state.json` (`MODEL_ROUTING_STATE` overrides it). For a role with author independence, identify the models that produced the work under review or judgment. Apply the policy's independence, selection and preflight rules to `use`, then adjust effort for each selected target. Check availability again immediately before dispatch.

## 3. Dispatch and verify

Announce each dispatch with the policy's `route:` line. Give the worker a self-contained brief covering goal, scope, constraints, verification and expected output. For `read_only: true`, use a worker with read-only tools. Verify the result against the brief.

Send at most one round of corrections to the worker's existing thread. When the result fails the brief's verification, that round is the policy's single `task` retry; if it fails again, the policy's failure handling decides the last run. Give remaining review findings, a change of direction or an added request to a new worker as a new task, and choose its role again. Every new brief states the current commit or diff, what is settled and what remains.

Classify errors locally using the account's `signals` first and the limit signals table in `references/dispatch.md` second. When both checks miss and `assist.mode` is `on`, pipe the sanitized error text to `python3 ~/.agents/skills/model-routing/scripts/assist.py failure <account>`. Use a confident `failure` of `quota`, `rate` or `auth`. For `other` or any local decision, use the dispatch reference. Apply the policy's retry, state and fallback rules before another attempt. Announce each switch and its reason.

## 4. Report

For a single attempt, retain the route line and give the result. For multiple attempts, summarize them in a table with role, target, agent, model, effort, account, form and result. Include state changes, skipped candidates, dropped seats, inherited effort, the independence level and any independence check that could not run.

## Setup

Run this when the config is missing, when the user asks to change assignments, or after adding an agent or account.

1. **Detect.** List the installed agents (`command -v codex claude pi dsh agy`) and read their model settings: `~/.codex/config.toml`, `~/.claude/settings.json`, `~/.pi/agent/settings.json`, `~/.dsh/profiles/*/cordis.yml` and `cordis.patch.yml`.
2. **Confirm the accounts.** For each provider, ask for the form (`subscription`, `api`, `local`), the plan name, and which agents may use it. Do not guess a plan or a billing form. Set `defaults.fallback_forms`; include `api` only if a metered fallback is allowed.
3. **Confirm the assignments.** Propose a target or target list per role and the fallback chain for each policy. Ask which roles must stop instead of falling back.
4. **Write.** Create the config at the path above, using `assets/model-routing.example.yml` as the shape. Keep secrets out. If the config already exists, read it and change only what the user asked; do not regenerate it from the example.
5. **Validate.** Run `ruby ~/.agents/skills/model-routing/scripts/validate.rb` with an optional config path. Fix every error. Warnings are choices, not failures. If Ruby is unavailable, check every reference by hand against `references/config.md`.
6. **Show the table.** Print account, form, target, agent, model, effort, and policy for every role. State the fallback behavior in one line per policy.

A minimal config needs one account, one model, one agent, one target, one policy, and one role. Add the rest only when they earn their keep.
