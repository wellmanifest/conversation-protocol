# Ticket 033: Hold public README projections when artifact metadata is missing (PLF-26116)

- **ID**: ticket-033
- **Owner**: agent:codex (implementation)
- **Status**: IN_PROGRESS
- **Workflow state**: VALIDATION
- **Created**: 2026-12-29

## Goal and scope

PLF-26116, SESSION_EXECUTION_AUTHORIZATION, 2026-12-29. A sealed public
example still rendered after dropping any one of visibility, digest, revision
or license from an artifact. Hold incomplete public projections. Preserve
explicit nonpublic previews and the approved Registry inputs. This local
check verifies metadata presence. Export rights remain with the Registry
owner. No changes to the manifest, live state, external services or publication settings.

On 2026-12-29 the owner authorized this change for protected review and
merge into `main`. The independent Validator must approve the exact head.
The request excludes releases and deployment.

## Acceptance criteria

- [x] AC-01: Missing or unknown public artifact metadata produces HOLD with no Markdown.
- [x] AC-02: Keep explicit nonpublic filtering, opt-in local previews and the supported digest alias.
- [x] AC-03: Verify byte parity on the sealed two-project pilot and unchanged authority flags.

## Local validation

Omitting each of four fields previously returned Markdown for a public
artifact. The regression checks five missing or unknown values per field.
All 132 tests passed on Python 3.12. The complete eight-record Registry
example retained identical Markdown and report bytes. Dropping any one
field now yields HOLD without Markdown on that example. Explicit internal
previews are unchanged. Metadata alone conveys no export rights.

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
