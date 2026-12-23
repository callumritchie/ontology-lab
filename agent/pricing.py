"""What a call costs, and a shared ledger that stops spending before the cap."""
import json
import threading
from pathlib import Path

MODEL = "claude-opus-5-6"
HAIKU = "claude-haiku-5-5"
PRICES = {  # US dollars per million tokens, 5-minute cache
    MODEL: dict(input=4.0, cache_write=5.0, cache_read=0.20, output=20.0),
    HAIKU: dict(input=0.10, cache_write=0.125, cache_read=0.01, output=0.50),
}
LONG = {HAIKU: (100_000, 5)}  # a prompt over this many tokens, cached ones included, costs this many times more
CAP = 25.0
MAX_TOKENS = {MODEL: 16_000, HAIKU: 64_000}  # longest reply, thinking included. Set so that no setup is cut off: Haiku thinks for longer


class OverBudget(Exception):
    pass


def usage_of(u):
    return dict(input=u.input_tokens, cache_write=u.cache_creation_input_tokens or 0, cache_read=u.cache_read_input_tokens or 0, output=u.output_tokens)


def cost(usage, model=MODEL):
    limit, times = LONG.get(model, (float("inf"), 1))
    prompt = usage["input"] + usage["cache_write"] + usage["cache_read"]
    return sum(usage[k] * p for k, p in PRICES[model].items()) / 1e6 * (times if prompt > limit else 1)


class Ledger:
    """Every paid call is one line on disk. A call must reserve its worst case first, so parallel runs can't overshoot."""

    def __init__(self, path=Path(__file__).parent.parent / "evals" / "runs" / "ledger.jsonl", cap=CAP):
        self.path, self.cap, self.lock, self.held = Path(path), cap, threading.Condition(), 0.0
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def spent(self):
        if not self.path.exists():
            return 0.0
        return sum(json.loads(l)["usd"] for l in self.path.read_text().splitlines() if l.strip())

    def reserve(self, input_chars, model=MODEL):
        """Hold the most this call could cost: every input token written to the cache, and the longest allowed reply."""
        worst = cost(dict(input=0, cache_write=input_chars / 2.5, cache_read=0, output=MAX_TOKENS[model]), model)
        with self.lock:
            while (spent := self.spent()) + self.held + worst > self.cap:
                if spent + worst > self.cap:
                    raise OverBudget(f"${spent:.2f} spent, next call could cost ${worst:.2f}, cap ${self.cap:.2f}")
                self.lock.wait()  # it fits once calls already in flight settle for less than their worst case
            self.held += worst
        return worst

    def settle(self, worst, entry=None):
        with self.lock:
            self.held -= worst
            if entry:
                with self.path.open("a") as f:
                    f.write(json.dumps(entry) + "\n")
            self.lock.notify_all()
