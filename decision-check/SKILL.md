---
name: decision-check
description: Ask Gemini Decision 2 a fixed set of yes/no, choice or rubric questions about a shared input. Use for confidence-based classification or scoring in a workflow that can continue locally.
license: MIT
---

# Decision check

Use this client when a workflow needs a structured judgment. Send only material approved for the service. Google may use [free-tier inputs](https://aistudio.google.com/docs/models/gemini-decision-2#pricing) to improve its products. Remove secrets and private context before sending.

## Ask questions

Run `python3 ~/.agents/skills/decision-check/scripts/decision_check.py` with a JSON object on stdin, or pass a JSON file as its only argument. The client uses Python 3.9+ on macOS or Linux, the standard library, and system time-zone data.

```json
{
  "purpose": "support-triage",
  "input": "The download stops halfway every time.",
  "questions": {
    "repeatable": {"type": "noul", "instructions": "Does the user report repeated failures?"},
    "team": {
      "type": "choice",
      "instructions": "Which team owns this request?",
      "criteria": {"billing": "Payments and refunds", "product": "Feature failures", "other": "All remaining requests"}
    },
    "impact": {
      "type": "score",
      "instructions": "How much of the task can the user complete?",
      "criteria": ["None", "About half", "All"]
    }
  }
}
```

- Give `purpose` a short, non-sensitive label for the local log. Use a string or [Decisions API input blocks](https://aistudio.google.com/docs/decisions-api#input) for `input`. An image block uses `type: image`, `mime_type`, and base64 `data` or a `uri`.
- Ask 1–1,000 independent questions with keys matching `[A-Za-z0-9_-]{1,64}`. Put each full question in `instructions`. The model sees the shared input and evaluates each question separately.
- `noul` gives the probability of yes. A low probability with high confidence supports no.
- `choice` maps 2–255 option IDs to descriptions. Include `other` for unmatched cases. The API sorts IDs by UTF-8 byte order and picks the first ID on a tie. State any business priority explicitly in the instructions.
- `score` takes 2–255 descriptions in ascending order. Use equally spaced, linear levels. The result is a weighted average of zero-based indices and can fall between levels.
- Read `answers[key]` and its `confidence` separately. Set thresholds from labeled examples of actual work. Measure both agreement and the fraction of cases accepted.

## Handle the result

Success returns JSON with `answers` and `usage` and exits 0. On a nonzero exit read `{"status":"unavailable","reason":"..."}`. For `split_required`, split the input or questions before trying again. For a missing key, daily limit, service error or local failure, continue with the calling workflow's own judgment.

The client reads `GEMINI_API_KEY` first and then the macOS Keychain generic password for service `gemini-decision-api`. Keep credentials in those stores. Only the request header carries the key.

## Shared quota and records

- Set `DECISION_CHECK_MAX_WAIT` to a finite, nonnegative number of seconds (default 120). An empty or invalid value returns `unavailable` with reason `invalid_max_wait`. Live model routing sets a wait budget of at most three seconds.
- The client checks the remaining budget before Keychain access, quota waits, HTTP attempts and retries. A planned wait that consumes the remainder returns `unavailable` with reason `busy` immediately. Each HTTP attempt uses the smaller of 30 seconds and the remaining budget as the timeout for individual socket operations. Connecting and reading the response can involve several operations, so total elapsed time can exceed the budget.
- The estimate includes the questions, about one token per three ASCII characters, one per other character, and a fixed allowance for formatting. Set `DECISION_CHECK_IMAGE_TOKENS` per image (default 1,500). Compare estimates with `usage.total_input_tokens` to tune this allowance.
- A call above 40,000 estimated tokens requires splitting. Each HTTP attempt reserves space under a SQLite write lock before sending. The client waits for space within 45,000 tokens and 190 attempts in the last 60 seconds. The 9,500-attempt daily limit resets at [midnight Pacific time](https://aistudio.google.com/docs/rate-limits). A 429 or 5xx gets up to two retries after one and two seconds.
- Share `~/.agents/decision-check/state.sqlite3` (`DECISION_CHECK_STATE`) across callers. Each reservation holds a timestamp and estimate. The measured count replaces the estimate on success.
- `~/.agents/decision-check/calls.jsonl` (`DECISION_CHECK_LOG`) records one line per call with time, purpose, estimated and actual tokens, elapsed milliseconds, the answer value and confidence for each question, and any failure code. Keep question and option IDs suitable for logging. Input bodies stay out of both files.
