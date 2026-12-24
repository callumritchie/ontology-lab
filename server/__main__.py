import os

import uvicorn

from server import facts

if __name__ == "__main__":
    for off in ("", facts.CHAIN, facts.PLANS):  # work everything out once before the first visitor, not several times during it
        facts.outage(off), facts.reasons(off)
    facts.accounts(), facts.terms().index
    uvicorn.run("server.app:app", host="127.0.0.1", port=int(os.environ.get("PORT", 8770)), log_level="warning")
