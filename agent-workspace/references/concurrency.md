# Concurrent Workers and Resources

The project's workflow rules set the limits. When the project sets none, use these defaults as examples for workers running on one machine.

- Workers that use simulators or run heavy builds: up to 2 at once, including workers in other sessions. While the user is away (nightly or unattended work), keep it to 1. A task that uses neither simulators nor heavy builds skips this limit.
- All workers, including read-only reviews and research: up to 4 at once.
- Before launching a worker, count the workers running across sessions using the tools available to you, such as the harness's worker list, process list, or simulator status.
- Choose delegation by risk, the value of independent judgment, separation of work, and the benefit of parallel execution. Keep required verification and approvals in place. Workload alone does not decide delegation.
- Use structured briefs and handoffs for delegated work: keep the shared JSON record from [Worker Brief and Handoff Record](brief-common.md) as the one source. Concurrent workers return structured deltas with the same record `id` and the base version they started from, and the coordinator reconciles them into that record. Refer to actual facts and artifacts, and keep secrets out of records and views.
- When `.agents/workspace.yml` defines `nightly`, check `nightly.workflow`, `nightly.timezone`, `nightly.start`, and `nightly.avoid_from`. From `avoid_from` in `timezone` until the run scheduled at `start` completes, do not start heavy workers. Confirm the execution date and `completed` status as described in [Verification Scope and Result Acceptance](test-scope.md) so a delayed run is not mistaken for the previous day's result.
- When `fork: Resource temporarily unavailable` appears, stop launching new workers and commands, stop running workers, and report to the requester.
