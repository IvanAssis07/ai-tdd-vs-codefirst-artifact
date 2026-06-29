# Artifact — AI-TDD vs. Code-First (VEM 2026 submission)

This repository is the supplementary artifact for the paper "Test-Driven
Development in the AI Era", submitted to VEM 2026. It contains the domain
specification, the 27 specification units used as input, the four
persona skills, and the final snapshots of the two experimental conditions
(AI-TDD and Code-First) evaluated in the paper.

## Structure

- `domain_spec/` — full domain specification of the e-commerce pricing
  engine used as the object of study.
- `specification_units/` — the 27 specification units (`US-01.md`...`US-27.md`),
  each with a capability title, domain references, behavior description,
  testable acceptance criteria, and explicit out-of-scope notes. Identical
  input was given to both conditions, in the same fixed order.
- `skills/` — the four role-based prompt personas, as reusable skill
  definitions: `architect`, `test-writer`, `implementer` (AI-TDD), and
  `code-first` (baseline).
- `ai-tdd/` — final snapshot of the AI-TDD condition: `architecture.md`
  (shared skeleton), `src/`, `tests/`, the metric-collection scripts
  (`metrics/`, `scripts/`), and the raw per-criterion Fail-to-Pass logs and
  per-unit time logs (`log/`).
- `code-first/` — final snapshot of the Code-First baseline, same layout
  (without the Fail-to-Pass scripts/logs, which do not apply to this
  condition by design).

## Reproducing the metrics reported in the paper

Inside `ai-tdd/` or `code-first/`:

```
pip install -r requirements.txt
python metrics/collect.py      # cyclomatic complexity, coverage, mutation score
python metrics/summarize_time.py
```

Inside `ai-tdd/` only:

```
python metrics/summarize_ftp.py   # Fail-to-Pass rate
```

## Note on the logs

`ai-tdd/log/US-*_criterion-*.json` are the raw pre/post Fail-to-Pass
records (captured `pytest` output) for each acceptance criterion. Absolute
filesystem paths in the captured output were replaced with `/repo` to
preserve double-blind anonymity during review; no other content was
altered.
