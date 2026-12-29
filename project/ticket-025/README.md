# Ticket 025: Register render_static_readme_projection in DockURI manifest

- **ID**: ticket-025
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-29

## Goal and scope

Register `standard/readme_drift_qualifier.py:render_static_readme_projection` in
`operations/dockuri.json` as the 9th pure read-only DockURI v1 catalog operation
(`proc://wellmanifest-conversation-protocol/render-static-readme-projection/v1`) with
closed `inputSchema`/`outputSchema` and non-authoritative `HOLD` constants.

Non-goals: modifying `standard/*`, `tests/*`, or foreign worktree `ticket-013`, or
granting execution/import/acceptance authority.

## Acceptance criteria

- [x] AC-01: `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p 'test_dockuri_manifest.py' -v` passes (0 skips).
- [x] AC-02: Full `unittest` suite, `wellman check`, and `./project/governance-check.sh` all pass.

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
