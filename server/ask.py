"""One live question, answered by all three agents at once. Every agent has its own spending limit, and the project keeps its overall one."""
import fcntl
import json
import os
import threading
import time
import uuid

from agent.loop import run
from agent.pricing import HAIKU, Ledger, OverBudget
from evals.run import RUNS

EACH = 0.20    # dollars one agent may spend on one question
LIVE = 23.50   # live questions stop when the whole project has spent this much. The hard cap stays at $25
SAVED = RUNS / "live"


class Busy(Exception):
    pass


class Purse:
    """The shared ledger, with a limit of its own on top."""

    def __init__(self, ledger, limit=EACH, closing=lambda: False):
        self.ledger, self.limit, self.closing, self.used, self.held = ledger, limit, closing, 0.0, 0.0

    def reserve(self, chars, model):
        if self.closing():
            raise OverBudget("The app is stopping.")
        worst = self.ledger.reserve(chars, model)
        if self.used + self.held + worst > self.limit:
            self.ledger.settle(worst)
            raise OverBudget(f"The next step could take this agent past its {self.limit * 100:.0f}¢ limit.")
        self.held += worst
        return worst

    def settle(self, worst, entry=None):
        self.held -= worst
        self.used += entry["usd"] if entry else 0
        self.ledger.settle(worst, entry)


class Desk:
    def __init__(self, ledger=None, runner=run, saved=SAVED, lock=RUNS / ".lock"):
        self.ledger, self.runner, self.saved, self.lockfile = ledger or Ledger(cap=LIVE), runner, saved, lock
        self.jobs, self.gate, self.closing = {}, threading.Lock(), False

    def close(self):
        """Start no more paid calls. Ones already sent still finish and are written to the ledger, because these threads outlive the server."""
        self.closing = True

    def left(self):
        return max(0.0, self.ledger.cap - self.ledger.spent())

    def ready(self):
        if not os.environ.get("ANTHROPIC_API_KEY"):
            return "no_key"
        return "ok" if self.left() >= 3 * EACH else "no_money"

    def ask(self, question):
        if not self.gate.acquire(blocking=False):
            raise Busy("Another question is still being answered.")
        lock = None
        try:
            lock = self.lockfile.open("w")
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # the test runner takes the same lock, so the two never spend at once
            job = dict(id=uuid.uuid4().hex[:12], question=question, began=time.time(), done=False, agents={s: dict(setup=s, status="working", steps=[], answer=None, usd=0.0, seconds=None) for s in "BED"})
            self.jobs[job["id"]] = job
            threading.Thread(target=self._all, args=(job, lock)).start()
            return job["id"]
        except OSError:
            lock and lock.close()
            self.gate.release()
            raise Busy("The test runner is using the budget at the moment.")
        except BaseException:
            lock and lock.close()
            self.gate.release()
            raise

    def _all(self, job, lock):
        try:
            ts = [threading.Thread(target=self._one, args=(job, s)) for s in "BED"]
            [t.start() for t in ts]
            [t.join() for t in ts]
            self.saved.mkdir(parents=True, exist_ok=True)
            (self.saved / f"{job['id']}.json").write_text(json.dumps(dict(job, done=True), indent=1))
        finally:
            job["done"] = True
            lock.close()
            self.gate.release()

    def _one(self, job, setup):
        agent, purse = job["agents"][setup], Purse(self.ledger, closing=lambda: self.closing)
        try:
            r = self.runner(job["question"], setup, purse, tag=f"live/{job['id']}/{setup}", on_step=agent["steps"].append, model=HAIKU, world="ambiguity")
            agent.update(status="stopped" if self.closing and r["status"] == "budget" else r["status"], answer=r["answer"], usd=r["usd"] + r["usd_unknown"], seconds=r["seconds"])
        except Exception as e:  # shown as a failure of this agent only. The other two carry on
            print(f"live question, setup {setup}: {type(e).__name__}: {e}", flush=True)
            agent.update(status="error", usd=purse.used)

    def look(self, i):
        if i in self.jobs:
            return self.jobs[i]
        f = self.saved / f"{i}.json"
        return json.loads(f.read_text()) if i.isalnum() and f.exists() else None
