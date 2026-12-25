import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "standard"))
import benchmark as bm  # noqa: E402

EXAMPLE = json.loads((ROOT / "examples" / "benchmark.json").read_text())
JUDGE, RUNNER = "urn:example:judge:1", "urn:example:runner:1"


def put(record, path, value):
    """Copy ``record`` with one value replaced; ``path`` is dotted, a number is a list index."""
    copied = copy.deepcopy(record)
    *parents, last = [int(name) if name.isdigit() else name for name in path.split(".")]
    inner = copied
    for name in parents:
        inner = inner[name]
    inner[last] = value
    return copied


class Base(unittest.TestCase):
    def setUp(self):
        example = copy.deepcopy(EXAMPLE)
        self.study, self.keys, self.assignment = example["study"], example["keys"], example["assignment"]
        self.trials, self.judgements = example["trials"], example["judgements"]
        self.arm_of = {row["label"]: row for row in self.assignment["rows"]}

    def score(self, trials=None, judgements=None, accepted=(JUDGE,), **changes):
        parts = {"study": self.study, "keys": self.keys, "assignment": self.assignment, **changes}
        return bm.score(parts["study"], parts["keys"], parts["assignment"],
                        self.trials if trials is None else trials,
                        self.judgements if judgements is None else judgements, accepted)

    def change(self, label, trial=(), judgement=()):
        """Replace fields of one trial and its judgement and keep their digests consistent."""
        index = next(i for i, item in enumerate(self.trials) if item["label"] == label)
        old = bm.digest(self.trials[index])
        self.trials[index] = {**self.trials[index], **dict(trial)}
        for item in self.judgements:
            if item["trial"] == old:
                item.update({**dict(judgement), "trial": bm.digest(self.trials[index])})

    def label(self, arm, case):
        return next(k for k, row in self.arm_of.items() if (row["arm"], row["case"]) == (arm, case))

    def result(self, arm, holdout=False, **changes):
        return next(r for r in self.score(**changes)["results"] if (r["arm"], r["holdout"]) == (arm, holdout))

    def raises(self, code, call, *args, **kwargs):
        with self.assertRaises(bm.ConversationError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)


class ScoreTests(Base):
    def test_example(self):
        self.assertEqual(self.score(), EXAMPLE["score"])
        self.assertEqual(self.score(trials=self.trials[::-1] * 2, judgements=self.judgements[::-1] * 2),
                         EXAMPLE["score"])

    def test_metrics_of_one_trial(self):
        claims = [{"id": f"c{n}", "text": "Claim"} for n in range(5)]
        named = [{"claim": f"c{n}", "gap": gap} for n, gap in enumerate(("deadline", "deadline", "owner", None, None))]
        self.change(self.label("urg", "report"),
                    {"claims": claims, "started_at": "2026-12-25T12:00:00Z", "finished_at": "2026-12-25T12:01:30Z",
                     "tokens": 700, "cost_micro_usd": 90, "clarifications": 2},
                    {"claims": named, "criteria_met": ["totals"], "rework": 3, "accepted_first": False})
        found = {name: (m["value"], m["part"], m["whole"]) for name, m in self.result("urg")["metrics"].items()}
        self.assertEqual(found, {
            "recall": (0.6667, 2, 3), "precision": (0.5, 2, 4), "invented": (2, 2, 1), "duplicates": (1, 1, 1),
            "test_coverage": (0.5, 1, 2), "rework": (3, 3, 1), "clarifications": (2, 2, 1),
            "accepted_first": (0, 0, 1), "seconds": (90, 90, 1), "tokens": (700, 700, 1),
            "cost_micro_usd": (90, 90, 1)})

    def test_unknown_is_not_zero(self):
        self.change(self.label("urg", "report"), {"tokens": None, "cost_micro_usd": None, "clarifications": None},
                    {"criteria_met": None, "rework": None, "accepted_first": None})
        metrics = self.result("urg")["metrics"]
        for name in ("tokens", "cost_micro_usd", "clarifications", "test_coverage", "rework", "accepted_first"):
            self.assertEqual(metrics[name], {"value": None, "part": 0, "whole": 0, "unknown": 1}, name)

    def test_no_claims_has_no_precision(self):
        self.change(self.label("urg", "report"), {"claims": []}, {"claims": []})
        metrics = self.result("urg")["metrics"]
        self.assertEqual((metrics["precision"]["value"], metrics["recall"]["value"]), (None, 0))

    def test_what_does_not_count_stays_visible(self):
        label = self.label("urg", "report")
        limits = {"tokens": 100001, "cost_micro_usd": 500001, "finished_at": "2026-12-25T13:59:59Z"}
        cases = [("over_limit", {name: value}) for name, value in limits.items()]
        cases += [("other_model", {"model_answered": value}) for value in ("example-model-2", None)]
        for state, change in cases:
            with self.subTest(change=change):
                self.setUp()
                self.change(label, change, {"judged_at": "2026-12-25T14:00:00Z"})
                found = self.result("urg")
                self.assertEqual((found["trials"][state], found["trials"]["counted"]), (1, 0))
                self.assertIsNone(found["metrics"]["recall"]["value"])
                self.assertEqual(self.score()["state"], "incomplete")
        self.setUp()
        self.assertEqual(self.result("urg", accepted=())["trials"]["not_judged"], 1)
        self.assertEqual(self.result("urg", judgements=[])["trials"]["not_judged"], 1)
        self.assertEqual(self.result("urg", trials=[], judgements=[])["trials"]["missing"], 1)

    def test_run_at_the_limit_and_stopped_run_count(self):
        label = self.label("urg", "report")
        self.change(label, {"tokens": 100000, "cost_micro_usd": 500000, "stop": "token_limit"})
        found = self.result("urg")
        self.assertEqual((found["trials"]["counted"], found["stopped"]), (1, 1))

    def test_nothing_was_run(self):
        found = self.score(trials=[], judgements=[])
        self.assertEqual(found["state"], "not_run")
        self.assertEqual({m["value"] for r in found["results"] for m in r["metrics"].values()}, {None})

    def test_holdout_is_separate(self):
        self.change(self.label("urg", "meeting"), {"claims": []}, {"claims": []})
        self.assertEqual(self.result("urg"), next(r for r in EXAMPLE["score"]["results"]
                                                  if (r["arm"], r["holdout"]) == ("urg", False)))


