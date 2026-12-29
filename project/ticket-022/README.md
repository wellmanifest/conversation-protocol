# Ticket 022: Add read-only README drift, artifact collision, and source-join qualifier for Atlas r6.58

- **ID**: ticket-022
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-29
- **Authorization**: SESSION_EXECUTION_AUTHORIZATION

## Goal and scope

Add standalone pure-stdlib module `standard/readme_drift_qualifier.py` and unit tests `tests/test_readme_drift_qualifier.py` addressing Atlas r6.58 item 5 (InterSystem): deterministic README rebuild checks, manual README drift and `GENERATED` marker checks, repo-scoped artifact ID/path collision checks, path traversal rejection, DFS dependency cycle detection, exact source-join digest/field/resolution checks, and dynamic secret/host-path/PAN scanning.

All outputs remain strictly advisory and non-authoritative (`authority: "advisory_only"`, `grants_execution_authority: false`, `auto_publish: false`, `auto_import: false`, `acceptance_granted: false`, `production_gate: "HOLD"`).

## Acceptance criteria

- [x] AC-01: `standard/readme_drift_qualifier.py` implements `qualify_readme_drift_and_collisions(...)` with fail-closed findings and HOLD envelope.
- [x] AC-02: `ruff`, `tests/test_readme_drift_qualifier.py`, full `tests` suite, and `compileall` pass.
- [x] AC-03: `wellman check` and `./project/governance-check.sh` report `GOV-PASS`.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
