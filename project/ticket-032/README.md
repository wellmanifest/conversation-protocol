# Ticket 032: Describe README projection and validation fields for lossless API mapping (PLF-26116)

- **ID**: ticket-032
- **Owner**: agent:codex (implementation)
- **Status**: IN_PROGRESS
- **Workflow state**: VALIDATION
- **Created**: 2026-12-29

## Goal and scope

PLF-26116, SESSION_EXECUTION_AUTHORIZATION, 2026-12-29. The existing
v1 operations expose anonymous item objects to API mapping. Name their
actual fields without changing v1 value constraints. Cover the two scoped
README previews and their source labels. Preserve pure effects, both
renderers, advisory decisions and all unrelated operation declarations.
No imports from document content or service calls.

On 2026-12-29 the owner authorized this change for protected review and
merge into `main`. The independent Validator must approve the exact head.
The request excludes releases and deployment.

## Acceptance criteria

- [x] AC-01: Preserve wire acceptance, map native inputs and results including nested labels, retain drift HOLD.
- [x] AC-02: Verify project tests, lossless API mapping with the existing readers, and governance gates.

## Local validation

Both integration tests and 130 existing tests passed on Python 3.12. Pinned
APIFit source preserved native payloads and responses with the two actual
previews. An offline CoTutorial read returned only a plan for each operation
and refused an unmapped field. The installed APIFit client remains blocked
by a missing module. This change preserves the renderer, including a separate
finding on incomplete artifact metadata in public mode.

The original planning label S did not fit the two declared interfaces.
M is the smallest supported class for this budget. Only the estimate label
was corrected. Numeric limits, outcomes, paths and implementation stayed fixed.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 56/100 |
| Complexity | M |
| Estimated effort | 47 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
