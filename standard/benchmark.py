"""Reference for the collaboration benchmark (docs/BENCHMARK.md). It calls no model and starts no run."""

import re

from forecast import _DIGEST, _keys, _need, _time, digest
from reference import ConversationError, _is

STUDY, KEY, ASSIGNMENT, TRIAL, JUDGEMENT, SCORE = (
    f"wellmanifest.conversation/benchmark-{name}/v1alpha1"
    for name in ("study", "key", "assignment", "trial", "judgement", "score"))
ARMS = ("unstructured", "urg", "urg_triz")
STOPS = ("completed", "time_limit", "token_limit", "cost_limit", "error")
_PATTERNS = {
    "digest": _DIGEST,
    "commit": re.compile(r"[0-9a-f]{40}"),
    "scope": re.compile(r"scope://[a-z0-9.-]+(?:/[a-z0-9-]+){2,4}"),
    "gap": re.compile(r"urn:uritime:gap:[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?"),
    "model": re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,199}"),
    "salt": re.compile(r"[0-9a-f]{32,64}"),
}
_ITEM = {"id": "slug", "text": "text"}
_LIMITS = {"seconds": "count", "tokens": "count", "cost_micro_usd": "count"}
SHAPES = {
    STUDY: {"schema": "any", "id": "uri", "author": "uri", "sealed_at": "time", "scope": "scope",
            "source_revision": "commit", "gap": "gap", "gap_digest": "digest", "environment_digest": "digest",
            "harness_digest": "digest", "model": {"requested": "model", "installed_digest": "digest?"},
            "limits": _LIMITS, "repetitions": "count", "instructions": {arm: "digest" for arm in ARMS},
            "cases": [{"id": "slug", "digest": "digest", "key_digest": "digest", "holdout": "bool"}],
            "assignment_digest": "digest"},
    KEY: {"schema": "any", "case": "slug", "by": "uri", "gaps": [_ITEM], "criteria": [_ITEM]},
    ASSIGNMENT: {"schema": "any", "salt": "salt",
                 "rows": [{"label": "slug", "case": "slug", "repetition": "count", "arm": ARMS}]},
    TRIAL: {"schema": "any", "study": "digest", "label": "slug", "runner": "uri", "model_answered": "model?",
            "started_at": "time", "finished_at": "time", "stop": STOPS, "tokens": "number?",
            "cost_micro_usd": "number?", "clarifications": "number?", "claims": [_ITEM], "evidence": "uri"},
    JUDGEMENT: {"schema": "any", "trial": "digest", "by": "uri", "judged_at": "time",
                "claims": [{"claim": "slug", "gap": "slug?"}], "criteria_met": "slugs?", "rework": "number?",
                "accepted_first": "bool?", "evidence": "uri"},
}


def _check(shape, value, where):
    """A dict is a closed object, a list holds such objects, a tuple is an enumeration, ``?`` allows null."""
    if isinstance(shape, dict):
        _keys(value, *shape)
        for name, kind in shape.items():
            _check(kind, value[name], f"{where}.{name}")
    elif isinstance(shape, list):
        _need(isinstance(value, list) and len(value) <= 10000, where)
        for item in value:
            _check(shape[0], item, where)
    elif isinstance(shape, tuple):
        _need(isinstance(value, str) and value in shape, where)
    elif shape.endswith("?"):
        if value is not None:
            _check(shape[:-1], value, where)
    elif shape in _PATTERNS:
        _need(isinstance(value, str) and _PATTERNS[shape].fullmatch(value), where)
    elif shape == "time":
        _time(value, where)
    elif shape == "number":
        _need(type(value) is int and value >= 0, where)
    elif shape == "slugs":
        _need(isinstance(value, list) and all(_is("slug", v) for v in value) and len(set(value)) == len(value), where)
    elif shape != "any":
        _need(_is(shape, value), where)


def _unique(items, field):
    names = [item[field] for item in items]
    _need(len(set(names)) == len(names), field)
    return names


