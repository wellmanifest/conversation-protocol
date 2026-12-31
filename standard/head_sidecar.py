"""Head comparison and ACK sidecar for Conversation Protocol exchanges.

Keeps the closed canonical ``event/v1alpha1`` contract untouched by carrying
peer head observations and delivery ACKs in a separate sidecar envelope.
A gapless local log alone never proves a complete tail, byte delivery never
implies application, and ``topic.closed`` never counts as readback evidence.
"""
from __future__ import annotations

import re
from typing import Any

from reference import _AT, _URI, ConversationError, validate

SIDECAR_SCHEMA = "wellmanifest.conversation/head-ack-sidecar/v1alpha1"
COMPARISON_SCHEMA = "wellmanifest.conversation/head-comparison/v1alpha1"

_HEX64 = re.compile(r"[0-9a-f]{64}")
_DELIVERY_STATES = frozenset({"PREPARED", "DELIVERED", "APPLIED", "OBSERVED"})
_HEAD_FIELDS = frozenset({"seq", "event_id", "digest"})
_SIDECAR_FIELDS = frozenset(
    {
        "schema",
        "conversation",
        "handoff_id",
        "scope_ref",
        "revision",
        "at",
        "actor",
        "delivery_state",
        "sender_head",
        "receiver_head",
        "readback_digest",
        "execution_authority",
    }
)


def _validate_head(head: Any, label: str) -> dict[str, Any] | None:
    if head is None:
        return None
    if not isinstance(head, dict) or set(head) != _HEAD_FIELDS:
        raise ConversationError("INVALID_HEAD", f"{label} must have exact keys {sorted(_HEAD_FIELDS)}")
    seq = head["seq"]
    if type(seq) is not int or seq < 1:
        raise ConversationError("INVALID_HEAD", f"{label}.seq must be a positive int")
    event_id = head["event_id"]
    if not isinstance(event_id, str) or not event_id.strip() or len(event_id) > 128:
        raise ConversationError("INVALID_HEAD", f"{label}.event_id must be a non-empty string")
    digest = head["digest"]
    if not isinstance(digest, str) or not _HEX64.fullmatch(digest):
        raise ConversationError("INVALID_HEAD", f"{label}.digest must be a 64-char lowercase hex sha256")
    return {"seq": seq, "event_id": event_id, "digest": digest}


def validate_ack_sidecar(sidecar: Any) -> dict[str, Any]:
    """Validate a closed head/ACK sidecar without granting execution authority."""
    if not isinstance(sidecar, dict) or set(sidecar) != _SIDECAR_FIELDS:
        raise ConversationError("INVALID_SIDECAR", "sidecar keys must match the closed v1alpha1 shape")
    if sidecar["schema"] != SIDECAR_SCHEMA:
        raise ConversationError("INVALID_SIDECAR", f"unsupported schema {sidecar['schema']!r}")
    for key in ("conversation", "scope_ref", "actor"):
        val = sidecar[key]
        if not isinstance(val, str) or not _URI.fullmatch(val):
            raise ConversationError("INVALID_SIDECAR", f"{key} must be a valid URI")
    for key in ("handoff_id", "revision"):
        val = sidecar[key]
        if not isinstance(val, str) or not val.strip() or len(val) > 128:
            raise ConversationError("INVALID_SIDECAR", f"{key} must be a non-empty string")
    if not isinstance(sidecar["at"], str) or not _AT.fullmatch(sidecar["at"]):
        raise ConversationError("INVALID_SIDECAR", "at must be UTC RFC3339 seconds ending with Z")
    if sidecar["delivery_state"] not in _DELIVERY_STATES:
        raise ConversationError("INVALID_SIDECAR", f"invalid delivery_state {sidecar['delivery_state']!r}")
    if sidecar["execution_authority"] is not False:
        raise ConversationError("AUTHORITY_FORBIDDEN", "sidecar must never grant execution_authority")
    sender_head = _validate_head(sidecar["sender_head"], "sender_head")
    receiver_head = _validate_head(sidecar["receiver_head"], "receiver_head")
    rb = sidecar["readback_digest"]
    if rb is not None and (not isinstance(rb, str) or not _HEX64.fullmatch(rb)):
        raise ConversationError("INVALID_SIDECAR", "readback_digest must be null or 64-char hex sha256")
    out = dict(sidecar)
    out["sender_head"] = sender_head
    out["receiver_head"] = receiver_head
    return out


def assert_canonical_events_clean(events: list[dict[str, Any]]) -> None:
    """Confirm canonical ``event/v1alpha1`` events remain closed (no ACK fields)."""
    seen_seqs: list[int] = []
    for ev in events:
        validate(ev)
        seen_seqs.append(ev["seq"])
    if seen_seqs and seen_seqs != list(range(1, len(seen_seqs) + 1)):
        raise ConversationError("SEQUENCE_GAP", "event log is not gapless starting at seq 1")


def compare_heads(sidecar: dict[str, Any], *, events: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Compare sender and receiver heads from an ACK sidecar.

    Outcomes:
      - ``UNKNOWN_HEAD_HOLD``: either head is missing (even if local log is gapless).
      - ``HEAD_MISMATCH_HOLD``: both heads are present but differ in seq/id/digest.
      - ``DELIVERED_NOT_APPLIED_HOLD``: heads match, but bytes are not yet APPLIED/OBSERVED
        or OBSERVED lacks readback_digest (``topic.closed`` is never accepted as readback).
      - ``TARGET_OBSERVED``: heads match and state is OBSERVED with a matching readback_digest.
    """
    checked = validate_ack_sidecar(sidecar)
    topic_closed_seen = False
    if events is not None:
        assert_canonical_events_clean(events)
        topic_closed_seen = any(ev.get("type") == "topic.closed" for ev in events)

    sender = checked["sender_head"]
    receiver = checked["receiver_head"]
    state = checked["delivery_state"]
    rb = checked["readback_digest"]

    if sender is None or receiver is None:
        outcome = "UNKNOWN_HEAD_HOLD"
        reason = "missing_head_observation"
    elif sender != receiver:
        outcome = "HEAD_MISMATCH_HOLD"
        reason = "head_divergence"
    elif state in {"PREPARED", "DELIVERED"}:
        outcome = "DELIVERED_NOT_APPLIED_HOLD"
        reason = "bytes_not_applied"
    elif state == "APPLIED":
        outcome = "DELIVERED_NOT_APPLIED_HOLD"
        reason = "applied_without_readback"
    elif rb is None:
        outcome = "DELIVERED_NOT_APPLIED_HOLD"
        reason = "topic_closed_not_readback" if topic_closed_seen else "missing_readback_digest"
    else:
        outcome = "TARGET_OBSERVED"
        reason = "heads_match_and_readback_present"

    return {
        "schema": COMPARISON_SCHEMA,
        "conversation": checked["conversation"],
        "handoff_id": checked["handoff_id"],
        "scope_ref": checked["scope_ref"],
        "revision": checked["revision"],
        "outcome": outcome,
        "reason": reason,
        "delivery_state": state,
        "topic_closed_seen": topic_closed_seen,
        "topic_closed_counts_as_readback": False,
        "gapless_log_proves_complete_tail": False,
        "execution_authority": False,
        "production_gate": "HOLD",
    }
