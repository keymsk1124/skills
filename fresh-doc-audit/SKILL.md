---
name: fresh-doc-audit
license: MIT
context: fork
description: Audit evergreen documentation as a first-time reader in a read-only isolated context. Use as a pre-completion check after creating or rewriting docs or changing what they tell readers to do (procedures, rules, contracts, fields, statuses, commands), and on documentation review requests. Triggers on "first-time reader review", "present-tense check", "doc audit", "fresh-doc-audit", "初見読者レビュー", "現在形チェック", "ドキュメント監査". Do not use for code-only edits, Q&A, history files such as CHANGELOG, or meaning-preserving typo, formatting, and link fixes.
---

# First-Time Reader / State-Only Audit

Run as a pre-completion check after creating or rewriting evergreen documentation or instructions, after edits that add, change, or remove what they tell a reader to do or expect (procedures, rules, contracts, or descriptions of fields, statuses, and commands), and when a documentation audit is requested. In these edits, the editor's knowledge of the conversation and prior versions hides gaps that a first-time reader runs into. Small edits that keep the meaning unchanged, such as typo, formatting, or link fixes, are complete without this audit; a rewrite takes this audit even when its meaning stays the same. To physically cut off the editing session's conversation history (the curse of knowledge), launch in a **read-only isolated context (subagent)** (in Claude Code via `context: fork`; in Codex and other harnesses as a read-only isolated task without passing conversation history). This skill itself does not edit files; it reads only the target files and their references (templates, scripts, actual code) and returns an audit report. Apply findings as described in Handling Findings.

The auditor is an independent read-only reviewer. It fixes the audited target version, inspects the target files and their references, and reports the inspected scope, supporting evidence, and verdict (CLEAN or findings). The editor or coordinator selects and applies fixes and decides integration, release, and other approvals. When [review-policy](../review-policy/SKILL.md) applies, this audit supplies the read-only independent documentation review at depth D when it covers the same target version, and the documentation evidence within a higher-depth review's single round. It counts as one review round; a re-check inspects only the locations edited for prior findings and their references. An audit result is not release permission.

## Audit Scope and Assumptions

- **In scope:** Evergreen documentation that first-time human or AI readers treat as current specification, such as `SKILL.md`, `AGENTS.md`, `CLAUDE.md`, `README*`, `docs/`, and code comments.
- **Out of scope (legitimate places for history and rejected rationale):** `CHANGELOG*`, ADRs / decision records, commit history, and PR descriptions.

## Audit Procedure

1. **Automated scan (candidate extraction):**
   - Run `scripts/scan_delta.sh <target-path...>` relative to this skill's directory to surface candidates for delta phrasing and negative references to removed features in Markdown (`*.md`) files (`CHANGELOG*.md` is excluded by default; use `--exclude <glob>` for extra exclusions or `--all` to scan everything, and inspect code comments directly in step 2). If the exit code is non-zero, report an unrunnable audit state (e.g., bad path).
2. **Close reading as a first-time reader (4 angles):**
   Read the target files along with any referenced templates (`assets/`), check scripts (`scripts/`), and actual code, and inspect:
   - **Angle 1 (Negative references to nonexistent elements):** Does the text name and negate fields or steps that do not exist in templates, scripts, or code?
   - **Angle 2 (Delta phrasing tied to conversation history or prior versions):** Are there expressions written as diffs from a past state rather than current behavior, leaving first-time readers unable to fill in the missing premise?
   - **Angle 3 (Rejected rationale inside procedural docs):** Do files specifying execution steps or output contracts (`SKILL.md`, etc.) include rationales or apologies for unchosen options? (Isolate rejected rationale in design decision records or commit history.)
   - **Angle 4 (Duplication or contradiction with primary sources):** Does any text duplicate or contradict field names, statuses, or exit codes defined and enforced by templates or check scripts?
3. **Report output format:**
   - State the target version inspected (commit or file version) and the scope covered.
   - If there are no findings, concisely return `CLEAN` and the list of audited files.
   - If there are findings, include for each item: **File path and line number**, **Quoted passage**, **Angle (1–4)**, **Impact on a first-time reader / AI**, and **Concrete rewrite (or deletion) in affirmative present tense**.

## Handling Findings

- The auditor reports findings; the editor or coordinator decides which findings to apply and performs the edits.
- Fix major errors that lead a reader to misuse or misunderstand the document, and contradictions with a contract.
- Select minor findings using the fixing criteria in the consuming project's work rules. Without such criteria, judge each by actual impact and the cost of the fix, tests, and maintenance.
- Do not repeat the audit only for minor findings.
- Do not expand product requirements or implementation based only on audit findings.
