"""Tests for head comparison and ACK sidecar (Atlas r6.96 P0)."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "standard"))

from head_sidecar import (  # noqa: E402
    SIDECAR_SCHEMA,
    compare_heads,
    validate_ack_sidecar,
)
from reference import SCHEMA as EVENT_SCHEMA, ConversationError, validate  # noqa: E402

_H1 = "a" * 64
_H2 = "b" * 64
_RB = "c" * 64


def _base_sidecar(**overrides):
    doc = {
        "schema": SIDECAR_SCHEMA,
        "conversation": "urn:atlas:conv:r696",
        "handoff_id": "handoff-r696-001",
        "scope_ref": "scope://github.com/prototypowanie/atlas",
        "revision": "r6.96-20261231-155229Z",
        "at": "2026-12-31T16:00:00Z",
        "actor": "urn:actor:owner",
        "delivery_state": "OBSERVED",
        "sender_head": {"seq": 3, "event_id": "evt-3", "digest": _H1},
        "receiver_head": {"seq": 3, "event_id": "evt-3", "digest": _H1},
        "readback_digest": _RB,
        "execution_authority": False,
    }
    doc.update(overrides)
    return doc


def _canonical_events(*, include_close: bool = False):
    events = [
        {
            "schema": EVENT_SCHEMA,
            "id": "urn:event:1",
            "conversation": "urn:atlas:conv:r696",
            "seq": 1,
            "at": "2026-12-31T15:58:00Z",
            "actor": "urn:actor:owner",
            "type": "conversation.opened",
            "data": {"owner": "urn:actor:owner", "participants": ["urn:actor:owner", "urn:actor:agent"]},
        },
        {
            "schema": EVENT_SCHEMA,
            "id": "urn:event:2",
            "conversation": "urn:atlas:conv:r696",
            "seq": 2,
            "at": "2026-12-31T15:59:00Z",
            "actor": "urn:actor:agent",
            "type": "topic.proposed",
            "data": {"topic": "atlas-r696", "text": "Review r6.96 readback."},
        },
    ]
    if include_close:
        events.append(
            {
                "schema": EVENT_SCHEMA,
                "id": "urn:event:3",
                "conversation": "urn:atlas:conv:r696",
                "seq": 3,
                "at": "2026-12-31T16:00:00Z",
                "actor": "urn:actor:owner",
                "type": "topic.closed",
                "data": {"topic": "atlas-r696", "revision": 1, "evidence": "urn:atlas:exchange:r696"},
            }
        )
    return events


class HeadSidecarTest(unittest.TestCase):
    def test_four_synthetic_head_fixtures(self):
        # 1. uncertain-tail: receiver head missing even when canonical log is gapless
        res1 = compare_heads(_base_sidecar(receiver_head=None, readback_digest=None), events=_canonical_events())
        self.assertEqual("UNKNOWN_HEAD_HOLD", res1["outcome"])
        self.assertFalse(res1["gapless_log_proves_complete_tail"])
        self.assertFalse(res1["execution_authority"])
        self.assertEqual("HOLD", res1["production_gate"])

        # 2. missing-tail: sender and receiver heads diverge
        res2 = compare_heads(
            _base_sidecar(receiver_head={"seq": 2, "event_id": "evt-2", "digest": _H2}),
            events=_canonical_events(include_close=True),
        )
        self.assertEqual("HEAD_MISMATCH_HOLD", res2["outcome"])
        self.assertEqual("head_divergence", res2["reason"])

        # 3. delivery-only: heads match, bytes delivered, not applied/read back
        res3 = compare_heads(_base_sidecar(delivery_state="DELIVERED", readback_digest=None))
        self.assertEqual("DELIVERED_NOT_APPLIED_HOLD", res3["outcome"])
        self.assertEqual("bytes_not_applied", res3["reason"])

        # 4. target-observed: heads match, OBSERVED with explicit readback digest
        res4 = compare_heads(_base_sidecar(), events=_canonical_events(include_close=True))
        self.assertEqual("TARGET_OBSERVED", res4["outcome"])
        self.assertFalse(res4["topic_closed_counts_as_readback"])
        self.assertFalse(res4["execution_authority"])

    def test_topic_closed_never_counts_as_readback_and_applied_requires_readback(self):
        closed_events = _canonical_events(include_close=True)
        res = compare_heads(_base_sidecar(delivery_state="OBSERVED", readback_digest=None), events=closed_events)
        self.assertEqual("DELIVERED_NOT_APPLIED_HOLD", res["outcome"])
        self.assertEqual("topic_closed_not_readback", res["reason"])
        self.assertTrue(res["topic_closed_seen"])
        self.assertFalse(res["topic_closed_counts_as_readback"])

        applied = compare_heads(_base_sidecar(delivery_state="APPLIED", readback_digest=None))
        self.assertEqual("DELIVERED_NOT_APPLIED_HOLD", applied["outcome"])
        self.assertEqual("applied_without_readback", applied["reason"])

    def test_canonical_event_stays_closed_and_sidecar_rejects_authority_or_extra_fields(self):
        polluted = dict(_canonical_events()[0], ack_sidecar="must-be-rejected")
        with self.assertRaises(ConversationError):
            validate(polluted)
        with self.assertRaises(ConversationError):
            compare_heads(_base_sidecar(), events=[polluted])

        with self.assertRaises(ConversationError):
            validate_ack_sidecar(_base_sidecar(execution_authority=True))
        with self.assertRaises(ConversationError):
            validate_ack_sidecar(dict(_base_sidecar(), extra="nope"))
        with self.assertRaises(ConversationError):
            validate_ack_sidecar(_base_sidecar(sender_head={"seq": 1, "event_id": "e1", "digest": "bad"}))

        gapped = [_canonical_events(include_close=True)[0], _canonical_events(include_close=True)[2]]
        with self.assertRaises(ConversationError):
            compare_heads(_base_sidecar(), events=gapped)


if __name__ == "__main__":
    unittest.main()
