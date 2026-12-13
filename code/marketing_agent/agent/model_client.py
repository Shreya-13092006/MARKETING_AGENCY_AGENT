"""Thin OpenAI Responses API adapter (stateless: store=False, encrypted reasoning passed back)."""
from __future__ import annotations

import json
import os

from .cost_meter import CostMeter

IMAGE_TOKENS = {"low": 100, "high": 1600, "auto": 1600}


def estimate_input_tokens(input_items: list, instructions: str | None = None, tools: list | None = None) -> int:
    """Conservative pre-call estimate (about 3 characters per token); images are counted by detail level."""
    chars, images = len(instructions or ""), 0

    def walk(x):
        nonlocal chars, images
        if isinstance(x, dict):
            if x.get("type") == "input_image":
                images += IMAGE_TOKENS.get(x.get("detail", "auto"), 1600)
                return
            if x.get("type") == "reasoning":
                chars += len(json.dumps(x.get("summary", ""))) + len(x.get("encrypted_content", "")) // 2
                return
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        elif isinstance(x, str):
            chars += len(x)

    walk(input_items)
    if tools:
        chars += len(json.dumps(tools))
    return chars // 3 + images + 50


class ModelClient:
    def __init__(self, meter: CostMeter, reasoning_effort: str = "low", max_output_tokens: int = 6000, max_retries: int = 4):
        from openai import OpenAI
        if not os.environ.get("OPENAI_API_KEY"):
            raise SystemExit("OPENAI_API_KEY is not set (use --rules-only to run without a model)")
        self.client = OpenAI(max_retries=max_retries, timeout=180)
        self.meter, self.effort, self.max_out = meter, reasoning_effort, max_output_tokens

    def create(self, model: str, input_items: list, *, instructions: str | None = None, tools: list | None = None,
               schema: dict | None = None, case_id: str | None = None, purpose: str = "agent", effort: str | None = None,
               cascade: bool = False, max_output_tokens: int | None = None):
        max_out = max_output_tokens or self.max_out
        self.meter.check(model, estimate_input_tokens(input_items, instructions, tools), max_out, case_id, cascade)
        kw = dict(model=model, input=input_items, store=False, include=["reasoning.encrypted_content"],
                  reasoning={"effort": effort or self.effort}, max_output_tokens=max_out)
        if instructions:
            kw["instructions"] = instructions
        if tools:
            kw["tools"] = tools
            kw["parallel_tool_calls"] = True
        if schema:
            kw["text"] = {"format": {"type": "json_schema", "name": schema.get("title", "result"), "schema": schema, "strict": True}}
        resp = self.client.responses.create(**kw)   # the SDK retries transient errors (max_retries)
        self.meter.record(model, resp.usage, case_id, purpose, cascade)
        return resp

    def json(self, model: str, prompt: list, schema: dict, *, instructions: str | None = None, case_id=None, purpose="json",
             cascade: bool = False, max_output_tokens: int | None = None):
        r = self.create(model, prompt, instructions=instructions, schema=schema, case_id=case_id, purpose=purpose,
                        cascade=cascade, max_output_tokens=max_output_tokens)
        if getattr(r, "status", None) == "incomplete":
            raise OutputCutOff(str(getattr(getattr(r, "incomplete_details", None), "reason", "incomplete")))
        try:
            return json.loads(r.output_text), r
        except json.JSONDecodeError as e:   # truncated JSON is a cut-off too
            raise OutputCutOff(f"unparseable output: {e}") from e


class OutputCutOff(RuntimeError):
    """The model stopped before finishing its JSON (max_output_tokens or similar). The call was still billed."""


def strict_schema(props: dict, required: list | None = None, title: str = "result") -> dict:
    """Helper for strict JSON schemas (every property required, no extras)."""
    return {"title": title, "type": "object", "properties": props, "required": required or list(props), "additionalProperties": False}
