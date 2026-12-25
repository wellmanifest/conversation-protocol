# Moderation of people and agents

Status: experimental. The reference implementation is `standard/moderation.py`.

People and agents work in one room. Anyone can stop the work, only people can let it go on, and
the owner decides conflicts. The room has its own log beside the
[conversation log](SPEC.md), which holds the topics and the consent.

## 1. Roles

| Role | May |
| --- | --- |
| `owner` | Add members, change roles, assign and cancel work, decide conflicts, lift any stop |
| `moderator` | Assign and cancel work |
| `worker` | Do the work assigned to it and report the result |
| `verifier` | Verify the work of others |
| `participant` | Nothing more than every member |

Every member may raise a stop or a conflict. There is one owner, always a person. Every other
role can belong to a person or an agent. An agent that moderates cannot give consent for others,
decide a conflict or lift a stop.

## 2. Work

`work.assigned` names a worker and one consent request. A request serves one piece of work,
because consent covers one action. The first matching row gives the state:

| State | Rule |
| --- | --- |
| `confirmed` | Reported as `done`, and the verifier says `met` |
| `not_confirmed` | Any other verified result |
| `reported` | The worker reported `done`, `failed` or `unknown` |
| `cancelled` | Cancelled by a moderator or the owner, or by the decision of a conflict |
| `stopped` | A stop for this work, or for everything, is active |
| `in_conflict` | A conflict waits for the owner |
| `open` | None of these |

Nobody verifies their own work, even after a change of role.

## 3. Stop

- A stop concerns one piece of work, or everything when `work` is `null`.
- Only a person lifts a stop. A stop raised by a person is lifted by that person or the owner.
- Several stops are independent: each one must be lifted. The decision of a conflict lifts none.
- A worker that is already acting stops at the next safe point and reports. If it does not know
  what happened, it reports `unknown`. A report is accepted after a stop or a cancellation too.

## 4. Conflict

A conflict names the work and a position. The work waits until the owner decides `continue` or
`cancel`. Votes do not count, so three agents cannot outvote a person.

## 5. Before the action

The worker calls `refusal` just before it acts. It answers with the first reason:

| Reason | Rule |
| --- | --- |
| `log_incomplete` | An event of either log is missing |
| `not_assigned`, `not_a_worker` | The work belongs to somebody else, or the role changed |
| A state from section 2 | The work is not `open` |
| `no_consent_request`, `consent_…` | The consent is not `granted` |
| `no_person_agreed` | Only agents agreed |

Without a reason the work may start here. That is not a technical permission: the executor
applies its own authorization as well.

## 6. On URI Bus

Each event is sent on [URI Bus](https://github.com/uritime/uribus) under its `type`. The bus can
repeat an event or lose it for one reader. Repetition has no effect. For a loss, the worker asks
the writers for the last `seq` of both logs (`heads`) just before it acts. A lost stop therefore
blocks the work instead of passing unnoticed.

The writer keeps an event until it is delivered. The gesture log in
[gesture-control](https://github.com/wellmanifest/gesture-control/blob/main/docs/BUS.md) shows
one way to do this.

## 7. Limits

- A stop that is written after the check does not reach an action that has begun. Keep one action
  short.
- The log authenticates nobody. Its writer must check `actor`, and `kind` is a statement of the
  owner.
- The writer gives `seq` and answers for `heads`. If it does not answer, do not act.
- The example is synthetic: 2 people and 3 agents, with no real agent behind them.
