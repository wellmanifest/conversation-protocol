import copy
import importlib.util
import json
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "standard"))
import forecast as fc  # noqa: E402

LATER = "2026-12-25T23:00:00Z"
SPAN = ("review", "started", "finished")


def load():
    return json.loads((ROOT / "examples" / "forecast.json").read_text())


def at(seconds):
    return f"2026-12-25T{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}Z"


def plan(n=0, low=60, middle=120, high=240, issued=0, **changes):
    return {"schema": fc.FORECAST, "subject": f"urn:example:work:{n}", "cohort": "review", "issued_at": at(issued),
            "from": "started", "to": "finished", "seconds": {"low": low, "middle": middle, "high": high},
            "basis": [], "known": [], "unknown": [], **changes}


def done(forecast, took=120, started=10, recorded=5000, result="completed", **points):
    return {"schema": fc.OUTCOME, "forecast": fc.digest(forecast), "recorded_at": at(recorded), "result": result,
            "points": {"accepted": None, "started": at(started), "finished": at(started + took), "delivered": None,
                       **points}, "evidence": None}


def history(times, **changes):
    forecasts = [plan(n, **changes) for n in range(len(times))]
    return forecasts, [done(f, t) for f, t in zip(forecasts, times)]


class CompareTests(unittest.TestCase):
    def state(self, forecast, **changes):
        return fc.compare(forecast, done(forecast, **changes))

    def test_time_is_compared_with_the_range(self):
        for took, state in ((59, "below"), (60, "inside"), (240, "inside"), (241, "above")):
            self.assertEqual(self.state(plan(), took=took),
                             {"state": state, "actual_seconds": took, "deviation_seconds": took - 120})

    def test_forecast_written_after_the_start_does_not_count(self):
        self.assertEqual(self.state(plan(issued=10))["state"], "inside")
        self.assertEqual(self.state(plan(issued=11))["state"], "late")

    def test_missing_observation_is_not_zero(self):
        found = self.state(plan(), finished=None)
        self.assertEqual(found, {"state": "unmeasured", "actual_seconds": None, "deviation_seconds": None})
        self.assertEqual(self.state(plan(), started=10, **{"finished": at(20)})["actual_seconds"], 10)
        outcome = done(plan())
        outcome["points"]["started"] = None
        self.assertEqual(fc.compare(plan(), outcome)["state"], "unproven")

    def test_result_is_separate_from_time(self):
        for result in ("failed", "abandoned"):
            found = self.state(plan(), result=result)
            self.assertEqual((found["state"], found["actual_seconds"]), ("not_completed", 120))

    def test_unknown_duration_keeps_the_observed_time(self):
        found = self.state(plan(seconds=None, unknown=["No history"]))
        self.assertEqual(found, {"state": "no_estimate", "actual_seconds": 120, "deviation_seconds": None})

    def test_spans_are_not_mixed(self):
        points = {"accepted": at(0), "delivered": at(700)}
        for start, end, expected in (("accepted", "finished", 220), ("issued", "finished", 215),
                                     ("started", "finished", 120), ("accepted", "delivered", 700),
                                     ("issued", "delivered", 695), ("started", "delivered", 600)):
            forecast = plan(issued=5, **{"from": start, "to": end})
            self.assertEqual(self.state(forecast, started=100, **points)["actual_seconds"], expected)

    def test_changed_forecast_no_longer_matches(self):
        with self.assertRaises(fc.ConversationError) as caught:
            fc.compare(plan(high=999), done(plan()))
        self.assertEqual(caught.exception.code, "OTHER_FORECAST")

    def test_forecast_after_the_end_measures_nothing(self):
        found = self.state(plan(issued=500, **{"from": "issued"}))
        self.assertEqual(found, {"state": "late", "actual_seconds": None, "deviation_seconds": None})


