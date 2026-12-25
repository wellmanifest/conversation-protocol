import copy
import importlib.util
import json
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "standard"))
import moderation as mod  # noqa: E402

EXAMPLE = json.loads((ROOT / "examples" / "moderation.json").read_text())
TALK, EVENTS = EXAMPLE["talk"], EXAMPLE["events"]
OLA, JAN = "urn:example:person:ola", "urn:example:person:jan"
CHAIR, WORKER, VERIFIER = (f"urn:example:agent:{name}" for name in ("moderator", "worker", "verifier"))
ASSIGN = EVENTS[1]["actor"], EVENTS[1]["type"], EVENTS[1]["data"]
STOP = ("stop.raised", {"stop": "s", "work": "send", "reason": "Wait"})
LIFT = ("stop.lifted", {"stop": "s", "reason": "Checked"})
CONFLICT = ("conflict.raised", {"conflict": "c", "work": "send", "position": "No"})


def decide(decision):
    return ("conflict.decided", {"conflict": "c", "decision": decision, "reason": "Because"})


def report(outcome="done", work="send"):
    return ("work.reported", {"work": work, "outcome": outcome, "evidence": "urn:example:r"})


def verify(verdict="met"):
    return ("work.verified", {"work": "send", "verdict": verdict, "evidence": "urn:example:v"})


CANCEL = ("work.cancelled", {"work": "send", "reason": "No longer needed"})


def role(member, name):
    return ("role.changed", {"member": member, "role": name})


def room(*rows, assigned=True):
    """The room of the example with other events after the assignment."""
    log = copy.deepcopy(EVENTS[:2] if assigned else EVENTS[:1])
    for actor, kind, data in rows:
        seq = len(log) + 1
        log.append({**EVENTS[0], "id": f"urn:example:room:{seq}", "seq": seq, "actor": actor, "type": kind,
                    "data": data})
    return log


class Base(unittest.TestCase):
    def refusal(self, *rows, actor=WORKER, work="send", talk=TALK, assigned=True):
        log = room(*rows, assigned=assigned)
        return mod.refusal(log, talk, (len(log), len(talk)), actor, work)

    def ignored(self, *rows, assigned=True):
        return [item["reason"] for item in mod.view(room(*rows, assigned=assigned))["ignored"]]

    def raises(self, code, call, *args):
        with self.assertRaises(mod.ConversationError) as caught:
            call(*args)
        self.assertEqual(caught.exception.code, code)


