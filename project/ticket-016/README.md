# Ticket 016: Add transport-neutral artifact-exchange profile for URIExchange

- **ID**: ticket-016
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-29

## Goal and scope

Implement the Atlas r6.49 `URIExchange` normative **`artifact-exchange`**
profile (`walidacja/r649/adoption/URIExchange/PLAN.md` Steps 1, 3, 6 and
`TRANSPORT.md`) in `standard/artifact_exchange.py` without modifying
`schemas/event.schema.json`, `standard/reference.py`, or any existing files.

Non-goals:
- No edits to closed event schemas or existing modules.
- No network services, transport runtime, or Planfile status migration.
- No execution or import authority (`execution_authority: false`,
  `auto_import: false`, `transport_grants_authority: false`,
  `attachment_is_command: false`, `readback_proves_execution: false`).
- No new canonical Atlas IDs.

## Acceptance criteria

- [x] AC-01: `validate_manifest`, `from_draft_manifest`,
  `canonical_manifest_sha256`, `map_transport_envelope`, and
  `evaluate_exchange_lifecycle` enforce closed schemas, 32 MiB size bounds,
  safe relative destination paths, HTTP/SSE/WS/gRPC envelope parity,
  immutable `supersedes_sha256` chains, scope/sender authorization, replay and
  hash conflict `HOLD`, distinct receive/readback receipt SHAs, and decision
  topic-revision/consent binding.
- [x] AC-02: Zero-skip tests in `tests/test_artifact_exchange.py` cover all
  Atlas r6.49 synthetic URIExchange acceptance criteria.
- [x] AC-03: `ruff check`, `unittest`, `compileall`, and
  `./project/governance-check.sh` pass.

## Verification commands

- `ruff check standard/artifact_exchange.py tests/test_artifact_exchange.py`
- `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p test_artifact_exchange.py -v`
- `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v`
- `PYTHONDONTWRITEBYTECODE=1 python3 -m compileall -q standard tests`
- `PYTHONDONTWRITEBYTECODE=1 ./project/governance-check.sh`
