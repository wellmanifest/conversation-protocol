# Ticket 030: add-criterion-acceptance-envelope-markdown-renderer

- **ID**: ticket-030
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: VALIDATION
- **Created**: 2026-12-29

## Goal and scope

Add `CRITERION_ACCEPTANCE_ENVELOPE_MARKDOWN_SCHEMA`, Python 3.10 RFC3339 trailing-`Z` normalization in `_parse_utc()`, single-pass `_md_cell()`, and `render_criterion_acceptance_envelope_markdown(report)` to `standard/criterion_acceptance_envelope.py` for Atlas r6.62 P0, with unit tests in `tests/test_criterion_acceptance_envelope.py`.

## Acceptance criteria

- [x] AC-01: Deterministic Markdown rendering with single-pass pipe/newline escaping, `markdown_digest`, and all non-authority `HOLD` invariants.
- [x] AC-02: Fail-closed rejection on wrong schema, secrets, host paths, and Luhn PANs.
