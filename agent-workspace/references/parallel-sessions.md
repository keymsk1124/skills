# Multiple Sessions on One Parent Issue

1. When removing a feature or area, announce the target and affected scope in a comment on the parent issue before other sessions start work.
2. Before starting, read the parent issue comments and write your ranges of files, components, or screens in a comment so ranges do not overlap. Include shared implementation and test files.
3. When ranges overlap, wait for the earlier work to merge. When your range grows, update the comment and check for overlap again.
4. Use the structured handoff record from [Worker Brief and Handoff Record](brief-common.md) when a comment hands off work: point to the record path and generated view instead of duplicating facts in prose. Concurrent workers return structured deltas with the same record `id` and base version; the coordinator merges them into the one record. Follow that reference to confirm target branch changes before starting and before merging.
