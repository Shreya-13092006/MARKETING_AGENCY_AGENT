"""Tool-calling loop over the Responses API for one case. Falls back to the rules-only plan on failure."""
from __future__ import annotations

import json
import time
from pathlib import Path

from ..tools.registry import TOOLS, ToolRegistry
from .case_context import CaseContext
from .cost_meter import BudgetExceeded, LedgerWriteError
from .rules_only_planner import plan_row


def _item_dict(it) -> dict:
    d = it.model_dump(exclude_none=True) if hasattr(it, "model_dump") else dict(it)
    d.pop("status", None) if d.get("type") == "reasoning" else None
    return d


def run_case(ctx: CaseContext, client, model: str, system_prompt: str, registry: ToolRegistry, trace_path: Path,
             max_steps: int = 30, cascade: bool = False) -> tuple[dict, dict]:
    case_id = ctx.req["case_id"]
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    tf = open(trace_path, "w", encoding="utf-8", newline="\n")

    def log(kind, **kw):
        tf.write(json.dumps({"ts": round(time.time(), 3), "case_id": case_id, "kind": kind, **kw}, ensure_ascii=False, default=str) + "\n")

    status, err = "ok", None
    items = [{"role": "user", "content": [{"type": "input_text", "text":
              f"Case {case_id}. Question:\n{ctx.req['question']}\n\nStart with get_case_overview."}]}]
    log("start", model=model, as_of=ctx.req["as_of"], question=ctx.req["question"])
    try:
        for step in range(max_steps):
            resp = client.create(model, items, instructions=system_prompt, tools=TOOLS, case_id=case_id,
                                 purpose="agent", cascade=cascade)
            out = [_item_dict(i) for i in resp.output]
            u = resp.usage
            log("model", step=step, usage={"input": u.input_tokens, "output": u.output_tokens,
                                          "cached": getattr(getattr(u, "input_tokens_details", None), "cached_tokens", 0)},
                output=[{k: v for k, v in o.items() if k != "encrypted_content"} for o in out])
            items += out
            calls = [o for o in out if o.get("type") == "function_call"]
            if not calls:
                items.append({"role": "user", "content": [{"type": "input_text", "text": "Call submit_plan with your final answer."}]})
                continue
            for c in calls:
                try:
                    args = json.loads(c.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                res = registry.call(c["name"], args, c["call_id"])
                log("tool", name=c["name"], args=args, ok=res["ok"], warnings=res["warnings"], source_ids=res["source_ids"],
                    data=res["data"] if c["name"] in ("submit_plan", "set_constraint", "exclude_line", "set_creative_verdict") else "…")
                items.append({"type": "function_call_output", "call_id": c["call_id"],
                              "output": json.dumps(res, ensure_ascii=False, default=str)})
            if registry.final_row is not None:
                break
        else:
            status = "MAX_STEPS"
    except BudgetExceeded as e:
        status, err = "BUDGET", str(e)
    except LedgerWriteError:
        tf.close()
        raise
    except Exception as e:  # noqa: BLE001
        status, err = "ERROR", f"{type(e).__name__}: {e}"
    row = registry.final_row
    if row is None:
        row = plan_row(ctx)
        status = status if status != "ok" else "NO_SUBMIT"
        log("fallback", reason=status, error=err)
    log("end", status=status, allocations=row["allocations_json"], unallocated=row["unallocated_budget_usd"])
    tf.close()
    return row, {"case_id": case_id, "status": status, "error": err, "attempts": registry.attempts,
                 "rejections": registry.rejections, "validator_accepted": registry.final_accepted}
