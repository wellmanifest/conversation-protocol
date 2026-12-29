# Ticket 015: Add Atlas r6.48 synthetic multi-actor acceptance suite (cp-01, cp-04)

- **ID**: ticket-015
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-29

## Goal and scope

Add a pure stdlib end-to-end synthetic multi-actor acceptance test suite (`tests/test_r648_synthetic_acceptance.py`) implementing Atlas r6.48 `adoption/Conversation/PLAN.md` Kolejność #6 across `cp-01` (`standard/reference.py`) and `cp-04` (`standard/moderation.py`), without altering closed schemas or reference semantics.

Boundaries: `0` new canonical Atlas IDs, `execution_authority: false`, `acceptance_granted: false`, `auto_import: false`, `production_gate: HOLD`, `native_conversation_integration: NOT_RUN`.

## Acceptance criteria

- [x] AC-01: Covers 2 people + 3 agents, `next`/`active`/`closed` queues, owner-only guard, missing/refused/agent-only/outdated consent, `STOP` raise/lift, conflict continue/cancel, independent verification, replay invariance, collisions, sequence gaps, lagging heads, and redacted view -> report parity.
- [x] AC-02: Standard `.venv` suite and `0`-skip run (with `jsonschema` + `uribus` on `PYTHONPATH`) pass with `0` failures.
- [x] AC-03: `wellman check` and `./project/governance-check.sh` pass cleanly.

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
