import copy
import importlib.util
import json
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "standard"))
import reference as conv  # noqa: E402

OLA, JAN, EWA = ("urn:example:" + name for name in ("ola", "jan", "ewa"))


def load(name):
    return json.loads((ROOT / "examples" / f"{name}.json").read_text())


def log(*rows, people=(OLA, JAN, EWA)):
    rows = [(OLA, "conversation.opened", {"owner": OLA, "participants": list(people)}), *rows]
    return [{"schema": conv.SCHEMA, "id": f"urn:example:event:{n}", "conversation": "urn:example:talk", "seq": n,
             "at": "2026-12-25T10:00:00Z", "actor": actor, "type": kind, "data": data}
            for n, (actor, kind, data) in enumerate(rows, 1)]


ACTIVE = [(JAN, "topic.proposed", {"topic": "a", "text": "First"}), (OLA, "topic.promoted", {"topic": "a"})]


def correct(actor, revision, text="Second"):
    return (actor, "topic.corrected", {"topic": "a", "text": text, "revision": revision})


def ask(personal=False, people=(JAN, EWA), revision=1):
    return (OLA, "consent.requested", {"request": "r", "topic": "a", "revision": revision, "action": "Do it",
                                       "personal": personal, "from": list(people)})


def answer(actor, value, kind="answered"):
    return (actor, f"consent.{kind}", {"request": "r", "answer": value})


CLOSE = (OLA, "topic.closed", {"topic": "a", "revision": 1, "evidence": "urn:example:result"})


class Base(unittest.TestCase):
    def reasons(self, *rows):
        return [item["reason"] for item in conv.view(log(*rows))["ignored"]]

    def topic(self, *rows):
        return conv.view(log(*rows))["topics"][0]

    def consent(self, *rows):
        return conv.view(log(*ACTIVE, *rows))["consents"][0]["state"]

    def refused(self, code, events):
        with self.assertRaises(conv.ConversationError) as caught:
            conv.view(events)
        self.assertEqual(caught.exception.code, code)


class Topics(Base):
    def test_new_idea_waits_in_next(self):
        found = conv.view(log(*ACTIVE, (EWA, "topic.proposed", {"topic": "b", "text": "Idea"})))["topics"]
        self.assertEqual([(t["topic"], t["queue"]) for t in found], [("a", "active"), ("b", "next")])

    def test_correction_changes_the_active_scope(self):
        found = self.topic(*ACTIVE, correct(EWA, 1))
        self.assertEqual((found["text"], found["revision"]), ("Second", 2))

    def test_stale_correction_is_kept_as_ignored(self):
        rows = [*ACTIVE, correct(JAN, 1), correct(EWA, 1, "Third")]
        self.assertEqual((self.topic(*rows)["text"], self.reasons(*rows)), ("Second", ["stale_revision"]))

    def test_a_waiting_topic_cannot_be_corrected_or_closed(self):
        self.assertEqual(self.reasons(ACTIVE[0], correct(JAN, 1), CLOSE), ["topic_not_active"] * 2)

    def test_only_the_owner_promotes_and_closes(self):
        self.assertEqual(self.reasons(ACTIVE[0], (JAN, *ACTIVE[1][1:])), ["owner_only"])
        self.assertEqual(self.reasons(*ACTIVE, (JAN, *CLOSE[1:])), ["owner_only"])

    def test_closed_topic_keeps_its_evidence_and_does_not_change(self):
        rows = [*ACTIVE, CLOSE, correct(JAN, 1), ACTIVE[1]]
        found = self.topic(*rows)
        self.assertEqual((found["queue"], found["evidence"], found["text"]), ("closed", "urn:example:result", "First"))
        self.assertEqual(self.reasons(*rows), ["topic_not_active", "topic_not_in_next"])

    def test_other_events_without_effect(self):
        stranger = ("urn:example:stranger", "topic.proposed", {"topic": "b", "text": "Idea"})
        unknown = (OLA, "topic.promoted", {"topic": "zzz"})
        stale_close = (OLA, "topic.closed", {**CLOSE[2], "revision": 2})
        self.assertEqual(self.reasons(*ACTIVE, ACTIVE[0], stranger, unknown, stale_close),
                         ["topic_exists", "not_a_participant", "unknown_topic", "stale_revision"])


