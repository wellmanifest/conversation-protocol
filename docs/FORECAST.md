# Forecasts and calibration

Status: experimental. The reference implementation is `standard/forecast.py`.

A forecast says how long a piece of work will take. It is written before the work starts and
never changed. What happened is a separate record. Comparing the two shows how far the next
forecast can be trusted.

## 1. Times

| Point | Meaning |
| --- | --- |
| `accepted` | The request was accepted |
| `issued` | The forecast was written |
| `started` | The work began |
| `finished` | The result was ready |
| `delivered` | The recipient had the result |

A forecast names its span: `from` is `accepted`, `issued` or `started`, and `to` is `finished`
or `delivered`. Times over different spans are never compared.

## 2. Forecast

- `seconds` has `low`, `middle` and `high`. The range is meant to hold in 8 of 10 cases.
- `seconds: null` means that no estimate is possible. Then `unknown` must say why.
- `known` and `unknown` list what the author knew at that moment.
- `basis` lists the earlier subjects that the numbers come from. An empty list means judgement.
- `subject` has one forecast. To estimate again during the work, make the remaining part a new
  subject.

`estimate` gives the numbers from history: completed work of the same `cohort` and span whose
outcome was recorded by the time of the forecast. It needs 9 cases, because the range is taken
from the 10% and 90% ranks. With fewer cases the answer is `null`. Of a longer history it uses
the 100 cases recorded last.

`check_basis` repeats this calculation. A forecast that uses later data is refused.

## 3. Outcome

An outcome names the forecast by its digest, so a changed forecast no longer matches. A point
that nobody observed is `null`, never zero or a guess. `result` is separate from time: fast work
can fail.

`compare` gives the first matching state:

| State | Rule | In the calibration |
| --- | --- | --- |
| `unproven` | The start was not observed | no |
| `late` | The forecast was written after the start | no |
| `not_completed` | The work failed or was abandoned | no |
| `unmeasured` | An end of the span was not observed | no |
| `no_estimate` | `seconds` is `null` | no |
| `below`, `inside`, `above` | The time against the range | yes |

`deviation_seconds` is the observed time minus `middle`. A forecast written after the end of an
`issued` span measures nothing.

## 4. Calibration

`calibrate` summarizes one cohort and span at one moment. It counts every state, including
`open` forecasts without an outcome, so work left out of the result stays visible. `state` is
`insufficient` below 9 measured cases, and a consumer must not use the result then.

For a good forecast about 8 of 10 measured cases are `inside`. Many `above` cases mean that the
estimates are too short.

## 5. Limits

- The records do not prove when they were written. The store must set `issued_at` and
  `recorded_at` itself and must not allow changes.
- Whether work in one `cohort` is comparable is a decision of its author.
- Unfinished work is not in the time distribution. If hard work is often abandoned, the
  estimates are too short; look at `not_completed` and `open`.
- With 9 cases the share of `inside` is still rough.
- A calibration is data and starts no work. The reactor has a
  [reader](https://github.com/uritime/urireactor/blob/main/docs/CALIBRATION_READBACK.md) for one
  pinned record. Nothing collects calibrations for it yet.
- The JSON Schemas check the shape. The order of times, the order of `seconds` and dates in the
  calendar are checked by the reference implementation.
