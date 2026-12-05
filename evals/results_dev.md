# Evaluation results

Generated 20261205T164628Z by `evals/run_evals.py` (split: dev).

| Setting | Value |
|---|---|
| Mode | LIVE (Claude API) |
| Model | `claude-opus-5-5` (effort `low`) |
| Prompt version | v1 |
| Max steps | 8 |
| Questions | 8 (6 answerable, 2 not available) |

## Summary

| Metric | Result |
|---|---|
| answer_accuracy | 100% (6/6) |
|   value | 100% (1/1) |
|   trend | 100% (1/1) |
|   ranking | 100% (1/1) |
|   target | 100% (1/1) |
|   ad hoc SQL | 100% (1/1) |
|   data quality | 100% (1/1) |
| source_choice | 100% (6/6) |
| false_not_available (answerable) | 0% (0/6) |
| not_available_correct (unanswerable) | 100% (2/2) |
| false_answers (unanswerable answered) | 0% (0/2) |
| unverified (all facts removed) | 0% (0/8) |
| facts_removed_by_grounding | 0 of 14 |
| errors_or_limits | 0% (0/8) |
| model_calls_mean | 3.1 |
| tool_calls_mean | 2.2 |
| latency_mean_s | 7.0 |
| latency_max_s | 9.0 |
| cost_per_question_usd | 0.0105 |
| cost_total_usd | 0.08 |

## Failures and removed facts

- None.

## Per question

| id | type | status | correct | calls | tools | cost | latency |
|---|---|---|---|---|---|---|---|
| d01 | value | answered | yes | 4 | 3 | $0.011 | 7.07s |
| d02 | trend | answered | yes | 4 | 4 | $0.014 | 9.03s |
| d03 | ranking | answered | yes | 3 | 2 | $0.013 | 8.71s |
| d04 | target | answered | yes | 4 | 3 | $0.011 | 6.75s |
| d05 | ad hoc SQL | answered | yes | 3 | 2 | $0.011 | 7.48s |
| d06 | data quality | answered | yes | 2 | 1 | $0.006 | 4.98s |
| d07 | trap | not_available | yes | 3 | 2 | $0.011 | 6.03s |
| d08 | trap | not_available | yes | 2 | 1 | $0.005 | 5.66s |

Data: synthetic programme monitoring data. Gold answers are computed by SQL from the warehouse in `evals/build_questions.py`; the warehouse is checked against an independent calculation from the raw CSVs in `tests/test_warehouse.py`.
