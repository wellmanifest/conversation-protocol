# wellmanifest/conversation-protocol

Rules for cooperation between people and agents: topics, revisions, consent, moderation and forecasts.

Status: experimental. Three parts have schemas, a reference implementation and tests:

- the [event log](docs/SPEC.md) for topics, corrections and consent,
- [forecasts and calibration](docs/FORECAST.md),
- the [collaboration benchmark](docs/BENCHMARK.md); no model has been run.

Moderation roles are not defined yet.

It does not replace Planfile or the executors. Missing consent is not consent.

- Scope: `scope://github.com/wellmanifest/conversation-protocol`
- Tasks: [TODO.md](TODO.md)

```bash
python3 -m unittest discover -s tests
```