class HistoryTests(unittest.TestCase):
    def test_ranks(self):
        nine = fc.estimate(*history([90, 10, 80, 20, 70, 30, 60, 40, 50]), *SPAN, LATER)
        self.assertEqual(nine["seconds"], {"low": 10, "middle": 50, "high": 90})
        self.assertEqual(len(nine["basis"]), 9)
        many = fc.estimate(*history(range(1, 100)), *SPAN, LATER)
        self.assertEqual(many["seconds"], {"low": 10, "middle": 50, "high": 90})
        eleven = fc.estimate(*history(range(1, 12)), *SPAN, LATER)
        self.assertEqual(eleven["seconds"], {"low": 1, "middle": 6, "high": 11})

    def test_short_history_gives_no_number(self):
        self.assertEqual(fc.estimate(*history(range(8)), *SPAN, LATER), {"seconds": None, "basis": []})

    def test_long_history_uses_the_latest_cases(self):
        forecasts, outcomes = history(range(1, 121))
        for n, outcome in enumerate(outcomes):
            outcome["recorded_at"] = at(5000 + n)
        found = fc.estimate(forecasts, outcomes, *SPAN, LATER)
        self.assertEqual(found["seconds"], {"low": 30, "middle": 70, "high": 111})
        fc.check_basis(plan(500, issued=6000, **found), forecasts, outcomes)

    def test_only_comparable_completed_work_counts(self):
        forecasts, outcomes = history(range(1, 10))
        extra = [plan(20, cohort="other"), plan(21, to="delivered"), plan(22, **{"from": "issued"}), plan(23), plan(24)]
        results = [done(f, 9000, recorded=9999) for f in extra[:3]]
        results += [done(extra[3], 9000, recorded=9999, result="failed"), done(extra[4], finished=None)]
        found = fc.estimate(forecasts + extra, outcomes + results, *SPAN, LATER)
        self.assertEqual(found, fc.estimate(forecasts, outcomes, *SPAN, LATER))

    def test_late_forecast_still_measures_the_work(self):
        self.assertEqual(len(fc.estimate(*history(range(100, 109), issued=11), *SPAN, LATER)["basis"]), 9)

    def test_later_data_cannot_enter_a_forecast(self):
        forecasts, outcomes = history(range(100, 109))
        for issued, accepted in ((4999, False), (5000, True)):
            new = plan(50, 100, 104, 108, issued=issued, basis=[f["subject"] for f in forecasts])
            with self.subTest(issued=issued):
                if accepted:
                    fc.check_basis(new, forecasts, outcomes)
                else:
                    with self.assertRaises(fc.ConversationError) as caught:
                        fc.check_basis(new, forecasts, outcomes)
                    self.assertEqual(caught.exception.code, "BASIS_MISMATCH")

    def test_basis_must_give_the_numbers(self):
        forecasts, outcomes = history(range(100, 109))
        names = [f["subject"] for f in forecasts]
        fc.check_basis(plan(50, 1, 2, 3), forecasts, outcomes)
        for new in (plan(50, 100, 104, 109, issued=6000, basis=names),
                    plan(50, 100, 104, 108, issued=6000, basis=names[1:])):
            with self.assertRaises(fc.ConversationError):
                fc.check_basis(new, forecasts, outcomes)


class CalibrationTests(unittest.TestCase):
    def test_every_forecast_is_counted_once(self):
        forecasts, outcomes = history([120] * 7 + [10, 500, 600])
        extra = [plan(20), plan(21), plan(22, issued=11), plan(23), plan(24), plan(25, seconds=None, unknown=["?"])]
        unproven = done(extra[4])
        unproven["points"]["started"] = None
        outcomes += [done(extra[1], result="failed"), done(extra[2]), done(extra[3], finished=None), unproven,
                     done(extra[5])]
        forecasts += extra
        found = fc.calibrate(forecasts, outcomes, *SPAN, LATER)
        self.assertEqual(found["counts"], {"inside": 7, "below": 1, "above": 2, "open": 1, "late": 1, "unproven": 1,
                                           "not_completed": 1, "unmeasured": 1, "no_estimate": 1})
        self.assertEqual((found["state"], found["measured"], found["middle_deviation_seconds"]), ("usable", 10, 0))
        self.assertEqual(sum(found["counts"].values()), len(forecasts))
        random.Random(1).shuffle(forecasts)
        self.assertEqual(fc.calibrate(forecasts * 2, outcomes * 2, *SPAN, LATER), found)

    def test_small_or_empty_cohort_is_insufficient(self):
        self.assertEqual(fc.calibrate(*history([120] * 8), *SPAN, LATER)["state"], "insufficient")
        self.assertEqual(fc.calibrate(*history([120] * 9), *SPAN, LATER)["state"], "usable")
        empty = fc.calibrate([], [], *SPAN, LATER)
        self.assertEqual((empty["state"], empty["middle_deviation_seconds"]), ("insufficient", None))

    def test_calibration_uses_what_was_known_then(self):
        forecasts, outcomes = history([120] * 9, issued=5)
        self.assertEqual(fc.calibrate(forecasts, outcomes, *SPAN, at(4999))["counts"]["open"], 9)
        self.assertEqual(sum(fc.calibrate(forecasts, outcomes, *SPAN, at(4))["counts"].values()), 0)

    def test_inconsistent_records_are_refused(self):
        a = plan()
        cases = (("SUBJECT_REPEATED", [a, plan(high=999)], []), ("UNKNOWN_FORECAST", [], [done(a)]),
                 ("CONFLICTING_OUTCOME", [a], [done(a), done(a, 121)]))
        for code, forecasts, outcomes in cases:
            with self.subTest(code=code), self.assertRaises(fc.ConversationError) as caught:
                fc.calibrate(forecasts, outcomes, *SPAN, LATER)
            self.assertEqual(caught.exception.code, code)

    def test_example(self):
        example = load()
        new, past = example["forecast"], example["history"]
        fc.check_basis(new, past["forecasts"], past["outcomes"])
        self.assertEqual(fc.compare(new, example["outcome"]), example["comparison"])
        found = fc.calibrate(past["forecasts"] + [new], past["outcomes"] + [example["outcome"]],
                             new["cohort"], new["from"], new["to"], example["calibration"]["at"])
        self.assertEqual(found, example["calibration"])


