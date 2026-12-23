"""Marks a submitted answer against the correct one. Code only, no model."""


def _id(x):
    return str(x).strip().strip("<>").split("/")[-1].lower()


def grade(q, record):
    """outcome: right, wrong, failed or void.
    failed: the agent gave up, ran out of steps, refused or was cut off. It counts against the setup, but is reported apart from wrong answers.
    void: our plumbing broke, so there is nothing to mark. It is rerun, never counted."""
    a = record.get("answer")
    if record["status"] != "submitted" or not a:
        return dict(outcome="void" if record["status"] in ("budget", "error") else "failed", why=record["status"])
    want = q["answer"]
    said_unknown = a.get("status") == "cannot_be_determined"
    if not want["determinable"]:
        return dict(outcome="right", why="correctly said it can't be determined") if said_unknown else dict(outcome="wrong", why="answered something that can't be determined")
    if said_unknown:
        return dict(outcome="wrong", why="gave up on something that can be determined")
    v = want["value"]
    if q["kind"] == "ids":
        got, need = {_id(x) for x in a.get("ids") or []}, {_id(x) for x in v}
        hit = len(got & need)
        f1 = 2 * hit / (len(got) + len(need)) if got or need else 1.0
        miss, extra = len(need - got), len(got - need)
        return dict(outcome="right" if got == need else "wrong", f1=round(f1, 3), why="exact match" if got == need else f"{miss} missing, {extra} extra")
    if q["kind"] == "number":
        n = a.get("number")
        ok = n is not None and abs(float(n) - float(v)) <= (0 if isinstance(v, int) else 0.0051 if "credit" in q["question"] or "fee" in q["question"] else 0.0011)
        return dict(outcome="right" if ok else "wrong", why=f"said {n}, correct is {v}")
    got = a.get(q["kind"])
    ok = got is not None and str(got).strip().lower() == str(v).lower()
    return dict(outcome="right" if ok else "wrong", why=f"said {got}, correct is {v}")
