"""Runs questions through the setups in parallel, marks them, and saves every step.

    python -m evals.run --split dev --ids L1,R1 --world scale --setups BED --name pilot
"""
import argparse
import fcntl
import hashlib
import json
import random
import sqlite3
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agent.loop import run
from agent.pricing import HAIKU, MODEL, Ledger
from agent.setups import Toolbox, system, tools
from agent.tools import WORLDS
from evals.grade import grade
from pipeline.graph import ROOT

HERE = Path(__file__).parent
RUNS = HERE / "runs"


def load(world="base"):
    return json.loads((HERE / ("questions-ambiguity.json" if world == "ambiguity" else "questions.json")).read_text())


def locked():
    """A fingerprint of everything fixed before the main test: the 24 questions in each condition, all the rule text and records, what the agent is told, and the code that runs and marks it."""
    h = hashlib.sha256()
    for world in ("base", "scale", "ambiguity"):
        h.update(json.dumps([q for q in load(world) if q["split"] == "test" and q["id"][-1] in "12"], sort_keys=True).encode())
        for f in sorted(p for p in (WORLDS / world).rglob("*") if p.suffix in (".md", ".ttl", ".sql", ".yaml")):
            h.update(f.read_bytes())
        for s in "BDE":
            h.update((system(s, world) + json.dumps(tools(s, world))).encode())
        for db in ("company.sqlite", "with-views.sqlite"):
            con = sqlite3.connect(f"file:{WORLDS / world / db}?mode=ro", uri=True)
            h.update("\n".join(con.iterdump()).encode())
            con.close()
    for f in sorted([*(ROOT / "agent").glob("*.py"), *(ROOT / "pipeline").glob("*.py"), *HERE.glob("*.py")]):
        h.update(f.read_bytes())
    return h.hexdigest()


def results(name):
    f = RUNS / name / "results.jsonl"
    return [json.loads(l) for l in f.read_text().splitlines()] if f.exists() else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], required=True)
    ap.add_argument("--ids")
    ap.add_argument("--setups", default="BED")
    ap.add_argument("--world", choices=["base", "scale", "ambiguity"], default="base")
    ap.add_argument("--reps", default="1", help="which repeats, such as 1 or 2,3")
    ap.add_argument("--model", choices=["opus", "haiku"], default="haiku")
    ap.add_argument("--name", required=True)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--cap", type=float, help="stop when total spend across the whole project reaches this")
    a = ap.parse_args()
    if a.split == "test":
        assert a.model == "haiku", "the main test runs on Haiku only"
        assert locked() == (HERE / "locked.sha256").read_text().strip(), "the questions, rules or prompts changed after they were locked"
    RUNS.mkdir(exist_ok=True)
    only_me = (RUNS / ".lock").open("w")
    fcntl.flock(only_me, fcntl.LOCK_EX | fcntl.LOCK_NB)  # one runner at a time, so the cap covers everything in flight
    ledger = Ledger(**({"cap": min(a.cap, 25.0)} if a.cap else {}))
    qs = [q for q in load(a.world) if q["split"] == a.split and (a.split != "test" or q["id"][-1] in "12") and (not a.ids or q["id"] in a.ids.split(","))]
    assert all(r.get("model", MODEL) == {"opus": MODEL, "haiku": HAIKU}[a.model] and r.get("world", "base") == a.world for r in results(a.name)), "one model and condition per run name"
    done = {(r["qid"], r["setup"], r["rep"]) for r in results(a.name)}  # a rerun picks up where it stopped
    jobs = [(q, s, rep) for rep in map(int, a.reps.split(",")) for q in qs for s in a.setups if (q["id"], s, rep) not in done]
    random.Random(7).shuffle(jobs)  # so no setup gets a quieter time of day
    folder, lock, stop = RUNS / a.name, threading.Lock(), threading.Event()
    (folder / "steps").mkdir(parents=True, exist_ok=True)
    for s in a.setups:
        Toolbox(s, a.world)
    before = ledger.spent()

    def one(job):
        q, s, rep = job
        if stop.is_set():
            return
        r = run(q["question"], s, ledger, tag=f"{a.name}/{q['id']}/{s}/{rep}", model={"opus": MODEL, "haiku": HAIKU}[a.model], world=a.world)
        if r["status"] == "budget" or any(x in (r.get("error") or "") for x in ("credit balance", "AuthenticationError", "PermissionDeniedError")):
            stop.set()  # every other run would hit the same wall
        g = grade(q, r)
        row = dict(qid=q["id"], type=q["type"], split=q["split"], world=a.world, model=r["model"], setup=s, rep=rep, status=r["status"], **g, answer=r["answer"], usd=r["usd"], usd_unknown=r["usd_unknown"], seconds=r["seconds"], calls=r["calls"],
                   tools=sum(x["kind"] == "tool" for x in r["steps"]), usage=r["usage"], served_by=r["served_by"], run_id=r["run_id"], error=r.get("error"))
        infra = r["status"] in ("budget", "error")
        with lock:
            if not infra:
                (folder / "steps" / f"{q['id']}-{s}-{rep}.json").write_text(json.dumps(dict(qid=q["id"], rep=rep, grade=g, **r), indent=1))
            with (folder / ("errors.jsonl" if infra else "results.jsonl")).open("a") as f:
                f.write(json.dumps(row) + "\n")
            print(f"{q['id']:3} {s} {rep} {g['outcome']:5} ${r['usd']:.3f} {r['seconds']:5.0f}s {r['calls']:2} calls  {g['why']}", flush=True)

    with ThreadPoolExecutor(a.workers) as ex:
        for f in [ex.submit(one, j) for j in jobs]:
            f.result()
    print(f"\nthis batch ${ledger.spent() - before:.2f}, project total ${ledger.spent():.2f} of ${ledger.cap:.2f}" + ("  STOPPED EARLY: out of budget or credit, or the key was refused" if stop.is_set() else ""))


if __name__ == "__main__":
    if sys.argv[1:] == ["lock"]:
        (HERE / "locked.sha256").write_text(locked() + "\n")
    else:
        main()
