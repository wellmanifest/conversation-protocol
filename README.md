# wellmanifest/conversation-protocol

Rules for cooperation between people and agents: topics, revisions, consent, moderation and forecasts.

Status: experimental. Four parts have schemas, a reference implementation and tests:

- the [event log](docs/SPEC.md) for topics, corrections and consent,
- [forecasts and calibration](docs/FORECAST.md),
- the [collaboration benchmark](docs/BENCHMARK.md); no model has been run,
- [moderation](docs/MODERATION.md): roles, stop and conflict between people and agents.

The examples are synthetic. No program uses these contracts yet.

It does not replace Planfile or the executors. Missing consent is not consent.

- Scope: `scope://github.com/wellmanifest/conversation-protocol`
- Documentation: [docs/README.md](docs/README.md)
- Tasks: [TODO.md](TODO.md)

The URI Bus test needs `pip install uribus`; without it the test is skipped.

```bash
python3 -m unittest discover -s tests
```
