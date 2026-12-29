"""Transport-neutral artifact-exchange profile for URIExchange (Atlas r6.49)."""
from __future__ import annotations

import copy
import hashlib
import json
import re
from collections.abc import Iterable
from typing import Any

from reference import _AT, _SLUG, _URI, ConversationError

MANIFEST_SCHEMA = "wellmanifest.conversation/artifact-exchange-manifest/v1alpha1"
DRAFT_MANIFEST_SCHEMA = "uriexchange.manifest/v1-draft"
EVENT_SCHEMA = "wellmanifest.conversation/artifact-exchange-event/v1alpha1"
ENVELOPE_SCHEMA = "wellmanifest.conversation/artifact-exchange-envelope/v1alpha1"
SUMMARY_SCHEMA = "wellmanifest.conversation/artifact-exchange-summary/v1alpha1"

MAX_EXCHANGE_BYTES = 33554432  # 32 MiB
AUDIENCES = frozenset({"owner", "client", "contractor"})
TRANSPORTS = frozenset({"http", "sse", "ws", "grpc"})
EXCHANGE_STATES = (
    "PROPOSED",
    "RECEIVED",
    "VERIFIED",
    "READBACK",
    "HOLD",
    "REJECTED",
    "SUPERSEDED",
)
EXCHANGE_STATE_SET = frozenset(EXCHANGE_STATES)

MANIFEST_FIELDS = frozenset(
    {
        "schema",
        "exchange_id",
        "revision",
        "timestamp_utc",
        "scope_ref",
        "audience",
        "sender",
        "manifest_sha256",
        "artifact_sha256",
        "bytes",
        "supersedes_sha256",
        "decision_ref",
        "execution_authority",
        "auto_import",
    }
)
DRAFT_MANIFEST_FIELDS = frozenset(
    {
        "schema",
        "exchange_id",
        "timestamp_utc",
        "scope_ref",
        "audience",
        "manifest_sha256",
        "artifact_sha256",
        "bytes",
        "supersedes_sha256",
        "execution_authority",
        "auto_import",
    }
)
DECISION_REF_FIELDS = frozenset({"conversation", "topic", "topic_revision"})
EVENT_FIELDS = frozenset(
    {
        "schema",
        "id",
        "exchange_id",
        "revision",
        "state",
        "at",
        "actor",
        "manifest_sha256",
        "artifact_sha256",
        "scope_ref",
        "receipt_sha256",
    }
)

_HEX64 = re.compile(r"[0-9a-f]{64}")
_SCOPE_URI = re.compile(
    r"scope://[a-z0-9](?:[a-z0-9.-]{0,61}[a-z0-9])?(?:/[a-z0-9][a-z0-9._-]{0,62}){2,4}"
)
_EXCHANGE_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,127}")


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def canonical_manifest_sha256(manifest: dict[str, Any]) -> str:
    """Compute SHA-256 of canonical manifest JSON excluding ``manifest_sha256``."""
    if not isinstance(manifest, dict):
        raise ConversationError("INVALID_MANIFEST", "manifest must be an object")
    payload = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def _require_hex64(value: Any, field: str, code: str = "INVALID_MANIFEST") -> str:
    if not isinstance(value, str) or not _HEX64.fullmatch(value):
        raise ConversationError(code, f"{field} must be 64 lowercase hex chars")
    return value


def _require_uri(value: Any, field: str, code: str = "INVALID_MANIFEST") -> str:
    if not isinstance(value, str) or not _URI.fullmatch(value):
        raise ConversationError(code, f"{field} must be a valid URI")
    return value


def _require_at(value: Any, field: str, code: str = "INVALID_MANIFEST") -> str:
    if not isinstance(value, str) or not _AT.fullmatch(value):
        raise ConversationError(code, f"{field} must be UTC RFC3339 seconds")
    return value


