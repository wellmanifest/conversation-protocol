# SPDX-License-Identifier: Apache-2.0
"""Tests for standard/criterion_acceptance_envelope.py."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STANDARD_DIR = ROOT / "standard"
if str(STANDARD_DIR) not in sys.path:
    sys.path.insert(0, str(STANDARD_DIR))

from criterion_acceptance_envelope import (
    CRITERION_ACCEPTANCE_ENVELOPE_SCHEMA,
    validate_criterion_acceptance_envelope,
)

H1 = "a" * 64
H2 = "b" * 64
C1 = "c" * 40


def _base(**overrides: object) -> dict:
    item: dict = {
        "criterion_id": "example/pkg/ur-01#primary:aaaaaaaaaaaaaaaa",
        "version": 1,
        "criterion_sha256": H1,
        "evidence_ref": "example/pkg/docs/evidence/PR-12.json",
        "evidence_sha256": H2,
        "source_commit": C1,
        "scope": "scope://example/pkg",
        "native_store_ref": "PLF-005",
        "implementer_actor": "agent:implementer",
        "merged_at": "2026-12-24T08:54:56Z",
        "fixtures_confirmed": True,
    }
    item.update(overrides)
    return item


class CriterionAcceptanceEnvelopeTests(unittest.TestCase):
    def test_pr_code_review_holds_at_a1(self) -> None:
        env = _base(
            decision_basis="pr_code_review",
            decision_id="D-010-5124",
            independent_reviewer_actor="human:reviewer",
            reviewed_at="2026-12-24T09:00:00Z",
        )
        res = validate_criterion_acceptance_envelope(env)
        self.assertEqual(res["schema"], CRITERION_ACCEPTANCE_ENVELOPE_SCHEMA)
        self.assertTrue(res["valid"])
        self.assertEqual(res["status"], "HOLD")
        self.assertEqual(res["last_successful_stage"], "A1")
        self.assertIn("pr_code_review_not_criterion_acceptance", res["findings"])
        self.assertIn("independent_criterion_review", res["missing_requirements"])
        self.assertEqual(res["merge_to_review_seconds"], 304.0)
        self.assertIsNone(res["merge_to_decision_seconds"])
        self.assertIs(res["acceptance_granted"], False)
        self.assertEqual(res["production_gate"], "HOLD")

    def test_a2_missing_owner_authorization(self) -> None:
        env = _base(
            decision_basis="independent_criterion_review",
            independent_reviewer_actor="human:verifier",
            reviewed_at="2026-12-24T09:00:00Z",
            decision_id="DEC-001",
            decision_outcome="ACCEPT_CANDIDATE",
        )
        res = validate_criterion_acceptance_envelope(env)
        self.assertTrue(res["valid"])
        self.assertEqual(res["status"], "HOLD")
        self.assertEqual(res["last_successful_stage"], "A2")
        self.assertIn("owner_explicit_authorization", res["missing_requirements"])
        self.assertIs(res["acceptance_granted"], False)

    def test_a3_ready_for_owner_and_a4_readback_candidate(self) -> None:
        a3_env = _base(
            decision_basis="independent_criterion_review",
            independent_reviewer_actor="human:verifier",
            reviewed_at="2026-12-24T09:00:00Z",
            decision_id="DEC-001",
            decision_outcome="ACCEPT_CANDIDATE",
            owner_authorizer_actor="human:owner",
            owner_explicit_authorization=True,
            decided_at="2026-12-24T09:05:00Z",
            native_store_readback_verified=False,
        )
        a3 = validate_criterion_acceptance_envelope(a3_env)
        self.assertEqual(a3["status"], "READY_FOR_OWNER_REVIEW")
        self.assertEqual(a3["last_successful_stage"], "A3_READY_FOR_OWNER")
        self.assertEqual(a3["merge_to_decision_seconds"], 604.0)
        self.assertIs(a3["acceptance_granted"], False)

        a4 = validate_criterion_acceptance_envelope(
            dict(a3_env, native_store_readback_verified=True)
        )
        self.assertEqual(a4["status"], "QUALIFIED_READBACK_CANDIDATE")
        self.assertEqual(a4["last_successful_stage"], "A4_READBACK_CANDIDATE")
        self.assertEqual(a4["missing_requirements"], [])
        self.assertIs(a4["auto_accept"], False)
        self.assertIs(a4["acceptance_granted"], False)
        self.assertEqual(a4["production_gate"], "HOLD")

    def test_self_review_and_inverted_windows_fail_closed(self) -> None:
        self_rev = validate_criterion_acceptance_envelope(
            _base(independent_reviewer_actor="agent:implementer")
        )
        self.assertFalse(self_rev["valid"])
        self.assertEqual(self_rev["status"], "HOLD")
        self.assertIn("self_review_forbidden", self_rev["findings"])

        inverted = validate_criterion_acceptance_envelope(
            _base(
                reviewed_at="2026-12-24T08:00:00Z",
                decided_at="2026-12-24T07:00:00Z",
            )
        )
        self.assertFalse(inverted["valid"])
        self.assertIn("inverted_merge_to_review_window", inverted["findings"])
        self.assertIn("inverted_merge_to_decision_window", inverted["findings"])
        self.assertIsNone(inverted["merge_to_review_seconds"])
        self.assertIsNone(inverted["merge_to_decision_seconds"])

    def test_security_scans_and_non_luhn_id_allowed(self) -> None:
        secret_val = "s" + "k-" + ("A" * 24)
        host_val = "/h" + "ome/alice/key"
        pan_val = "4111" + (" 1111" * 3)
        non_luhn = "12345678901234"

        for bad_scope, expected in (
            (secret_val, "secret_pattern_detected"),
            (host_val, "host_path_leak"),
            (pan_val, "payment_card_pan_forbidden"),
        ):
            res = validate_criterion_acceptance_envelope(_base(scope=bad_scope))
            self.assertFalse(res["valid"])
            self.assertEqual(res["status"], "HOLD")
            self.assertIn(expected, res["findings"])

        ok = validate_criterion_acceptance_envelope(
            _base(native_store_ref=f"PLF-{non_luhn}")
        )
        self.assertTrue(ok["valid"])

    def test_determinism(self) -> None:
        env = _base()
        r1 = validate_criterion_acceptance_envelope(env)
        r2 = validate_criterion_acceptance_envelope(env)
        self.assertEqual(r1["report_digest"], r2["report_digest"])


if __name__ == "__main__":
    unittest.main()
