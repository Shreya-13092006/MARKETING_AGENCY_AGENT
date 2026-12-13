# Usage report

- Run: `final-rules-votes` (rules_only, model `None`), 500 cases, 6.2 s wall time
- Created: 2026-12-13T06:01:52+00:00
- Total model cost: **$0.0000** (OpenAI list prices from config.yaml)
- Case statuses: {'rules_only': 500}

No model calls were made in this run (deterministic rules-only planner).

Offline creative runs (`extract-creatives`): 6, total $0.1874.

| Run | Calls | USD | By purpose |
|---|---|---|---|
| creative-20261212T234232Z | 0 | 0.0000 | - |
| creative-20261212T234746Z | 8 | 0.0027 | creative_facts 2 ($0.0013), creative_judge 6 ($0.0014) |
| creative-20261212T235627Z | 2 | 0.0008 | creative_judge 2 ($0.0008) |
| creative-20261213T010816Z | 158 | 0.0624 | creative_facts 61 ($0.0343), creative_judge 77 ($0.0227), creative_label 20 ($0.0054) |
| creative-20261213T011835Z | 77 | 0.0245 | creative_judge 77 ($0.0245) |
| creative-20261213T055137Z | 244 | 0.0970 | creative_judge 231 ($0.0534), creative_judge_split 9 ($0.0262), creative_mirror 4 ($0.0174) |

Lifetime model spend from `budget_ledger.json`: **$0.1874** (cap $15).
