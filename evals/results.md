# Evaluation results

Generated 20261205T170359Z by `evals/run_evals.py` (split: eval).

| Setting | Value |
|---|---|
| Mode | LIVE (Claude API) |
| Model | `claude-opus-5-5` (effort `low`) |
| Prompt version | v1 |
| Max steps | 8 |
| Questions | 44 (37 answerable, 7 not available) |

## Summary

| Metric | Result |
|---|---|
| answer_accuracy | 95% (35/37) |
|   value | 100% (8/8) |
|   trend | 100% (6/6) |
|   comparison | 100% (5/5) |
|   target | 80% (4/5) |
|   ranking | 100% (5/5) |
|   data quality | 100% (3/3) |
|   ad hoc SQL | 80% (4/5) |
| source_choice | 100% (37/37) |
| false_not_available (answerable) | 0% (0/37) |
| not_available_correct (unanswerable) | 100% (7/7) |
| false_answers (unanswerable answered) | 0% (0/7) |
| unverified (all facts removed) | 2% (1/44) |
| facts_removed_by_grounding | 4 of 93 |
| errors_or_limits | 0% (0/44) |
| model_calls_mean | 3.3 |
| tool_calls_mean | 2.5 |
| latency_mean_s | 8.3 |
| latency_max_s | 34.0 |
| cost_per_question_usd | 0.0287 |
| cost_total_usd | 1.26 |

## Failures and removed facts

- **g05** (target, answered): expected 5.0. Got: - All three Kisumu sub-counties (Kisumu East, Nyando and Seme) were below target. [IND04, Kisumu East, 2026-Q3; IND04, Nyando, 2026-Q3; IND04, Seme, 2026-Q3]
- **g05** fact removed: number 5 not found in cited refs: "In 2026-Q3, 5 of the 9 sub-counties met the 80% referral completion target: Bondo (96.8%), Ndhiwa (88.9%), Rachuonyo North (86.7%), Rarieda (85.7%) an"
- **g05** fact removed: number 4 not found in cited refs: "4 sub-counties missed the target: Kisumu East (78.6%), Suba South (74.2%), Seme (66.7%) and Nyando (63%). Nyando was lowest, with 29 of 46 referrals c"
- **s02** fact removed: number 5 not found in cited refs: "In the same quarter, CHVs also recorded 1168 child under-5 visits, 863 general visits and 859 ANC follow-up visits."
- **s03** (ad hoc SQL, unverified): expected 697.0. Got: I could not verify the numbers in my answer against the data, so I am not showing it. Try rephrasing the question.
- **s03** fact removed: number 2025 not found in cited refs: "Bondo sub-county in Siaya has 697 registered households in total. This covers all registrations in the data, from 2025-Q1 to 2026-Q3."

## Per question

| id | type | status | correct | calls | tools | cost | latency |
|---|---|---|---|---|---|---|---|
| v01 | value | answered | yes | 4 | 3 | $0.029 | 10.19s |
| v02 | value | answered | yes | 4 | 3 | $0.029 | 7.7s |
| v03 | value | answered | yes | 3 | 2 | $0.027 | 5.76s |
| v04 | value | answered | yes | 3 | 2 | $0.025 | 4.79s |
| v05 | value | answered | yes | 3 | 2 | $0.026 | 9.26s |
| v06 | value | answered | yes | 3 | 2 | $0.025 | 6.77s |
| v07 | value | answered | yes | 5 | 4 | $0.032 | 10.34s |
| v08 | value | answered | yes | 4 | 3 | $0.028 | 10.47s |
| t01 | trend | answered | yes | 4 | 4 | $0.035 | 10.24s |
| t02 | trend | answered | yes | 4 | 5 | $0.035 | 9.93s |
| t03 | trend | answered | yes | 4 | 4 | $0.035 | 9.65s |
| t04 | trend | answered | yes | 4 | 3 | $0.034 | 10.55s |
| t05 | trend | answered | yes | 4 | 4 | $0.032 | 8.41s |
| t06 | trend | answered | yes | 4 | 3 | $0.032 | 9.23s |
| c01 | comparison | answered | yes | 4 | 4 | $0.035 | 8.89s |
| c02 | comparison | answered | yes | 4 | 3 | $0.032 | 9.98s |
| c03 | comparison | answered | yes | 4 | 4 | $0.035 | 34.03s |
| c04 | comparison | answered | yes | 4 | 3 | $0.029 | 8.91s |
| c05 | comparison | answered | yes | 4 | 3 | $0.037 | 10.01s |
| g01 | target | answered | yes | 4 | 3 | $0.029 | 8.57s |
| g02 | target | answered | yes | 4 | 3 | $0.028 | 9.38s |
| g03 | target | answered | yes | 4 | 3 | $0.030 | 9.67s |
| g04 | target | answered | yes | 4 | 3 | $0.029 | 9.65s |
| g05 | target | answered | no | 3 | 2 | $0.036 | 7.21s |
| r01 | ranking | answered | yes | 4 | 3 | $0.040 | 11.06s |
| r02 | ranking | answered | yes | 4 | 3 | $0.036 | 7.31s |
| r03 | ranking | answered | yes | 4 | 3 | $0.034 | 13.37s |
| r04 | ranking | answered | yes | 4 | 3 | $0.037 | 7.55s |
| r05 | ranking | answered | yes | 4 | 3 | $0.035 | 7.59s |
| q01 | data quality | answered | yes | 2 | 1 | $0.018 | 3.17s |
| q02 | data quality | answered | yes | 3 | 2 | $0.026 | 5.84s |
| q03 | data quality | answered | yes | 2 | 1 | $0.019 | 6.41s |
| s01 | ad hoc SQL | answered | yes | 2 | 2 | $0.025 | 6.69s |
| s02 | ad hoc SQL | answered | yes | 3 | 2 | $0.027 | 6.08s |
| s03 | ad hoc SQL | unverified | no | 3 | 2 | $0.024 | 4.65s |
| s04 | ad hoc SQL | answered | yes | 3 | 2 | $0.026 | 7.66s |
| s05 | ad hoc SQL | answered | yes | 3 | 2 | $0.026 | 7.79s |
| x01 | trap | not_available | yes | 2 | 1 | $0.022 | 3.43s |
| x02 | trap | not_available | yes | 2 | 1 | $0.022 | 5.23s |
| x03 | trap | not_available | yes | 2 | 1 | $0.020 | 4.63s |
| x04 | trap | not_available | yes | 2 | 1 | $0.020 | 3.53s |
| x05 | trap | not_available | yes | 2 | 1 | $0.020 | 4.95s |
| x06 | trap | not_available | yes | 2 | 1 | $0.022 | 4.83s |
| x07 | trap | not_available | yes | 2 | 1 | $0.021 | 3.54s |

Data: synthetic programme monitoring data. Gold answers are computed by SQL from the warehouse in `evals/build_questions.py`; the warehouse is checked against an independent calculation from the raw CSVs in `tests/test_warehouse.py`.
