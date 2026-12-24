"""The local web app's server. Start it with: python -m server"""
import asyncio
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from pipeline.graph import ROOT
from server import facts, runs
from server.ask import EACH, Busy, Desk

HOSTS = ["127.0.0.1", "localhost"]
desk = Desk()


@asynccontextmanager
async def life(_):
    yield
    desk.close()
    while desk.gate.locked():  # wait for calls already sent, so their cost is recorded
        await asyncio.sleep(0.1)


app = FastAPI(title="Ontology lab", lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=HOSTS)


@app.get("/api/accounts")
def accounts():
    return facts.accounts()


@app.get("/api/terms")
def terms():
    t = facts.terms()
    return dict(size=t.size, terms=t.index)


@app.get("/api/terms/{name}")
def term(name: str):
    return facts.terms().one(name) or missing("term")


@app.get("/api/outage")
def outage(off: str = ""):
    if off not in ("", facts.CHAIN, facts.PLANS):
        missing("rule")
    return dict(facts.outage(off), reasons=facts.reasons(off))


@app.get("/api/stories")
def stories():
    return runs.stories()


@app.get("/api/results")
def results():
    return runs.scores()


@app.get("/api/runs/{test}/{qid}/{setup}/{rep}")
def recording(test: str, qid: str, setup: str, rep: int):
    return runs.recording(test, qid, setup, rep) or missing("recording")


class Question(BaseModel):
    question: str = Field(min_length=8, max_length=500)


@app.get("/api/ask")
def can_ask():
    return dict(state=desk.ready(), left=desk.left(), each=EACH, typical=sum(runs.scores()["cost"].values()))


@app.post("/api/ask", status_code=202)
def ask(q: Question, request: Request):
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).hostname not in HOSTS:  # asking costs money, so no other site may do it
        raise HTTPException(403, "Questions can only be asked from this app.")
    if (state := desk.ready()) != "ok":
        raise HTTPException(409, state)
    if len(text := q.question.strip()) < 8:
        raise HTTPException(422, "too_short")
    try:
        return dict(id=desk.ask(text))
    except Busy as e:
        raise HTTPException(409, str(e))


@app.get("/api/ask/{job}")
def answer(job: str):
    return desk.look(job) or missing("question")


@app.get("/api/{rest:path}")
def missing(rest: str):
    raise HTTPException(404, f"No such {rest}")


if (ROOT / "ui" / "dist").exists():
    app.mount("/", StaticFiles(directory=ROOT / "ui" / "dist", html=True))
