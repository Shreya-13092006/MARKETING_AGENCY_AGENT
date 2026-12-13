# HANDOFF

For a coding agent with no memory of this work. Facts only. Binding design: `code/ARCHITECTURE_PLAN.md`. Repo rules: `AGENTS.md`.

## Project
HackerRank Orchestrate Dec 2026, "Are the Campaigns Working?". For each of 500 scored requests in `dataset/marketing_requests.csv`, write one allocation row to `output.csv` at the repo root, using only evidence visible at the request's `as_of`.

One command (from the repo root) produces `output.csv`:
```
python code/main.py run --rules-only
```
It needs no API key; it reads the creative verdicts from `code/evaluation/creative_verdicts.json`. Paid creative judging is a separate step: `python code/main.py extract-creatives --split scored`.

## Repo map (`code/`)
- `marketing_agent/data_access/` – read-only SQLite and CSV loader; `as_of` visibility (latest report ≤ as_of wins).
- `marketing_agent/rules/` – deterministic core: metrics, ad-limit timing and content (`ad_limits.py`), eligibility gate, allocator, case params.
- `marketing_agent/agent/` – case context, rules-only planner, agent loop, model client (OpenAI Responses), cost meter and ledger.
- `marketing_agent/creative/` – media facts (ffprobe/ffmpeg/PIL plus vision), code pre-checks (`media_check.py`), judge, label judge, mirror check, work plan, service.
- `marketing_agent/tools/` – tool registry for the agent loop.
- `marketing_agent/output/` – row builder, CSV writer, submission checks.
- `marketing_agent/prompts/` – system, describe, judge, label and mirror prompts.
- `evaluation/` – evaluator (`main.py`), `evaluation.md`, `usage_report.md`, `creative_verdicts.json`.
- `tests/` – pytest suite plus `check_steps_1_4.py` (plan checks for steps 1–4).
- `prep/` – `build_clean.py` (writes the cleaned data copy in `data_clean/`).
- `runs/`, `creative_cache/` – generated, git-ignored.

## Plan status (ARCHITECTURE_PLAN.md build steps)
Done:
- 0–8: config, loader, metrics, limits, gate, allocator, writer, sample scorer, regex params. Baseline `3f674b9`. Step 3 rewritten in `b203772`.
- 15a: creative facts, judge and verdict export. Commits: `d9aaaf3`, `9af0d35`, `e616e56`.
  - The self-consistency vote run (luna x3, terra on splits), the mirror check, prompt-version stamps and the partial-run guard are in the commit after `6cd8264`.

Partial:
- 9–11: tool layer, `submit_plan` and agent loop are written (`3f674b9`) but have never been run with a model.
- 15b: slot rules and creative verdicts are wired into the gate. There is no `inspect_creative` tool and no recommendation mapping.
- 16–17: tests (62) and an evaluator exist. There are no ablations.
- 18: the full rules-only run on 500 is done. The agent run is not.

Not started:
- 11b: evidence pack and worked examples. There is no `prompts/examples/` and no `evaluation/split.json`.
- 12: agent on the 37 samples.
- 13: `parse_constraints` specialist.
- 14: A/B and benchmark judges.
- 17b: cascade (`agent/cascade.py`). `config.yaml` `cascade.enabled` is false.
- 19: hand-in.

Next steps, in order:
1. 11b: split the 37 samples 25 dev / 12 holdout into `evaluation/split.json`, then build the worked examples from the dev half only.
2. 17b: cascade to terra on measured doubt.
3. 18: full agent run.
4. 19: README, AGENTS.md, rehearsal.

## Current numbers (rules-only run `final-rules-votes`)
- Samples: allocations 37/37 exact, metrics 270/270 exact. pytest: 62 passed. `check_steps_1_4.py`: 15/15.
- 64 scored cases were held by creative rules ($8,870). 50 now fund something; $6,760 released. 14 still hold.
- Creative verdicts (128 lines): 56 pass, 69 fail, 3 unknown.
  - The unknowns: case_246 ad_206, case_456 ad_194, case_536 ad_204.
- Lifetime OpenAI spend (`code/budget_ledger.json`): $0.187 of the $15 cap.

## Rules that must not break
- **as_of visibility:** no delivery, report or limit dated after `as_of`; the latest report ≤ as_of wins.
- **Gate before allocator:** only lines that pass every gate reason get money; the allocator never decides eligibility.
- **Unknown creative means no money:** a `SLOT_RULE_UNKNOWN` or creative `unknown` line is never funded.
- **`creative_verdicts.json` is authoritative:** the rules-only run uses it over the cache.
  - Each entry carries `prompt_version` (`judge-v4`, `label-v2`, `mirror-v1`, `code`). The run warns if any entry is older than the current code.
  - Refresh it with `extract-creatives`, never by hand.
- **A budget stop means no export:** a partial creative run writes `unfinished_lines.json` and leaves the previous export in force.
- **Worked examples only from the dev half of `evaluation/split.json`.** Holdout cases never go into prompts.
- Never hand-edit `output.csv`. Fix the code and rerun.
- Never modify `dataset/`.
- Never open, print or commit `code/.env`.

## Checks after every change (from the repo root)
```
python -m pytest code/tests -q
python code/tests/check_steps_1_4.py
python code/main.py run --rules-only --no-publish --run-id dev-check
python .claude/skills/campaign-eval/scripts/check_output.py --output code/runs/dev-check/output.csv --requests dataset/marketing_requests.csv --dataset dataset
python code/evaluation/main.py --run-dir code/runs/dev-check
```
Expect:
- pytest all passed; 15/15; 500 rows; 0 FAIL; samples 37/37.
- `cmp code/runs/dev-check/output.csv output.csv` matches, unless the change is meant to alter output.
- Every changed row is explained.

Byte-identical check: move `code/creative_cache` aside, rerun rules-only, and `cmp` against `output.csv`. Restore the cache afterwards.

## Known open issues
- **Judge instability on borderline rules.** luna at low reasoning flipped 5 of 77 judgments between identical runs. Three votes split on 9 of 79 voted lines, and terra decided those.
- **The 3 unknowns:**
  - case_246: the facts don't establish a discussion shot or that the laptop is out of frame.
  - case_456: unclear whether "Quick Share" labels the phone screen; terra said cannot_tell.
  - case_536: unclear whether the payment card is a checkout capture.
- **case_536 ad_204 is still unknown after terra.** The luna votes were unknown/fail/fail, and terra could not tell whether the payment card is a checkout capture.
- **case_376/536 is a mirror pair on ad_204.** ad_204 passes case_376 and is unknown in case_536. It did not go to the mirror check, because no ad passes both rules there.
- **Mirror pairs where terra confirmed one ad meets both rules:** case_126/228 (ad_198) and case_268/627 (ad_203). Both stand as passes.
- **Label rules are judged once and not voted on.**
- **Some files mix line endings:** `core.autocrlf` warnings on commit. The files are written with LF.

## Budget rules
- Models:
  - OpenAI only. `gpt-6-luna` for every role.
  - `gpt-6.1-terra` only through the cascade: `cascade=True`, registered with `meter.start_cascade`.
  - `gpt-6.2-sol` and `gpt-6.3-astra` are refused.
- Caps (`code/config.yaml`):
  - total $15 lifetime;
  - run $1.50 (about $10 only for the final run);
  - case $0.05, or $0.15 for a cascade case;
  - at most 80 cascade cases;
  - `creative_judge.stop_if_projected_usd_over` 0.50, which is also the hard cap of that run.
- Always run `--dry-run` first and get the owner's approval before any paid run.
- Never delete or edit `code/budget_ledger.json`.
