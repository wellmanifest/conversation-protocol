# Ticket 024: Qualify two-repo distinct-byte artifacts and deterministic static README projection

- **ID**: ticket-024
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-29

## Goal and scope

Implement Atlas r6.59 item #5 in `standard/readme_drift_qualifier.py` with zero-skip tests
in `tests/test_readme_drift_qualifier.py`:

- Preserve and qualify full repo-scoped identity (`repo`, `artifact_id`, `sha256`, `revision`,
  `license`, `visibility`) for two-repo same-path distinct-byte artifacts (e.g.
  `docs/icons/plan.svg`) via `artifact_summary.cross_repo_shared_paths`.
- Add pure, deterministic, LLM-off `render_static_readme_projection(...)` rendering only
  approved static inputs with `public_only` filtering, inert fence sanitization, and
  non-authoritative `HOLD` invariants.

Non-goals: modifying `operations/dockuri.json`, changing the signature of
`qualify_readme_drift_and_collisions`, touching foreign worktree `ticket-013`, or granting
execution/import/acceptance authority.

## Acceptance criteria

- [x] AC-01: `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p 'test_readme_drift_qualifier.py' -v` passes (12/12, 0 skipped).
- [x] AC-02: `ruff check`, full `unittest` suite, `wellman check`, and `./project/governance-check.sh` all pass.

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
