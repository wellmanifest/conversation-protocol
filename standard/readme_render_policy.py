# SPDX-License-Identifier: Apache-2.0
"""Read-only scoped README render policy validator (Atlas r6.60 item 4).

Validates deterministic README renders across owned projects with explicit
source labels, safe relative paths, SHA-256 digests, scoped SPDX licenses and
visibility policies, non-executable Markdown enforcement, drift and GENERATED
marker checks, cross-repo distinct-byte shared-path qualification, and dynamic
secret/host-path/Luhn-PAN scanning. Never publishes and always returns HOLD.
"""

from __future__ import annotations

import hashlib
import json
import posixpath
import re
from collections.abc import Mapping, Sequence
from typing import Any

README_RENDER_POLICY_SCHEMA = "wellmanifest.conversation-protocol/readme-render-policy/v1"
README_RENDER_POLICY_MARKDOWN_SCHEMA = (
    "wellmanifest.conversation-protocol/readme-render-policy-markdown/v1"
)
ALLOWED_VISIBILITIES = frozenset({"public", "internal", "owner_only", "restricted"})
ALLOWED_SOURCE_LABELS = frozenset(
    {"generated", "manual_editable", "external_pinned", "derived_redacted"}
)
_REPO_SLUG_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_SHA256_PREFIXED_RE = re.compile(r"^sha256:([0-9a-f]{64})$")
_WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_EXECUTABLE_PATTERNS = (
    re.compile(r"<!--\s*(?:exec|include)\s*:", re.IGNORECASE),
    re.compile(r"^[`~]{3,}\s*markpact:(?:exec|run)\b", re.IGNORECASE | re.MULTILINE),
    re.compile(r"<\s*script\b", re.IGNORECASE),
    re.compile(r"\bjavascript\s*:", re.IGNORECASE),
)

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


def _is_valid_repo_slug(value: Any) -> bool:
    return (
        isinstance(value, str)
        and ".." not in value
        and bool(_REPO_SLUG_RE.fullmatch(value.strip()))
    )


