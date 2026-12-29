# SPDX-License-Identifier: Apache-2.0
"""Unit tests for standard/readme_drift_qualifier.py (Atlas r6.58 item 5)."""

from __future__ import annotations

import unittest

from standard.readme_drift_qualifier import (
    README_DRIFT_QUALIFIER_SCHEMA,
    STATIC_README_PROJECTION_SCHEMA,
    qualify_readme_drift_and_collisions,
    render_static_readme_projection,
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

    def test_two_repos_same_path_distinct_bytes_svg_preserves_full_identity(self) -> None:
        alpha_art = {
            "repo": "wellmanifest/repo-alpha",
            "artifact_id": "plan-svg",
            "path": "docs/icons/plan.svg",
            "sha256": DIGEST_A,
            "revision": "1111111111111111111111111111111111111111",
            "license": "Apache-2.0",
            "visibility": "public",
        }
        beta_art = {
            "repo": "wellmanifest/repo-beta",
            "artifact_id": "plan-svg",
            "path": "docs/icons/plan.svg",
            "sha256": DIGEST_B,
            "revision": "2222222222222222222222222222222222222222",
            "license": "MIT",
            "visibility": "internal",
        }
        res = _base_call(artifacts=[beta_art, alpha_art])
        self.assertTrue(res["valid"])
        self.assertEqual(res["status"], "QUALIFIED")
        self.assertEqual(res["artifact_summary"]["distinct_repos"], 3)
        self.assertEqual(res["artifact_summary"]["id_collisions"], [])
        self.assertEqual(res["artifact_summary"]["path_collisions"], [])
        shared = res["artifact_summary"]["cross_repo_shared_paths"]
        self.assertEqual(len(shared), 1)
        entry = shared[0]
        self.assertEqual(entry["path"], "docs/icons/plan.svg")
        self.assertEqual(entry["repos"], ["wellmanifest/repo-alpha", "wellmanifest/repo-beta"])
        self.assertEqual(entry["distinct_digests"], [DIGEST_A, DIGEST_B])
        self.assertTrue(entry["distinct_bytes_confirmed"])
        self.assertEqual(
            entry["identities"],
            [
                {
                    "repo": "wellmanifest/repo-alpha",
                    "artifact_id": "plan-svg",
                    "sha256": DIGEST_A,
                    "revision": "1111111111111111111111111111111111111111",
                    "license": "Apache-2.0",
                    "visibility": "public",
                },
                {
                    "repo": "wellmanifest/repo-beta",
                    "artifact_id": "plan-svg",
                    "sha256": DIGEST_B,
                    "revision": "2222222222222222222222222222222222222222",
                    "license": "MIT",
                    "visibility": "internal",
                },
            ],
        )

    def test_rejects_invalid_artifact_digest_visibility_and_metadata(self) -> None:
        res = _base_call(
            artifacts=[
                {
                    "repo": "wellmanifest/repo-alpha",
                    "artifact_id": "bad-meta",
                    "path": "docs/icons/plan.svg",
                    "sha256": "not-a-sha256",
                    "revision": "   ",
                    "license": "",
                    "visibility": "world_writable",
                }
            ]
        )
        self.assertFalse(res["valid"])
        self.assertEqual(res["status"], "HOLD")
        self.assertIn("invalid_artifact_digest", res["findings"])
        self.assertIn("invalid_artifact_metadata", res["findings"])
        self.assertIn("invalid_artifact_visibility", res["findings"])

    def test_deterministic_static_input_projection_two_checkouts_and_qualifier_roundtrip(
        self,
    ) -> None:
        input_a = {
            "repo": "wellmanifest/repo-alpha",
            "source_id": "src-alpha",
            "path": "docs/overview.md",
            "sha256": DIGEST_A,
            "revision": "1111111111111111111111111111111111111111",
            "visibility": "public",
            "license": "Apache-2.0",
            "summary": "Alpha approved overview",
            "approved": True,
        }
        input_b = {
            "repo": "wellmanifest/repo-beta",
            "source_id": "src-beta",
            "path": "docs/overview.md",
            "sha256": DIGEST_B,
            "revision": "2222222222222222222222222222222222222222",
            "visibility": "public",
            "license": "MIT",
            "summary": "Beta approved overview",
            "approved": True,
        }
        art_alpha = {
            "repo": "wellmanifest/repo-alpha",
            "artifact_id": "plan-svg",
            "path": "docs/icons/plan.svg",
            "sha256": DIGEST_A,
            "revision": "1111111111111111111111111111111111111111",
            "license": "Apache-2.0",
            "visibility": "public",
        }
        art_beta = {
            "repo": "wellmanifest/repo-beta",
            "artifact_id": "plan-svg",
            "path": "docs/icons/plan.svg",
            "sha256": DIGEST_B,
            "revision": "2222222222222222222222222222222222222222",
            "license": "MIT",
            "visibility": "public",
        }
        art_internal = {
            "repo": "wellmanifest/repo-beta",
            "artifact_id": "internal-note",
            "path": "docs/internal.md",
            "sha256": DIGEST_C,
            "revision": "3333333333333333333333333333333333333333",
            "license": "Proprietary",
            "visibility": "internal",
        }

        r1 = render_static_readme_projection(
            repo="wellmanifest/conversation-protocol",
            title="InterSystem Static README",
            approved_inputs=[input_a, input_b],
            artifacts=[art_alpha, art_beta, art_internal],
            public_only=True,
        )
        r2 = render_static_readme_projection(
            repo="wellmanifest/conversation-protocol",
            title="InterSystem Static README",
            approved_inputs=[input_b, input_a],
            artifacts=[art_internal, art_beta, art_alpha],
            public_only=True,
        )
        self.assertEqual(r1["schema"], STATIC_README_PROJECTION_SCHEMA)
        self.assertTrue(r1["valid"])
        self.assertEqual(r1["status"], "RENDERED")
        self.assertEqual(r1["markdown"], r2["markdown"])
        self.assertEqual(r1["rendered_sha256"], r2["rendered_sha256"])
        self.assertEqual(r1["input_manifest_sha256"], r2["input_manifest_sha256"])
        self.assertEqual(r1["included_input_count"], 2)
        self.assertEqual(r1["included_artifact_count"], 2)
        self.assertEqual(r1["excluded_non_public_count"], 1)
        self.assertNotIn("internal-note", r1["markdown"])
        self.assertEqual(r1["authority"], "advisory_only")
        self.assertIs(r1["grants_execution_authority"], False)
        self.assertEqual(r1["production_gate"], "HOLD")

        qual = qualify_readme_drift_and_collisions(
            repo="wellmanifest/conversation-protocol",
            expected_readme_text=r1["markdown"],
            observed_readme_text=r1["markdown"],
            rebuilt_readme_text=r2["markdown"],
            editable_sources=["docs/overview.md"],
            artifacts=[art_alpha, art_beta],
        )
        self.assertTrue(qual["valid"])
        self.assertEqual(qual["status"], "QUALIFIED")
        self.assertTrue(qual["readme"]["deterministic"])
        self.assertFalse(qual["readme"]["drifted"])
        self.assertTrue(qual["artifact_summary"]["cross_repo_shared_paths"][0]["distinct_bytes_confirmed"])
        self.assertEqual(qual["production_gate"], "HOLD")

    def test_incomplete_public_artifact_holds_the_whole_projection(self) -> None:
        artifact = {
            "artifact_id": "guide",
            "path": "docs/guide.md",
            "revision": "1" * 40,
            "license": "Apache-2.0",
            "visibility": "public",
            "sha256": DIGEST_A,
        }
        for field in ("visibility", "revision", "license", "sha256"):
            for value in (None, " UNKNOWN ", "unspecified", "NOASSERTION", "None"):
                with self.subTest(field=field, value=value):
                    broken = dict(artifact)
                    if value is None:
                        del broken[field]
                    else:
                        broken[field] = value
                    result = render_static_readme_projection(
                        repo="wellmanifest/registry",
                        title="Example",
                        approved_inputs=[],
                        artifacts=[
                            dict(artifact, artifact_id="other", path="docs/other.md"),
                            broken,
                        ],
                    )
                    self.assertEqual(result["status"], "HOLD")
                    issue = {
                        "visibility": "invalid_artifact_visibility",
                        "sha256": "invalid_artifact_digest",
                    }.get(field, "invalid_artifact_metadata")
                    self.assertIn(issue, result["findings"])
                    self.assertEqual(result["markdown"], "")
                    self.assertIsNone(result["rendered_sha256"])
                    self.assertFalse(result["auto_publish"])

    def test_static_public_metadata_gate_preserves_nonpublic_filter_and_digest_alias(self) -> None:
        params = {"repo": "wellmanifest/registry", "title": "Example", "approved_inputs": []}
        public = {
            "artifact_id": "guide",
            "path": "docs/guide.md",
            "revision": "1" * 40,
            "license": "Apache-2.0",
            "visibility": "public",
        }
        hidden = {"artifact_id": "other", "path": "docs/other.md", "visibility": "owner_only"}
        result = render_static_readme_projection(
            **params, artifacts=[dict(public, bytes_sha256=DIGEST_A), hidden]
        )
        expected = render_static_readme_projection(
            **params, artifacts=[dict(public, sha256=DIGEST_A)]
        )
        self.assertTrue(result["valid"], result["findings"])
        self.assertEqual(result["excluded_non_public_count"], 1)
        self.assertEqual(result["markdown"], expected["markdown"])
        self.assertNotIn(hidden["path"], result["markdown"])
        local = render_static_readme_projection(**params, artifacts=[hidden], public_only=False)
        self.assertTrue(local["valid"], local["findings"])
        self.assertIn(hidden["path"], local["markdown"])

    def test_static_projection_rejects_unapproved_inputs_secrets_and_neutralizes_fences(
        self,
    ) -> None:
        unapproved = render_static_readme_projection(
            repo="wellmanifest/conversation-protocol",
            title="Blocked README",
            approved_inputs=[
                {
                    "source_id": "src-draft",
                    "path": "docs/draft.md",
                    "sha256": DIGEST_A,
                    "revision": "1111111111111111111111111111111111111111",
                    "visibility": "public",
                    "approved": False,
                }
            ],
        )
        self.assertFalse(unapproved["valid"])
        self.assertEqual(unapproved["status"], "HOLD")
        self.assertIn("unapproved_static_input", unapproved["findings"])
        self.assertEqual(unapproved["markdown"], "")
        self.assertIsNone(unapproved["rendered_sha256"])

        fake_tok = "gh" + "p_" + ("A1b2" * 6)
        fake_host = "/h" + "ome/alice/secret.md"
        leaked = render_static_readme_projection(
            repo="wellmanifest/conversation-protocol",
            title=f"Bad {fake_tok}",
            approved_inputs=[
                {
                    "source_id": "src-leak",
                    "path": "docs/ok.md",
                    "sha256": DIGEST_A,
                    "revision": "1111111111111111111111111111111111111111",
                    "visibility": "public",
                    "summary": fake_host,
                    "approved": True,
                }
            ],
        )
        self.assertFalse(leaked["valid"])
        self.assertIn("secret_pattern_detected", leaked["findings"])
        self.assertIn("host_path_leak", leaked["findings"])
        self.assertEqual(leaked["markdown"], "")

        fenced = render_static_readme_projection(
            repo="wellmanifest/conversation-protocol",
            title="Title ```bash\nrm -rf /",
            approved_inputs=[
                {
                    "source_id": "src-safe",
                    "path": "docs/safe.md",
                    "sha256": DIGEST_A,
                    "revision": "1111111111111111111111111111111111111111",
                    "visibility": "public",
                    "summary": "Line1\n~~~python\nprint(1)\n~~~",
                    "approved": True,
                }
            ],
        )
        self.assertTrue(fenced["valid"])
        self.assertNotIn("```", fenced["markdown"])
        self.assertNotIn("~~~", fenced["markdown"])


if __name__ == "__main__":
    unittest.main()
