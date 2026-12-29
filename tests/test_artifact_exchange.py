"""Tests for the transport-neutral URIExchange artifact-exchange profile (Atlas r6.49)."""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "standard"))

import artifact_exchange as ax
from reference import ConversationError

SCOPE = "scope://github.com/example/demo"
SENDER = "urn:example:actor:sender"
RECEIVER = "urn:example:actor:receiver"
ART_1 = "b" * 64
ART_2 = "c" * 64
RCPT_RECV = "d" * 64
RCPT_READBACK = "e" * 64


def _draft_fixture() -> dict[str, Any]:
    # Exact payload from Atlas r6.49 URIExchange/source/exchange-fixture.json.
    return {
        "schema": ax.DRAFT_MANIFEST_SCHEMA,
        "exchange_id": "synthetic-r6.49",
        "timestamp_utc": "2026-12-29T10:00:00Z",
        "scope_ref": SCOPE,
        "audience": "owner",
        "manifest_sha256": "a" * 64,
        "artifact_sha256": ART_1,
        "bytes": 1000,
        "supersedes_sha256": None,
        "execution_authority": False,
        "auto_import": False,
    }


def _manifest(
    revision: int = 1,
    *,
    artifact_sha: str = ART_1,
    supersedes_sha: str | None = None,
    scope_ref: str = SCOPE,
    sender: str = SENDER,
    decision_ref: dict[str, Any] | None = None,
    exchange_id: str = "synthetic-r6.49",
) -> dict[str, Any]:
    doc: dict[str, Any] = {
        "schema": ax.MANIFEST_SCHEMA,
        "exchange_id": exchange_id,
        "revision": revision,
        "timestamp_utc": f"2026-12-29T10:0{revision}:00Z",
        "scope_ref": scope_ref,
        "audience": "owner",
        "sender": sender,
        "manifest_sha256": "0" * 64,
        "artifact_sha256": artifact_sha,
        "bytes": 1000,
        "supersedes_sha256": supersedes_sha,
        "decision_ref": decision_ref,
        "execution_authority": False,
        "auto_import": False,
    }
    doc["manifest_sha256"] = ax.canonical_manifest_sha256(doc)
    return doc


def _event(
    eid: str,
    manifest: dict[str, Any],
    state: str,
    *,
    actor: str = RECEIVER,
    at: str = "2026-12-29T10:10:00Z",
    receipt_sha256: str | None = None,
    artifact_sha256: str | None = None,
    scope_ref: str | None = None,
) -> dict[str, Any]:
    return {
        "schema": ax.EVENT_SCHEMA,
        "id": eid,
        "exchange_id": manifest["exchange_id"],
        "revision": manifest["revision"],
        "state": state,
        "at": at,
        "actor": actor,
        "manifest_sha256": manifest["manifest_sha256"],
        "artifact_sha256": artifact_sha256 or manifest["artifact_sha256"],
        "scope_ref": scope_ref or manifest["scope_ref"],
        "receipt_sha256": receipt_sha256,
    }


def _codes(summary: dict[str, Any]) -> set[str]:
    return {item["code"] for item in summary["findings"]}


