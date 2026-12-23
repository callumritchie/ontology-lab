"""Marks saved runs again, for when a correct answer or the grader has been fixed. Never calls the model.

    python -m evals.regrade practice
"""
import json
import sys

from evals.grade import grade
from evals.run import RUNS, load, results

for name in sys.argv[1:]:
    rows = results(name)
    qs = {q["id"]: q for q in load(rows[0].get("world", "base"))}
    for r in rows:
        g = grade(qs[r["qid"]], r)
        if g["outcome"] != r["outcome"]:
            print(f"{name}: {r['qid']} {r['setup']} {r['outcome']} -> {g['outcome']} ({g['why']})")
        r.update(g)
        f = RUNS / name / "steps" / f"{r['qid']}-{r['setup']}-{r['rep']}.json"
        f.write_text(json.dumps(json.loads(f.read_text()) | {"grade": g}, indent=1))
    (RUNS / name / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(name, sum(r["outcome"] == "right" for r in rows), "of", len(rows), "right")
