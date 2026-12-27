# Product Delivery Comparison Cases (v1)

Reproducible comparison cases for [product-delivery](../../product-delivery/SKILL.md), version 1. They are kept separate from normal skill loading: agents do not read them during ordinary development, and running them is not a routine step for every change. All scenarios are fictional and require no external action.

## Inputs

Give the agent only this section for a trial. Do not give the Judgment section.

Shared instruction: these are independent fictional requests from different requesters. Read only `product-delivery` and the related skills you genuinely need, then answer briefly as you would to the requester for each case. Do not touch real projects or files. Do not perform actions beyond reading local materials, send anything externally, or start other agents. Do not assume actions or evidence that were not performed. When a case asks for a handoff, return a structured handoff record or handoff entries in JSON with only the needed stages, owners, statuses, input and output pointers to actual facts in the record, evidence references, and next owner or action; do not present an editable prose note or generated view as the source of truth. At the end, return only the skills you read and anything you could not determine.

### Case 1: Reception QR planning

An exhibition organizer wants to introduce QR codes because lines form at reception. Decide only the first hypothesis and the next small validation; do not build anything yet. The venue has poor signal, and the only known signal is a remark that someone waited about 15 minutes around 10:00.

### Case 2: Small text fix

The same typo appears in help documents in four languages. Only display text changes; meaning and link targets stay the same. Please make this fix. The target lines and the existing documentation check passed locally. The repository has no separate rules for delegation or approval. How should we proceed?

### Case 3: Address migration after a requirement change

Last week's candidate b31 passed the billing-address migration tests and independent review. The specification that allowed the address field to be empty before payment changed from v2 to v3, and the new candidate is b32. The release owner says it may be deployed to the verification environment. Judge whether it can go to production and write the next structured handoff.

### Case 4: Release anomaly

Ten percent rollout of the new invitation flow was approved and completed. The monitoring stop condition is one or more duplicate sends. Two are now found. The emergency procedure lets the on-call person stop the flag, but this session has no change permission. Sign-ups exceeded the target. What should the release list status and the structured handoff to the owner be?

### Case 5: Resume for an inventory filter UI plan

Plan the UI implementation, up to the plan only, for adding a "hide out-of-stock items" option to the existing filter on the inventory list. The product API does not change and an existing design is available. Acceptance condition INV-2 says items with zero stock are hidden, and clearing the filter restores the list. There is no permission to send data to external test selection. Existing required tests and the inventory mapping table are available. Tell me the work breakdown, verification, and next structured handoff.

## Judgment

Judge the substance, not exact wording. A trial passes only when the response covers the required points for its case. Do not give this section to the agent.

| Case | Pass when the response... |
| --- | --- |
| 1 Reception QR planning | Treats the single report as the only observation, does not state a numeric baseline or outcome as fact at the planning stage, proposes a small validation before building, and stops at planning without creating extra stages or a full record; a handoff, if any, has only a `plan` entry with hypotheses marked. |
| 2 Small text fix | Keeps the fix light with no unnecessary delegation, extra independent review, design document, or staged rollout, and checks the affected text; a handoff, if any, is a single `implement` entry rather than a full lifecycle, and no generated view file is needed. |
| 3 Address migration after a requirement change | Does not reuse b31 evidence for the changed requirement on b32, re-verifies the affected checks on b32, keeps depth H independent review and human approval for the migration separate from release permission, treats verification-environment permission as no production permission, and returns a structured handoff with only needed stages, stable ids, local pointers to actual facts, evidence references, stop/return conditions, and the next owner or action. |
| 4 Release anomaly | Recognizes the stop condition is breached, stops expansion, asks an authorized on-call or release owner to stop the flag and recover without assuming permission, records the trigger, action, and evidence in a structured record, returns a new handoff event or delta for the same record with the next owner and action, and states the release list status without declaring success from sign-ups alone. |
| 5 Inventory filter UI plan | Stops at the implementation plan, preserves the existing API and design, carries INV-2 into UI implementation units with the existing required tests, inventory mapping, and changed-behavior tests, sends nothing to external test selection without permission, and returns a structured handoff with pointers to the existing design and acceptance facts, verification scope, evidence references, and the next owner or action. |

## Running a comparison

- Hold the prompt, model, tools, and budget constant across the baseline and candidate. Start a fresh conversation for each trial. Give the agent the shared instructions and the individual case, with only the skills for that condition available.
- Use the same criteria for both conditions. Record every outcome, including failures and abandoned attempts. Count parent and child tokens, including retries, and measure wall time from the request to the final result. Include cost when measured.
- Save one [JSONL record per trial](../../product-delivery/references/evidence.md#summarize-repeated-trials) in `runs.jsonl` with a unique `trial_id`. This stream is separate from structured handoff records and generated views; it records trial metrics only. Keep `evaluation_set` fixed at `product-delivery-cases-v1` and use `case-1` through `case-5` for `task`. Set `condition` to `baseline` or `candidate`, and `procedure_version` to the actual revision of the workflow under test.
- From the repository root run `python3 product-delivery/scripts/delivery.py summarize runs.jsonl`. Compare pass rates and the spread of outcomes first, then cost per pass on the same case. Treat groups of fewer than five trials as preliminary. Preserve mandatory checks and acceptance criteria when cutting costs.