class SealTests(Base):
    def test_sealed_parts_cannot_change(self):
        rows = self.assignment["rows"]
        swapped = put(put(self.assignment, "rows.0.arm", rows[1]["arm"]), "rows.1.arm", rows[0]["arm"])
        self.raises("OTHER_ASSIGNMENT", self.score, assignment=swapped)
        self.raises("OTHER_KEY", self.score, keys=self.keys[:1])
        self.raises("OTHER_KEY", self.score, keys=[put(self.keys[0], "gaps.0.text", "Easier"), self.keys[1]])
        self.raises("OTHER_STUDY", self.score, study=put(self.study, "limits.tokens", 5))

    def test_every_case_runs_in_every_arm(self):
        for rows in (self.assignment["rows"][:-1],
                     put(self.assignment, "rows.0.repetition", 2)["rows"]):
            assignment = {**self.assignment, "rows": rows}
            study = {**self.study, "assignment_digest": bm.digest(assignment)}
            self.raises("INCOMPLETE_ASSIGNMENT", self.score, study=study, assignment=assignment)

    def test_inconsistent_runs_are_refused(self):
        first, judgement = self.trials[0], next(j for j in self.judgements if j["trial"] == bm.digest(self.trials[0]))
        self.raises("OTHER_STUDY", self.score, trials=[{**first, "label": "other"}], judgements=[])
        self.raises("TRIAL_REPEATED", self.score, trials=[first, {**first, "tokens": 1}], judgements=[])
        self.raises("STARTED_BEFORE_SEAL", self.score, judgements=[],
                    trials=[{**first, "started_at": "2026-12-24T00:00:00Z"}])
        self.raises("UNKNOWN_TRIAL", self.score, trials=[], judgements=[judgement])
        self.raises("INVALID_RECORD", self.score, accepted=JUDGE)
        for code, change in (("JUDGE_IS_RUNNER", {"by": RUNNER}),
                             ("JUDGED_TOO_EARLY", {"judged_at": "2026-12-25T00:00:00Z"})):
            self.raises(code, self.score, judgements=[{**judgement, **change}])
        self.raises("JUDGEMENT_REPEATED", self.score, judgements=[judgement, {**judgement, "rework": 9}])
        self.raises("CLAIM_NOT_JUDGED", self.score, judgements=[{**judgement, "claims": judgement["claims"][:-1]}])
        self.raises("NOT_IN_KEY", self.score, judgements=[put(judgement, "claims.0.gap", "other")])
        self.raises("NOT_IN_KEY", self.score, judgements=[{**judgement, "criteria_met": ["other"]}])

    def test_judge_does_not_see_the_arm(self):
        text = json.dumps([self.trials, self.judgements])
        for arm in bm.ARMS:
            self.assertNotIn(f'"{arm}"', text)
            self.assertNotIn(self.study["instructions"][arm], text)