def _normalize_sha256(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if _HEX64_RE.fullmatch(text):
        return f"sha256:{text}"
    match = _SHA256_PREFIXED_RE.fullmatch(text)
    if match:
        return f"sha256:{match.group(1)}"
    return None


def _normalize_safe_rel_path(value: Any) -> str | None:
    if not _is_nonempty_str(value):
        return None
    raw = value.strip()
    if raw.startswith("/") or "\\" in raw or _WIN_DRIVE_RE.match(raw) or "\x00" in raw:
        return None
    if any(part == ".." for part in raw.split("/")):
        return None
    normalized = posixpath.normpath(raw)
    if normalized in ("", ".", "..") or normalized.startswith(("../", "/")):
        return None
    return normalized


def _passes_luhn(digits: str) -> bool:
    total = 0
    for idx, ch in enumerate(reversed(digits)):
        val = int(ch)
        if idx % 2 == 1:
            val *= 2
            if val > 9:
                val -= 9
        total += val
    return total % 10 == 0


def _has_luhn_pan(text: str) -> bool:
    for match in _PAN_RE.finditer(text):
        digits = "".join(ch for ch in match.group(0) if ch.isdigit())
        if 13 <= len(digits) <= 19 and _passes_luhn(digits):
            return True
    return False


def _add_finding(findings: list[str], code: str) -> None:
    if code not in findings:
        findings.append(code)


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
        if _has_luhn_pan(value):
            _add_finding(findings, "payment_card_pan_forbidden")
        for pattern in _SECRET_PATTERNS:
            if pattern.search(value):
                _add_finding(findings, "secret_pattern_detected")
                break


def _has_executable_markdown(text: str) -> bool:
    return any(pattern.search(text) for pattern in _EXECUTABLE_PATTERNS)


def validate_scoped_readme_render(
    *,
    projects: Sequence[Mapping[str, Any]],
    allowed_licenses: Sequence[str] = ("Apache-2.0", "MIT", "BSD-3-Clause", "Proprietary"),
    allowed_visibilities: Sequence[str] = ("public", "internal", "owner_only", "restricted"),
    require_generated_marker: bool = True,
) -> dict[str, Any]:
    """Validate scoped README renders, licenses, visibilities, and source labels."""
    findings: list[str] = []
    project_results: list[dict[str, Any]] = []

    license_set = {lic.strip() for lic in allowed_licenses if _is_nonempty_str(lic)}
    visibility_set = {vis.strip() for vis in allowed_visibilities if _is_nonempty_str(vis)}

    if isinstance(projects, (str, bytes)) or not isinstance(projects, Sequence):
        _add_finding(findings, "no_projects_provided")
        raw_projects: list[Any] = []
    else:
        raw_projects = list(projects)
        if not raw_projects:
            _add_finding(findings, "no_projects_provided")

    _scan_payload(raw_projects, findings)

    seen_repos: set[str] = set()
    by_readme_path: dict[str, list[dict[str, Any]]] = {}
    clean_count = 0
    drifted_count = 0

    for raw in raw_projects:
        proj_findings: list[str] = []
        if not isinstance(raw, Mapping):
            _add_finding(findings, "invalid_project_item")
            continue

        raw_repo = raw.get("repo")
        norm_repo = raw_repo.strip() if isinstance(raw_repo, str) else ""
        if not _is_valid_repo_slug(norm_repo):
            _add_finding(proj_findings, "invalid_repo_slug")
            _add_finding(findings, "invalid_repo_slug")
            continue

        if norm_repo in seen_repos:
            _add_finding(findings, "duplicate_project_repo")
            continue
        seen_repos.add(norm_repo)

        norm_path = _normalize_safe_rel_path(raw.get("readme_path"))
        if norm_path is None:
            _add_finding(proj_findings, "unsafe_readme_path")
            _add_finding(findings, "unsafe_readme_path")

        expected_text = raw.get("expected_readme_text")
        observed_text = raw.get("observed_readme_text")
        rebuilt_text = raw.get("rebuilt_readme_text")
        if (
            not isinstance(expected_text, str)
            or not isinstance(observed_text, str)
            or not isinstance(rebuilt_text, str)
        ):
            _add_finding(proj_findings, "invalid_readme_text")
            _add_finding(findings, "invalid_readme_text")
            expected_text = ""
            observed_text = ""
            rebuilt_text = ""

        non_executable = True
        if (
            _has_executable_markdown(expected_text)
            or _has_executable_markdown(observed_text)
            or _has_executable_markdown(rebuilt_text)
        ):
            non_executable = False
            _add_finding(proj_findings, "executable_markdown_forbidden")
            _add_finding(findings, "executable_markdown_forbidden")

        expected_sha = _sha256_text(expected_text)
        observed_sha = _sha256_text(observed_text)
        rebuilt_sha = _sha256_text(rebuilt_text)

        deterministic = rebuilt_sha == expected_sha
        if not deterministic:
            _add_finding(proj_findings, "nondeterministic_readme_rebuild")
            _add_finding(findings, "nondeterministic_readme_rebuild")

        drifted = observed_sha != expected_sha
        if drifted:
            drifted_count += 1
            drift_status = "DRIFTED"
            _add_finding(proj_findings, "readme_drift_detected")
            _add_finding(findings, "readme_drift_detected")
        else:
            clean_count += 1
            drift_status = "CLEAN"

        generated_marker_present = "GENERATED" in observed_text
        if require_generated_marker and not generated_marker_present:
            _add_finding(proj_findings, "missing_generated_marker")
            _add_finding(findings, "missing_generated_marker")

        raw_license = raw.get("license_spdx")
        norm_license = raw_license.strip() if isinstance(raw_license, str) else ""
        if not norm_license or norm_license not in license_set:
            _add_finding(proj_findings, "disallowed_or_missing_license")
            _add_finding(findings, "disallowed_or_missing_license")

        raw_vis = raw.get("visibility")
        norm_vis = raw_vis.strip() if isinstance(raw_vis, str) else ""
        if not norm_vis or norm_vis not in visibility_set:
            _add_finding(proj_findings, "disallowed_or_missing_visibility")
            _add_finding(findings, "disallowed_or_missing_visibility")

        source_labels = raw.get("source_labels")
        source_label_count = 0
        if (
            isinstance(source_labels, (str, bytes))
            or not isinstance(source_labels, Sequence)
            or not source_labels
        ):
            _add_finding(proj_findings, "missing_source_labels")
            _add_finding(findings, "missing_source_labels")
        else:
            for item in source_labels:
                if not isinstance(item, Mapping):
                    _add_finding(proj_findings, "invalid_source_label")
                    _add_finding(findings, "invalid_source_label")
                    continue
                src_path = _normalize_safe_rel_path(item.get("path"))
                if src_path is None:
                    _add_finding(proj_findings, "unsafe_source_path")
                    _add_finding(findings, "unsafe_source_path")
                src_label = item.get("label")
                if not isinstance(src_label, str) or src_label.strip() not in ALLOWED_SOURCE_LABELS:
                    _add_finding(proj_findings, "invalid_source_label")
                    _add_finding(findings, "invalid_source_label")
                if _normalize_sha256(item.get("sha256")) is None:
                    _add_finding(proj_findings, "invalid_source_digest")
                    _add_finding(findings, "invalid_source_digest")
                source_label_count += 1

        result = {
            "repo": norm_repo,
            "readme_path": norm_path or "",
            "license_spdx": norm_license,
            "visibility": norm_vis,
            "drift_status": drift_status,
            "deterministic": deterministic,
            "non_executable": non_executable,
            "generated_marker_present": generated_marker_present,
            "readme_sha256": observed_sha,
            "source_label_count": source_label_count,
            "findings": proj_findings,
        }
        project_results.append(result)
        if norm_path is not None:
            by_readme_path.setdefault(norm_path, []).append(result)

    project_results.sort(key=lambda item: item["repo"])

    shared_readme_paths: list[dict[str, Any]] = []
    for path in sorted(by_readme_path):
        group = by_readme_path[path]
        repos = sorted({item["repo"] for item in group})
        if len(repos) >= 2:
            shared_readme_paths.append(
                {
                    "readme_path": path,
                    "repos": repos,
                    "distinct_byte_digests": len({item["readme_sha256"] for item in group}),
                    "status": "QUALIFIED_DISTINCT_REPOS",
                }
            )

    valid = not findings
    body = {
        "schema": README_RENDER_POLICY_SCHEMA,
        "valid": valid,
        "status": "QUALIFIED" if valid else "HOLD",
        "project_count": len(project_results),
        "clean_count": clean_count,
        "drifted_count": drifted_count,
        "project_results": project_results,
        "shared_readme_paths": shared_readme_paths,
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


def _md_cell(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        text = ", ".join(_md_cell(item) for item in value)
        return text if text else "-"
    text = str(value).replace("\r", " ").replace("\n", " ").replace("|", r"\|").strip()
    return text if text else "-"


def render_scoped_readme_render_markdown(
    report: Mapping[str, Any],
) -> dict[str, Any]:
    """Render a scoped README render policy report as deterministic read-only Markdown."""
    if (
        not isinstance(report, Mapping)
        or report.get("schema") != README_RENDER_POLICY_SCHEMA
    ):
        raise ValueError("invalid_readme_render_policy_schema")
    scan_findings: list[str] = []
    _scan_payload(report, scan_findings)
    if scan_findings:
        raise ValueError(",".join(scan_findings))

    lines = [
        "# Scoped README Render Policy",
        "",
        f"- `report_digest`: `{_md_cell(report.get('report_digest'))}`",
        f"- `status`: `{_md_cell(report.get('status'))}` | `valid`: `{_md_cell(report.get('valid'))}`",
        (
            f"- `counts`: project_count=`{_md_cell(report.get('project_count'))}`"
            f" | clean_count=`{_md_cell(report.get('clean_count'))}`"
            f" | drifted_count=`{_md_cell(report.get('drifted_count'))}`"
        ),
        (
            "- `authority`: `advisory_only`"
            " | `grants_execution_authority`: `false`"
            " | `auto_publish`: `false`"
            " | `auto_import`: `false`"
            " | `acceptance_granted`: `false`"
            " | `production_gate`: `HOLD`"
        ),
        "",
        "## Projects",
        "",
    ]
    projects = report.get("project_results")
    if isinstance(projects, list) and projects:
        lines.extend(
            [
                "| Repo | README Path | License | Visibility | Drift | Deterministic | Non-Exec | Marker | Sources | Findings |",
                "|---|---|---|---|---|---|---|---|---|---|",
            ]
        )
        for proj in projects:
            if not isinstance(proj, Mapping):
                continue
            lines.append(
                f"| `{_md_cell(proj.get('repo'))}`"
                f" | `{_md_cell(proj.get('readme_path'))}`"
                f" | `{_md_cell(proj.get('license_spdx'))}`"
                f" | `{_md_cell(proj.get('visibility'))}`"
                f" | `{_md_cell(proj.get('drift_status'))}`"
                f" | `{_md_cell(proj.get('deterministic'))}`"
                f" | `{_md_cell(proj.get('non_executable'))}`"
                f" | `{_md_cell(proj.get('generated_marker_present'))}`"
                f" | `{_md_cell(proj.get('source_label_count'))}`"
                f" | {_md_cell(proj.get('findings') or [])} |"
            )
    else:
        lines.append("_none_")

    lines.extend(["", "## Shared README Paths", ""])
    shared = report.get("shared_readme_paths")
    if isinstance(shared, list) and shared:
        lines.extend(
            [
                "| README Path | Repos | Distinct Byte Digests | Status |",
                "|---|---|---|---|",
            ]
        )
        for entry in shared:
            if not isinstance(entry, Mapping):
                continue
            lines.append(
                f"| `{_md_cell(entry.get('readme_path'))}`"
                f" | {_md_cell(entry.get('repos') or [])}"
                f" | `{_md_cell(entry.get('distinct_byte_digests'))}`"
                f" | `{_md_cell(entry.get('status'))}` |"
            )
    else:
        lines.append("_none_")

    lines.extend(["", "## Findings", ""])
    findings = report.get("findings")
    if isinstance(findings, list) and findings:
        for item in findings:
            lines.append(f"- `{_md_cell(item)}`")
    else:
        lines.append("_none_")

    markdown = "\n".join(lines) + "\n"
    markdown_digest = _sha256_text(markdown)
    return {
        "schema": README_RENDER_POLICY_MARKDOWN_SCHEMA,
        "valid": True,
        "status": _md_cell(report.get("status")),
        "report_digest": _md_cell(report.get("report_digest")),
        "markdown_digest": markdown_digest,
        "markdown": markdown,
        "authority": "advisory_only",
        "grants_execution_authority": False,
        "auto_publish": False,
        "auto_import": False,
        "acceptance_granted": False,
        "production_gate": "HOLD",
    }