class RoleTests(Base):
    def test_two_people_and_three_agents(self):
        for step in EXAMPLE["steps"]:
            n = step["after"]
            self.assertEqual(mod.refusal(EVENTS[:n], TALK, (n, len(TALK)), WORKER, "send"), step["refusal"], n)
        self.assertEqual(mod.view(EVENTS), EXAMPLE["view"])
        self.assertEqual(EXAMPLE["view"]["ignored"], [{"id": EVENTS[3]["id"], "reason": "person_only"}])
        self.assertEqual([m["kind"] for m in EXAMPLE["view"]["members"]].count("agent"), 3)

    def test_only_the_owner_changes_members(self):
        new = {"member": "urn:example:agent:new", "kind": "agent", "role": "worker"}
        self.assertEqual(self.ignored((OLA, "member.joined", new), (OLA, "member.joined", new),
                                      (CHAIR, "member.joined", new)), ["member_exists", "owner_only"])
        self.assertEqual(self.ignored((CHAIR, *role(WORKER, "moderator")), (JAN, *role(JAN, "moderator")),
                                      (OLA, *role("urn:example:x", "worker")), (OLA, *role(OLA, "worker"))),
                         ["owner_only", "owner_only", "unknown_member", "owner_is_fixed"])

    def test_who_assigns_and_cancels(self):
        for actor in (JAN, WORKER, VERIFIER):
            self.assertEqual(self.ignored((actor, *ASSIGN[1:]), assigned=False), ["moderator_only"])
            self.assertEqual(self.ignored((actor, *CANCEL)), ["moderator_only"])
        for actor in (OLA, CHAIR):
            self.assertEqual(self.ignored((actor, *ASSIGN[1:]), (actor, *CANCEL), assigned=False), [])
        self.assertEqual(self.ignored(("urn:example:x", *STOP)), ["not_a_member"])

    def test_assignment_needs_a_worker_and_its_own_consent(self):
        data = ASSIGN[2]
        self.assertEqual(self.ignored(ASSIGN, (CHAIR, "work.assigned", {**data, "work": "again"}),
                                      (CHAIR, "work.assigned", {"work": "b", "request": "b", "to": VERIFIER}),
                                      (CHAIR, "work.assigned", {"work": "c", "request": "c", "to": "urn:example:x"})),
                         ["work_exists", "request_used", "not_a_worker", "not_a_worker"])

    def test_result_is_verified_by_somebody_else(self):
        self.assertEqual(self.ignored((VERIFIER, *verify()), (JAN, *report()), (WORKER, *report(work="x")),
                                      (WORKER, *report()), (WORKER, *report("failed")), (CHAIR, *CANCEL),
                                      (WORKER, *verify()), (OLA, *role(WORKER, "verifier")), (WORKER, *verify()),
                                      (VERIFIER, *verify()), (VERIFIER, *verify("not_met"))),
                         ["nothing_to_verify", "not_assigned", "not_assigned", "already_reported", "work_not_open",
                          "verifier_only", "own_work", "already_verified"])

    def test_state_after_a_report(self):
        for outcome, verdict, state in (("done", "met", "confirmed"), ("done", "not_met", "not_confirmed"),
                                        ("unknown", "met", "not_confirmed"), ("done", None, "reported")):
            rows = [(WORKER, *report(outcome))] + ([(VERIFIER, *verify(verdict))] if verdict else [])
            self.assertEqual(mod.view(room(*rows))["work"][0]["state"], state)
            self.assertEqual(self.refusal(*rows), state)


class StopTests(Base):
    def test_every_member_can_stop(self):
        for actor in (OLA, JAN, CHAIR, WORKER, VERIFIER):
            self.assertEqual(self.refusal((actor, *STOP)), "stopped")

    def test_only_a_person_lifts_a_stop(self):
        for raised, lifted, reason in ((JAN, JAN, None), (JAN, OLA, None), (OLA, JAN, "not_your_stop"),
                                       (CHAIR, JAN, None), (CHAIR, CHAIR, "person_only"), (JAN, CHAIR, "person_only")):
            with self.subTest(raised=raised, lifted=lifted):
                rows = (raised, *STOP), (lifted, *LIFT)
                self.assertEqual(self.ignored(*rows), [reason] if reason else [])
                self.assertEqual(self.refusal(*rows), "stopped" if reason else None)

    def test_stop_for_everything_and_for_other_work(self):
        all_work = ("stop.raised", {"stop": "s", "work": None, "reason": "Wait"})
        self.assertEqual(self.refusal((JAN, *all_work)), "stopped")
        other = (CHAIR, "work.assigned", {"work": "b", "request": "b", "to": WORKER})
        self.assertIsNone(self.refusal(other, (JAN, "stop.raised", {"stop": "s", "work": "b", "reason": "Wait"})))
        self.assertEqual(self.ignored((JAN, "stop.raised", {"stop": "s", "work": "x", "reason": "Wait"})),
                         ["unknown_work"])

    def test_every_stop_must_be_lifted(self):
        second = (OLA, "stop.raised", {"stop": "t", "work": "send", "reason": "Wait"})
        self.assertEqual(self.refusal((JAN, *STOP), second, (JAN, *LIFT)), "stopped")
        self.assertEqual(self.ignored((JAN, *STOP), (OLA, *STOP), (JAN, *LIFT), (JAN, *LIFT)),
                         ["stop_exists", "stop_not_active"])

    def test_stopped_worker_still_reports(self):
        for stop in ((JAN, *STOP), (CHAIR, *CANCEL)):
            self.assertEqual(self.ignored(stop, (WORKER, *report("unknown"))), [])


