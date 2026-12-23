"""The ambiguity condition's questions: the portfolio ones, each naming the team whose meanings apply.

In every family one of the two test questions names a team with its own meanings and the other names the team that owns the shared rules.
Which is which is set by hand: six of each, avoiding ones where a team's answer would be nearly every customer.
"""
import json
from pathlib import Path

from evals import portfolio
from evals.questions import solve
from evals.team_reference import WORLDS

FILE = Path(__file__).parent / "questions-ambiguity.json"
OWN = dict(credit="Finance", nocredit="Finance", fees="Support Operations", breach="Product", whatif="Product", below="Product",
           deadline="Account Management", retire="Account Management", major="Support Operations", replies="Support Operations", unknown="Product")
OWN["class"] = "Account Management"
FIRST = {"credit", "fees", "breach", "whatif", "major", "replies"}


def build():
    worlds = {t: c() for t, c in WORLDS.items()}
    out = []
    for i, typ, split, kind, text, fn, fam, params in portfolio.rows():
        n = int(i[-1])
        if n == 3:
            continue
        own = n == 0 or n == (1 if fam in FIRST else 2)  # practice always uses a team's own meanings
        team = OWN[fam] if own else "Customer Promises"
        with portfolio.seen_by(worlds[team]):
            answer = solve(fn)
        out.append(dict(id=i, type=typ, split=split, kind=kind, question=f"This is for the {team} team, so use {team}'s definitions. {text}", answer=answer, family=fam, team=team, shared=solve(fn) == answer))
    return out


if __name__ == "__main__":
    from evals.team_graph import solver
    qs, check, params = build(), solver(), {r[0]: r[7] for r in portfolio.rows()}
    FILE.write_text(json.dumps(qs, indent=1))
    for q in qs:
        g = check(q["team"], q["family"], params[q["id"]])
        a = {k: q["answer"][k] for k in g}
        size = lambda v: len(v["value"]) if isinstance(v["value"], list) else v["value"]
        print(f"{q['id']:10} {q['team']:19} {size(a)!s:9} routes agree {a == g!s:5} same as shared answer {q['shared']}", "" if a == g else (g, set(map(str, a["value"])) ^ set(map(str, g["value"])) if isinstance(g["value"], list) else ""))