class UribenchTests(Base):
    def test_arms_share_conditions_and_differ_in_paradigm(self):
        found = []
        for trial in self.trials:
            if self.arm_of[trial["label"]]["case"] == "report":
                judgement = next(j for j in self.judgements if j["trial"] == bm.digest(trial))
                found.append(bm.to_uribench(self.study, self.assignment, trial, judgement))
        self.assertEqual({item["record"]["paradigm"] for item in found}, set(bm.ARMS))
        self.assertEqual(len({bm.digest(item["binding"]["conditions"]) for item in found}), 1)
        for item in found:
            self.assertEqual(item["binding"]["record_digest"], bm.digest(item["record"]))
            self.assertIsNone(item["record"]["quality_score"])

    def test_parts_must_belong_together(self):
        trial, judgement = self.trials[0], self.judgements[0]
        for parts in ((put(self.study, "repetitions", 2), self.assignment, trial, judgement),
                      (self.study, put(self.assignment, "salt", "0" * 32), trial, judgement),
                      (self.study, self.assignment, {**trial, "tokens": 1}, judgement)):
            self.raises("OTHER_STUDY", bm.to_uribench, *parts)


class ShapeTests(Base):
    def records(self):
        return [(bm.STUDY, self.study), (bm.KEY, self.keys[0]), (bm.ASSIGNMENT, self.assignment),
                (bm.TRIAL, self.trials[0]), (bm.JUDGEMENT, self.judgements[0])]

    def broken(self):
        for schema, record in self.records():
            for field in record:
                yield schema, {k: v for k, v in record.items() if k != field}
            yield schema, {**record, "extra": 1}
            yield schema, {**record, "schema": "x"}
        rows = {
            bm.STUDY: [("source_revision", "main"), ("scope", "x"), ("gap", "x"), ("gap_digest", "x"),
                       ("model.requested", ""), ("limits.tokens", 0), ("repetitions", True), ("cases", []),
                       ("cases.0.holdout", 1), ("sealed_at", "now"), ("instructions.urg", None)],
            bm.KEY: [("gaps", {}), ("gaps.0.id", "A b"), ("criteria.0.text", " ")],
            bm.ASSIGNMENT: [("salt", "short"), ("rows.0.arm", "other")],
            bm.TRIAL: [("stop", "ok"), ("tokens", -1), ("tokens", 1.5), ("clarifications", True), ("claims", None)],
            bm.JUDGEMENT: [("criteria_met", ["a", "a"]), ("criteria_met", "a"), ("accepted_first", 1),
                           ("claims.0.gap", 1)]}
        for schema, record in self.records():
            for path, value in rows[schema]:
                yield schema, put(record, path, value)

    def test_malformed_records_are_refused(self):
        same = put(self.study, "instructions.urg", self.study["instructions"]["unstructured"])
        twice = [(bm.STUDY, {**self.study, "cases": self.study["cases"][:1] * 2}), (bm.STUDY, same),
                 (bm.KEY, {**self.keys[0], "gaps": self.keys[0]["gaps"][:1] * 2}),
                 (bm.KEY, {**self.keys[0], "criteria": self.keys[0]["criteria"][:1] * 2}),
                 (bm.ASSIGNMENT, {**self.assignment, "rows": self.assignment["rows"][:1] * 2}),
                 (bm.TRIAL, {**self.trials[0], "claims": self.trials[0]["claims"][:1] * 2}),
                 (bm.TRIAL, {**self.trials[0], "finished_at": "2026-12-25T00:00:00Z"}),
                 (bm.JUDGEMENT, {**self.judgements[0], "claims": self.judgements[0]["claims"][:1] * 2})]
        for schema, record in [*self.broken(), *twice]:
            with self.subTest(record=record):
                self.raises("INVALID_RECORD", bm.validate, record, schema)

    @unittest.skipUnless(importlib.util.find_spec("jsonschema"), "jsonschema is not installed")
    def test_schema_agrees_with_the_reference(self):
        from jsonschema import Draft202012Validator
        schema = json.loads((ROOT / "schemas" / "benchmark.schema.json").read_text())
        Draft202012Validator.check_schema(schema)
        check = Draft202012Validator(schema)
        good = [record for _, record in self.records()]
        good += [*self.trials, *self.judgements, *self.keys, self.score(), self.score(trials=[], judgements=[])]
        for record in good:
            self.assertEqual(list(check.iter_errors(record)), [])
        for _, record in self.broken():
            with self.subTest(record=record):
                self.assertFalse(check.is_valid(record))


if __name__ == "__main__":
    unittest.main()