class ConflictTests(Base):
    def test_only_the_owner_decides(self):
        self.assertEqual(self.refusal((VERIFIER, *CONFLICT)), "in_conflict")
        for actor in (JAN, CHAIR, VERIFIER):
            rows = (VERIFIER, *CONFLICT), (actor, *decide("continue"))
            self.assertEqual((self.ignored(*rows), self.refusal(*rows)), (["owner_only"], "in_conflict"))
        self.assertIsNone(self.refusal((VERIFIER, *CONFLICT), (OLA, *decide("continue"))))
        self.assertEqual(self.refusal((VERIFIER, *CONFLICT), (OLA, *decide("cancel"))), "cancelled")

    def test_decision_does_not_lift_a_stop(self):
        self.assertEqual(self.refusal((JAN, *STOP), (JAN, *CONFLICT), (OLA, *decide("continue"))), "stopped")

    def test_wrong_conflicts(self):
        self.assertEqual(self.ignored((OLA, *decide("cancel")), (JAN, *CONFLICT), (JAN, *CONFLICT),
                                      (JAN, "conflict.raised", {**CONFLICT[1], "conflict": "d", "work": "x"}),
                                      (OLA, *decide("continue")), (OLA, *decide("cancel"))),
                         ["conflict_not_open", "conflict_exists", "unknown_work", "conflict_not_open"])


class RefusalTests(Base):
    def talk(self, *rows, drop=0):
        log = copy.deepcopy(TALK[:len(TALK) - drop])
        for actor, kind, data in rows:
            seq = len(log) + 1
            log.append({**TALK[0], "id": f"urn:example:talk:{seq}", "seq": seq, "actor": actor, "type": kind,
                        "data": data})
        return log

    def test_consent_is_needed(self):
        self.assertIsNone(self.refusal())
        self.assertEqual(self.refusal(talk=self.talk(drop=1)), "consent_pending")
        self.assertEqual(self.refusal(talk=self.talk(drop=3)), "no_consent_request")
        change = (JAN, "topic.corrected", {"topic": "report", "text": "Send it on Monday", "revision": 1})
        self.assertEqual(self.refusal(talk=self.talk(change)), "consent_outdated")

    def test_agents_alone_cannot_agree(self):
        people = {"owner": OLA, "participants": [OLA, JAN, CHAIR]}
        talk = self.talk(drop=3)
        talk[0]["data"] = people
        ask = {**TALK[3]["data"], "from": [CHAIR]}
        for actor, kind, data in ((OLA, "consent.requested", ask),
                                  (CHAIR, "consent.answered", {"request": "send-report", "answer": "granted"})):
            seq = len(talk) + 1
            talk.append({**talk[0], "id": f"urn:example:talk:{seq}", "seq": seq, "actor": actor, "type": kind,
                         "data": data})
        self.assertEqual(self.refusal(talk=talk), "no_person_agreed")

    def test_only_the_assigned_worker(self):
        self.assertEqual(self.refusal(actor=VERIFIER), "not_assigned")
        self.assertEqual(self.refusal(work="other"), "not_assigned")
        self.assertEqual(self.refusal((OLA, *role(WORKER, "participant"))), "not_a_worker")
        self.assertEqual(self.refusal((CHAIR, *CANCEL)), "cancelled")

    def test_missing_events_block(self):
        log = room((JAN, *STOP), (JAN, *LIFT))
        for events, talk, heads in ((log[:2], TALK, (4, 6)), (log[:2] + log[3:], TALK, (4, 6)), ([], TALK, (4, 6)),
                                    (log, TALK[:5], (4, 6)), (log, TALK[:3] + TALK[4:], (4, 6)), (log, TALK, (5, 6))):
            self.assertEqual(mod.refusal(events, talk, heads, WORKER, "send"), "log_incomplete")
        self.assertIsNone(mod.refusal(log, TALK, (3, 5), WORKER, "send"))

    def test_logs_must_belong_together(self):
        other = [{**event, "conversation": "urn:example:other"} for event in TALK]
        self.raises("OTHER_CONVERSATION", mod.refusal, EVENTS, other, (9, 6), WORKER, "send")
        self.raises("CONFLICTING_EVENT", mod.refusal, EVENTS + [{**EVENTS[0], "at": "2026-12-25T11:00:00Z"}], TALK,
                    (9, 6), WORKER, "send")