def validate(record, schema):
    """Refuse a record that does not have the exact closed shape of ``schema``."""
    _need(isinstance(record, dict) and record.get("schema") == schema, "schema")
    _check(SHAPES[schema], record, "record")
    if schema == STUDY:
        _need(record["cases"] and _unique(record["cases"], "id"), "cases")
        _need(len(set(record["instructions"].values())) == len(ARMS), "instructions")
    elif schema == KEY:
        _unique(record["gaps"], "id")
        _unique(record["criteria"], "id")
    elif schema == ASSIGNMENT:
        _unique(record["rows"], "label")
    elif schema == TRIAL:
        _unique(record["claims"], "id")
        _need(record["started_at"] <= record["finished_at"], "finished_at")
    else:
        _unique(record["claims"], "claim")
    return record


def _refuse(code, detail=""):
    raise ConversationError(code, detail)


def _plan(study, keys, assignment):
    """Check the sealed parts of a study. Returns the keys by case and the rows by label."""
    validate(study, STUDY)
    validate(assignment, ASSIGNMENT)
    if digest(assignment) != study["assignment_digest"]:
        _refuse("OTHER_ASSIGNMENT")
    rows = sorted((row["case"], row["repetition"], row["arm"]) for row in assignment["rows"])
    if rows != sorted((case["id"], n + 1, arm) for case in study["cases"]
                      for n in range(study["repetitions"]) for arm in ARMS):
        _refuse("INCOMPLETE_ASSIGNMENT")
    found = {validate(key, KEY)["case"]: key for key in keys}
    for case in study["cases"]:
        if case["id"] not in found or digest(found[case["id"]]) != case["key_digest"]:
            _refuse("OTHER_KEY", case["id"])
    return found, {row["label"]: row for row in assignment["rows"]}


def _seconds(trial):
    return int((_time(trial["finished_at"], "to") - _time(trial["started_at"], "from")).total_seconds())


def _state(study, trial, judgement, accepted):
    """Why a trial does not count, or ``counted``."""
    if trial["model_answered"] != study["model"]["requested"]:
        return "other_model"
    used = {"seconds": _seconds(trial), "tokens": trial["tokens"], "cost_micro_usd": trial["cost_micro_usd"]}
    if any(value is not None and value > study["limits"][name] for name, value in used.items()):
        return "over_limit"
    if judgement is None or judgement["by"] not in accepted:
        return "not_judged"
    return "counted"


def _measure(trial, judgement, key):
    """The part and the whole of every metric for one trial; ``None`` where it was not observed."""
    gaps, criteria = {gap["id"] for gap in key["gaps"]}, {item["id"] for item in key["criteria"]}
    named = [claim["gap"] for claim in judgement["claims"] if claim["gap"] is not None]
    met = judgement["criteria_met"]
    if {claim["claim"] for claim in judgement["claims"]} != {claim["id"] for claim in trial["claims"]}:
        _refuse("CLAIM_NOT_JUDGED", trial["label"])
    if not set(named) <= gaps or not set(met or ()) <= criteria:
        _refuse("NOT_IN_KEY", trial["label"])
    found, invented = len(set(named)), len(trial["claims"]) - len(named)

    def each(value):
        return None if value is None else (int(value), 1)
    return {"recall": (found, len(gaps)), "precision": (found, found + invented), "invented": (invented, 1),
            "duplicates": (len(named) - found, 1),
            "test_coverage": None if met is None else (len(met), len(criteria)),
            "rework": each(judgement["rework"]), "clarifications": each(trial["clarifications"]),
            "accepted_first": each(judgement["accepted_first"]), "seconds": (_seconds(trial), 1),
            "tokens": each(trial["tokens"]), "cost_micro_usd": each(trial["cost_micro_usd"])}


METRICS = ("recall", "precision", "invented", "duplicates", "test_coverage", "rework", "clarifications",
           "accepted_first", "seconds", "tokens", "cost_micro_usd")


def _metric(values):
    known = [value for value in values if value is not None]
    part, whole = sum(value[0] for value in known), sum(value[1] for value in known)
    return {"value": round(part / whole, 4) if whole else None, "part": part, "whole": whole,
            "unknown": len(values) - len(known)}


