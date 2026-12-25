"""Reference for the moderation of people and agents (docs/MODERATION.md). It grants no technical permission."""

import reference as conversation
from forecast import _keys, _need, _time
from reference import ConversationError, _is

SCHEMA = "wellmanifest.conversation/moderation-event/v1alpha1"
VIEW = "wellmanifest.conversation/moderation-view/v1alpha1"
KINDS = ("person", "agent")
ROLES = ("moderator", "worker", "verifier", "participant")
_MEMBER = {"member": "uri", "kind": KINDS, "role": ROLES}
DATA = {
    "moderation.opened": {"owner": "uri", "members": [_MEMBER]},
    "member.joined": _MEMBER,
    "role.changed": {"member": "uri", "role": ROLES},
    "work.assigned": {"work": "slug", "request": "slug", "to": "uri"},
    "work.cancelled": {"work": "slug", "reason": "text"},
    "work.reported": {"work": "slug", "outcome": ("done", "failed", "unknown"), "evidence": "uri"},
    "work.verified": {"work": "slug", "verdict": ("met", "not_met"), "evidence": "uri"},
    "stop.raised": {"stop": "slug", "work": "slug?", "reason": "text"},
    "stop.lifted": {"stop": "slug", "reason": "text"},
    "conflict.raised": {"conflict": "slug", "work": "slug", "position": "text"},
    "conflict.decided": {"conflict": "slug", "decision": ("continue", "cancel"), "reason": "text"},
}


def _check(shape, value, where):
    if isinstance(shape, dict):
        _keys(value, *shape)
        for name, kind in shape.items():
            _check(kind, value[name], f"{where}.{name}")
    elif isinstance(shape, list):
        _need(isinstance(value, list) and len(value) <= 100, where)
        for item in value:
            _check(shape[0], item, where)
    elif isinstance(shape, tuple):
        _need(isinstance(value, str) and value in shape, where)
    elif not (shape == "slug?" and value is None):
        _need(_is(shape.rstrip("?"), value), where)


def validate(event):
    """Refuse an event that does not have the exact closed shape."""
    _keys(event, "schema", "id", "conversation", "seq", "at", "actor", "type", "data")
    _need(event["schema"] == SCHEMA, "schema")
    _need(isinstance(event["type"], str) and event["type"] in DATA, "type")
    _time(event["at"], "at")
    for field, kind in (("id", "uri"), ("conversation", "uri"), ("actor", "uri"), ("seq", "count")):
        _need(_is(kind, event[field]), field)
    _check(DATA[event["type"]], event["data"], "data")
    return event


def _ordered(events):
    by_seq, ids = {}, {}
    for event in events:
        validate(event)
        if by_seq.setdefault(event["seq"], event) != event or ids.setdefault(event["id"], event) != event:
            raise ConversationError("CONFLICTING_EVENT", event["id"])
    if not by_seq or max(by_seq) != len(by_seq):
        raise ConversationError("INCOMPLETE_LOG")
    log = [by_seq[seq] for seq in sorted(by_seq)]
    if len({event["conversation"] for event in log}) != 1:
        raise ConversationError("MIXED_CONVERSATIONS")
    if [event["type"] == "moderation.opened" for event in log] != [True] + [False] * (len(log) - 1):
        raise ConversationError("INVALID_OPENING")
    return log


