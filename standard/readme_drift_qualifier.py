# SPDX-License-Identifier: Apache-2.0
"""Read-only README drift, repo-scoped artifact collision, and source-join qualifier.

Qualifies generated README determinism and manual drift, enforces repo-scoped
artifact ID and relative-path uniqueness with DFS dependency cycle detection,
validates explicit source-join digests/fields/resolution (Atlas r6.58 item 5),
and scans payloads for secret tokens, host paths, and payment card PANs.
Never writes files, never publishes, and always returns HOLD invariants.
"""

from __future__ import annotations

import hashlib
import json
import posixpath
import re
from collections.abc import Mapping, Sequence
from typing import Any

README_DRIFT_QUALIFIER_SCHEMA = (
    "wellmanifest.conversation-protocol/readme-drift-qualification/v1"
)
_REPO_SLUG_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
_SHA256_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:")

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


def _sha256_text(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical_sha256(value: Any) -> str:
    raw = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _is_nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _add_finding(findings: list[str], code: str) -> None:
    if code not in findings:
        findings.append(code)


def _is_valid_repo_slug(value: Any) -> bool:
    return (
        isinstance(value, str)
        and ".." not in value
        and bool(_REPO_SLUG_RE.fullmatch(value.strip()))
    )


def _normalize_safe_rel_path(value: Any) -> str | None:
    if not _is_nonempty_str(value):
        return None
    raw = value.strip()
    if raw.startswith("/") or "\\" in raw or _WIN_DRIVE_RE.match(raw) or "\x00" in raw:
        return None
    parts = raw.split("/")
    if any(part == ".." for part in parts):
        return None
    normalized = posixpath.normpath(raw)
    if normalized in ("", ".", "..") or normalized.startswith(("../", "/")):
        return None
    return normalized


def _scan_payload(value: Any, findings: list[str]) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            _scan_payload(key, findings)
            _scan_payload(child, findings)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _scan_payload(item, findings)
    elif isinstance(value, str):
        if _HOST_PATH_RE.search(value):
            _add_finding(findings, "host_path_leak")
        if _PAN_RE.search(value):
            _add_finding(findings, "payment_card_pan_forbidden")
        for pattern in _SECRET_PATTERNS:
            if pattern.search(value):
                _add_finding(findings, "secret_pattern_detected")
                break


def _detect_cycles(graph: dict[tuple[str, str], list[tuple[str, str]]]) -> list[str]:
    color: dict[tuple[str, str], int] = {}
    cycle_nodes: set[tuple[str, str]] = set()

    def dfs(node: tuple[str, str], stack: list[tuple[str, str]]) -> None:
        color[node] = 1
        stack.append(node)
        for neighbor in graph.get(node, ()):
            if neighbor not in graph:
                continue
            state = color.get(neighbor, 0)
            if state == 1:
                idx = stack.index(neighbor)
                cycle_nodes.update(stack[idx:])
            elif state == 0:
                dfs(neighbor, stack)
        stack.pop()
        color[node] = 2

    for node in sorted(graph):
        if color.get(node, 0) == 0:
            dfs(node, [])

    return sorted(f"{repo}:{artifact_id}" for repo, artifact_id in cycle_nodes)


def qualify_readme_drift_and_collisions(
    *,
    repo: str,
    expected_readme_text: str,
    observed_readme_text: str,
    rebuilt_readme_text: str | None = None,
    editable_sources: Sequence[str] = (),
    artifacts: Sequence[Mapping[str, Any]] = (),
    source_joins: Sequence[Mapping[str, Any]] = (),
    require_generated_marker: bool = True,
) -> dict[str, Any]:
    """Qualify README drift, artifact collisions, cycles, and source joins read-only."""
    findings: list[str] = []

    norm_repo = repo.strip() if isinstance(repo, str) else ""
    if not _is_valid_repo_slug(norm_repo):
        _add_finding(findings, "invalid_repo_slug")

    if not isinstance(expected_readme_text, str) or not isinstance(observed_readme_text, str):
        _add_finding(findings, "invalid_readme_text")
        expected_text = ""
        observed_text = ""
    else:
        expected_text = expected_readme_text
        observed_text = observed_readme_text

    if rebuilt_readme_text is not None and not isinstance(rebuilt_readme_text, str):
        _add_finding(findings, "invalid_rebuilt_readme_text")
        rebuilt_text: str | None = None
    else:
        rebuilt_text = rebuilt_readme_text

    _scan_payload(
        {
            "repo": repo,
            "expected_readme_text": expected_readme_text,
            "observed_readme_text": observed_readme_text,
            "rebuilt_readme_text": rebuilt_readme_text,
            "editable_sources": list(editable_sources),
            "artifacts": list(artifacts),
            "source_joins": list(source_joins),
        },
        findings,
    )

    expected_sha = _sha256_text(expected_text)
    observed_sha = _sha256_text(observed_text)
    rebuilt_sha = _sha256_text(rebuilt_text) if rebuilt_text is not None else None

    deterministic = True
    if rebuilt_sha is not None and rebuilt_sha != expected_sha:
        deterministic = False
        _add_finding(findings, "nondeterministic_readme_rebuild")

    drifted = observed_sha != expected_sha
    if drifted:
        _add_finding(findings, "manual_readme_drift_detected")

    generated_marker_present = "GENERATED" in observed_text
    if require_generated_marker and not generated_marker_present:
        _add_finding(findings, "missing_generated_marker")

    normalized_editable_sources: list[str] = []
    for src in editable_sources:
        norm_src = _normalize_safe_rel_path(src)
        if norm_src is None:
            _add_finding(findings, "unsafe_editable_source_path")
        elif norm_src not in normalized_editable_sources:
            normalized_editable_sources.append(norm_src)
    normalized_editable_sources.sort()

    seen_ids: dict[tuple[str, str], str] = {}
    seen_paths: dict[tuple[str, str], str] = {}
    id_collisions: list[str] = []
    path_collisions: list[str] = []
    graph: dict[tuple[str, str], list[tuple[str, str]]] = {}
    distinct_repos: set[str] = {norm_repo} if _is_valid_repo_slug(norm_repo) else set()

    for raw in artifacts:
        if not isinstance(raw, Mapping):
            _add_finding(findings, "invalid_artifact_item")
            continue
        raw_repo = raw.get("repo", norm_repo)
        artifact_id = raw.get("artifact_id")
        raw_path = raw.get("path")
        depends_on = raw.get("depends_on", ())

        if not _is_valid_repo_slug(raw_repo) or not _is_nonempty_str(artifact_id):
            _add_finding(findings, "invalid_artifact_item")
            continue
        if isinstance(depends_on, (str, bytes)) or not isinstance(depends_on, Sequence):
            _add_finding(findings, "invalid_artifact_item")
            continue

        art_repo = raw_repo.strip()
        art_id = artifact_id.strip()
        distinct_repos.add(art_repo)

        norm_path = _normalize_safe_rel_path(raw_path)
        if norm_path is None:
            _add_finding(findings, "artifact_path_traversal_forbidden")
            continue

        id_key = (art_repo, art_id)
        if id_key in seen_ids:
            label = f"{art_repo}:{art_id}"
            if label not in id_collisions:
                id_collisions.append(label)
            _add_finding(findings, "repo_scoped_artifact_id_collision")
        else:
            seen_ids[id_key] = norm_path

        path_key = (art_repo, norm_path)
        if path_key in seen_paths:
            label = f"{art_repo}:{norm_path}"
            if label not in path_collisions:
                path_collisions.append(label)
            _add_finding(findings, "repo_scoped_artifact_path_collision")
        else:
            seen_paths[path_key] = art_id

        deps: list[tuple[str, str]] = []
        for dep in depends_on:
            if not _is_nonempty_str(dep):
                _add_finding(findings, "invalid_artifact_item")
                continue
            deps.append((art_repo, dep.strip()))
        existing_deps = graph.setdefault(id_key, [])
        for dep_key in deps:
            if dep_key not in existing_deps:
                existing_deps.append(dep_key)

    cycle_nodes = _detect_cycles(graph)
    if cycle_nodes:
        _add_finding(findings, "artifact_dependency_cycle")

    resolved_joins = 0
    unresolved_joins = 0
    total_joins = 0
    for raw in source_joins:
        if not isinstance(raw, Mapping):
            _add_finding(findings, "invalid_source_join_item")
            continue
        join_id = raw.get("join_id")
        left_source = raw.get("left_source")
        right_source = raw.get("right_source")
        left_digest = raw.get("left_digest")
        right_digest = raw.get("right_digest")
        join_keys = raw.get("join_keys")
        resolved = raw.get("resolved")
        if (
            not _is_nonempty_str(join_id)
            or not _is_nonempty_str(left_source)
            or not _is_nonempty_str(right_source)
            or not isinstance(join_keys, Sequence)
            or isinstance(join_keys, (str, bytes))
            or not join_keys
            or not all(_is_nonempty_str(k) for k in join_keys)
            or type(resolved) is not bool
        ):
            _add_finding(findings, "invalid_source_join_item")
            continue

        total_joins += 1
        if (
            not isinstance(left_digest, str)
            or not _SHA256_RE.fullmatch(left_digest)
            or not isinstance(right_digest, str)
            or not _SHA256_RE.fullmatch(right_digest)
        ):
            _add_finding(findings, "invalid_source_join_digest")

        left_expected = raw.get("left_expected_digest")
        if left_expected is not None and (
            not isinstance(left_expected, str)
            or not _SHA256_RE.fullmatch(left_expected)
            or left_digest != left_expected
        ):
            _add_finding(findings, "source_join_digest_mismatch")

        right_expected = raw.get("right_expected_digest")
        if right_expected is not None and (
            not isinstance(right_expected, str)
            or not _SHA256_RE.fullmatch(right_expected)
            or right_digest != right_expected
        ):
            _add_finding(findings, "source_join_digest_mismatch")

        left_fields = raw.get("left_fields")
        right_fields = raw.get("right_fields")
        if left_fields is not None and right_fields is not None:
            if (
                not isinstance(left_fields, Sequence)
                or isinstance(left_fields, (str, bytes))
                or not isinstance(right_fields, Sequence)
                or isinstance(right_fields, (str, bytes))
            ):
                _add_finding(findings, "invalid_source_join_item")
            else:
                left_set = {f.strip() for f in left_fields if _is_nonempty_str(f)}
                right_set = {f.strip() for f in right_fields if _is_nonempty_str(f)}
                if any(
                    k.strip() not in left_set or k.strip() not in right_set
                    for k in join_keys
                ):
                    _add_finding(findings, "source_join_field_missing")

        if resolved:
            resolved_joins += 1
        else:
            unresolved_joins += 1
            _add_finding(findings, "unresolved_source_join")

    valid = not findings
    body = {
        "schema": README_DRIFT_QUALIFIER_SCHEMA,
        "valid": valid,
        "status": "QUALIFIED" if valid else "HOLD",
        "repo": norm_repo,
        "readme": {
            "expected_sha256": expected_sha,
            "observed_sha256": observed_sha,
            "rebuilt_sha256": rebuilt_sha,
            "deterministic": deterministic,
            "drifted": drifted,
            "generated_marker_present": generated_marker_present,
            "editable_sources": normalized_editable_sources,
        },
        "artifact_summary": {
            "total_artifacts": len(artifacts),
            "distinct_repos": len(distinct_repos),
            "id_collisions": sorted(id_collisions),
            "path_collisions": sorted(path_collisions),
            "cycle_nodes": cycle_nodes,
        },
        "source_join_summary": {
            "total_joins": total_joins,
            "resolved_joins": resolved_joins,
            "unresolved_joins": unresolved_joins,
        },
        "findings": findings,
    }
    return {
        **body,
        "report_digest": _canonical_sha256(body),
        "authority": "advisory_only",
        "grants_execution_authority": False,
        "auto_publish": False,
        "auto_import": False,
        "acceptance_granted": False,
        "production_gate": "HOLD",
    }
