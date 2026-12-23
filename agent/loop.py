"""One agent run: ask, let the model use its tools, stop when it submits an answer. Every step is recorded."""
import json
import random
import time
import uuid

import anthropic

from agent.pricing import MAX_TOKENS, MODEL, Ledger, OverBudget, cost, usage_of
from agent.setups import Toolbox, system, tools

EFFORT = "medium"
MAX_CALLS = 60
MAX_TRIES, RETRY_WAIT = 5, 4
TIMEOUT = 180  # seconds with nothing arriving


def run(question, setup, ledger=None, client=None, tag="", on_step=lambda s: None, model=MODEL, world="base"):
    """Returns a full record. status: submitted, no_answer, refused, truncated, step_limit, budget or error."""
    ledger, client = ledger or Ledger(), client or anthropic.Anthropic(max_retries=0, timeout=TIMEOUT)
    box, rid = Toolbox(setup, world), uuid.uuid4().hex[:12]
    messages = [{"role": "user", "content": question}]
    out = dict(run_id=rid, tag=tag, setup=setup, world=world, model=model, effort=EFFORT, question=question, status=None, answer=None, steps=[], calls=0, usd=0.0, usd_unknown=0.0,
               usage=dict(input=0, cache_write=0, cache_read=0, output=0), served_by=[])
    began, nudged, resent, tries = time.time(), False, 0, 0

    def step(**s):
        out["steps"].append(dict(at=round(time.time() - began, 1), **s))
        on_step(out["steps"][-1])

    def finish(status, **extra):
        out.update(status=status, seconds=round(time.time() - began, 1), usd=round(out["usd"], 6), **extra)
        return out

    while True:
        if out["calls"] >= MAX_CALLS:
            return finish("step_limit")
        retry = None
        try:
            held = ledger.reserve(len(system(setup, world)) + len(json.dumps(tools(setup, world))) + sum(len(str(m["content"])) for m in messages), model)
        except OverBudget as e:
            return finish("budget", error=str(e))
        entry = dict(run=rid, tag=tag, setup=setup, model=model, usd=held, note="outcome unknown, recorded at worst case")
        try:
            with client.messages.stream(model=model, max_tokens=MAX_TOKENS[model], system=[{"type": "text", "text": system(setup, world), "cache_control": {"type": "ephemeral"}}],
                                       tools=tools(setup, world), messages=messages, thinking={"type": "adaptive", "display": "summarized"},
                                       output_config={"effort": EFFORT}, cache_control={"type": "ephemeral"}) as reply:
                r = reply.get_final_message()
            u = usage_of(r.usage)
            entry = dict(run=rid, tag=tag, setup=setup, model=r.model, **u, usd=cost(u, model))
        except anthropic.APIStatusError as e:  # the API turned it down, so it isn't billed
            retry = f"{type(e).__name__}: {e}"
            if e.status_code < 400:  # it broke off partway through a reply, so part of it was billed
                out["usd_unknown"] += held
            elif e.status_code in (408, 409, 429) or e.status_code >= 500:
                entry = None
            else:
                entry = None
                return finish("truncated" if "prompt is too long" in str(e).lower() else "error", error=retry)
        except TypeError:  # a fault in our own code: nothing was sent
            entry = None
            raise
        except Exception as e:  # lost connection or unreadable reply. It may have finished at the other end, so it stays in the ledger
            out["usd_unknown"] += held
            retry = f"{type(e).__name__}: {e}"
        finally:
            ledger.settle(held, entry)
        if retry:
            tries += 1
            if tries > MAX_TRIES:
                return finish("error", error=retry)
            time.sleep(RETRY_WAIT * 2 ** (tries - 1) * random.uniform(0.5, 1))
            continue
        tries = 0
        out["calls"] += 1
        out["usd"] += entry["usd"]
        for k in u:
            out["usage"][k] += u[k]
        if r.model not in out["served_by"]:
            out["served_by"].append(r.model)
        if r.stop_reason == "refusal":
            return finish("refused", error=str(getattr(r, "stop_details", None)))
        if r.stop_reason in ("max_tokens", "model_context_window_exceeded"):
            return finish("truncated")
        if r.stop_reason == "schema_enforcement_failed":  # the reply is unusable by design: drop it and ask again
            resent += 1
            if resent > 2:
                return finish("no_answer", error="schema_enforcement_failed three times")
            continue
        for b in r.content:
            if b.type == "thinking" and b.thinking:
                step(kind="thinking", text=b.thinking)
            elif b.type == "text" and b.text.strip():
                step(kind="text", text=b.text)
        messages.append({"role": "assistant", "content": r.content})
        if r.stop_reason != "tool_use":
            if nudged:
                return finish("no_answer")
            nudged = True
            messages.append({"role": "user", "content": "Please finish by calling submit_answer."})
            continue
        results = []
        for b in (b for b in r.content if b.type == "tool_use"):
            if b.name == "submit_answer":
                out["answer"] = dict(b.input)
                step(kind="answer", **b.input)
                return finish("submitted")
            t = time.time()
            text, failed = box.run(b.name, b.input)
            step(kind="tool", tool=b.name, input=dict(b.input), output=text, failed=failed, ms=round(1000 * (time.time() - t)))
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": text, "is_error": failed})
        messages.append({"role": "user", "content": results})
