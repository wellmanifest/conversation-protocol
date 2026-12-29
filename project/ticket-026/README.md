# Ticket 026: Add read-only scoped README render policy, license/visibility, and non-executable Markdown validator for Atlas r6.60

- **ID**: ticket-026
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-29
- **Authorization**: SESSION_EXECUTION_AUTHORIZATION

## Goal and scope

Add standalone pure-stdlib module `standard/readme_render_policy.py` and unit tests `tests/test_readme_render_policy.py` addressing Atlas r6.60 item 4: scoped license/visibility policy, required source labels with safe relative paths and SHA-256 digests, non-executable Markdown enforcement (rejecting `markpact:exec`/`markpact:run`, `<!-- exec: -->`, `<!-- include: -->`, `<script`, `javascript:`), deterministic rebuild and drift checks, `GENERATED` marker check, cross-repo shared-path distinct-byte qualification, and dynamic secret/host-path/Luhn-PAN scans.

All outputs remain strictly advisory and non-authoritative (`authority: "advisory_only"`, `grants_execution_authority: false`, `auto_publish: false`, `auto_import: false`, `acceptance_granted: false`, `production_gate: "HOLD"`).

## Acceptance criteria

- [x] AC-01: `standard/readme_render_policy.py` implements `validate_scoped_readme_render(...)` with fail-closed findings and HOLD invariants.
- [x] AC-02: `tests/test_readme_render_policy.py` covers multi-project distinct-byte qualification, executable Markdown, license/visibility, drift/determinism, source labels, duplicates, leakage scans, and order independence.
- [x] AC-03: `ruff`, `tests`, `compileall`, `wellman check`, and `./project/governance-check.sh` report `GOV-PASS`.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