def score(study, keys, assignment, trials, judgements, accepted):
    """Compare the arms. ``accepted`` are the judges the caller trusts. It names no winner."""
    if isinstance(accepted, str):
        _refuse("INVALID_RECORD", "accepted")
    key_of, rows = _plan(study, keys, assignment)
    by_label, by_digest = {}, {}
    for trial in trials:
        if validate(trial, TRIAL)["study"] != digest(study) or trial["label"] not in rows:
            _refuse("OTHER_STUDY", trial["label"])
        if by_label.setdefault(trial["label"], trial) != trial:
            _refuse("TRIAL_REPEATED", trial["label"])
        if trial["started_at"] < study["sealed_at"]:
            _refuse("STARTED_BEFORE_SEAL", trial["label"])
        by_digest[digest(trial)] = trial
    judged = {}
    for judgement in judgements:
        trial = by_digest.get(validate(judgement, JUDGEMENT)["trial"])
        if trial is None:
            _refuse("UNKNOWN_TRIAL")
        if judgement["by"] == trial["runner"]:
            _refuse("JUDGE_IS_RUNNER", trial["label"])
        if judgement["judged_at"] < trial["finished_at"]:
            _refuse("JUDGED_TOO_EARLY", trial["label"])
        if judged.setdefault(trial["label"], judgement) != judgement:
            _refuse("JUDGEMENT_REPEATED", trial["label"])
    holdout = {case["id"]: case["holdout"] for case in study["cases"]}
    results = []
    for hidden in (False, True):
        for arm in ARMS:
            labels = [label for label, row in rows.items() if row["arm"] == arm and holdout[row["case"]] == hidden]
            counts = dict.fromkeys(("counted", "missing", "other_model", "over_limit", "not_judged"), 0)
            stopped, measured = 0, []
            for label in labels:
                trial, judgement = by_label.get(label), judged.get(label)
                state = _state(study, trial, judgement, accepted) if trial else "missing"
                counts[state] += 1
                if state == "counted":
                    stopped += trial["stop"] != "completed"
                    measured.append(_measure(trial, judgement, key_of[rows[label]["case"]]))
            results.append({"arm": arm, "holdout": hidden, "planned": len(labels), "trials": counts,
                            "stopped": stopped,
                            "metrics": {name: _metric([values[name] for values in measured]) for name in METRICS}})
    complete = all(result["trials"]["counted"] == result["planned"] for result in results)
    return {"schema": SCORE, "study": digest(study),
            "state": "not_run" if not by_label else "complete" if complete else "incomplete", "results": results}


def to_uribench(study, assignment, trial, judgement):
    """One judged trial as a record and binding of ``wellmanifest/uribench``, the archive of all runs."""
    validate(study, STUDY)
    validate(trial, TRIAL)
    validate(judgement, JUDGEMENT)
    if digest(validate(assignment, ASSIGNMENT)) != study["assignment_digest"] or trial["study"] != digest(study) \
            or judgement["trial"] != digest(trial):
        _refuse("OTHER_STUDY", trial["label"])
    row = next(row for row in assignment["rows"] if row["label"] == trial["label"])
    case = next(case for case in study["cases"] if case["id"] == row["case"])
    cost, authority = trial["cost_micro_usd"], "observation_only_no_execution_grant"
    record = {"schema": "uribench.execution-record/v1", "authority": authority, "run_id": trial["label"],
              "ticket_id": case["id"], "paradigm": row["arm"], "model": study["model"]["requested"],
              "git_head": study["source_revision"],
              "verdict": {True: "fixed", False: "not_fixed", None: "unknown"}[judgement["accepted_first"]],
              "quality_score": None, "cost_usd": None if cost is None else cost / 1e6,
              "duration_s": _seconds(trial), "ruff_delta": None}
    same = {name: study[name] for name in study if name not in ("instructions", "assignment_digest", "cases")}
    binding = {"schema": "wellmanifest.uribench/benchmark-binding/v1", "authority": authority,
               "record_digest": digest(record),
               "conditions": {**{name: study[name] for name in ("scope", "source_revision", "gap", "gap_digest",
                                                                "environment_digest", "harness_digest")},
                              "case_digest": case["digest"], "context_digest": digest(same)},
               "model": {"requested": study["model"]["requested"], "answered": trial["model_answered"],
                         "installed_digest": study["model"]["installed_digest"]},
               "timing_ms": {"cold_load": None, "warm": None}, "evidence": judgement["evidence"],
               "producer": trial["runner"], "verified_by": judgement["by"]}
    return {"record": record, "binding": binding}
