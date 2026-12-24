# TODO

Tasks from the Scope Ecosystem r6.1 register. The live status is in the local Planfile;
each ticket carries the identifier given here.

## cp-01: Zdefiniuj asynchroniczny protokół rozmowy wieloosobowej z kolejkami tematów i rewizją.

- [ ] Acceptance: Dwie osoby i grupa; nowe pomysły do next backlog, korekta do aktywnego scope; konflikt zgody wymaga właściciela, brak zgody nie jest zgodą.
- Priority: P1
- Depends on: none

## cp-03: Prognoza z historii i feedback: znane/nieznane, estymacja, rozkład czasu.

- [ ] Acceptance: Zapis przed wykonaniem, rzeczywisty czas, odchylenie i porównywalna kohorta; nie doklejaj danych przyszłych do prognozy; reaktor odczytuje kalibrację.
- Priority: P1
- Depends on: none

## cp-02: Benchmark współpracy i modeli: A bez struktury B URG C URG+TRIZ.

- [ ] Acceptance: Ten sam niezależny zestaw, pin model/harness/prompt, limit czasu/token/koszt; recall, precision, invented gaps, duplicate, test coverage, rework, clarification count, first-pass acceptance; no-model scorer i ślepa ocena; real model runs NOT_RUN.
- Priority: P1
- Depends on: `wellmanifest/conversation-protocol/cp-01`, `wellmanifest/uribench/benchmark-binding-01`

## cp-04: Protokół moderacji ludzi i agentów

- [ ] Acceptance: 2 osoby plus 3 agentów, role/stop/konflikt/URI Bus
- Priority: P2
- Depends on: `wellmanifest/conversation-protocol/cp-01`, `wellmanifest/urg/urg-03`
