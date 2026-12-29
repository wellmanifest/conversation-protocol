# SPDX-License-Identifier: Apache-2.0
"""Unit tests for standard/readme_drift_qualifier.py (Atlas r6.58 item 5)."""

from __future__ import annotations

import unittest

from standard.readme_drift_qualifier import (
    README_DRIFT_QUALIFIER_SCHEMA,
    qualify_readme_drift_and_collisions,
)

DIGEST_A = "sha256:" + ("a" * 64)
DIGEST_B = "sha256:" + ("b" * 64)
DIGEST_C = "sha256:" + ("c" * 64)
GENERATED_README = "<!-- GENERATED: do not edit manually -->\n# Atlas Index\n"


def _base_call(**overrides):
    kwargs = {
        "repo": "wellmanifest/conversation-protocol",
        "expected_readme_text": GENERATED_README,
        "observed_readme_text": GENERATED_README,
        "rebuilt_readme_text": GENERATED_README,
        "editable_sources": ["docs/sources/overview.md"],
        "artifacts": [
            {
                "artifact_id": "art-01",
                "path": "docs/a.md",
                "depends_on": [],
            },
            {
                "artifact_id": "art-02",
                "path": "docs/b.md",
                "depends_on": ["art-01"],
            },
        ],
        "source_joins": [
            {
                "join_id": "evaluations-to-task-audits",
                "left_source": "evaluations[]",
                "right_source": "task_audits[]",
                "left_digest": DIGEST_A,
                "right_digest": DIGEST_B,
                "left_expected_digest": DIGEST_A,
                "right_expected_digest": DIGEST_B,
                "join_keys": ["task_ref"],
                "left_fields": ["criterion_id", "version", "task_ref"],
                "right_fields": ["task_ref", "file", "sha256"],
                "resolved": True,
            }
        ],
    }
    kwargs.update(overrides)
    return qualify_readme_drift_and_collisions(**kwargs)


