# SPDX-License-Identifier: Apache-2.0
"""Exercise the existing pure README boundaries with a nested field-aware client."""

import hashlib
import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from standard.readme_drift_qualifier import render_static_readme_projection
from standard.readme_render_policy import validate_scoped_readme_render

MANIFEST = Path(__file__).with_name("dockuri.json")


class ReadmeItemContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ops = json.loads(MANIFEST.read_bytes())["operations"]
        cls.static = next(
            op for op in ops if op["id"] == "render_static_readme_projection"
        )
        cls.scoped = next(
            op for op in ops if op["id"] == "validate_scoped_readme_render"
        )
        for op in (cls.static, cls.scoped):
            for key in ("inputSchema", "outputSchema"):
                Draft202012Validator.check_schema(op[key])

    def check_fields(self, schema, value):
        if isinstance(value, dict):
            declared = schema.get("properties", {})
            self.assertFalse(
                set(value) - set(declared), "Missing field names in the item schema"
            )
            for name, child in value.items():
                self.check_fields(declared[name], child)
        elif isinstance(value, list):
            for child in value:
                self.check_fields(schema.get("items", {}), child)

    def verify(self, operation, function, **request):
        self.assertEqual(operation["effects"], ["pure"])
        Draft202012Validator(operation["inputSchema"]).validate(request)
        self.check_fields(operation["inputSchema"], request)
        result = function(**request)
        Draft202012Validator(operation["outputSchema"]).validate(result)
        self.check_fields(operation["outputSchema"], result)
        self.assertEqual(result["production_gate"], "HOLD")
        for flag in (
            "grants_execution_authority",
            "acceptance_granted",
            "auto_import",
            "auto_publish",
        ):
            self.assertIs(result[flag], False)
        return result

    def test_projection_and_scoped_validation_round_trip_fields(self):
        projects = []
        for repo in ("wellmanifest/webpage", "wellmanifest/registry"):
            digest = "sha256:" + hashlib.sha256(repo.encode()).hexdigest()
            base = {
                "repo": repo,
                "revision": "a" * 40,
                "visibility": "public",
                "license": "Apache-2.0",
            }
            source = dict(
                base,
                path="docs/readme.md",
                approved=True,
                source_id="guide",
                summary=repo,
                sha256=digest,
            )
            artifact = dict(
                base, path="docs/policy.svg", artifact_id="policy", depends_on=[]
            )
            projection = self.verify(
                self.static,
                render_static_readme_projection,
                repo=repo,
                title=repo,
                approved_inputs=[source],
                artifacts=[dict(artifact, sha256=digest)],
                public_only=True,
            )
            self.assertTrue(projection["valid"], projection["findings"])
            legacy = self.verify(
                self.static,
                render_static_readme_projection,
                repo=repo,
                title=repo,
                approved_inputs=[source],
                artifacts=[dict(artifact, bytes_sha256=digest)],
            )
            text = projection["markdown"]
            self.assertEqual(text, legacy["markdown"])
            projects.append(
                {
                    "repo": repo,
                    "readme_path": "README.md",
                    "visibility": "public",
                    "license_spdx": "Apache-2.0",
                    "expected_readme_text": text,
                    "observed_readme_text": text,
                    "rebuilt_readme_text": text,
                    "source_labels": [
                        {
                            "path": source["path"],
                            "label": "manual_editable",
                            "sha256": digest,
                        }
                    ],
                }
            )
        result = self.verify(
            self.scoped, validate_scoped_readme_render, projects=projects
        )
        self.assertTrue(result["valid"], result["findings"])
        self.assertEqual(result["shared_readme_paths"][0]["distinct_byte_digests"], 2)
        projects[0]["observed_readme_text"] += "\nmanual change\n"
        held = self.verify(
            self.scoped, validate_scoped_readme_render, projects=projects
        )
        self.assertEqual(held["status"], "HOLD")
        self.assertIn("readme_drift_detected", held["findings"])

    def test_previous_wire_values_reach_the_native_diagnostic(self):
        malformed = [{"repo": None, "source_labels": [{"label": False}]}]
        Draft202012Validator(self.scoped["inputSchema"]).validate(
            {"projects": malformed}
        )
        self.assertEqual(
            validate_scoped_readme_render(projects=malformed)["status"], "HOLD"
        )
