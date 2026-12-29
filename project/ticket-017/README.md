# Ticket 017: Add read-only DockURI catalog manifest for conversation protocol

- **ID**: ticket-017
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: VALIDATION
- **Created**: 2026-12-29

## Goal and scope

Add `operations/dockuri.json` (`wellmanifest.dockuri/manifest/v1`,
`catalog_only_no_execution_grant`, `grants_execution_authority: false`)
declaring 6 pure operations across `cp-01`, `cp-03`, `cp-04`, and URIExchange
`artifact-exchange`. Follows the `conversation-atlas` workstream-split pattern
(`integration` owns `operations/**`; conformance tests follow in an
`application`-owned ticket). Does not modify `schemas/*`, `standard/*`, or
foreign worktree `ticket-013`.

## Acceptance criteria

- [x] AC-01: `operations/dockuri.json` is valid JSON declaring 6 unique pure `proc://wellmanifest-conversation-protocol/*/v1` operations with `grants_execution_authority: false`.
- [x] AC-02: Existing test suite passes cleanly.
- [x] AC-03: `./project/governance-check.sh` returns `GOV-PASS`.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
