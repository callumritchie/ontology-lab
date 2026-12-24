"""The recorded test: scores, every run, and the six stories told from them."""
import json
import re
from functools import lru_cache
from pathlib import Path
from statistics import median

from evals.run import RUNS, load, results

TESTS = ("main-base", "main-scale", "main-ambiguity")
WORLD_OF = dict(zip(TESTS, ("base", "scale", "ambiguity")))
FAMILIES = {"below": "Uptime below a line", "breach": "Broken promises", "class": "Service class changes", "credit": "Credits owed", "deadline": "Notice deadlines", "fees": "Fees of affected customers",
            "major": "Major incidents", "nocredit": "Broken promise, no credit", "replies": "Late replies", "retire": "Short notice", "unknown": "Uptime can’t be determined", "whatif": "What if"}


@lru_cache
def rows():
    return {(t, r["qid"], r["setup"], r["rep"]): r for t in TESTS for r in results(t)}


def brief(key):
    r = rows()[key]
    return dict(id="/".join(map(str, key)), test=key[0], setup=key[2], rep=key[3], right=r["outcome"] == "right", why=r["why"], usd=r["usd"], seconds=r["seconds"])


def typical(test, setup):
    """The middle run's time. A few runs sat through the laptop sleeping, which makes an average meaningless."""
    return median(r["seconds"] for (t, _, s, _), r in rows().items() if (t, s) == (test, setup))


@lru_cache
def scores():
    summary = {s["name"]: s for s in json.loads((RUNS / "summary.json").read_text())}
    tests = [dict(id=t, setups={k: dict({f: v[f] for f in ("score", "range", "right", "runs", "usd")}, seconds=typical(t, k)) for k, v in summary[t]["setups"].items()}) for t in TESTS]
    grid = [dict(id=f, name=n, setups={s: [brief(k) for t in TESTS for k in sorted(rows()) if k[0] == t and k[2] == s and re.fullmatch(f + r"\d", k[1])] for s in "BED"}) for f, n in FAMILIES.items()]
    clear = [p for t in TESTS for p, v in summary[t]["pairs"].items() if v and v["clear"]]
    return dict(tests=tests, grid=grid, clear=clear, cost={s: sum(summary[t]["setups"][s]["usd"] for t in TESTS) / 3 for s in "BED"})


@lru_cache
def stories():
    out = json.loads((Path(__file__).parent / "stories.json").read_text())
    for s in out:
        s["runs"] = {k: brief((s["test"], s["qid"], k, s["rep"])) for k in "BED"}
        s["again"] = {k: [brief(x) for x in sorted(rows()) if x[:3] == (s["test"], s["qid"], k) and x[3] != s["rep"]] for k in "BED"}
    return out


@lru_cache(64)
def recording(test, qid, setup, rep):
    if (test, qid, setup, rep) not in rows():  # only names we already know ever reach the disk
        return None
    r = json.loads((RUNS / test / "steps" / f"{qid}-{setup}-{rep}.json").read_text())
    want = next(q for q in load(WORLD_OF[test]) if q["id"] == qid)
    return dict(brief((test, qid, setup, rep)), question=r["question"], status=r["status"], answer=r["answer"], steps=r["steps"], calls=r["calls"], correct=want["answer"], kind=want["kind"], family=FAMILIES[qid.rstrip("0123456789")])