class LogTests(Base):
    def test_order_and_repetition_do_not_matter(self):
        events = EVENTS * 2
        random.Random(1).shuffle(events)
        self.assertEqual(mod.view(events), EXAMPLE["view"])

    def test_inconsistent_logs_are_refused(self):
        first, second = EVENTS[:2]
        worker = {"member": OLA, "kind": "person", "role": "worker"}
        cases = (("INCOMPLETE_LOG", []), ("INCOMPLETE_LOG", [second]),
                 ("CONFLICTING_EVENT", [first, {**second, "id": first["id"]}]),
                 ("MIXED_CONVERSATIONS", [first, {**second, "conversation": "urn:example:x"}]),
                 ("INVALID_OPENING", [first, {**first, "id": "urn:example:x", "seq": 2}]),
                 ("INVALID_OPENING", [{**second, "seq": 1}]), ("INVALID_OPENING", [{**first, "actor": JAN}]),
                 ("INVALID_OPENING", [{**first, "data": {"owner": OLA, "members": [worker]}}]))
        for code, events in cases:
            with self.subTest(events=events):
                self.raises(code, mod.view, events)

    def broken(self):
        for field in EVENTS[0]:
            yield {k: v for k, v in EVENTS[0].items() if k != field}
        for field, value in (("schema", "x"), ("seq", 0), ("seq", True), ("at", "now"), ("actor", "ola"), ("id", 1),
                             ("type", "x"), ("type", None), ("data", None), ("extra", 1)):
            yield {**EVENTS[0], field: value}
        for number, field, value in ((0, "members", {}), (0, "members", [{"member": OLA}]), (1, "work", "A b"),
                                     (1, "to", None), (2, "reason", " "), (2, "work", 1), (4, "work", None),
                                     (6, "decision", "yes"), (7, "outcome", "ok"), (8, "verdict", True)):
            yield {**EVENTS[number], "data": {**EVENTS[number]["data"], field: value}}

    def test_malformed_events_are_refused(self):
        for event in self.broken():
            with self.subTest(event=event):
                self.raises("INVALID_RECORD", mod.validate, event)

    @unittest.skipUnless(importlib.util.find_spec("jsonschema"), "jsonschema is not installed")
    def test_schema_agrees_with_the_reference(self):
        from jsonschema import Draft202012Validator
        schema = json.loads((ROOT / "schemas" / "moderation-event.schema.json").read_text())
        Draft202012Validator.check_schema(schema)
        check = Draft202012Validator(schema)
        for event in room((CHAIR, *CANCEL), (OLA, *role(JAN, "worker"))) + EVENTS:
            self.assertEqual(list(check.iter_errors(event)), [])
        for event in self.broken():
            with self.subTest(event=event):
                self.assertFalse(check.is_valid(event))


@unittest.skipUnless(importlib.util.find_spec("uribus"), "uribus is not installed")
class UriBusTests(Base):
    def test_lost_stop_blocks_the_worker_on_the_real_bus(self):
        from uribus import InMemoryUriTransport

        bus, written, inbox, lost = InMemoryUriTransport(), [], [], {3}

        def receive(_subject, event):
            if event["seq"] in lost:
                raise ConnectionError("the event did not arrive")
            inbox.append(event)
        bus.subscribe("room.>", receive)

        def send(event):
            written.append(event)
            return bus.publish(f"room.{event['type']}", event)

        def ask():
            return mod.refusal(inbox, TALK, (len(written), len(TALK)), WORKER, "send")
        log = room((JAN, *STOP), (JAN, *LIFT))
        self.assertEqual([send(event) for event in log[:2]], [1, 1])
        self.assertIsNone(ask())
        self.assertEqual(send(log[2]), 0)
        self.assertEqual(ask(), "log_incomplete")
        lost.clear()
        bus.publish("room.stop.raised", log[2])  # the writer sends it again, and once too often
        bus.publish("room.stop.raised", log[2])
        self.assertEqual(ask(), "stopped")
        send(log[3])
        self.assertIsNone(ask())


if __name__ == "__main__":
    unittest.main()