class ReadmeDriftQualifierTests(unittest.TestCase):
    def test_qualified_happy_path_and_hold_envelope(self) -> None:
        res = _base_call()
        self.assertEqual(res["schema"], README_DRIFT_QUALIFIER_SCHEMA)
        self.assertTrue(res["valid"])
        self.assertEqual(res["status"], "QUALIFIED")
        self.assertEqual(res["findings"], [])
        self.assertTrue(res["readme"]["deterministic"])
        self.assertFalse(res["readme"]["drifted"])
        self.assertTrue(res["readme"]["generated_marker_present"])
        self.assertEqual(res["readme"]["editable_sources"], ["docs/sources/overview.md"])
        self.assertEqual(res["artifact_summary"]["id_collisions"], [])
        self.assertEqual(res["artifact_summary"]["path_collisions"], [])
        self.assertEqual(res["artifact_summary"]["cycle_nodes"], [])
        self.assertEqual(
            res["source_join_summary"],
            {"total_joins": 1, "resolved_joins": 1, "unresolved_joins": 0},
        )
        self.assertRegex(res["report_digest"], r"^sha256:[0-9a-f]{64}$")
        self.assertEqual(res["authority"], "advisory_only")
        self.assertIs(res["grants_execution_authority"], False)
        self.assertIs(res["auto_publish"], False)
        self.assertIs(res["auto_import"], False)
        self.assertIs(res["acceptance_granted"], False)
        self.assertEqual(res["production_gate"], "HOLD")

    def test_detects_nondeterministic_rebuild_drift_and_missing_marker(self) -> None:
        res = _base_call(
            observed_readme_text="# Manually edited README\n",
            rebuilt_readme_text=GENERATED_README + "timestamp=2026\n",
        )
        self.assertFalse(res["valid"])
        self.assertEqual(res["status"], "HOLD")
        self.assertIn("nondeterministic_readme_rebuild", res["findings"])
        self.assertIn("manual_readme_drift_detected", res["findings"])
        self.assertIn("missing_generated_marker", res["findings"])
        self.assertFalse(res["readme"]["deterministic"])
        self.assertTrue(res["readme"]["drifted"])
        self.assertFalse(res["readme"]["generated_marker_present"])

    def test_same_artifact_id_and_path_across_distinct_repos_do_not_collide(self) -> None:
        res = _base_call(
            artifacts=[
                {
                    "repo": "wellmanifest/conversation-protocol",
                    "artifact_id": "shared-id",
                    "path": "docs/index.md",
                },
                {
                    "repo": "wellmanifest/conversation-atlas",
                    "artifact_id": "shared-id",
                    "path": "docs/index.md",
                },
            ]
        )
        self.assertTrue(res["valid"])
        self.assertEqual(res["artifact_summary"]["distinct_repos"], 2)
        self.assertEqual(res["artifact_summary"]["id_collisions"], [])
        self.assertEqual(res["artifact_summary"]["path_collisions"], [])

    def test_detects_repo_scoped_id_and_path_collisions(self) -> None:
        res = _base_call(
            artifacts=[
                {"artifact_id": "dup-id", "path": "docs/one.md"},
                {"artifact_id": "dup-id", "path": "docs/one.md"},
            ]
        )
        self.assertFalse(res["valid"])
        self.assertIn("repo_scoped_artifact_id_collision", res["findings"])
        self.assertIn("repo_scoped_artifact_path_collision", res["findings"])
        self.assertEqual(
            res["artifact_summary"]["id_collisions"],
            ["wellmanifest/conversation-protocol:dup-id"],
        )
        self.assertEqual(
            res["artifact_summary"]["path_collisions"],
            ["wellmanifest/conversation-protocol:docs/one.md"],
        )

    def test_rejects_path_traversal_and_unsafe_editable_source(self) -> None:
        res = _base_call(
            editable_sources=["../secrets.md"],
            artifacts=[
                {"artifact_id": "bad-rel", "path": "docs/../../etc/passwd"},
                {"artifact_id": "bad-abs", "path": "/etc/passwd"},
            ],
        )
        self.assertFalse(res["valid"])
        self.assertIn("unsafe_editable_source_path", res["findings"])
        self.assertIn("artifact_path_traversal_forbidden", res["findings"])

    def test_detects_dependency_cycle_via_dfs(self) -> None:
        res = _base_call(
            artifacts=[
                {"artifact_id": "a", "path": "docs/a.md", "depends_on": ["b"]},
                {"artifact_id": "b", "path": "docs/b.md", "depends_on": ["c"]},
                {"artifact_id": "c", "path": "docs/c.md", "depends_on": ["a"]},
            ]
        )
        self.assertFalse(res["valid"])
        self.assertIn("artifact_dependency_cycle", res["findings"])
        self.assertEqual(
            res["artifact_summary"]["cycle_nodes"],
            [
                "wellmanifest/conversation-protocol:a",
                "wellmanifest/conversation-protocol:b",
                "wellmanifest/conversation-protocol:c",
            ],
        )

    def test_detects_source_join_digest_mismatch_missing_field_and_unresolved(self) -> None:
        res = _base_call(
            source_joins=[
                {
                    "join_id": "broken-join",
                    "left_source": "evaluations[]",
                    "right_source": "task_audits[]",
                    "left_digest": DIGEST_A,
                    "right_digest": DIGEST_B,
                    "left_expected_digest": DIGEST_C,
                    "right_expected_digest": DIGEST_B,
                    "join_keys": ["missing_key"],
                    "left_fields": ["criterion_id"],
                    "right_fields": ["file"],
                    "resolved": False,
                }
            ]
        )
        self.assertFalse(res["valid"])
        self.assertIn("source_join_digest_mismatch", res["findings"])
        self.assertIn("source_join_field_missing", res["findings"])
        self.assertIn("unresolved_source_join", res["findings"])
        self.assertEqual(
            res["source_join_summary"],
            {"total_joins": 1, "resolved_joins": 0, "unresolved_joins": 1},
        )

    def test_rejects_secret_host_path_and_pan_patterns(self) -> None:
        fake_tok = "gh" + "p_" + ("A1b2" * 6)
        fake_host = "/h" + "ome/alice/project/file.md"
        fake_pan = "4111" + (" 1111" * 3)
        res = _base_call(
            observed_readme_text=f"{GENERATED_README}\n{fake_tok}\n{fake_host}\n{fake_pan}\n",
        )
        self.assertFalse(res["valid"])
        self.assertIn("secret_pattern_detected", res["findings"])
        self.assertIn("host_path_leak", res["findings"])
        self.assertIn("payment_card_pan_forbidden", res["findings"])
        self.assertEqual(res["production_gate"], "HOLD")


if __name__ == "__main__":
    unittest.main()
