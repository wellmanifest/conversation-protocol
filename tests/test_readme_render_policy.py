# SPDX-License-Identifier: Apache-2.0
"""Tests for standard/readme_render_policy.py (Atlas r6.60 item 4)."""

from __future__ import annotations

import unittest

from standard.readme_render_policy import (
    README_RENDER_POLICY_MARKDOWN_SCHEMA,
    README_RENDER_POLICY_SCHEMA,
    render_scoped_readme_render_markdown,
    validate_scoped_readme_render,
)

SHA_A = "a" * 64
SHA_B = "b" * 64
README_URG = "<!-- GENERATED: read-only -->\n# URG\n"
README_SCOPE = "<!-- GENERATED: read-only -->\n# Scope\n"


def _project(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "repo": "wellmanifest/urg",
        "readme_path": "README.md",
        "expected_readme_text": README_URG,
        "observed_readme_text": README_URG,
        "rebuilt_readme_text": README_URG,
        "license_spdx": "Apache-2.0",
        "visibility": "public",
        "source_labels": [
            {"path": "docs/SPEC.md", "label": "manual_editable", "sha256": SHA_A},
        ],
    }
    base.update(overrides)
    return base


class ReadmeRenderPolicyTests(unittest.TestCase):
    def test_two_projects_same_path_distinct_bytes_qualify(self) -> None:
        res = validate_scoped_readme_render(
            projects=[
                _project(repo="wellmanifest/urg", license_spdx="Apache-2.0", visibility="public"),
                _project(
                    repo="wellmanifest/scope",
                    expected_readme_text=README_SCOPE,
                    observed_readme_text=README_SCOPE,
                    rebuilt_readme_text=README_SCOPE,
                    license_spdx="MIT",
                    visibility="internal",
                    source_labels=[
                        {"path": "docs/INDEX.md", "label": "generated", "sha256": f"sha256:{SHA_B}"},
                    ],
                ),
            ]
        )
        self.assertEqual(res["schema"], README_RENDER_POLICY_SCHEMA)
        self.assertTrue(res["valid"])
        self.assertEqual(res["status"], "QUALIFIED")
        self.assertEqual(res["project_count"], 2)
        self.assertEqual(res["clean_count"], 2)
        self.assertEqual(res["drifted_count"], 0)
        self.assertEqual(res["findings"], [])
        self.assertEqual(
            res["shared_readme_paths"],
            [
                {
                    "readme_path": "README.md",
                    "repos": ["wellmanifest/scope", "wellmanifest/urg"],
                    "distinct_byte_digests": 2,
                    "status": "QUALIFIED_DISTINCT_REPOS",
                }
            ],
        )
        self.assertEqual(res["authority"], "advisory_only")
        self.assertIs(res["grants_execution_authority"], False)
        self.assertIs(res["auto_publish"], False)
        self.assertIs(res["auto_import"], False)
        self.assertIs(res["acceptance_granted"], False)
        self.assertEqual(res["production_gate"], "HOLD")

    def test_rejects_executable_markdown_constructs(self) -> None:
        samples = (
            f"{README_URG}```markpact:exec\necho hi\n```\n",
            f"{README_URG}```markpact:run\necho hi\n```\n",
            f"{README_URG}<!-- exec: run -->\n",
            f"{README_URG}<!-- include: other.md -->\n",
            f"{README_URG}<script>alert(1)</script>\n",
            f"{README_URG}[click](javascript:void(0))\n",
        )
        for bad_text in samples:
            res = validate_scoped_readme_render(
                projects=[
                    _project(
                        expected_readme_text=bad_text,
                        observed_readme_text=bad_text,
                        rebuilt_readme_text=bad_text,
                    )
                ]
            )
            self.assertFalse(res["valid"])
            self.assertIn("executable_markdown_forbidden", res["findings"])
            self.assertFalse(res["project_results"][0]["non_executable"])

    def test_rejects_disallowed_license_and_visibility(self) -> None:
        res = validate_scoped_readme_render(
            projects=[_project(license_spdx="GPL-3.0-only", visibility="world_open")]
        )
        self.assertFalse(res["valid"])
        self.assertIn("disallowed_or_missing_license", res["findings"])
        self.assertIn("disallowed_or_missing_visibility", res["findings"])

    def test_rejects_drift_nondeterminism_and_missing_marker(self) -> None:
        res = validate_scoped_readme_render(
            projects=[
                _project(
                    observed_readme_text="# Manual edit\n",
                    rebuilt_readme_text=README_URG + "drift\n",
                )
            ]
        )
        self.assertFalse(res["valid"])
        self.assertEqual(res["drifted_count"], 1)
        self.assertIn("readme_drift_detected", res["findings"])
        self.assertIn("nondeterministic_readme_rebuild", res["findings"])
        self.assertIn("missing_generated_marker", res["findings"])

    def test_rejects_invalid_source_labels_paths_and_digests(self) -> None:
        empty_res = validate_scoped_readme_render(projects=[_project(source_labels=[])])
        self.assertIn("missing_source_labels", empty_res["findings"])

        bad_res = validate_scoped_readme_render(
            projects=[
                _project(
                    source_labels=[
                        {"path": "../secret.md", "label": "unknown_label", "sha256": "not-sha"},
                    ]
                )
            ]
        )
        self.assertFalse(bad_res["valid"])
        self.assertIn("unsafe_source_path", bad_res["findings"])
        self.assertIn("invalid_source_label", bad_res["findings"])
        self.assertIn("invalid_source_digest", bad_res["findings"])

    def test_rejects_duplicate_repo_and_empty_projects(self) -> None:
        empty = validate_scoped_readme_render(projects=[])
        self.assertFalse(empty["valid"])
        self.assertIn("no_projects_provided", empty["findings"])

        dup = validate_scoped_readme_render(projects=[_project(), _project()])
        self.assertFalse(dup["valid"])
        self.assertIn("duplicate_project_repo", dup["findings"])

    def test_rejects_secret_host_path_and_luhn_pan_allows_non_luhn_id(self) -> None:
        fake_tok = "gh" + "p_" + ("A1b2" * 6)
        fake_host = "/h" + "ome/alice/project/README.md"
        luhn_pan = "4111" + (" 1111" * 3)
        bad_text = f"{README_URG}{fake_tok}\n{fake_host}\n{luhn_pan}\n"
        bad = validate_scoped_readme_render(
            projects=[
                _project(
                    expected_readme_text=bad_text,
                    observed_readme_text=bad_text,
                    rebuilt_readme_text=bad_text,
                )
            ]
        )
        self.assertFalse(bad["valid"])
        self.assertIn("secret_pattern_detected", bad["findings"])
        self.assertIn("host_path_leak", bad["findings"])
        self.assertIn("payment_card_pan_forbidden", bad["findings"])

        safe_text = f"{README_URG}2026-1229-1506-57\n"
        ok = validate_scoped_readme_render(
            projects=[
                _project(
                    expected_readme_text=safe_text,
                    observed_readme_text=safe_text,
                    rebuilt_readme_text=safe_text,
                )
            ]
        )
        self.assertTrue(ok["valid"], ok["findings"])

    def test_report_digest_independent_of_project_order(self) -> None:
        p1 = _project(repo="wellmanifest/urg")
        p2 = _project(
            repo="wellmanifest/scope",
            expected_readme_text=README_SCOPE,
            observed_readme_text=README_SCOPE,
            rebuilt_readme_text=README_SCOPE,
        )
        res_12 = validate_scoped_readme_render(projects=[p1, p2])
        res_21 = validate_scoped_readme_render(projects=[p2, p1])
        self.assertEqual(res_12["report_digest"], res_21["report_digest"])
        self.assertEqual(res_12["project_results"], res_21["project_results"])

    def test_render_markdown_qualified_two_repo_shared_path(self) -> None:
        report = validate_scoped_readme_render(
            projects=[
                _project(repo="wellmanifest/urg", license_spdx="Apache-2.0", visibility="public"),
                _project(
                    repo="wellmanifest/scope",
                    expected_readme_text=README_SCOPE,
                    observed_readme_text=README_SCOPE,
                    rebuilt_readme_text=README_SCOPE,
                    license_spdx="MIT",
                    visibility="internal",
                    source_labels=[
                        {"path": "docs/INDEX.md", "label": "generated", "sha256": f"sha256:{SHA_B}"},
                    ],
                ),
            ]
        )
        rendered = render_scoped_readme_render_markdown(report)
        replay = render_scoped_readme_render_markdown(report)
        self.assertEqual(rendered, replay)
        self.assertEqual(rendered["schema"], README_RENDER_POLICY_MARKDOWN_SCHEMA)
        self.assertTrue(rendered["valid"])
        self.assertEqual(rendered["status"], "QUALIFIED")
        self.assertEqual(rendered["report_digest"], report["report_digest"])
        self.assertTrue(str(rendered["markdown_digest"]).startswith("sha256:"))
        self.assertEqual(rendered["authority"], "advisory_only")
        self.assertIs(rendered["grants_execution_authority"], False)
        self.assertIs(rendered["auto_publish"], False)
        self.assertIs(rendered["auto_import"], False)
        self.assertIs(rendered["acceptance_granted"], False)
        self.assertEqual(rendered["production_gate"], "HOLD")
        md = rendered["markdown"]
        self.assertIn("# Scoped README Render Policy", md)
        self.assertIn("## Projects", md)
        self.assertIn("## Shared README Paths", md)
        self.assertIn("## Findings", md)
        self.assertIn("QUALIFIED_DISTINCT_REPOS", md)

    def test_render_markdown_hold_and_cell_escaping(self) -> None:
        hold_report = validate_scoped_readme_render(
            projects=[_project(license_spdx="GPL-3.0-only", visibility="world_open")]
        )
        sanitized_report = {
            **hold_report,
            "project_results": [
                {
                    **hold_report["project_results"][0],
                    "repo": "wellmanifest/urg|pipe\nbreak",
                }
            ],
            "findings": ["disallowed_or_missing_license|a\nb"],
        }
        rendered = render_scoped_readme_render_markdown(sanitized_report)
        self.assertEqual(rendered["status"], "HOLD")
        self.assertIn(r"wellmanifest/urg\|pipe break", rendered["markdown"])
        self.assertIn(r"disallowed_or_missing_license\|a b", rendered["markdown"])

    def test_render_markdown_fails_closed_on_invalid_or_unsafe_payload(self) -> None:
        valid_report = validate_scoped_readme_render(projects=[_project()])
        fake_tok = "gh" + "p_" + ("A1b2" * 6)
        fake_host = "/h" + "ome/alice/project/README.md"
        luhn_pan = "4111" + (" 1111" * 3)
        for bad in (
            None,
            {"schema": "invalid"},
            {**valid_report, "findings": [fake_tok]},
            {**valid_report, "findings": [fake_host]},
            {**valid_report, "findings": [luhn_pan]},
        ):
            with self.assertRaises(ValueError):
                render_scoped_readme_render_markdown(bad)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
