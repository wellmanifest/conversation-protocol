# Ticket 035: Close remaining four bare_object outputSchemas in operations/dockuri.json

- **ID**: ticket-035
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

Close the remaining four `bare_object` `outputSchema` definitions in `operations/dockuri.json` (`project_conversation_view`, `project_moderation_view`, `calibrate_forecast`, `evaluate_exchange_lifecycle`) without adding operations or modifying `standard/*` or `tests/*` (integration workstream).

## Acceptance criteria

- [x] AC-01: All four operations declare closed (`additionalProperties: false`, `required`, `properties`) `outputSchema` definitions matching the live return shapes of `standard/{reference,moderation,forecast,artifact_exchange}.py`.
- [x] AC-02: CoTutorial `repo-registry --include-dockuri-v1 --partitioned` reports `12/12` closed (`nonClosedOperationCount: 0`).
- [x] AC-03: `unittest` passes (135 tests, 1 pre-existing skip for optional `uribus`), `./project/governance-check.sh` and `wellman check` pass with 0 errors.

## Verification evidence

- `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v`: `Ran 135 tests in 1.318s`, `OK (skipped=1)` (`test_lost_stop_blocks_the_worker_on_the_real_bus`, `uribus is not installed`).
- Live return shape check against `operations/dockuri.json`: exact key match for `project_conversation_view` (8 keys), `project_moderation_view` (9 keys), `calibrate_forecast` (9 keys + 9 `counts` keys), `evaluate_exchange_lifecycle` (11 keys + non-authority `false` constants).
- CoTutorial audit on worktree: `operations: 12, closed: 12, openObject: 0, openArray: 0, bareObject: 0, missing: 0, nonClosedOperationCount: 0`, `partitionDigest: sha256:fad6537e9317eb34f68fbb50b04c7e50bab811b320f6cd467f7f279bb42ed7b9`.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 48/100 |
| Complexity | M |
| Estimated effort | 44 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
