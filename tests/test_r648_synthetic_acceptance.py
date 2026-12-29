# SPDX-License-Identifier: Apache-2.0
"""Atlas r6.48 Conversation synthetic multi-actor acceptance suite (cp-01, cp-04).

Covers 2 people + 3 agents, next/active/closed queue progression, owner-only
guards, missing/refused/agent-only/outdated consent, STOP raise/lift, conflict
continue/cancel, independent verification with evidence-bound closure, duplicate
and out-of-order replay invariance, colliding id/seq, sequence gaps, lagging
heads, and redacted view -> report parity.
"""

from __future__ import annotations

import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "standard"))

import moderation  # noqa: E402
import reference  # noqa: E402
from reference import ConversationError  # noqa: E402

CONV = "urn:example:conversation:r648-acceptance"
OWNER = "urn:example:person:owner"
REVIEWER = "urn:example:person:reviewer"
WORKER_1 = "urn:example:agent:worker-1"
WORKER_2 = "urn:example:agent:worker-2"
VERIFIER = "urn:example:agent:verifier"
ALL_ACTORS = [OWNER, REVIEWER, WORKER_1, WORKER_2, VERIFIER]


def _ts(seq: int) -> str:
    return f"2026-12-29T10:{seq // 60:02d}:{seq % 60:02d}Z"


def _ev(schema: str, prefix: str, seq: int, actor: str, kind: str, data: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema": schema,
        "id": f"urn:example:event:{prefix}:{seq}",
        "conversation": CONV,
        "seq": seq,
        "at": _ts(seq),
        "actor": actor,
        "type": kind,
        "data": data,
    }


def _talk_event(seq: int, actor: str, kind: str, data: dict[str, Any]) -> dict[str, Any]:
    return _ev(reference.SCHEMA, "talk", seq, actor, kind, data)


def _mod_event(seq: int, actor: str, kind: str, data: dict[str, Any]) -> dict[str, Any]:
    return _ev(moderation.SCHEMA, "mod", seq, actor, kind, data)


def _base_talk() -> list[dict[str, Any]]:
    return [
        _talk_event(1, OWNER, "conversation.opened", {"owner": OWNER, "participants": ALL_ACTORS}),
        _talk_event(2, WORKER_1, "topic.proposed", {"topic": "r648-sync", "text": "Prepare redacted readback"}),
        _talk_event(3, REVIEWER, "topic.promoted", {"topic": "r648-sync"}),  # ignored: owner_only
        _talk_event(4, OWNER, "topic.promoted", {"topic": "r648-sync"}),
    ]


def _base_mod() -> list[dict[str, Any]]:
    members = [
        {"member": REVIEWER, "kind": "person", "role": "moderator"},
        {"member": WORKER_1, "kind": "agent", "role": "worker"},
        {"member": WORKER_2, "kind": "agent", "role": "worker"},
        {"member": VERIFIER, "kind": "agent", "role": "verifier"},
    ]
    return [
        _mod_event(1, OWNER, "moderation.opened", {"owner": OWNER, "members": members}),
    ]


def _redacted_report(talk_view: dict[str, Any], mod_view: dict[str, Any]) -> dict[str, Any]:
    """Project views into a metadata-only report excluding raw transcript text."""
    return {
        "schema": "wellmanifest.conversation/redacted-report/v1",
        "conversation": talk_view["conversation"],
        "talk_seq": talk_view["seq"],
        "mod_seq": mod_view["seq"],
        "topics": [
            {
                "topic": item["topic"],
                "queue": item["queue"],
                "revision": item["revision"],
                "evidence": item["evidence"],
            }
            for item in talk_view["topics"]
        ],
        "consents": [
            {
                "request": item["request"],
                "topic": item["topic"],
                "revision": item["revision"],
                "state": item["state"],
                "granted_by_count": len(item["granted_by"]),
            }
            for item in talk_view["consents"]
        ],
        "work": [
            {
                "work": item["work"],
                "state": item["state"],
                "outcome": item["outcome"],
                "verdict": item["verdict"],
                "evidence": item["evidence"],
            }
            for item in mod_view["work"]
        ],
        "ignored_talk_reasons": [item["reason"] for item in talk_view["ignored"]],
        "ignored_mod_reasons": [item["reason"] for item in mod_view["ignored"]],
        "execution_authority": False,
        "production_gate": "HOLD",
    }


