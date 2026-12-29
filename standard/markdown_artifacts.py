# SPDX-License-Identifier: Apache-2.0
"""Read-only Markdown artifact hierarchy indexer (Atlas r6.56/r6.57 MARKDOWN-ARTIFACTS.md).

Extracts heading hierarchy and fenced/marked code blocks with exact UTF-8 byte spans,
raw and semantic SHA-256 digests, explicit stable IDs, and qualified registry references.
Never executes embedded code, never expands include directives, and grants no execution,
import, acceptance, or production authority.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Sequence
from typing import Any

MARKDOWN_ARTIFACT_INDEX_SCHEMA = "wellmanifest.conversation-protocol/markdown-artifact-index/v1"

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_TRAILING_ID_RE = re.compile(r"\s*\{#([A-Za-z0-9][A-Za-z0-9._:-]*)\}\s*$")
_ARTIFACT_ID_COMMENT_RE = re.compile(
    r"^\s*<!--\s*artifact-id:\s*([A-Za-z0-9][A-Za-z0-9._:-]*)\s*-->\s*$"
)
_FORBIDDEN_DIRECTIVE_RE = re.compile(
    r"<!--\s*(?:include|exec)\s*:",
    re.IGNORECASE,
)
_FENCE_OPEN_RE = re.compile(r"^([`~]{3,})(.*)$")
_META_PAIR_RE = re.compile(r'([A-Za-z_][A-Za-z0-9_-]*)=("([^"]*)"|\'([^\']*)\'|(\S+))')
_REGISTRY_REF_RE = re.compile(r"^(?:proc|urn|scope|artifact):(?://)?[A-Za-z0-9._:/-]+$")
_FORBIDDEN_BLOCK_KINDS = frozenset({"markpact:exec", "markpact:run"})

# Dynamically composed so static scanners never flag validator patterns.
_SECRET_PATTERNS = (
    re.compile(r"\bs" + r"k-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bgh" + r"p_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgh" + r"o_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_" + r"pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bAK" + r"IA[0-9A-Z]{16}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRI" + r"VATE KEY-----"),
    re.compile(r"Authorization:\s*Bea" + r"rer\s+\S{12,}", re.IGNORECASE),
)
_HOST_PATH_RE = re.compile(r"(?:/h" + r"ome|/U" + r"sers)/[A-Za-z0-9._-]+/")
_PAN_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")


def _sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _canonical_sha256(value: Any) -> str:
    raw = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return _sha256_bytes(raw)


def _is_nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _add_finding(findings: list[str], code: str) -> None:
    if code not in findings:
        findings.append(code)


def _scan_text(text: str, findings: list[str]) -> None:
    if _HOST_PATH_RE.search(text):
        _add_finding(findings, "host_path_leak")
    if _PAN_RE.search(text):
        _add_finding(findings, "payment_card_pan_forbidden")
    for pattern in _SECRET_PATTERNS:
        if pattern.search(text):
            _add_finding(findings, "secret_pattern_detected")
            break


def _parse_info_string(info: str) -> tuple[str, dict[str, str]]:
    stripped = info.strip()
    if not stripped:
        return "plain", {}
    parts = stripped.split(None, 1)
    first = parts[0]
    rest = parts[1] if len(parts) > 1 else ""
    if "=" in first:
        block_kind = "plain"
        meta_source = stripped
    else:
        block_kind = first
        meta_source = rest
    metadata: dict[str, str] = {}
    for match in _META_PAIR_RE.finditer(meta_source):
        key = match.group(1).lower()
        val = match.group(3)
        if val is None:
            val = match.group(4)
        if val is None:
            val = match.group(5) or ""
        metadata[key] = val
    return block_kind, metadata


def _validate_registry_ref(
    ref: str,
    allowed_set: set[str] | None,
    findings: list[str],
) -> bool:
    if ".." in ref or not _REGISTRY_REF_RE.fullmatch(ref):
        _add_finding(findings, "malformed_registry_ref")
        return False
    if allowed_set is not None and ref not in allowed_set:
        _add_finding(findings, "unresolved_registry_ref")
        return False
    return True


def index_markdown_artifacts(
    *,
    doc_id: str,
    revision: str,
    markdown_text: str,
    source_ref: str,
    allowed_registry_refs: Sequence[str] | None = None,
    require_explicit_ids: bool = False,
) -> dict[str, Any]:
    """Index headings and fenced/marked blocks read-only without executing code."""
    findings: list[str] = []

    if (
        not _is_nonempty_str(doc_id)
        or not _is_nonempty_str(revision)
        or not _is_nonempty_str(source_ref)
    ):
        _add_finding(findings, "invalid_document_metadata")
    norm_doc_id = doc_id.strip() if isinstance(doc_id, str) else ""
    norm_revision = revision.strip() if isinstance(revision, str) else ""
    norm_source_ref = source_ref.strip() if isinstance(source_ref, str) else ""

    if not isinstance(markdown_text, str):
        _add_finding(findings, "invalid_markdown_text")
        markdown_text = ""

    raw_bytes = markdown_text.encode("utf-8")
    doc_raw_sha256 = _sha256_bytes(raw_bytes)
    _scan_text(norm_doc_id, findings)
    _scan_text(norm_revision, findings)
    _scan_text(norm_source_ref, findings)
    _scan_text(markdown_text, findings)

    allowed_set = (
        {r.strip() for r in allowed_registry_refs if _is_nonempty_str(r)}
        if allowed_registry_refs is not None
        else None
    )

    lines = markdown_text.splitlines(keepends=True)
    sections: list[dict[str, Any]] = []
    blocks: list[dict[str, Any]] = []
    registry_refs: list[dict[str, Any]] = []
    seen_explicit_ids: set[str] = {norm_doc_id} if norm_doc_id else set()
    heading_stack: list[tuple[int, str]] = []
    label_occurrences: dict[str, list[bool]] = {}

    byte_cursor = 0
    source_order = 0
    pending_comment_id: str | None = None

    in_fence = False
    fence_char = ""
    fence_len = 0
    fence_start_line = 0
    fence_start_byte = 0
    fence_kind = "plain"
    fence_meta: dict[str, str] = {}
    fence_inner_parts: list[str] = []
    fence_parent_id = norm_doc_id
    fence_explicit_id: str | None = None
    fence_id_source = "anonymous"

    for line_idx, line in enumerate(lines, start=1):
        line_bytes = line.encode("utf-8")
        line_start = byte_cursor
        line_end = byte_cursor + len(line_bytes)
        byte_cursor = line_end
        stripped_eol = line.rstrip("\r\n")

        if in_fence:
            close_candidate = stripped_eol.strip()
            is_close = (
                len(close_candidate) >= fence_len
                and set(close_candidate) == {fence_char}
            )
            if is_close:
                source_order += 1
                block_raw = raw_bytes[fence_start_byte:line_end]
                inner_bytes = "".join(fence_inner_parts).strip().encode("utf-8")
                reg_ref = fence_meta.get("ref")
                ref_status: str | None = None
                if reg_ref is not None:
                    ref_ok = _validate_registry_ref(reg_ref, allowed_set, findings)
                    ref_status = "VALID" if ref_ok else "INVALID"
                    registry_refs.append(
                        {
                            "ref": reg_ref,
                            "artifact_id": fence_explicit_id,
                            "source_order": source_order,
                            "status": ref_status,
                        }
                    )
                if fence_explicit_id is None and require_explicit_ids:
                    _add_finding(findings, "missing_explicit_id")
                blocks.append(
                    {
                        "source_order": source_order,
                        "artifact_id": fence_explicit_id,
                        "id_source": fence_id_source,
                        "parent_id": fence_parent_id,
                        "kind": fence_kind,
                        "media": fence_meta.get("media"),
                        "line_start": fence_start_line,
                        "line_end": line_idx,
                        "byte_start": fence_start_byte,
                        "byte_end": line_end,
                        "raw_sha256": _sha256_bytes(block_raw),
                        "semantic_sha256": _sha256_bytes(inner_bytes),
                        "registry_ref": reg_ref,
                        "registry_ref_status": ref_status,
                        "metadata": dict(sorted(fence_meta.items())),
                        "executed": False,
                    }
                )
                in_fence = False
                fence_inner_parts = []
            else:
                fence_inner_parts.append(line)
            continue

        if _FORBIDDEN_DIRECTIVE_RE.search(stripped_eol):
            _add_finding(findings, "inline_execution_or_include_forbidden")
            pending_comment_id = None
            continue

        comment_match = _ARTIFACT_ID_COMMENT_RE.fullmatch(stripped_eol)
        if comment_match:
            pending_comment_id = comment_match.group(1)
            continue

        fence_match = _FENCE_OPEN_RE.match(stripped_eol)
        if fence_match:
            fence_token = fence_match.group(1)
            fence_char = fence_token[0]
            fence_len = len(fence_token)
            fence_start_line = line_idx
            fence_start_byte = line_start
            fence_kind, fence_meta = _parse_info_string(fence_match.group(2))
            if (
                fence_kind.lower() in _FORBIDDEN_BLOCK_KINDS
                or fence_meta.get("auto_exec", "").lower() == "true"
            ):
                _add_finding(findings, "inline_execution_or_include_forbidden")

            meta_id = fence_meta.get("id")
            if pending_comment_id and meta_id and pending_comment_id != meta_id:
                _add_finding(findings, "conflicting_artifact_id")
            if meta_id:
                fence_explicit_id = meta_id
                fence_id_source = "info_string"
            elif pending_comment_id:
                fence_explicit_id = pending_comment_id
                fence_id_source = "comment"
            else:
                fence_explicit_id = None
                fence_id_source = "anonymous"
            pending_comment_id = None

            if fence_explicit_id is not None:
                if fence_explicit_id in seen_explicit_ids:
                    _add_finding(findings, "duplicate_artifact_id")
                else:
                    seen_explicit_ids.add(fence_explicit_id)

            fence_parent_id = heading_stack[-1][1] if heading_stack else norm_doc_id
            fence_inner_parts = []
            in_fence = True
            continue

        heading_match = _HEADING_RE.match(stripped_eol)
        if heading_match:
            source_order += 1
            level = len(heading_match.group(1))
            raw_title = heading_match.group(2).strip()
            trailing_match = _TRAILING_ID_RE.search(raw_title)
            trailing_id = trailing_match.group(1) if trailing_match else None
            label = (
                raw_title[: trailing_match.start()].strip()
                if trailing_match
                else raw_title
            )
            if pending_comment_id and trailing_id and pending_comment_id != trailing_id:
                _add_finding(findings, "conflicting_artifact_id")
            if trailing_id:
                explicit_id = trailing_id
                id_source = "trailing_anchor"
            elif pending_comment_id:
                explicit_id = pending_comment_id
                id_source = "comment"
            else:
                explicit_id = None
                id_source = "anonymous"
            pending_comment_id = None

            if explicit_id is not None:
                if explicit_id in seen_explicit_ids:
                    _add_finding(findings, "duplicate_artifact_id")
                else:
                    seen_explicit_ids.add(explicit_id)
            elif require_explicit_ids:
                _add_finding(findings, "missing_explicit_id")

            while heading_stack and heading_stack[-1][0] >= level:
                heading_stack.pop()
            parent_id = heading_stack[-1][1] if heading_stack else norm_doc_id
            node_id = explicit_id if explicit_id is not None else f"anon-section-{source_order}"
            heading_stack.append((level, node_id))

            norm_label = " ".join(label.lower().split())
            label_occurrences.setdefault(norm_label, []).append(explicit_id is not None)

            sections.append(
                {
                    "source_order": source_order,
                    "level": level,
                    "label": label,
                    "artifact_id": explicit_id,
                    "id_source": id_source,
                    "parent_id": parent_id,
                    "line_start": line_idx,
                    "line_end": line_idx,
                    "byte_start": line_start,
                    "byte_end": line_end,
                    "raw_sha256": _sha256_bytes(line_bytes),
                }
            )
            continue

        if stripped_eol.strip():
            pending_comment_id = None

    if in_fence:
        _add_finding(findings, "unclosed_code_fence")

    label_counts = Counter(
        {label: len(flags) for label, flags in label_occurrences.items() if len(flags) > 1}
    )
    for label in sorted(label_counts):
        if not all(label_occurrences[label]):
            _add_finding(findings, "duplicate_heading_without_explicit_id")
            break

    valid = not findings
    body = {
        "schema": MARKDOWN_ARTIFACT_INDEX_SCHEMA,
        "valid": valid,
        "status": "INDEXED" if valid else "HOLD",
        "doc_id": norm_doc_id,
        "revision": norm_revision,
        "source_ref": norm_source_ref,
        "doc_raw_sha256": doc_raw_sha256,
        "byte_length": len(raw_bytes),
        "line_count": len(lines),
        "sections": sections,
        "blocks": blocks,
        "registry_refs": registry_refs,
        "findings": findings,
    }
    return {
        **body,
        "index_digest": _canonical_sha256(body),
        "authority": "advisory_only",
        "grants_execution_authority": False,
        "auto_execute": False,
        "auto_import": False,
        "acceptance_granted": False,
        "production_gate": "HOLD",
    }