class Consent(Base):
    def test_missing_consent_is_not_consent(self):
        self.assertEqual(self.consent(ask()), "pending")
        self.assertEqual(self.consent(ask(), answer(JAN, "granted")), "pending")
        self.assertEqual(self.consent(ask(), answer(JAN, "granted"), answer(EWA, "granted")), "granted")

    def test_owner_cannot_decide_for_a_silent_person(self):
        rows = [ask(), answer(JAN, "granted"), answer(OLA, "granted", "decided")]
        self.assertEqual((self.consent(*rows), self.reasons(*ACTIVE, *rows)), ("pending", ["no_conflict"]))

    def test_conflict_needs_the_owner(self):
        split = [ask(), answer(JAN, "granted"), answer(EWA, "refused")]
        self.assertEqual(self.consent(*split), "conflict")
        self.assertEqual(self.consent(*split, answer(JAN, "granted", "decided")), "conflict")
        for value in ("granted", "refused"):
            self.assertEqual(self.consent(*split, answer(OLA, value, "decided")), value)

    def test_changed_answer_removes_the_decision(self):
        split = [ask(), answer(JAN, "granted"), answer(EWA, "refused"), answer(OLA, "granted", "decided")]
        self.assertEqual(self.consent(*split, answer(EWA, "refused")), "conflict")
        self.assertEqual(self.consent(*split, answer(JAN, "refused")), "refused")

    def test_personal_refusal_is_final_for_the_owner(self):
        split = [ask(personal=True), answer(JAN, "granted"), answer(EWA, "refused")]
        self.assertEqual(self.consent(*split, answer(OLA, "granted", "decided")), "refused")
        self.assertEqual(self.consent(ask(personal=True), answer(EWA, "refused")), "refused")

    def test_consent_ends_when_the_topic_changes_or_closes(self):
        given = [ask(people=(JAN,)), answer(JAN, "granted")]
        self.assertEqual(self.consent(*given), "granted")
        self.assertEqual(self.consent(*given, correct(EWA, 1)), "outdated")
        self.assertEqual(self.consent(*given, CLOSE), "outdated")
        self.assertEqual(self.reasons(*ACTIVE, *given, correct(EWA, 1), answer(JAN, "granted")), ["stale_revision"])
        self.assertEqual(self.reasons(*ACTIVE, *given, CLOSE, answer(JAN, "granted")), ["topic_not_active"])

    def test_other_events_without_effect(self):
        self.assertEqual(self.reasons(*ACTIVE, ask(revision=2), ask(people=("urn:example:stranger",)),
                                      answer(JAN, "granted"), ask(people=(JAN,)), ask(), answer(EWA, "granted")),
                         ["stale_revision", "not_a_participant", "unknown_request", "request_exists", "not_asked"])


class Log(Base):
    def test_examples_are_reproduced_in_any_order_with_repetitions(self):
        for name in ("pair", "group"):
            example = load(name)
            events = example["events"] + copy.deepcopy(example["events"][:3])
            random.Random(1).shuffle(events)
            before = copy.deepcopy(events)
            self.assertEqual(conv.view(events), example["view"])
            self.assertEqual(events, before)

    def test_broken_logs_are_refused(self):
        events = log(*ACTIVE)
        self.refused("INCOMPLETE_LOG", [])
        self.refused("INCOMPLETE_LOG", [events[0], events[2]])
        self.refused("CONFLICTING_EVENT", [*events, {**events[1], "actor": EWA}])
        self.refused("CONFLICTING_EVENT", [*events, {**events[1], "seq": 4}])
        self.refused("MIXED_CONVERSATIONS", [*events[:2], {**events[2], "conversation": "urn:example:other"}])
        self.refused("INVALID_OPENING", [{**events[1], "seq": 1}])
        self.refused("INVALID_OPENING", [events[0], {**events[0], "seq": 2, "id": "urn:example:event:2"}])
        self.refused("INVALID_OPENING", log(people=(JAN,)))
        self.refused("INVALID_OPENING", [{**events[0], "actor": JAN}])

    def invalid(self):
        event = log(*ACTIVE)[1]
        yield from ({**event, **change} for change in (
            {"extra": 1}, {"schema": "v0"}, {"type": "topic.deleted"}, {"type": []}, {"seq": 0}, {"seq": True},
            {"actor": "ola"}, {"id": 1}, {"at": "today"}, {"data": []}, {"data": {"topic": "b"}},
            {"data": {"topic": "B c", "text": "x"}}, {"data": {"topic": "b", "text": " "}},
            {"data": {"topic": "b", "text": "x" * 2001}}))
        request = log(*ACTIVE, ask())[3]
        yield from ({**request, "data": {**request["data"], **change}} for change in (
            {"personal": 1}, {"from": []}, {"from": [JAN, JAN]}, {"from": JAN}, {"revision": "1"}))
        reply = log(*ACTIVE, ask(), answer(JAN, "granted"))[4]
        yield {**reply, "data": {**reply["data"], "answer": "maybe"}}

    def test_invalid_events_are_refused(self):
        for event in self.invalid():
            with self.subTest(event=event), self.assertRaises(conv.ConversationError) as caught:
                conv.validate(event)
            self.assertEqual(caught.exception.code, "INVALID_EVENT")

    @unittest.skipUnless(importlib.util.find_spec("jsonschema"), "jsonschema is not installed")
    def test_schema_agrees_with_the_reference(self):
        from jsonschema import Draft202012Validator
        schema = json.loads((ROOT / "schemas" / "event.schema.json").read_text())
        Draft202012Validator.check_schema(schema)
        check = Draft202012Validator(schema)
        for name in ("pair", "group"):
            for event in load(name)["events"]:
                self.assertEqual(list(check.iter_errors(event)), [])
        close = log(CLOSE)[1]
        self.assertTrue(check.is_valid(close))
        for event in self.invalid():
            with self.subTest(event=event):
                self.assertFalse(check.is_valid(event))


if __name__ == "__main__":
    unittest.main()
