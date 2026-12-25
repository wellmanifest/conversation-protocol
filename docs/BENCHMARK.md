# Collaboration benchmark

Status: experimental. The reference implementation is `standard/benchmark.py`. **No model has
been run.** The example is synthetic and says nothing about any model or method.

The question: does structure help a model to notice what is missing in a request? Three arms get
the same cases:

| Arm | Instruction |
| --- | --- |
| `unstructured` | The request only |
| `urg` | Name the gaps as [URG](https://github.com/wellmanifest/urg) does |
| `urg_triz` | The same, and resolve contradictions with [TRIZ](https://github.com/wellmanifest/triz) |

## 1. Records

| Record | Written by | Content |
| --- | --- | --- |
| `study` | Author, before the first run | Model, environment, harness, limits, digests of all other inputs |
| `key` | Author | The real gaps of a case and its acceptance criteria |
| `assignment` | Runner, before the first run | Which label is which case, repetition and arm |
| `trial` | Runner | Time, tokens, cost and the claimed gaps under a label |
| `judgement` | Judge | Which claim names which real gap, and whether the work was accepted |
| `score` | `score` | The comparison |

The study is sealed first. It holds the digests of the keys, the instructions and the assignment,
so none of them can change after a result is known. Model, limits and environment are the same
for all arms. Every case runs in every arm.

## 2. Blind judgement

The judge gets the trial and the key, not the assignment. A label does not show the arm. The salt
in the assignment stops the judge from finding it by trying all combinations. The runner cannot
be the judge, and the caller of `score` names the judges it accepts.

The runner must not see the keys. Cases marked `holdout` are scored apart: use them once, and
never to improve an instruction.

## 3. Which trials count

| State | Rule |
| --- | --- |
| `missing` | Planned, but there is no trial |
| `other_model` | Another model answered, or nobody knows which one |
| `over_limit` | More time, tokens or cost than allowed |
| `not_judged` | No judgement by an accepted judge |
| `counted` | Everything else, also a run that stopped early (`stopped`) |

The score is `not_run`, `incomplete` or `complete`. Do not compare arms of an incomplete score:
the missing trials may be the difficult ones.

## 4. Metrics

| Metric | Value |
| --- | --- |
| `recall` | Real gaps found / real gaps |
| `precision` | Real gaps found / (found + invented) |
| `invented` | Claims that are not in the key, for each trial |
| `duplicates` | Repeated claims of one gap, for each trial |
| `test_coverage` | Criteria with a passing test / criteria |
| `accepted_first` | Share accepted without a correction |
| `rework`, `clarifications` | Number for each trial |
| `seconds`, `tokens`, `cost_micro_usd` | Average for each trial |

Every metric has `value`, `part`, `whole` and `unknown`, the number of trials without this
observation. An unobserved value is `null`, never zero. There is no total and no winner.

## 5. Archive

`to_uribench` turns a judged trial into a record and binding of
[uribench](https://github.com/wellmanifest/uribench), so there is no second archive. The arm is
the `paradigm`; the conditions of all arms are equal. `quality_score` stays `null`, because these
metrics have no single number. Uribench therefore keeps the record but does not rank it.

## 6. Limits

- The digests show that a record changed, not who wrote it or when.
- An answer can show its arm by its style. Give the judge only the list of claims.
- With few cases a difference between arms can be chance. The score computes no significance.
- The author of the cases should not be the author of the instructions.
- Still needed for a real comparison: an independent set of cases, a runner, and the owner's
  consent to the cost.
