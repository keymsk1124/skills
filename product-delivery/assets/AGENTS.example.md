# Product Delivery Rules (example)

Sample for `AGENTS.md`; respect other project rules.

- Start where the request needs and stop at its end; record a short reply with no handoff directly and do not advance from planning-only unasked.
- Keep one local structured JSON record for handoffs (default `.agents/delivery/<id>.json`) with stable acceptance IDs, hypotheses marked, owners, and evidence; record only the stages the work needs, point to actual facts, and never store secrets. Reuse valid evidence and record why; regenerate Markdown or HTML views from the record instead of editing them as sources.
- Act within explicit permission; plans, reviews, and checks never add authority, and granted confirmations are not repeated. Name owners, stop/return conditions, and recovery before release.
- Follow `agent-workspace` for briefs, cleanup, and test scope, and `review-policy` for review need and exemptions; use specialist skills when needed.
- Decide delegation by cost, benefit, and independence, not file count; use structured briefs and handoffs, with concurrent workers returning deltas for the same record `id` and base version for the coordinator to reconcile. Keep typo fixes light, skip unhelpful optional test selection, and report out-of-scope major harm to the decision owner.
