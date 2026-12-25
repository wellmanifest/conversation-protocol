"""Reference implementation of the conversation event log (docs/SPEC.md)."""

import re

SCHEMA = "wellmanifest.conversation/event/v1alpha1"
VIEW = "wellmanifest.conversation/view/v1alpha1"
_URI = re.compile(r"[a-z][a-z0-9+.-]*:[!#-;=?-Z_a-z~]{1,300}")
_AT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_SLUG = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?")
_FIELDS = {"schema", "id", "conversation", "seq", "at", "actor", "type", "data"}
_DATA = {
    "conversation.opened": {"owner": "uri", "participants": "uris"},
    "topic.proposed": {"topic": "slug", "text": "text"},
    "topic.promoted": {"topic": "slug"},
    "topic.corrected": {"topic": "slug", "text": "text", "revision": "count"},
    "topic.closed": {"topic": "slug", "revision": "count", "evidence": "uri"},
    "consent.requested": {"request": "slug", "topic": "slug", "revision": "count",
                          "action": "text", "personal": "bool", "from": "uris"},
    "consent.answered": {"request": "slug", "answer": "answer"},
    "consent.decided": {"request": "slug", "answer": "answer"},
}


class ConversationError(ValueError):
    """The log is malformed. ``code`` is stable."""

    def __init__(self, code, detail=""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


def _is(kind, value):
    if kind == "uri":
        return isinstance(value, str) and bool(_URI.fullmatch(value))
    if kind == "uris":
        return (isinstance(value, list) and 1 <= len(value) <= 100
                and all(_is("uri", v) for v in value) and len(set(value)) == len(value))
    if kind == "slug":
        return isinstance(value, str) and bool(_SLUG.fullmatch(value))
    if kind == "text":
        return isinstance(value, str) and 1 <= len(value) <= 2000 and bool(value.strip())
    if kind == "count":
        return type(value) is int and value >= 1
    if kind == "bool":
        return type(value) is bool
    return isinstance(value, str) and value in ("granted", "refused")


def validate(event):
    """Refuse an event that does not have the exact closed shape."""
    if not isinstance(event, dict) or set(event) != _FIELDS or event["schema"] != SCHEMA:
        raise ConversationError("INVALID_EVENT", "fields")
    shape = _DATA.get(event["type"]) if isinstance(event["type"], str) else None
    if shape is None:
        raise ConversationError("INVALID_EVENT", "type")
    for field, kind in (("id", "uri"), ("conversation", "uri"), ("actor", "uri"), ("seq", "count")):
        if not _is(kind, event[field]):
            raise ConversationError("INVALID_EVENT", field)
    if not isinstance(event["at"], str) or not _AT.fullmatch(event["at"]):
        raise ConversationError("INVALID_EVENT", "at")
    data = event["data"]
    if not isinstance(data, dict) or set(data) != set(shape):
        raise ConversationError("INVALID_EVENT", "data")
    for field, kind in shape.items():
        if not _is(kind, data[field]):
            raise ConversationError("INVALID_EVENT", f"data.{field}")


def _ordered(events):
    """Drop exact repetitions and require one complete sequence from 1."""
    by_seq, ids = {}, {}
    for event in events:
        validate(event)
        if by_seq.setdefault(event["seq"], event) != event or ids.setdefault(event["id"], event) != event:
            raise ConversationError("CONFLICTING_EVENT", event["id"])
    log = [by_seq[seq] for seq in sorted(by_seq)]
    if not log or [e["seq"] for e in log] != list(range(1, len(log) + 1)):
        raise ConversationError("INCOMPLETE_LOG")
    if len({e["conversation"] for e in log}) != 1:
        raise ConversationError("MIXED_CONVERSATIONS")
    if [e["type"] == "conversation.opened" for e in log] != [True] + [False] * (len(log) - 1):
        raise ConversationError("INVALID_OPENING")
    return log


def _apply(event, owner, people, topics, requests):
    """Apply one event, or return the reason why it has no effect."""
    kind, data, actor = event["type"], event["data"], event["actor"]
    if actor not in people:
        return "not_a_participant"
    if kind in ("topic.promoted", "topic.closed", "consent.decided") and actor != owner:
        return "owner_only"
    if kind == "topic.proposed":
        if data["topic"] in topics:
            return "topic_exists"
        topics[data["topic"]] = {"text": data["text"], "revision": 1, "queue": "next",
                                 "proposed_by": actor, "evidence": None}
        return None
    if kind in ("consent.answered", "consent.decided"):
        request = requests.get(data["request"])
        if request is None:
            return "unknown_request"
        if topics[request["topic"]]["queue"] != "active":
            return "topic_not_active"
        if topics[request["topic"]]["revision"] != request["revision"]:
            return "stale_revision"
        if kind == "consent.answered":
            if actor not in request["from"]:
                return "not_asked"
            request["answers"][actor] = data["answer"]
            request["decision"] = None
            return None
        if _state(request, 0) != "conflict":
            return "no_conflict"
        request["decision"] = data["answer"]
        return None
    topic = topics.get(data["topic"])
    if topic is None:
        return "unknown_topic"
    if kind == "topic.promoted":
        if topic["queue"] != "next":
            return "topic_not_in_next"
        topic["queue"] = "active"
        return None
    if topic["queue"] != "active":
        return "topic_not_active"
    if data["revision"] != topic["revision"]:
        return "stale_revision"
    if kind == "topic.corrected":
        topic["text"], topic["revision"] = data["text"], topic["revision"] + 1
    elif kind == "topic.closed":
        topic["queue"], topic["evidence"] = "closed", data["evidence"]
    else:
        if data["request"] in requests:
            return "request_exists"
        if not set(data["from"]) <= people:
            return "not_a_participant"
        requests[data["request"]] = {**{k: data[k] for k in ("topic", "revision", "action", "personal")},
                                     "from": sorted(data["from"]), "answers": {}, "decision": None}
    return None


def _current(topic):
    """The revision consent can still apply to; -1 when the topic is closed."""
    return topic["revision"] if topic["queue"] == "active" else -1


def _state(request, current):
    if current and request["revision"] != current:
        return "outdated"
    answers = set(request["answers"].values())
    if request["personal"] and "refused" in answers:
        return "refused"
    if len(request["answers"]) < len(request["from"]):
        return "pending"
    if len(answers) == 1:
        return answers.pop()
    return request["decision"] or "conflict"


def view(events):
    """Rebuild the state of one conversation from its events, in any order."""
    log = _ordered(events)
    opening = log[0]["data"]
    owner, people = opening["owner"], set(opening["participants"])
    if owner not in people or log[0]["actor"] != owner:
        raise ConversationError("INVALID_OPENING", "owner")
    topics, requests, ignored = {}, {}, []
    for event in log[1:]:
        reason = _apply(event, owner, people, topics, requests)
        if reason:
            ignored.append({"id": event["id"], "reason": reason})
    return {
        "schema": VIEW, "conversation": log[0]["conversation"], "seq": log[-1]["seq"],
        "owner": owner, "participants": sorted(people),
        "topics": [{"topic": name, **topic} for name, topic in topics.items()],
        "consents": [{"request": name, **{k: v for k, v in r.items() if k != "answers"},
                      "granted_by": sorted(a for a, v in r["answers"].items() if v == "granted"),
                      "refused_by": sorted(a for a, v in r["answers"].items() if v == "refused"),
                      "missing": sorted(set(r["from"]) - set(r["answers"])),
                      "state": _state(r, _current(topics[r["topic"]]))}
                     for name, r in requests.items()],
        "ignored": ignored,
    }
