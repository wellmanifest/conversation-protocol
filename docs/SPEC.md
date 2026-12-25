# Conversation event log

Status: experimental. The reference implementation is `standard/reference.py`.

A conversation is a list of events. Participants do not have to be present at the same
time. `view` rebuilds the same state from the same events, in whatever order they arrive.

## 1. Events

Every event has `id`, `conversation`, `seq`, `at` (UTC), `actor`, `type` and `data`. The log
writer gives `seq` without gaps, starting at 1. An exact repetition has no effect. Two
different events with one `id` or one `seq`, or a missing `seq`, make the log invalid.

| Type | Who | Effect |
| --- | --- | --- |
| `conversation.opened` | owner | Sets the owner and the participants |
| `topic.proposed` | anyone | Puts a new idea in `next` |
| `topic.promoted` | owner | Moves a topic from `next` to `active` |
| `topic.corrected` | anyone | Changes the text of an active topic and raises its revision |
| `topic.closed` | owner | Closes an active topic and names the evidence |
| `consent.requested` | anyone | Asks named participants about one action |
| `consent.answered` | a person asked | Records `granted` or `refused` |
| `consent.decided` | owner | Settles a conflict |

"Anyone" means any participant.

## 2. Topics

- A new idea never changes the active scope. Only the owner promotes it.
- A correction names the revision it was written for. If the topic has changed since, the
  correction is ignored as `stale_revision`; its author reads the new text first.
- An event without effect stays in `ignored` with a reason. Nothing disappears silently.

## 3. Consent

Consent covers one action on one revision of an active topic. The first matching row wins:

| State | Rule |
| --- | --- |
| `outdated` | The topic was corrected or closed after the request |
| `refused` | The request is `personal` and someone refused |
| `pending` | Someone has not answered |
| `granted`, `refused` | Everyone gave the same answer |
| owner's decision | The answers differ and the owner has decided |
| `conflict` | The answers differ |

- Missing consent is not consent. Only `granted` permits the action.
- The owner cannot answer for a person who is silent, and cannot decide before everyone
  has answered.
- `personal` marks an action on a person's own data, such as a recording. The owner cannot
  override that refusal.
- An answer can be changed. This removes an earlier decision of the owner.

## 4. Limits

- The log does not prove who wrote an event. The writer must authenticate `actor`.
- A view is data. It starts no work, and `granted` gives no technical permission.
- Tasks stay in Planfile. The log does not replace it.
- The JSON Schema checks one event. Sequence, roles and revisions are checked by the
  reference implementation, which does not check that a date exists in the calendar.