def _validate_decision_ref(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != DECISION_REF_FIELDS:
        raise ConversationError("INVALID_MANIFEST", "decision_ref must have exact fields")
    _require_uri(value["conversation"], "decision_ref.conversation")
    if not isinstance(value["topic"], str) or not _SLUG.fullmatch(value["topic"]):
        raise ConversationError("INVALID_MANIFEST", "decision_ref.topic must be a slug")
    if type(value["topic_revision"]) is not int or value["topic_revision"] < 1:
        raise ConversationError(
            "INVALID_MANIFEST", "decision_ref.topic_revision must be positive integer"
        )
    return value


def validate_manifest(manifest: Any, *, verify_self_digest: bool = False) -> dict[str, Any]:
    """Validate a closed ``artifact-exchange-manifest/v1alpha1`` document."""
    if not isinstance(manifest, dict) or set(manifest) != MANIFEST_FIELDS:
        raise ConversationError("INVALID_MANIFEST", "exact closed fields required")
    if manifest["schema"] != MANIFEST_SCHEMA:
        raise ConversationError("INVALID_MANIFEST", "unsupported manifest schema")
    if not isinstance(manifest["exchange_id"], str) or not _EXCHANGE_ID.fullmatch(
        manifest["exchange_id"]
    ):
        raise ConversationError("INVALID_MANIFEST", "invalid exchange_id")
    revision = manifest["revision"]
    if type(revision) is not int or revision < 1:
        raise ConversationError("INVALID_MANIFEST", "revision must be a positive integer")
    _require_at(manifest["timestamp_utc"], "timestamp_utc")
    if not isinstance(manifest["scope_ref"], str) or not _SCOPE_URI.fullmatch(
        manifest["scope_ref"]
    ):
        raise ConversationError("INVALID_MANIFEST", "invalid scope_ref")
    if manifest["audience"] not in AUDIENCES:
        raise ConversationError("INVALID_MANIFEST", "invalid audience")
    _require_uri(manifest["sender"], "sender")
    _require_hex64(manifest["manifest_sha256"], "manifest_sha256")
    _require_hex64(manifest["artifact_sha256"], "artifact_sha256")
    size = manifest["bytes"]
    if type(size) is not int or not (0 <= size <= MAX_EXCHANGE_BYTES):
        raise ConversationError("INVALID_MANIFEST", "bytes must be 0..33554432")
    supersedes = manifest["supersedes_sha256"]
    if (revision == 1) != (supersedes is None):
        raise ConversationError(
            "INVALID_MANIFEST", "only revision 1 may have null supersedes_sha256"
        )
    if supersedes is not None:
        _require_hex64(supersedes, "supersedes_sha256")
    _validate_decision_ref(manifest["decision_ref"])
    if manifest["execution_authority"] is not False:
        raise ConversationError("INVALID_MANIFEST", "execution_authority must be false")
    if manifest["auto_import"] is not False:
        raise ConversationError("INVALID_MANIFEST", "auto_import must be false")
    if verify_self_digest and manifest["manifest_sha256"] != canonical_manifest_sha256(manifest):
        raise ConversationError("EXCHANGE_HASH_MISMATCH", "manifest_sha256 does not match payload")
    return manifest


def from_draft_manifest(
    draft: Any,
    *,
    sender: str,
    revision: int = 1,
    decision_ref: dict[str, Any] | None = None,
    recompute_manifest_sha256: bool = False,
) -> dict[str, Any]:
    """Convert an Atlas r6.49 ``uriexchange.manifest/v1-draft`` fixture into normative form."""
    if not isinstance(draft, dict) or set(draft) != DRAFT_MANIFEST_FIELDS:
        raise ConversationError("INVALID_MANIFEST", "invalid draft manifest fields")
    if draft["schema"] != DRAFT_MANIFEST_SCHEMA:
        raise ConversationError("INVALID_MANIFEST", "unsupported draft manifest schema")
    size = draft["bytes"]
    if type(size) is not int or not (0 <= size <= MAX_EXCHANGE_BYTES):
        raise ConversationError("INVALID_MANIFEST", "bytes must be 0..33554432")
    if draft["execution_authority"] is not False or draft["auto_import"] is not False:
        raise ConversationError("INVALID_MANIFEST", "draft authority/auto_import must be false")
    manifest: dict[str, Any] = {
        "schema": MANIFEST_SCHEMA,
        "exchange_id": draft["exchange_id"],
        "revision": revision,
        "timestamp_utc": draft["timestamp_utc"],
        "scope_ref": draft["scope_ref"],
        "audience": draft["audience"],
        "sender": sender,
        "manifest_sha256": draft["manifest_sha256"],
        "artifact_sha256": draft["artifact_sha256"],
        "bytes": size,
        "supersedes_sha256": draft["supersedes_sha256"],
        "decision_ref": copy.deepcopy(decision_ref),
        "execution_authority": False,
        "auto_import": False,
    }
    if recompute_manifest_sha256:
        manifest["manifest_sha256"] = canonical_manifest_sha256(manifest)
    return validate_manifest(manifest, verify_self_digest=recompute_manifest_sha256)


def _validate_target_relpath(target_relpath: str | None) -> str | None:
    if target_relpath is None:
        return None
    if (
        not isinstance(target_relpath, str)
        or not target_relpath
        or "\x00" in target_relpath
        or target_relpath.startswith("/")
        or "\\" in target_relpath
        or ".." in target_relpath.split("/")
    ):
        raise ConversationError("EXCHANGE_UNSAFE_PATH", f"unsafe target_relpath: {target_relpath!r}")
    return target_relpath


def map_transport_envelope(
    manifest: Any,
    *,
    transport: str,
    target_relpath: str | None = None,
    cursor: str | None = None,
    stream_id: str | None = None,
) -> dict[str, Any]:
    """Wrap a manifest in a transport-neutral envelope with zero granted authority."""
    valid_manifest = validate_manifest(manifest)
    if transport not in TRANSPORTS:
        raise ConversationError("EXCHANGE_INVALID_TRANSPORT", f"unsupported transport: {transport!r}")
    safe_path = _validate_target_relpath(target_relpath)
    return {
        "schema": ENVELOPE_SCHEMA,
        "transport": transport,
        "manifest": copy.deepcopy(valid_manifest),
        "manifest_canonical_sha256": canonical_manifest_sha256(valid_manifest),
        "target_relpath": safe_path,
        "cursor": cursor,
        "stream_id": stream_id,
        "capabilities": {
            "read": False,
            "export": False,
            "accept": False,
            "deploy": False,
        },
        "transport_grants_authority": False,
        "attachment_is_command": False,
        "execution_authority": False,
        "auto_import": False,
    }


def _validate_event(event: Any) -> dict[str, Any]:
    if not isinstance(event, dict) or set(event) != EVENT_FIELDS:
        raise ConversationError("INVALID_EVENT", "exact closed event fields required")
    if event["schema"] != EVENT_SCHEMA:
        raise ConversationError("INVALID_EVENT", "unsupported exchange event schema")
    _require_uri(event["id"], "id", "INVALID_EVENT")
    if not isinstance(event["exchange_id"], str) or not _EXCHANGE_ID.fullmatch(event["exchange_id"]):
        raise ConversationError("INVALID_EVENT", "invalid exchange_id")
    if type(event["revision"]) is not int or event["revision"] < 1:
        raise ConversationError("INVALID_EVENT", "revision must be positive integer")
    if event["state"] not in EXCHANGE_STATE_SET:
        raise ConversationError("INVALID_EVENT", f"invalid state: {event['state']!r}")
    _require_at(event["at"], "at", "INVALID_EVENT")
    _require_uri(event["actor"], "actor", "INVALID_EVENT")
    _require_hex64(event["manifest_sha256"], "manifest_sha256", "INVALID_EVENT")
    _require_hex64(event["artifact_sha256"], "artifact_sha256", "INVALID_EVENT")
    if not isinstance(event["scope_ref"], str) or not _SCOPE_URI.fullmatch(event["scope_ref"]):
        raise ConversationError("INVALID_EVENT", "invalid scope_ref")
    if event["receipt_sha256"] is not None:
        _require_hex64(event["receipt_sha256"], "receipt_sha256", "INVALID_EVENT")
    return event


def evaluate_exchange_lifecycle(
    manifests: Iterable[Any],
    events: Iterable[Any],
    *,
    authorized_scopes: Iterable[str],
    trusted_senders: Iterable[str],
    decision_states: dict[tuple[str, str], dict[str, Any]] | None = None,
    verify_self_digest: bool = False,
) -> dict[str, Any]:
    """Evaluate immutable manifest revisions and lifecycle events fail-closed."""
    manifest_list = list(manifests)
    event_list = list(events)
    if not manifest_list:
        raise ConversationError("INVALID_MANIFEST", "at least one manifest is required")

    allowed_scopes = frozenset(authorized_scopes)
    allowed_senders = frozenset(trusted_senders)
    findings: list[dict[str, str]] = []

    def add_finding(code: str, detail: str, severity: str = "hold") -> None:
        findings.append({"code": code, "detail": detail, "severity": severity})

    deduped_manifests = 0
    by_rev: dict[int, dict[str, Any]] = {}
    exchange_id: str | None = None
    for raw_manifest in manifest_list:
        manifest = validate_manifest(raw_manifest, verify_self_digest=verify_self_digest)
        if exchange_id is None:
            exchange_id = manifest["exchange_id"]
        elif manifest["exchange_id"] != exchange_id:
            raise ConversationError("EXCHANGE_MIXED_ID", "all manifests must share exchange_id")
        rev = manifest["revision"]
        if rev in by_rev:
            if by_rev[rev] == manifest:
                deduped_manifests += 1
            else:
                add_finding(
                    "EXCHANGE_HASH_CONFLICT",
                    f"conflicting manifest for revision {rev}",
                    "hold",
                )
            continue
        by_rev[rev] = manifest

    ordered_revs = sorted(by_rev)
    if ordered_revs != list(range(1, len(ordered_revs) + 1)):
        add_finding(
            "EXCHANGE_REVISION_CHAIN",
            f"revisions must be contiguous from 1, got {ordered_revs}",
            "hold",
        )
    for rev in ordered_revs[1:]:
        prev_manifest = by_rev.get(rev - 1)
        cur_manifest = by_rev[rev]
        if prev_manifest is not None and (
            cur_manifest["supersedes_sha256"] != prev_manifest["manifest_sha256"]
        ):
            add_finding(
                "EXCHANGE_REVISION_CHAIN",
                f"revision {rev} supersedes_sha256 does not match revision {rev - 1}",
                "hold",
            )

    for rev in ordered_revs:
        manifest = by_rev[rev]
        if manifest["scope_ref"] not in allowed_scopes:
            add_finding(
                "EXCHANGE_SCOPE_DENIED",
                f"revision {rev} scope {manifest['scope_ref']!r} not authorized",
                "rejected",
            )
        if manifest["sender"] not in allowed_senders:
            add_finding(
                "EXCHANGE_SENDER_UNTRUSTED",
                f"revision {rev} sender {manifest['sender']!r} not trusted",
                "rejected",
            )
        dec_ref = manifest["decision_ref"]
        if dec_ref is not None and decision_states is not None:
            key = (dec_ref["conversation"], dec_ref["topic"])
            state_entry = decision_states.get(key)
            if (
                state_entry is None
                or state_entry.get("current_revision") != dec_ref["topic_revision"]
                or state_entry.get("consent") != "granted"
            ):
                add_finding(
                    "EXCHANGE_DECISION_STALE_OR_UNCONSENTED",
                    f"revision {rev} decision_ref {key} is stale or unconsented",
                    "hold",
                )

    deduped_events = 0
    seen_events: dict[str, dict[str, Any]] = {}
    unique_events: list[dict[str, Any]] = []
    for raw_event in event_list:
        event = _validate_event(raw_event)
        if event["exchange_id"] != exchange_id:
            raise ConversationError("EXCHANGE_MIXED_ID", "event exchange_id does not match")
        eid = event["id"]
        if eid in seen_events:
            if seen_events[eid] == event:
                deduped_events += 1
            else:
                add_finding(
                    "EXCHANGE_REPLAY_CONFLICT",
                    f"conflicting replay for event id {eid}",
                    "hold",
                )
            continue
        seen_events[eid] = event
        unique_events.append(event)

    revision_states: dict[int, str] = {rev: "PROPOSED" for rev in ordered_revs}
    received_receipts: dict[int, str] = {}
    latest_revision = ordered_revs[-1]

    for event in unique_events:
        rev = event["revision"]
        target = by_rev.get(rev)
        if target is None:
            add_finding(
                "EXCHANGE_REVISION_CHAIN",
                f"event {event['id']} references unknown revision {rev}",
                "hold",
            )
            continue
        ev_state = event["state"]
        sha_mismatch = (
            event["manifest_sha256"] != target["manifest_sha256"]
            or event["artifact_sha256"] != target["artifact_sha256"]
            or event["scope_ref"] != target["scope_ref"]
        )
        if sha_mismatch:
            if ev_state == "READBACK":
                add_finding(
                    "EXCHANGE_READBACK_MISMATCH",
                    f"readback event {event['id']} does not match revision {rev}",
                    "hold",
                )
            elif ev_state in {"RECEIVED", "VERIFIED"}:
                add_finding(
                    "EXCHANGE_HASH_MISMATCH",
                    f"event {event['id']} ({ev_state}) does not match revision {rev}",
                    "rejected",
                )
            continue

        if ev_state == "RECEIVED":
            if event["receipt_sha256"] is None:
                add_finding(
                    "EXCHANGE_RECEIPT_MISSING",
                    f"RECEIVED event {event['id']} requires receipt_sha256",
                    "hold",
                )
            else:
                received_receipts[rev] = event["receipt_sha256"]
            revision_states[rev] = "RECEIVED"
        elif ev_state == "VERIFIED":
            if revision_states[rev] not in {"RECEIVED", "VERIFIED"}:
                add_finding(
                    "EXCHANGE_STATE_ORDER",
                    f"VERIFIED event {event['id']} requires prior RECEIVED",
                    "hold",
                )
            else:
                revision_states[rev] = "VERIFIED"
        elif ev_state == "READBACK":
            if event["receipt_sha256"] is None:
                add_finding(
                    "EXCHANGE_RECEIPT_MISSING",
                    f"READBACK event {event['id']} requires receipt_sha256",
                    "hold",
                )
            elif rev in received_receipts and event["receipt_sha256"] == received_receipts[rev]:
                add_finding(
                    "EXCHANGE_RECEIPT_REUSE",
                    f"READBACK event {event['id']} reuses RECEIVED receipt_sha256",
                    "hold",
                )
            elif revision_states[rev] not in {"VERIFIED", "READBACK"}:
                add_finding(
                    "EXCHANGE_STATE_ORDER",
                    f"READBACK event {event['id']} requires prior VERIFIED",
                    "hold",
                )
            else:
                revision_states[rev] = "READBACK"
        elif ev_state in {"PROPOSED", "HOLD", "REJECTED", "SUPERSEDED"}:
            revision_states[rev] = ev_state

    # Prior revisions in a valid chain are marked SUPERSEDED.
    if ordered_revs == list(range(1, len(ordered_revs) + 1)):
        for rev in ordered_revs[:-1]:
            revision_states[rev] = "SUPERSEDED"

    if any(item["severity"] == "rejected" for item in findings):
        current_state = "REJECTED"
    elif findings:
        current_state = "HOLD"
    else:
        current_state = revision_states[latest_revision]

    return {
        "schema": SUMMARY_SCHEMA,
        "exchange_id": exchange_id,
        "latest_revision": latest_revision,
        "current_state": current_state,
        "revision_states": revision_states,
        "deduped_manifests": deduped_manifests,
        "deduped_events": deduped_events,
        "findings": findings,
        "execution_authority": False,
        "auto_import": False,
        "readback_proves_execution": False,
    }
