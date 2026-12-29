# SPDX-License-Identifier: Apache-2.0
"""Conformance tests for operations/dockuri.json read-only catalog manifest."""

from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STANDARD_DIR = ROOT / "standard"
if str(STANDARD_DIR) not in sys.path:
    sys.path.insert(0, str(STANDARD_DIR))

MANIFEST_PATH = ROOT / "operations" / "dockuri.json"


def _load_strict(path: Path) -> dict:
    def unique_object(pairs: list[tuple[str, object]]) -> dict:
        result: dict = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)


def _load_module_from_path(rel_path: str):
    path = ROOT / rel_path
    spec = importlib.util.spec_from_file_location(f"cp_manifest_{path.stem}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class ConversationProtocolDockuriManifestTests(unittest.TestCase):
    def test_manifest_is_closed_read_only_and_unique(self) -> None:
        manifest = _load_strict(MANIFEST_PATH)
        self.assertEqual(manifest["schema"], "wellmanifest.dockuri/manifest/v1")
        self.assertEqual(manifest["app"], "wellmanifest-conversation-protocol")
        self.assertEqual(
            manifest["repository"],
            "https://github.com/wellmanifest/conversation-protocol",
        )
        self.assertEqual(manifest["authority"], "catalog_only_no_execution_grant")
        self.assertIs(manifest["grants_execution_authority"], False)

        ops = manifest["operations"]
        self.assertGreaterEqual(len(ops), 6)
        ids = [op["id"] for op in ops]
        uris = [op["uri"] for op in ops]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(uris), len(set(uris)))

        expected_ids = {
            "validate_event",
            "project_conversation_view",
            "validate_moderation_event",
            "project_moderation_view",
            "calibrate_forecast",
            "evaluate_exchange_lifecycle",
        }
        self.assertTrue(expected_ids.issubset(set(ids)))

        for op in ops:
            self.assertTrue(op["uri"].startswith("proc://wellmanifest-conversation-protocol/"))
            self.assertTrue(op["uri"].endswith("/v1"))
            self.assertTrue(op["effects"])
            self.assertTrue(set(op["effects"]).issubset({"pure", "read"}))
            self.assertEqual(op["inputSchema"]["type"], "object")
            self.assertIs(op["inputSchema"]["additionalProperties"], False)
            self.assertEqual(op["outputSchema"]["type"], "object")

        by_id = {op["id"]: op for op in ops}
        if "index_markdown_artifacts" in by_id:
            entry = by_id["index_markdown_artifacts"]
            self.assertEqual(
                entry["uri"],
                "proc://wellmanifest-conversation-protocol/index-markdown-artifacts/v1",
            )
            self.assertEqual(
                entry["runtimeRef"],
                "standard/markdown_artifacts.py:index_markdown_artifacts",
            )
            self.assertEqual(entry["effects"], ["pure"])
            self.assertIs(entry["outputSchema"]["additionalProperties"], False)
            out_props = entry["outputSchema"]["properties"]
            self.assertEqual(
                out_props["schema"],
                {"const": "wellmanifest.conversation-protocol/markdown-artifact-index/v1"},
            )
            self.assertEqual(out_props["authority"], {"const": "advisory_only"})
            self.assertEqual(out_props["grants_execution_authority"], {"const": False})
            self.assertEqual(out_props["auto_execute"], {"const": False})
            self.assertEqual(out_props["auto_import"], {"const": False})
            self.assertEqual(out_props["acceptance_granted"], {"const": False})
            self.assertEqual(out_props["production_gate"], {"const": "HOLD"})

    def test_runtime_refs_resolve_to_callables(self) -> None:
        manifest = _load_strict(MANIFEST_PATH)
        for op in manifest["operations"]:
            rel_path, symbol = op["runtimeRef"].split(":", 1)
            self.assertTrue(rel_path.startswith("standard/"), rel_path)
            module = _load_module_from_path(rel_path)
            target = getattr(module, symbol, None)
            self.assertTrue(callable(target), f"{op['runtimeRef']} is not callable")

    def test_index_markdown_artifacts_manifest_smoke(self) -> None:
        manifest = _load_strict(MANIFEST_PATH)
        entry = next(
            (op for op in manifest["operations"] if op["id"] == "index_markdown_artifacts"),
            None,
        )
        if entry is None:
            return
        rel_path, symbol = entry["runtimeRef"].split(":", 1)
        fn = getattr(_load_module_from_path(rel_path), symbol)
        result = fn(
            doc_id="doc-manifest-smoke",
            revision="rev-1",
            markdown_text="# Title {#t1}\nbody\n",
            source_ref="urn:doc:manifest-smoke",
        )
        self.assertTrue(result["valid"])
        self.assertEqual(result["status"], "INDEXED")
        self.assertEqual(set(result.keys()), set(entry["outputSchema"]["required"]))
        self.assertEqual(result["authority"], "advisory_only")
        self.assertIs(result["grants_execution_authority"], False)
        self.assertIs(result["auto_execute"], False)
        self.assertIs(result["auto_import"], False)
        self.assertIs(result["acceptance_granted"], False)
        self.assertEqual(result["production_gate"], "HOLD")


if __name__ == "__main__":
    unittest.main()
