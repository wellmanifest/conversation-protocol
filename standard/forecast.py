"""Reference implementation of forecasts and calibration (docs/FORECAST.md)."""

import hashlib
import json
import re
from datetime import datetime

from reference import _AT, ConversationError, _is

FORECAST = "wellmanifest.conversation/forecast/v1alpha1"
OUTCOME = "wellmanifest.conversation/outcome/v1alpha1"
CALIBRATION = "wellmanifest.conversation/calibration/v1alpha1"
POINTS = ("accepted", "started", "finished", "delivered")
STARTS, ENDS = ("accepted", "issued", "started"), ("finished", "delivered")
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
MINIMUM = 9  # the smallest history whose 10% and 90% ranks exist
LATEST = 100  # an estimate uses at most this many cases
EXCLUDED = ("late", "unproven", "not_completed", "unmeasured", "no_estimate")


def _need(ok, field):
    if not ok:
        raise ConversationError("INVALID_RECORD", field)


def _time(value, field):
    _need(isinstance(value, str) and _AT.fullmatch(value), field)
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise ConversationError("INVALID_RECORD", field) from None


def _keys(record, *names):
    _need(isinstance(record, dict) and set(record) == set(names), "fields")


def _list(value, kind, field):
    _need(isinstance(value, list) and len(value) <= LATEST and all(_is(kind, v) for v in value)
          and len(set(value)) == len(value), field)


def digest(record):
    """SHA-256 of the canonical JSON form."""
    raw = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def validate_forecast(record):
    _keys(record, "schema", "subject", "cohort", "issued_at", "from", "to", "seconds", "basis", "known", "unknown")
    _need(record["schema"] == FORECAST, "schema")
    _need(_is("uri", record["subject"]), "subject")
    _need(_is("slug", record["cohort"]), "cohort")
    _time(record["issued_at"], "issued_at")
    _need(record["from"] in STARTS, "from")
    _need(record["to"] in ENDS, "to")
    _list(record["basis"], "uri", "basis")
    _list(record["known"], "text", "known")
    _list(record["unknown"], "text", "unknown")
    seconds = record["seconds"]
    if seconds is None:
        _need(record["unknown"] and not record["basis"], "seconds")
        return record
    _keys(seconds, "low", "middle", "high")
    _need(all(type(v) is int and v >= 0 for v in seconds.values()), "seconds")
    _need(seconds["low"] <= seconds["middle"] <= seconds["high"], "seconds")
    return record


def validate_outcome(record):
    _keys(record, "schema", "forecast", "recorded_at", "result", "points", "evidence")
    _need(record["schema"] == OUTCOME, "schema")
    _need(isinstance(record["forecast"], str) and _DIGEST.fullmatch(record["forecast"]), "forecast")
    _need(record["result"] in ("completed", "failed", "abandoned"), "result")
    _need(record["evidence"] is None or _is("uri", record["evidence"]), "evidence")
    _keys(record["points"], *POINTS)
    ordered = [_time(record["points"][n], n) for n in POINTS if record["points"][n] is not None]
    ordered.append(_time(record["recorded_at"], "recorded_at"))
    _need(ordered == sorted(ordered), "points")
    return record


def compare(forecast, outcome):
    """Compare one forecast with what was observed. An unobserved time stays ``None``."""
    validate_forecast(forecast)
    validate_outcome(outcome)
    if outcome["forecast"] != digest(forecast):
        raise ConversationError("OTHER_FORECAST")
    points = {**outcome["points"], "issued": forecast["issued_at"]}
    begin, end, started = points[forecast["from"]], points[forecast["to"]], points["started"]
    actual = None
    if begin and end:
        actual = int((_time(end, "to") - _time(begin, "from")).total_seconds())
        if actual < 0:  # written after the end: there is no span to measure
            actual = None
    seconds, deviation = forecast["seconds"], None
    if actual is not None and seconds:
        deviation = actual - seconds["middle"]
    if started is None:
        state = "unproven"
    elif forecast["issued_at"] > started:
        state = "late"
    elif outcome["result"] != "completed":
        state = "not_completed"
    elif actual is None:
        state = "unmeasured"
    elif seconds is None:
        state = "no_estimate"
    elif actual < seconds["low"]:
        state = "below"
    else:
        state = "above" if actual > seconds["high"] else "inside"
    return {"state": state, "actual_seconds": actual, "deviation_seconds": deviation}