class ArtifactExchangeTests(unittest.TestCase):
    def test_transport_parity_and_safe_paths(self) -> None:
        m1 = _manifest()
        envelopes = [
            ax.map_transport_envelope(
                m1,
                transport=t,
                target_relpath="returns/r649/manifest.json",
                cursor="cur-1",
                stream_id="stream-1",
            )
            for t in ("http", "sse", "ws", "grpc")
        ]
        for env in envelopes:
            self.assertEqual(env["manifest"], m1)
            self.assertEqual(env["manifest_canonical_sha256"], m1["manifest_sha256"])
            self.assertFalse(env["transport_grants_authority"])
            self.assertFalse(env["attachment_is_command"])
            self.assertFalse(env["execution_authority"])
            self.assertFalse(env["auto_import"])
            self.assertTrue(all(v is False for v in env["capabilities"].values()))

        for bad_path in ("../escape.json", "/etc/passwd", r"a\b.json", "", "a/\x00b"):
            with self.subTest(bad_path=bad_path):
                with self.assertRaises(ConversationError) as caught:
                    ax.map_transport_envelope(m1, transport="http", target_relpath=bad_path)
                self.assertEqual(caught.exception.code, "EXCHANGE_UNSAFE_PATH")

        with self.assertRaises(ConversationError) as bad_tr:
            ax.map_transport_envelope(m1, transport="ftp")
        self.assertEqual(bad_tr.exception.code, "EXCHANGE_INVALID_TRANSPORT")

    def test_from_draft_fixture_and_bounds(self) -> None:
        converted = ax.from_draft_manifest(_draft_fixture(), sender=SENDER)
        self.assertEqual(converted["schema"], ax.MANIFEST_SCHEMA)
        self.assertEqual(converted["manifest_sha256"], "a" * 64)
        self.assertFalse(converted["execution_authority"])
        self.assertFalse(converted["auto_import"])

        recomputed = ax.from_draft_manifest(
            _draft_fixture(), sender=SENDER, recompute_manifest_sha256=True
        )
        ax.validate_manifest(recomputed, verify_self_digest=True)

        too_big = {**_draft_fixture(), "bytes": ax.MAX_EXCHANGE_BYTES + 1}
        with self.assertRaises(ConversationError) as caught_big:
            ax.from_draft_manifest(too_big, sender=SENDER)
        self.assertEqual(caught_big.exception.code, "INVALID_MANIFEST")

        auth_true = {**_draft_fixture(), "execution_authority": True}
        with self.assertRaises(ConversationError) as caught_auth:
            ax.from_draft_manifest(auth_true, sender=SENDER)
        self.assertEqual(caught_auth.exception.code, "INVALID_MANIFEST")

    def test_happy_lifecycle_and_superseding_revision(self) -> None:
        m1 = _manifest(1)
        m2 = _manifest(2, artifact_sha=ART_2, supersedes_sha=m1["manifest_sha256"])
        events = [
            _event("urn:ex:1", m1, "RECEIVED", receipt_sha256=RCPT_RECV),
            _event("urn:ex:2", m1, "VERIFIED"),
            _event("urn:ex:3", m1, "READBACK", receipt_sha256=RCPT_READBACK),
        ]
        s1 = ax.evaluate_exchange_lifecycle(
            [m1],
            events,
            authorized_scopes=[SCOPE],
            trusted_senders=[SENDER],
            verify_self_digest=True,
        )
        self.assertEqual(s1["current_state"], "READBACK", s1["findings"])
        self.assertEqual(s1["findings"], [])
        self.assertFalse(s1["readback_proves_execution"])
        self.assertFalse(s1["execution_authority"])
        self.assertFalse(s1["auto_import"])

        # Revision 2 supersedes revision 1 and starts fresh at PROPOSED.
        s2 = ax.evaluate_exchange_lifecycle(
            [m1, m2],
            events,
            authorized_scopes=[SCOPE],
            trusted_senders=[SENDER],
            verify_self_digest=True,
        )
        self.assertEqual(s2["findings"], [])
        self.assertEqual(s2["revision_states"], {1: "SUPERSEDED", 2: "PROPOSED"})
        self.assertEqual(s2["current_state"], "PROPOSED")

    def test_denied_scope_and_untrusted_sender_rejected(self) -> None:
        m1 = _manifest()
        s_scope = ax.evaluate_exchange_lifecycle(
            [m1], [], authorized_scopes=["scope://github.com/other/repo"], trusted_senders=[SENDER]
        )
        self.assertEqual(s_scope["current_state"], "REJECTED")
        self.assertIn("EXCHANGE_SCOPE_DENIED", _codes(s_scope))

        s_sender = ax.evaluate_exchange_lifecycle(
            [m1], [], authorized_scopes=[SCOPE], trusted_senders=["urn:example:actor:other"]
        )
        self.assertEqual(s_sender["current_state"], "REJECTED")
        self.assertIn("EXCHANGE_SENDER_UNTRUSTED", _codes(s_sender))

    def test_replay_dedupe_conflicts_and_broken_chain(self) -> None:
        m1 = _manifest(1)
        ev1 = _event("urn:ex:1", m1, "RECEIVED", receipt_sha256=RCPT_RECV)
        s_dedupe = ax.evaluate_exchange_lifecycle(
            [m1, copy.deepcopy(m1)],
            [ev1, copy.deepcopy(ev1)],
            authorized_scopes=[SCOPE],
            trusted_senders=[SENDER],
        )
        self.assertEqual(s_dedupe["current_state"], "RECEIVED")
        self.assertEqual(s_dedupe["deduped_manifests"], 1)
        self.assertEqual(s_dedupe["deduped_events"], 1)

        # Conflicting event replay.
        ev_bad = {**copy.deepcopy(ev1), "state": "VERIFIED"}
        s_rep = ax.evaluate_exchange_lifecycle(
            [m1], [ev1, ev_bad], authorized_scopes=[SCOPE], trusted_senders=[SENDER]
        )
        self.assertEqual(s_rep["current_state"], "HOLD")
        self.assertIn("EXCHANGE_REPLAY_CONFLICT", _codes(s_rep))

        # Conflicting manifest hash for same revision.
        m1_alt = _manifest(1, artifact_sha=ART_2)
        s_hash = ax.evaluate_exchange_lifecycle(
            [m1, m1_alt], [], authorized_scopes=[SCOPE], trusted_senders=[SENDER]
        )
        self.assertEqual(s_hash["current_state"], "HOLD")
        self.assertIn("EXCHANGE_HASH_CONFLICT", _codes(s_hash))

        # Broken supersedes_sha256 chain.
        m2_bad = _manifest(2, artifact_sha=ART_2, supersedes_sha="f" * 64)
        s_chain = ax.evaluate_exchange_lifecycle(
            [m1, m2_bad], [], authorized_scopes=[SCOPE], trusted_senders=[SENDER]
        )
        self.assertEqual(s_chain["current_state"], "HOLD")
        self.assertIn("EXCHANGE_REVISION_CHAIN", _codes(s_chain))

    def test_mismatched_readback_hash_and_receipt_reuse(self) -> None:
        m1 = _manifest(1)
        ev_recv = _event("urn:ex:1", m1, "RECEIVED", receipt_sha256=RCPT_RECV)
        ev_ver = _event("urn:ex:2", m1, "VERIFIED")

        # Readback mismatch -> HOLD.
        ev_rb_bad = _event(
            "urn:ex:3",
            m1,
            "READBACK",
            receipt_sha256=RCPT_READBACK,
            artifact_sha256=ART_2,
        )
        s_rb = ax.evaluate_exchange_lifecycle(
            [m1], [ev_recv, ev_ver, ev_rb_bad], authorized_scopes=[SCOPE], trusted_senders=[SENDER]
        )
        self.assertEqual(s_rb["current_state"], "HOLD")
        self.assertIn("EXCHANGE_READBACK_MISMATCH", _codes(s_rb))

        # Reused receipt between RECEIVED and READBACK -> HOLD.
        ev_rb_reuse = _event("urn:ex:3", m1, "READBACK", receipt_sha256=RCPT_RECV)
        s_reuse = ax.evaluate_exchange_lifecycle(
            [m1],
            [ev_recv, ev_ver, ev_rb_reuse],
            authorized_scopes=[SCOPE],
            trusted_senders=[SENDER],
        )
        self.assertEqual(s_reuse["current_state"], "HOLD")
        self.assertIn("EXCHANGE_RECEIPT_REUSE", _codes(s_reuse))

        # VERIFIED artifact hash mismatch -> REJECTED.
        ev_ver_bad = _event("urn:ex:2", m1, "VERIFIED", artifact_sha256=ART_2)
        s_ver = ax.evaluate_exchange_lifecycle(
            [m1], [ev_recv, ev_ver_bad], authorized_scopes=[SCOPE], trusted_senders=[SENDER]
        )
        self.assertEqual(s_ver["current_state"], "REJECTED")
        self.assertIn("EXCHANGE_HASH_MISMATCH", _codes(s_ver))

    def test_decision_ref_revision_and_consent_binding(self) -> None:
        ref = {"conversation": "urn:example:conv:1", "topic": "exchange-scope", "topic_revision": 2}
        m1 = _manifest(1, decision_ref=ref)
        key = ("urn:example:conv:1", "exchange-scope")

        s_ok = ax.evaluate_exchange_lifecycle(
            [m1],
            [],
            authorized_scopes=[SCOPE],
            trusted_senders=[SENDER],
            decision_states={key: {"current_revision": 2, "consent": "granted"}},
        )
        self.assertEqual(s_ok["current_state"], "PROPOSED")
        self.assertEqual(s_ok["findings"], [])

        for bad_state in (
            {"current_revision": 3, "consent": "granted"},
            {"current_revision": 2, "consent": "refused"},
        ):
            with self.subTest(bad_state=bad_state):
                s_bad = ax.evaluate_exchange_lifecycle(
                    [m1],
                    [],
                    authorized_scopes=[SCOPE],
                    trusted_senders=[SENDER],
                    decision_states={key: bad_state},
                )
                self.assertEqual(s_bad["current_state"], "HOLD")
                self.assertIn("EXCHANGE_DECISION_STALE_OR_UNCONSENTED", _codes(s_bad))


if __name__ == "__main__":
    unittest.main()
