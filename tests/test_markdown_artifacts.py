# SPDX-License-Identifier: Apache-2.0
"""Unit tests for read-only Markdown artifact hierarchy indexer (Atlas r6.56/r6.57)."""

from __future__ import annotations

import hashlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STANDARD_DIR = ROOT / "standard"
if str(STANDARD_DIR) not in sys.path:
    sys.path.insert(0, str(STANDARD_DIR))

from markdown_artifacts import MARKDOWN_ARTIFACT_INDEX_SCHEMA, index_markdown_artifacts


def _sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _assert_hold(test: unittest.TestCase, result: dict[str, object]) -> None:
    test.assertEqual(result["schema"], MARKDOWN_ARTIFACT_INDEX_SCHEMA)
    test.assertEqual(result["authority"], "advisory_only")
    test.assertIs(result["grants_execution_authority"], False)
    test.assertIs(result["auto_execute"], False)
    test.assertIs(result["auto_import"], False)
    test.assertIs(result["acceptance_granted"], False)
    test.assertEqual(result["production_gate"], "HOLD")
    test.assertTrue(str(result["index_digest"]).startswith("sha256:"))


class MarkdownArtifactsTests(unittest.TestCase):
    def test_nested_headings_and_mixed_blocks_preserve_exact_bytes_and_order(self) -> None:
        doc = (
            "# Overview {#sec-overview}\n"
            "Intro with unicode: żółć.\n"
            "<!-- artifact-id: sec-details -->\n"
            "## Details\n"
            "```markpact:spec id=blk-spec ref=proc://wellmanifest-scope/criterion-readback/v1 "
            "media=application/json\n"
            '{"ok": true}\n'
            "```\n"
            "```python id=blk-code\n"
            "print('never executed')\n"
            "```\n"
        )
        raw = doc.encode("utf-8")
        result = index_markdown_artifacts(
            doc_id="doc-r657",
            revision="rev-1",
            markdown_text=doc,
            source_ref="urn:doc:r657:demo",
            allowed_registry_refs=["proc://wellmanifest-scope/criterion-readback/v1"],
        )
        self.assertTrue(result["valid"])
        self.assertEqual(result["status"], "INDEXED")
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["doc_raw_sha256"], _sha256(raw))
        self.assertEqual(result["byte_length"], len(raw))
        _assert_hold(self, result)

        self.assertEqual(len(result["sections"]), 2)
        s1, s2 = result["sections"]
        self.assertEqual(s1["artifact_id"], "sec-overview")
        self.assertEqual(s1["parent_id"], "doc-r657")
        self.assertEqual(s2["artifact_id"], "sec-details")
        self.assertEqual(s2["parent_id"], "sec-overview")

        for item in result["sections"] + result["blocks"]:
            sliced = raw[item["byte_start"] : item["byte_end"]]
            self.assertEqual(_sha256(sliced), item["raw_sha256"])

        self.assertEqual(len(result["blocks"]), 2)
        b1, b2 = result["blocks"]
        self.assertEqual(b1["parent_id"], "sec-details")
        self.assertEqual(b1["registry_ref_status"], "VALID")
        self.assertIs(b1["executed"], False)
        self.assertEqual(b2["kind"], "python")
        self.assertIs(b2["executed"], False)
        self.assertEqual(
            [item["source_order"] for item in result["sections"] + result["blocks"]],
            [1, 2, 3, 4],
        )

        replay = index_markdown_artifacts(
            doc_id="doc-r657",
            revision="rev-1",
            markdown_text=doc,
            source_ref="urn:doc:r657:demo",
            allowed_registry_refs=["proc://wellmanifest-scope/criterion-readback/v1"],
        )
        self.assertEqual(result["index_digest"], replay["index_digest"])

    def test_duplicate_headings_require_explicit_ids(self) -> None:
        with_ids = (
            "<!-- artifact-id: sec-a -->\n"
            "## Summary\n"
            "<!-- artifact-id: sec-b -->\n"
            "## Summary\n"
        )
        ok = index_markdown_artifacts(
            doc_id="doc-dup-ok",
            revision="rev-1",
            markdown_text=with_ids,
            source_ref="urn:doc:dup-ok",
        )
        self.assertTrue(ok["valid"])
        self.assertEqual(ok["status"], "INDEXED")

        without_ids = "## Summary\ntext\n## Summary\n"
        bad = index_markdown_artifacts(
            doc_id="doc-dup-bad",
            revision="rev-1",
            markdown_text=without_ids,
            source_ref="urn:doc:dup-bad",
        )
        self.assertFalse(bad["valid"])
        self.assertEqual(bad["status"], "HOLD")
        self.assertIn("duplicate_heading_without_explicit_id", bad["findings"])
        _assert_hold(self, bad)

    def test_duplicate_explicit_id_fails_closed(self) -> None:
        doc = "# A {#same-id}\n## B {#same-id}\n"
        result = index_markdown_artifacts(
            doc_id="doc-1",
            revision="rev-1",
            markdown_text=doc,
            source_ref="urn:doc:1",
        )
        self.assertFalse(result["valid"])
        self.assertIn("duplicate_artifact_id", result["findings"])
        _assert_hold(self, result)

    def test_unresolved_and_malformed_registry_refs_fail_closed(self) -> None:
        doc_unknown = (
            "```markpact:spec id=b1 ref=proc://example/unknown/v1\n"
            "body\n"
            "```\n"
        )
        res_unknown = index_markdown_artifacts(
            doc_id="doc-ref-1",
            revision="rev-1",
            markdown_text=doc_unknown,
            source_ref="urn:doc:ref-1",
            allowed_registry_refs=["proc://example/allowed/v1"],
        )
        self.assertFalse(res_unknown["valid"])
        self.assertEqual(res_unknown["status"], "HOLD")
        self.assertIn("unresolved_registry_ref", res_unknown["findings"])
        self.assertEqual(res_unknown["blocks"][0]["registry_ref_status"], "INVALID")

        doc_bad = (
            "```markpact:spec id=b2 ref=proc://example/../escape/v1\n"
            "body\n"
            "```\n"
        )
        res_bad = index_markdown_artifacts(
            doc_id="doc-ref-2",
            revision="rev-1",
            markdown_text=doc_bad,
            source_ref="urn:doc:ref-2",
        )
        self.assertFalse(res_bad["valid"])
        self.assertIn("malformed_registry_ref", res_bad["findings"])
        _assert_hold(self, res_bad)

    def test_unclosed_code_fence_fails_closed(self) -> None:
        doc = "# Title {#t1}\n```python id=b1\nprint(1)\n"
        result = index_markdown_artifacts(
            doc_id="doc-unclosed",
            revision="rev-1",
            markdown_text=doc,
            source_ref="urn:doc:unclosed",
        )
        self.assertFalse(result["valid"])
        self.assertIn("unclosed_code_fence", result["findings"])
        _assert_hold(self, result)

    def test_inline_execution_and_include_directives_fail_closed(self) -> None:
        exec_doc = "```markpact:exec id=b-exec\necho hi\n```\n"
        res_exec = index_markdown_artifacts(
            doc_id="doc-exec",
            revision="rev-1",
            markdown_text=exec_doc,
            source_ref="urn:doc:exec",
        )
        self.assertFalse(res_exec["valid"])
        self.assertIn("inline_execution_or_include_forbidden", res_exec["findings"])
        self.assertIs(res_exec["blocks"][0]["executed"], False)

        inc_doc = "# Top {#top}\n<!-- include: other.md -->\n"
        res_inc = index_markdown_artifacts(
            doc_id="doc-inc",
            revision="rev-1",
            markdown_text=inc_doc,
            source_ref="urn:doc:inc",
        )
        self.assertFalse(res_inc["valid"])
        self.assertIn("inline_execution_or_include_forbidden", res_inc["findings"])
        _assert_hold(self, res_inc)

    def test_secret_and_host_path_leak_fail_closed(self) -> None:
        synthetic_secret = "s" + "k-" + ("z" * 24)
        host_path = "/" + "home" + "/alice/notes.md"
        doc = f"# Note {{#n1}}\ntoken={synthetic_secret}\npath={host_path}\n"
        result = index_markdown_artifacts(
            doc_id="doc-leak",
            revision="rev-1",
            markdown_text=doc,
            source_ref="urn:doc:leak",
        )
        self.assertFalse(result["valid"])
        self.assertIn("secret_pattern_detected", result["findings"])
        self.assertIn("host_path_leak", result["findings"])
        _assert_hold(self, result)

    def test_require_explicit_ids_rejects_anonymous_nodes(self) -> None:
        doc = "# Anonymous Heading\n```text\nhello\n```\n"
        result = index_markdown_artifacts(
            doc_id="doc-req",
            revision="rev-1",
            markdown_text=doc,
            source_ref="urn:doc:req",
            require_explicit_ids=True,
        )
        self.assertFalse(result["valid"])
        self.assertIn("missing_explicit_id", result["findings"])
        _assert_hold(self, result)


if __name__ == "__main__":
    unittest.main()
