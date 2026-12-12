"""Step A check 3 (live, paid): exactly two tiny calls through ModelClient -> CostMeter.

1. gpt-6-luna as a normal case call.
2. gpt-6.1-terra through the cascade path (start_cascade, then cascade=True).
For each call it verifies that:
- the pre-call worst case is at least the billed cost;
- the recorded cost equals the cost recomputed from the raw `usage`;
- budget_ledger.json grew by exactly the sum.
No retries (max_retries=0). Expected spend: well under $0.01.
Run from the repository root: python code/tests/live_cost_check.py
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from marketing_agent.agent.cost_meter import CostMeter, usage_tokens  # noqa: E402
from marketing_agent.agent.model_client import ModelClient, estimate_input_tokens  # noqa: E402
from marketing_agent.settings import load_settings  # noqa: E402

MAX_OUT = 64
PROMPT = [{"role": "user", "content": [{"type": "input_text", "text": "Reply with the single word OK."}]}]


def main() -> int:
    s = load_settings()
    run_id = "costcheck-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    meter = CostMeter.from_config(s.cfg, run_id, CODE)
    before = meter.lifetime_usd
    client = ModelClient(meter, "low", MAX_OUT, max_retries=0)
    calls = [("luna", s.cfg["models"]["agent"], False), ("terra cascade", s.cfg["models"]["cascade"], True)]
    ok = True
    for label, model, cascade in calls:
        if cascade:
            meter.start_cascade("costcheck")
        worst = meter.worst_case(model, estimate_input_tokens(PROMPT), MAX_OUT)
        spent_before = meter.run_usd
        try:
            resp = client.create(model, PROMPT, case_id="costcheck", purpose="cost_check", cascade=cascade)
        except Exception as e:  # noqa: BLE001
            print(f"[{label}] API call failed, nothing billed or recorded: {type(e).__name__}: {str(e)[:200]}")
            ok = False
            break
        t = usage_tokens(resp.usage)
        recorded = meter.run_usd - spent_before
        recomputed = meter.cost(model, t["input"], t["cached"], t["cache_write"], t["output"])
        good = abs(recorded - recomputed) < 1e-12 and recorded <= worst
        ok &= good
        print(f"[{label}] model={resp.model} status={resp.status} usage={t} "
              f"billed=${recorded:.8f} worst_case=${worst:.8f} {'OK' if good else 'MISMATCH'}")
    after = json.loads(meter.ledger_path.read_text(encoding="utf-8"))["lifetime_usd"] if meter.ledger_path.exists() else before
    delta_ok = abs((after - before) - meter.run_usd) < 1e-9
    ok &= delta_ok
    print(f"ledger {meter.ledger_path.name}: ${before:.8f} -> ${after:.8f} (run ${meter.run_usd:.8f}) {'OK' if delta_ok else 'MISMATCH'}")
    print("CHECK 3:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