class _Room:
    """State of one room. Every handler returns the reason why its event has no effect, or ``None``."""

    def __init__(self, opening):
        data = opening["data"]
        self.owner = data["owner"]
        self.members = {self.owner: {"kind": "person", "role": "owner"}}
        self.work, self.stops, self.conflicts = {}, {}, {}
        if opening["actor"] != self.owner or any(self.join(self.owner, member) for member in data["members"]):
            raise ConversationError("INVALID_OPENING", "members")

    def role(self, actor):
        return self.members[actor]["role"]

    def join(self, actor, data):
        if actor != self.owner:
            return "owner_only"
        if data["member"] in self.members:
            return "member_exists"
        self.members[data["member"]] = {"kind": data["kind"], "role": data["role"]}
        return None

    def change_role(self, actor, data):
        if actor != self.owner:
            return "owner_only"
        if data["member"] not in self.members:
            return "unknown_member"
        if data["member"] == self.owner:
            return "owner_is_fixed"
        self.members[data["member"]]["role"] = data["role"]
        return None

    def assign(self, actor, data):
        if self.role(actor) not in ("owner", "moderator"):
            return "moderator_only"
        if data["work"] in self.work:
            return "work_exists"
        if any(work["request"] == data["request"] for work in self.work.values()):
            return "request_used"
        if data["to"] not in self.members or self.role(data["to"]) != "worker":
            return "not_a_worker"
        self.work[data["work"]] = {"request": data["request"], "to": data["to"], "outcome": None, "verdict": None,
                                   "verified_by": None, "cancelled": False, "evidence": []}
        return None

    def cancel(self, actor, data):
        if self.role(actor) not in ("owner", "moderator"):
            return "moderator_only"
        work = self.work.get(data["work"])
        if work is None or work["cancelled"] or work["outcome"]:
            return "work_not_open"
        work["cancelled"] = True
        return None

    def report(self, actor, data):
        """A stopped or cancelled worker still reports: something may have happened already."""
        work = self.work.get(data["work"])
        if work is None or work["to"] != actor:
            return "not_assigned"
        if work["outcome"]:
            return "already_reported"
        work["outcome"] = data["outcome"]
        work["evidence"].append(data["evidence"])
        return None

    def verify(self, actor, data):
        if self.role(actor) != "verifier":
            return "verifier_only"
        work = self.work.get(data["work"])
        if work is None or not work["outcome"]:
            return "nothing_to_verify"
        if work["to"] == actor:
            return "own_work"
        if work["verdict"]:
            return "already_verified"
        work["verdict"], work["verified_by"] = data["verdict"], actor
        work["evidence"].append(data["evidence"])
        return None

    def stop(self, actor, data):
        if data["stop"] in self.stops:
            return "stop_exists"
        if data["work"] is not None and data["work"] not in self.work:
            return "unknown_work"
        self.stops[data["stop"]] = {"work": data["work"], "by": actor, "reason": data["reason"], "lifted_by": None}
        return None

    def lift(self, actor, data):
        stop = self.stops.get(data["stop"])
        if stop is None or stop["lifted_by"]:
            return "stop_not_active"
        if self.members[actor]["kind"] != "person":
            return "person_only"
        if self.members[stop["by"]]["kind"] == "person" and actor not in (stop["by"], self.owner):
            return "not_your_stop"
        stop["lifted_by"] = actor
        return None

    def dispute(self, actor, data):
        if data["conflict"] in self.conflicts:
            return "conflict_exists"
        if data["work"] not in self.work:
            return "unknown_work"
        self.conflicts[data["conflict"]] = {"work": data["work"], "by": actor, "position": data["position"],
                                            "decision": None}
        return None

    def decide(self, actor, data):
        if actor != self.owner:
            return "owner_only"
        conflict = self.conflicts.get(data["conflict"])
        if conflict is None or conflict["decision"]:
            return "conflict_not_open"
        conflict["decision"] = data["decision"]
        if data["decision"] == "cancel":
            self.work[conflict["work"]]["cancelled"] = True
        return None

    def state(self, name):
        """The first matching state of one piece of work."""
        work = self.work[name]
        if work["verdict"]:
            return "confirmed" if work["verdict"] == "met" and work["outcome"] == "done" else "not_confirmed"
        if work["outcome"]:
            return "reported"
        if work["cancelled"]:
            return "cancelled"
        if any(stop["work"] in (None, name) and not stop["lifted_by"] for stop in self.stops.values()):
            return "stopped"
        if any(item["work"] == name and not item["decision"] for item in self.conflicts.values()):
            return "in_conflict"
        return "open"


_HANDLERS = {"member.joined": _Room.join, "role.changed": _Room.change_role, "work.assigned": _Room.assign,
             "work.cancelled": _Room.cancel, "work.reported": _Room.report, "work.verified": _Room.verify,
             "stop.raised": _Room.stop, "stop.lifted": _Room.lift, "conflict.raised": _Room.dispute,
             "conflict.decided": _Room.decide}


def _replay(events):
    log = _ordered(events)
    room, ignored = _Room(log[0]), []
    for event in log[1:]:
        reason = _HANDLERS[event["type"]](room, event["actor"], event["data"]) if event["actor"] in room.members \
            else "not_a_member"
        if reason:
            ignored.append({"id": event["id"], "reason": reason})
    return log, room, ignored


def view(events):
    """Rebuild the state of one room from its events, in any order."""
    log, room, ignored = _replay(events)
    return {"schema": VIEW, "conversation": log[0]["conversation"], "seq": log[-1]["seq"], "owner": room.owner,
            "members": [{"member": name, **member} for name, member in room.members.items()],
            "work": [{"work": name, "state": room.state(name), **{k: v for k, v in work.items() if k != "cancelled"}}
                     for name, work in room.work.items()],
            "stops": [{"stop": name, **stop} for name, stop in room.stops.items()],
            "conflicts": [{"conflict": name, **conflict} for name, conflict in room.conflicts.items()],
            "ignored": ignored}


def refusal(events, talk, heads, actor, work):
    """The first reason why ``actor`` must not start ``work`` now, or ``None``.

    ``events`` is the moderation log and ``talk`` the conversation log as the actor received them.
    ``heads`` are the last ``seq`` of both, asked from their writers just before the action.
    """
    try:
        log, room, _ = _replay(events)
        said = conversation.view(talk)
    except ConversationError as error:
        if error.code == "INCOMPLETE_LOG":
            return "log_incomplete"
        raise
    if log[-1]["seq"] < heads[0] or said["seq"] < heads[1]:
        return "log_incomplete"
    if (log[0]["conversation"], room.owner) != (said["conversation"], said["owner"]):
        raise ConversationError("OTHER_CONVERSATION")
    if work not in room.work or room.work[work]["to"] != actor:
        return "not_assigned"
    if room.role(actor) != "worker":
        return "not_a_worker"
    if (state := room.state(work)) != "open":
        return state
    consent = next((item for item in said["consents"] if item["request"] == room.work[work]["request"]), None)
    if consent is None:
        return "no_consent_request"
    if consent["state"] != "granted":
        return f"consent_{consent['state']}"
    if not any(room.members.get(name, {}).get("kind") == "person" for name in consent["granted_by"]):
        return "no_person_agreed"
    return None
