# Campaign allocation agent

Answers each request in `dataset/marketing_requests.csv` with one row of `output.csv`: allocations, metrics, comparisons, creative recommendations, evidence and rationale. The design follows `ARCHITECTURE_PLAN.md`.

## Setup

```bash
python3 -m pip install -r code/requirements.txt
cp code/.env.example code/.env      # then put your own key in code/.env; never commit it
```

- ffmpeg/ffprobe on `PATH` are needed only for video frame extraction.
- Python 3.11 or newer.

## Run (from the repository root)

```bash
python3 code/main.py                                # agent run on the 500 scored requests -> ./output.csv
python3 code/main.py run --rules-only               # deterministic planner, no model calls
python3 code/main.py run --dry-run                  # cost estimate only
python3 code/main.py run --split sample --no-publish  # the 37 public samples
python3 code/main.py extract-creatives --dry-run    # offline creative facts and rule verdicts (cached)
python3 code/evaluation/main.py --run-dir code/runs/<run_id>   # evaluation.md + usage_report.md
```

- Each run writes `code/runs/<run_id>/` with `output.csv`, `traces/<case>.jsonl`, `manifest.json` and `calls.jsonl` (one line per model call).
- A full scored run also copies `output.csv` to the repository root.
- If `OPENAI_API_KEY` is missing, the run falls back to rules-only.
- Models: `gpt-6-luna` for every role; `gpt-6.1-terra` only through the cascade (off until Step 17b).
- Spend guards (`budget` in `config.yaml`):
  - lifetime cap $15, kept in `code/budget_ledger.json` (git-ignored; never delete it);
  - run cap $1.50 (override with `RUN_BUDGET_USD`);
  - case cap $0.05, or $0.15 for a terra cascade case;
  - at most 80 cascade cases.
  Each call is checked against its worst case before it is sent; an unknown model id raises.

## How it works

```
request ─► CaseParams (regex over the templated rule phrasings, each field with its quote)
        ─► Store (read-only SQLite, as_of-filtered)
        ─► per ad×market metrics ─► gate (reason codes) ─► deterministic allocator
        ─► comparisons / proposed-test arithmetic / creative recs / evidence
        ─► agent loop (OpenAI Responses API + strict function tools) ─► submit_plan ─► validator ─► CSV
```

### Cutoff rules

- Only deliveries on or before `as_of` count.
- Each report row is used only if `reported_on <= as_of`, and the latest such row wins per delivery and event/metric.
- Rows defined as an "Operational dashboard export" or "Dashboard placeholder" never count as qualifying outcomes. The signed reconciliation is used instead (case_164, case_323).
- A null count or numerator means pending. A missing report means unavailable.
- An ad limit applies once it is both reported and effective on or before `as_of`.

### Gate

A line is fundable only if all of these hold:

- the scope is eligible;
- outcomes are settled and above zero (at least N when the text requires N);
- the secondary metric is settled and meets the limit, inclusive and with the request's operator;
- audit-floor cases also pass the campaign's base `<=` guardrail;
- net value is positive (for `net_value`);
- the ad limit is above $0;
- the creative is not failing or unverified against a placement content rule.

### Allocator

- **Ranking:**
  - cost_per_outcome: lowest cost per outcome first.
  - net_value: highest net value per dollar first.
  - max_confirmed_outcomes: most outcomes per dollar first.
  - Ties go to the safer secondary, then more outcomes, then the lower ad number.
- **Greedy fill:** each line gets the smallest of the remaining shared scope cap, the current ad limit, any shared text cap and the remaining budget. The rest stays unallocated.
- **Special modes:**
  - "at most one complete block": the projection is rounded down to whole outcomes.
  - "full-budget reservations": signed contribution minus incentive minus price.
  - Fixed signed booking options: the combined and per-market secondary rates are checked.
  - The text's worst-case audit replaces the reported rate when the request supplies one.
- Allocations above 2× past spend are flagged in the rationale.

### Proposed tests

- `estimated_cost_usd` = arms × per-arm media + setup fee.
- `available_for_test_usd` = money left after the rollout.
- `fits_budget` is the comparison of the two.
- Timing is checked against a "report by" date.
- A follow-up test is suppressed when the request's condition rules it out.

### The model's role

The model never types amounts. It can only:

- correct a parsed constraint, with a verbatim quote from the question;
- set a creative verdict, with frame or text evidence;
- exclude a line, with a reason code.

It then writes the rationale, creative recommendations and comparison wording. `submit_plan` rejects:

- unknown or future source IDs;
- dollar figures that don't appear in the plan or the records;
- tests that vary more than one element;
- any hard-rule breach.

The model gets up to 3 revisions; after that the deterministic plan is used. Every written row passes `output/submission_checks.py`.

### Creatives

`extract-creatives` describes each relevant image, or ffmpeg frames at the video-segment boundaries, with a vision model. Results are cached by sha256 in `creative_cache/`. A judge then checks each placement content rule against those facts and the ad copy and CTA (a CTA mismatch fails deterministically). Unverified rules hold the money.

## Layout

| Path | Purpose |
|---|---|
| `marketing_agent/data_access/` | read-only store, brief parser |
| `marketing_agent/rules/` | case params, metrics, ad-limit classes, gate, allocator, test arithmetic |
| `marketing_agent/agent/` | case context, rules-only planner, agent loop, model client, cost meter |
| `marketing_agent/tools/registry.py` | tool schemas and handlers (one envelope, as_of injected) |
| `marketing_agent/creative/` | frames, fact extraction, rule judge |
| `marketing_agent/output/` | row builder, CSV writer (LF), submission checks |
| `marketing_agent/prompts/` | system and creative prompts |
| `evaluation/` | evaluator (`main.py`, `output_checks.py`) and reports |
| `prep/build_clean.py` | optional derived, sorted SQLite copy for analysis (`data_clean/`), never used for scoring |

## Verification

- Deterministic core vs the 37 public samples: allocations 37/37 and metrics 270/270 exact.
- Scored output: 0 hard-rule failures.
- `evaluation/evaluation.md` lists one verdict per case.
