# Ticket 036: Add head comparison and ACK sidecar for exchange continuity

- **ID**: ticket-036
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-31

## Goal and scope

Atlas r6.96 P0 requires comparing sender/receiver heads and carrying ACK metadata in a sidecar without adding fields
to closed canonical `event/v1alpha1` (`standard/reference.py` pinned SHA-256 `277fe540...` stays byte-for-byte unchanged).
A gapless local log never proves a complete tail, byte delivery never implies application, and `topic.closed` never
counts as readback evidence.

## Acceptance criteria

- [x] AC-01: Existing test suite passes alongside `tests/test_head_sidecar.py`.
- [x] AC-02: All 4 synthetic head fixtures (`uncertain-tail`, `missing-tail`, `delivery-only`, `target-observed`) return expected outcomes, and `topic.closed` never counts as readback.
- [x] AC-03: `standard/reference.py` SHA-256 remains unchanged and canonical `event/v1alpha1` rejects extra ACK fields.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 52/100 |
| Complexity | M |
| Estimated effort | 51 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