def _cohort(forecasts, outcomes, cohort, start, end, at):
    """Pairs of one cohort as they were known at ``at``; the outcome is ``None`` while open."""
    _time(at, "at")
    known, subjects = {}, set()
    for forecast in forecasts:
        key = digest(validate_forecast(forecast))
        if key in known:
            continue
        if forecast["subject"] in subjects:
            raise ConversationError("SUBJECT_REPEATED", forecast["subject"])
        subjects.add(forecast["subject"])
        known[key] = [forecast, None]
    for outcome in outcomes:
        pair = known.get(validate_outcome(outcome)["forecast"])
        if pair is None:
            raise ConversationError("UNKNOWN_FORECAST", outcome["forecast"])
        if pair[1] not in (None, outcome):
            raise ConversationError("CONFLICTING_OUTCOME", outcome["forecast"])
        pair[1] = outcome
    return [(f, o if o and o["recorded_at"] <= at else None) for f, o in known.values()
            if (f["cohort"], f["from"], f["to"]) == (cohort, start, end) and f["issued_at"] <= at]


def estimate(forecasts, outcomes, cohort, start, end, at):
    """``seconds`` and ``basis`` from the comparable work that was recorded by ``at``."""
    times = []
    for forecast, outcome in _cohort(forecasts, outcomes, cohort, start, end, at):
        if outcome and outcome["result"] == "completed":
            actual = compare(forecast, outcome)["actual_seconds"]
            if actual is not None:
                times.append((outcome["recorded_at"], forecast["subject"], actual))
    times = sorted((actual, subject) for _, subject, actual in sorted(times)[-LATEST:])
    count = len(times)
    if count < MINIMUM:
        return {"seconds": None, "basis": []}
    ranks = {"low": (count + 1) // 10, "middle": (count + 1) // 2, "high": -(-(count + 1) * 9 // 10)}
    return {"seconds": {name: times[rank - 1][0] for name, rank in ranks.items()},
            "basis": sorted(subject for _, subject in times)}


def check_basis(forecast, forecasts, outcomes):
    """Refuse a forecast whose history does not give its numbers at the time it was issued."""
    validate_forecast(forecast)
    if forecast["basis"]:
        found = estimate(forecasts, outcomes, forecast["cohort"], forecast["from"], forecast["to"],
                         forecast["issued_at"])
        if found["seconds"] != forecast["seconds"] or found["basis"] != sorted(forecast["basis"]):
            raise ConversationError("BASIS_MISMATCH", forecast["subject"])


def calibrate(forecasts, outcomes, cohort, start, end, at):
    """How often the ranges of one cohort were right, from what was recorded by ``at``."""
    counts = dict.fromkeys(("inside", "below", "above", "open", *EXCLUDED), 0)
    deviations = []
    for forecast, outcome in _cohort(forecasts, outcomes, cohort, start, end, at):
        found = compare(forecast, outcome) if outcome else {"state": "open"}
        counts[found["state"]] += 1
        if found["state"] in ("inside", "below", "above"):
            deviations.append(found["deviation_seconds"])
    deviations.sort()
    measured = len(deviations)
    return {"schema": CALIBRATION, "cohort": cohort, "from": start, "to": end, "at": at,
            "state": "usable" if measured >= MINIMUM else "insufficient",
            "measured": measured, "counts": counts,
            "middle_deviation_seconds": deviations[(measured - 1) // 2] if measured else None}
