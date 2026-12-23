"""Turns saved runs into scores, and compares setups question by question.

    python -m evals.report main-base main-scale main-ambiguity

Rules fixed before the main test:
- A run that gave up or was cut off counts as not right, and is also shown on its own. Runs our own plumbing broke are rerun, never counted.
- D against B, D against E and E against B, in each condition. Setups are compared only on questions both answered.
- A gap counts as clear only when its interval excludes zero and the sign test gives p < 0.05. Anything else is "no clear difference", which is not proof that the two are equal.
- Conditions are compared by how far each setup's score, and each gap, moves from the base condition, paired by question.
- Questions in one family are alike, so the interval resamples whole families, not single questions.
"""
import json
import random
import sys
from collections import defaultdict
from math import comb, sqrt

from evals.run import RUNS, results

PAIRS = [("D", "B"), ("D", "E"), ("E", "B"), ("C", "B"), ("D", "C"), ("B", "A"), ("D", "A")]


def share(rows):
    """{question: share of its repeats that were right}"""
    by = defaultdict(list)
    for r in rows:
        by[r["qid"]].append(r["outcome"] == "right")
    return {q: sum(v) / len(v) for q, v in by.items()}


def wilson(p, n, z=1.96):
    if not n:
        return 0.0, 1.0
    mid, half = (p + z * z / (2 * n)) / (1 + z * z / n), z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, mid - half), min(1.0, mid + half)


def paired(x, y, draws=10_000, seed=11):
    """x minus y on shared questions, with a 95% interval, and how often each side alone was right."""
    qs = sorted(x.keys() & y.keys())
    if not qs:
        return None
    fam = defaultdict(list)
    for q in qs:
        fam[q.rstrip("0123456789")].append(x[q] - y[q])
    groups, rnd, means = list(fam.values()), random.Random(seed), []
    for _ in range(draws):
        pick = [d for g in rnd.choices(groups, k=len(groups)) for d in g]
        means.append(sum(pick) / len(pick))
    means.sort()
    up, down = sum(x[q] > y[q] for q in qs), sum(x[q] < y[q] for q in qs)
    n = up + down
    p = min(1.0, 2 * sum(comb(n, i) for i in range(min(up, down) + 1)) / 2 ** n) if n else 1.0
    low, high = means[int(draws * .025)], means[int(draws * .975) - 1]
    return dict(clear=(low > 0 or high < 0) and p < .05, n=len(qs), diff=sum(x[q] - y[q] for q in qs) / len(qs), low=low, high=high, only_first=up, only_second=down, sign_test_p=round(p, 4))


def summary(name):
    rows = results(name)
    setups = {}
    for s in sorted({r["setup"] for r in rows}):
        rs = [r for r in rows if r["setup"] == s]
        sh, k = share(rs), len(rs)
        p = sum(sh.values()) / len(sh)
        by = defaultdict(list)
        for r in rs:
            by[r["type"]].append(r["outcome"] == "right")
        mean = lambda f: sum(f(r) for r in rs) / k
        setups[s] = dict(questions=len(sh), runs=k, score=p, range=wilson(p, len(sh)), right=sum(r["outcome"] == "right" for r in rs), wrong=sum(r["outcome"] == "wrong" for r in rs),
                         failed=sum(r["outcome"] == "failed" for r in rs), usd=mean(lambda r: r["usd"]), usd_per_right=sum(r["usd"] for r in rs) / max(1, sum(r["outcome"] == "right" for r in rs)),
                         seconds=mean(lambda r: r["seconds"]), calls=mean(lambda r: r["calls"]), tools=mean(lambda r: r["tools"]), by_type={t: [sum(v), len(v)] for t, v in sorted(by.items())})
    pairs = {f"{a}-{b}": paired(share([r for r in rows if r["setup"] == a]), share([r for r in rows if r["setup"] == b])) for a, b in PAIRS if a in setups and b in setups}
    return dict(name=name, model=rows[0].get("model") if rows else None, setups=setups, pairs=pairs)


def moved(base, other):
    """How each setup, and each gap between setups, changes from one condition to another."""
    s = {n: {x: share([r for r in results(n) if r["setup"] == x]) for x in {r["setup"] for r in results(n)}} for n in (base, other)}
    both = s[base].keys() & s[other].keys()
    out = {x: paired(s[other][x], s[base][x]) for x in sorted(both)}
    gap = lambda n, a, b: {q: s[n][a][q] - s[n][b][q] for q in s[n][a].keys() & s[n][b].keys()}
    return out | {f"{a}-{b}": paired(gap(other, a, b), gap(base, a, b)) for a, b in PAIRS if a in both and b in both}


if __name__ == "__main__":
    out = [summary(n) for n in sys.argv[1:]]
    for o in out:
        print(f"\n{o['name']}  {o['model']}")
        for s, v in o["setups"].items():
            print(f"  {s} {v['score']:4.0%} [{v['range'][0]:.0%} to {v['range'][1]:.0%}]  right {v['right']}, wrong {v['wrong']}, failed {v['failed']}  ${v['usd']:.3f} a run, ${v['usd_per_right']:.3f} per right answer, {v['seconds']:.0f}s, {v['calls']:.1f} calls, {v['tools']:.1f} tools  {v['by_type']}")
        for k, v in o["pairs"].items():
            if v:
                print(f"  {k}: {v['diff']:+.0%} [{v['low']:+.0%} to {v['high']:+.0%}] on {v['n']} questions; right alone {v['only_first']} v {v['only_second']}, p={v['sign_test_p']}{'  CLEAR' if v['clear'] else '  no clear difference'}")
    for o in out[1:]:
        o["moved"] = moved(out[0]["name"], o["name"])
        print(f"\nfrom {out[0]['name']} to {o['name']}")
        for k, v in o["moved"].items():
            if v:
                print(f"  {k}: {v['diff']:+.0%} [{v['low']:+.0%} to {v['high']:+.0%}]")
    (RUNS / "summary.json").write_text(json.dumps(out, indent=1))