class ShapeTests(unittest.TestCase):
    @staticmethod
    def broken(record, rows):
        for path, value in rows:
            bad = copy.deepcopy(record)
            target = bad
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            yield bad
        for key in record:
            yield {k: v for k, v in record.items() if k != key}

    def forecasts(self):
        return self.broken(plan(), [
            (("schema",), "x"), (("extra",), 1), (("subject",), "no uri"), (("cohort",), "A b"), (("issued_at",), "now"),
            (("from",), "finished"), (("to",), "started"), (("basis",), ["no uri"]), (("known",), [" "]),
            (("known",), ["a", "a"]), (("unknown",), "text"), (("seconds",), None), (("seconds",), {"low": 1}),
            (("seconds", "low"), -1), (("seconds", "low"), True), (("seconds", "low"), 1.5)])

    def outcomes(self):
        return self.broken(done(plan()), [
            (("schema",), "x"), (("extra",), 1), (("forecast",), "urn:example:1"), (("forecast",), "sha256:1"),
            (("result",), "ok"), (("evidence",), ""), (("points", "extra"), None), (("points", "started"), 0),
            (("recorded_at",), None)])

    def test_malformed_records_are_refused(self):
        none = plan(seconds=None, unknown=["?"], basis=["urn:example:1"])
        rows = [(fc.validate_forecast, r) for r in [*self.forecasts(), none]]
        rows += [(fc.validate_outcome, r) for r in self.outcomes()]
        rows += [(fc.validate_forecast, r) for r in (plan(low=121), plan(high=119), None,
                                                     plan(issued_at="2026-02-30T00:00:00Z"))]
        rows += [(fc.validate_outcome, r) for r in (done(plan(), recorded=100), done(plan(), accepted=at(11)),
                                                    done(plan(), delivered=at(100)))]
        for check, record in rows:
            with self.subTest(record=record), self.assertRaises(fc.ConversationError) as caught:
                check(record)
            self.assertEqual(caught.exception.code, "INVALID_RECORD")

    @unittest.skipUnless(importlib.util.find_spec("jsonschema"), "jsonschema is not installed")
    def test_schemas_agree_with_the_reference(self):
        from jsonschema import Draft202012Validator
        checks = {}
        for name in ("forecast", "outcome", "calibration"):
            schema = json.loads((ROOT / "schemas" / f"{name}.schema.json").read_text())
            Draft202012Validator.check_schema(schema)
            checks[name] = Draft202012Validator(schema)
        example = load()
        good = [("forecast", example["forecast"]), ("outcome", example["outcome"]),
                ("calibration", example["calibration"]), ("calibration", fc.calibrate([], [], *SPAN, LATER)),
                ("forecast", plan(seconds=None, unknown=["?"]))]
        good += [("forecast", f) for f in example["history"]["forecasts"]]
        good += [("outcome", o) for o in example["history"]["outcomes"]]
        for name, record in good:
            self.assertEqual(list(checks[name].iter_errors(record)), [])
        bad = [("forecast", r) for r in self.forecasts()] + [("outcome", r) for r in self.outcomes()]
        bad += [("forecast", plan(seconds=None, unknown=["?"], basis=["urn:example:1"])),
                ("calibration", {**example["calibration"], "state": "good"})]
        for name, record in bad:
            with self.subTest(record=record):
                self.assertFalse(checks[name].is_valid(record))


if __name__ == "__main__":
    unittest.main()