def _canonical_sha256(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


class TestR648SyntheticAcceptance(unittest.TestCase):
    def test_queue_progression_and_owner_only_guard(self) -> None:
        talk = _base_talk()
        # Before owner promotion (events 1..3), topic stays in next queue.
        pre = reference.view(talk[:3])
        topic_pre = next(t for t in pre["topics"] if t["topic"] == "r648-sync")
        self.assertEqual(topic_pre["queue"], "next")
        self.assertEqual(topic_pre["revision"], 1)
        self.assertEqual([i["reason"] for i in pre["ignored"]], ["owner_only"])

        post = reference.view(talk)
        topic_post = next(t for t in post["topics"] if t["topic"] == "r648-sync")
        self.assertEqual(topic_post["queue"], "active")
        self.assertEqual(topic_post["revision"], 1)

    def test_consent_missing_refused_agent_only_and_outdated_revision(self) -> None:
        talk = _base_talk()
        mod_log = _base_mod()
        mod_log.append(_mod_event(2, OWNER, "work.assigned", {"work": "w-1", "request": "req-r1", "to": WORKER_1}))

        # No consent request exists yet.
        self.assertEqual(
            moderation.refusal(mod_log, talk, (2, 4), WORKER_1, "w-1"),
            "no_consent_request",
        )

        # Pending consent request.
        talk.append(_talk_event(5, WORKER_1, "consent.requested", {
            "request": "req-r1", "topic": "r648-sync", "revision": 1,
            "action": "Export redacted metadata", "personal": True, "from": [OWNER, REVIEWER],
        }))
        self.assertEqual(
            moderation.refusal(mod_log, talk, (2, 5), WORKER_1, "w-1"),
            "consent_pending",
        )

        # Reviewer refuses personal consent -> consent_refused.
        refused_talk = copy.deepcopy(talk)
        refused_talk.append(_talk_event(6, REVIEWER, "consent.answered", {"request": "req-r1", "answer": "refused"}))
        self.assertEqual(
            moderation.refusal(mod_log, refused_talk, (2, 6), WORKER_1, "w-1"),
            "consent_refused",
        )

        # Agent-only granted consent -> no_person_agreed.
        agent_talk = _base_talk()
        agent_talk.append(_talk_event(5, WORKER_1, "consent.requested", {
            "request": "req-agent", "topic": "r648-sync", "revision": 1,
            "action": "Internal check", "personal": False, "from": [WORKER_2],
        }))
        agent_talk.append(_talk_event(6, WORKER_2, "consent.answered", {"request": "req-agent", "answer": "granted"}))
        agent_mod = _base_mod()
        agent_mod.append(_mod_event(2, OWNER, "work.assigned", {"work": "w-a", "request": "req-agent", "to": WORKER_1}))
        self.assertEqual(
            moderation.refusal(agent_mod, agent_talk, (2, 6), WORKER_1, "w-a"),
            "no_person_agreed",
        )

        # Both people grant consent on revision 1 -> allowed (refusal is None).
        talk.append(_talk_event(6, REVIEWER, "consent.answered", {"request": "req-r1", "answer": "granted"}))
        talk.append(_talk_event(7, OWNER, "consent.answered", {"request": "req-r1", "answer": "granted"}))
        self.assertIsNone(moderation.refusal(mod_log, talk, (2, 7), WORKER_1, "w-1"))

        # Topic correction advances revision 1 -> 2, invalidating revision-1 consent.
        talk.append(_talk_event(8, OWNER, "topic.corrected", {
            "topic": "r648-sync", "text": "Prepare redacted readback v2", "revision": 1,
        }))
        self.assertEqual(
            moderation.refusal(mod_log, talk, (2, 8), WORKER_1, "w-1"),
            "consent_outdated",
        )

    def test_stop_conflict_verification_and_evidence_bound_closure(self) -> None:
        talk = _base_talk() + [
            _talk_event(5, OWNER, "topic.corrected", {
                "topic": "r648-sync", "text": "Scoped readback v2", "revision": 1,
            }),
            _talk_event(6, WORKER_1, "consent.requested", {
                "request": "req-r2", "topic": "r648-sync", "revision": 2,
                "action": "Run metadata projection", "personal": True, "from": [OWNER, REVIEWER],
            }),
            _talk_event(7, OWNER, "consent.answered", {"request": "req-r2", "answer": "granted"}),
            _talk_event(8, REVIEWER, "consent.answered", {"request": "req-r2", "answer": "granted"}),
        ]
        mod_log = _base_mod() + [
            _mod_event(2, OWNER, "work.assigned", {"work": "w-2", "request": "req-r2", "to": WORKER_1}),
            _mod_event(3, REVIEWER, "stop.raised", {"stop": "s-1", "work": "w-2", "reason": "Pause check"}),
        ]
        self.assertEqual(moderation.refusal(mod_log, talk, (3, 8), WORKER_1, "w-2"), "stopped")

        mod_log.append(_mod_event(4, OWNER, "stop.lifted", {"stop": "s-1", "reason": "Pause cleared"}))
        self.assertIsNone(moderation.refusal(mod_log, talk, (4, 8), WORKER_1, "w-2"))

        mod_log.append(_mod_event(5, WORKER_2, "conflict.raised", {
            "conflict": "c-1", "work": "w-2", "position": "Check scope boundary",
        }))
        self.assertEqual(moderation.refusal(mod_log, talk, (5, 8), WORKER_1, "w-2"), "in_conflict")

        # Cancel path verified on a separate branch.
        cancel_mod = copy.deepcopy(mod_log)
        cancel_mod.append(_mod_event(6, OWNER, "conflict.decided", {
            "conflict": "c-1", "decision": "cancel", "reason": "Superseded",
        }))
        self.assertEqual(moderation.refusal(cancel_mod, talk, (6, 8), WORKER_1, "w-2"), "cancelled")

        # Continue path -> report -> independent verify -> evidence-bound close.
        mod_log.append(_mod_event(6, OWNER, "conflict.decided", {
            "conflict": "c-1", "decision": "continue", "reason": "Scope confirmed",
        }))
        self.assertIsNone(moderation.refusal(mod_log, talk, (6, 8), WORKER_1, "w-2"))

        mod_log.append(_mod_event(7, WORKER_1, "work.reported", {
            "work": "w-2", "outcome": "done", "evidence": "urn:example:evidence:work-2",
        }))
        mod_log.append(_mod_event(8, VERIFIER, "work.verified", {
            "work": "w-2", "verdict": "met", "evidence": "urn:example:evidence:verify-2",
        }))
        talk.append(_talk_event(9, OWNER, "topic.closed", {
            "topic": "r648-sync", "revision": 2, "evidence": "urn:example:evidence:verify-2",
        }))

        tv = reference.view(talk)
        mv = moderation.view(mod_log)
        self.assertEqual(tv["topics"][0]["queue"], "closed")
        self.assertEqual(tv["topics"][0]["evidence"], "urn:example:evidence:verify-2")
        self.assertEqual(mv["work"][0]["state"], "confirmed")

        # Replay invariance (reversed + duplicated) and redacted report parity.
        talk_replayed = list(reversed(talk)) + [talk[1], talk[-1]]
        mod_replayed = list(reversed(mod_log)) + [mod_log[2], mod_log[-1]]
        tv_rep = reference.view(talk_replayed)
        mv_rep = moderation.view(mod_replayed)
        self.assertEqual(tv, tv_rep)
        self.assertEqual(mv, mv_rep)

        rep_a = _redacted_report(tv, mv)
        rep_b = _redacted_report(tv_rep, mv_rep)
        self.assertEqual(_canonical_sha256(rep_a), _canonical_sha256(rep_b))
        dumped = json.dumps(rep_a)
        self.assertNotIn("Scoped readback v2", dumped)
        self.assertNotIn("Prepare redacted readback", dumped)
        self.assertFalse(rep_a["execution_authority"])
        self.assertEqual(rep_a["production_gate"], "HOLD")

    def test_collisions_gaps_and_lagging_head(self) -> None:
        talk = _base_talk()
        mod_log = _base_mod() + [
            _mod_event(2, OWNER, "work.assigned", {"work": "w-3", "request": "req-gap", "to": WORKER_1}),
        ]

        # Lagging heads -> log_incomplete.
        self.assertEqual(moderation.refusal(mod_log, talk, (3, 4), WORKER_1, "w-3"), "log_incomplete")
        self.assertEqual(moderation.refusal(mod_log, talk, (2, 5), WORKER_1, "w-3"), "log_incomplete")

        # Missing intermediate seq -> INCOMPLETE_LOG and refusal log_incomplete.
        gapped_talk = [e for e in talk if e["seq"] != 2]
        with self.assertRaises(ConversationError) as ctx_gap:
            reference.view(gapped_talk)
        self.assertEqual(ctx_gap.exception.code, "INCOMPLETE_LOG")
        self.assertEqual(moderation.refusal(mod_log, gapped_talk, (2, 4), WORKER_1, "w-3"), "log_incomplete")

        # Colliding seq with altered payload -> CONFLICTING_EVENT.
        colliding_seq = copy.deepcopy(talk)
        colliding_seq.append(_talk_event(2, WORKER_2, "topic.proposed", {"topic": "other", "text": "Collision"}))
        with self.assertRaises(ConversationError) as ctx_seq:
            reference.view(colliding_seq)
        self.assertEqual(ctx_seq.exception.code, "CONFLICTING_EVENT")

        # Colliding id with different seq -> CONFLICTING_EVENT.
        colliding_id = copy.deepcopy(mod_log)
        bad_mod = _mod_event(3, OWNER, "stop.raised", {"stop": "s-x", "work": "w-3", "reason": "Dup ID"})
        bad_mod["id"] = mod_log[1]["id"]
        colliding_id.append(bad_mod)
        with self.assertRaises(ConversationError) as ctx_id:
            moderation.view(colliding_id)
        self.assertEqual(ctx_id.exception.code, "CONFLICTING_EVENT")
