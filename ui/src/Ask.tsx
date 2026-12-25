import { type FormEvent, useEffect, useState } from "react";
import { type Answer, type CanAsk, cents, each, get, type Job, type LiveAgent } from "./api";
import { AnswerText, Steps } from "./parts";

const ENDED: Record<string, string> = {
  budget: "Stopped at its cost limit", step_limit: "Stopped after too many steps", refused: "Declined to answer", no_answer: "Finished without giving an answer",
  truncated: "Its reply was cut off", stopped: "Stopped because the app was closed", error: "Something went wrong for this agent",
};

export default function Ask({ job: id }: { job?: string }) {
  const [can, setCan] = useState<CanAsk>(), [text, type] = useState(""), [job, setJob] = useState<Job>(), [problem, setProblem] = useState(""), [sending, send] = useState(false);
  useEffect(() => {
    get<CanAsk>("ask").then(setCan, () => {});
  }, [job?.done]);
  useEffect(() => {
    setJob(undefined);
    if (!id) return;
    let live = true, timer = 0, misses = 0;
    const look = () =>
      get<Job>("ask/" + id).then(
        (j) => {
          if (!live) return;
          misses = 0;
          setProblem("");
          setJob(j);
          if (!j.done) timer = window.setTimeout(look, 1000);
        },
        (e: Error) => {
          if (!live) return;
          if (e.message === "missing") setProblem("That question isn’t saved here any more.");
          else {
            setProblem("The app has lost touch with its server. It’s still trying.");
            timer = window.setTimeout(look, Math.min(8000, 1000 * 2 ** misses++));
          }
        },
      );
    look();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [id]);
  const working = !!job && !job.done, ready = can?.state === "ok" && !working && !sending;
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!ready) return;
    if (text.trim().length < 8) return setProblem("Write a full question first.");
    send(true);
    setProblem("");
    try {
      const r = await fetch("/api/ask", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ question: text.trim() }) });
      if (r.ok) window.location.hash = `#/explore/ask/${(await r.json()).id}`;
      else {
        const d = (await r.json().catch(() => ({}))).detail;
        setProblem(d === "no_money" ? "There isn’t enough budget left for another question." : typeof d === "string" && d.includes(" ") ? d : "That question couldn’t be sent. Try rewording it.");
      }
    } catch {
      setProblem("The app can’t reach its server. Check that it’s still running.");
    } finally {
      send(false);
    }
  }
  return (
    <section className="ask">
      <h1>Ask your own question</h1>
      <label htmlFor="own">All three agents answer it live from Marlpit’s records, which usually takes a minute or two. We don’t have a marked answer for your question, so you’ll see whether they agree, not who is right.</label>
      <form className="row" onSubmit={submit}>
        <input id="own" type="text" maxLength={500} autoComplete="off" placeholder="Which customers renew in the next 90 days?" value={text} onChange={(e) => type(e.target.value)} />
        <button className="go" disabled={!ready}>{working ? "Working on it" : `Ask all three${can ? `, about ${Math.round(can.typical * 100)}¢` : ""}`}</button>
      </form>
      <p className="soft">
        {can?.state === "no_key" ? "To ask questions, start the server from a terminal where ANTHROPIC_API_KEY is set." : can?.state === "no_money" ? "The budget for live questions is used up. The recorded runs still work." : can ? `Each agent stops at ${Math.round(can.each * 100)}¢. $${can.left.toFixed(2)} is left for live questions.` : ""}
      </p>
      {problem && <p role="alert" className="problem">{problem}</p>}
      {job && (
        <>
          <h3 className="asked">{job.question}</h3>
          <p role="status" className="lead">{job.done ? agreement(Object.values(job.agents)) : "The agents are working."}</p>
          <div className="live">{each((k, name) => <LiveCard key={k} name={name} id={k} agent={job.agents[k]} />)}</div>
        </>
      )}
    </section>
  );
}

function LiveCard({ name, id, agent }: { name: string; id: string; agent: LiveAgent }) {
  const n = agent.steps.filter((s) => s.kind === "tool").length;
  return (
    <article className={"card " + id}>
      <h4>{name}</h4>
      {agent.status === "working" ? <p>{n ? `Working. ${n} ${n === 1 ? "look-up" : "look-ups"} so far.` : "Reading the question."}</p>
        : agent.status === "submitted" && agent.answer ? <><AnswerText answer={agent.answer} /><p>{agent.answer.explanation}</p></>
        : <p><strong>{ENDED[agent.status] ?? "Stopped early"}</strong></p>}
      {agent.status !== "working" && <p className="soft">{cents(agent.usd)}{agent.seconds != null && `, ${Math.round(agent.seconds)} seconds`}</p>}
      {agent.steps.length > 0 && <details><summary>Show its steps</summary><Steps steps={agent.steps} /></details>}
    </article>
  );
}

/** Whether two answers say the same thing. One may give a list and the other only its length. */
function same(a: Answer, b: Answer) {
  const x = a.ids ?? [], y = b.ids ?? [], count = (n: Answer["number"], ids: string[]) => n ?? (ids.length || null), words = (t: Answer["text"]) => t?.trim().toLowerCase() || null;
  if ((a.status === "cannot_be_determined") !== (b.status === "cannot_be_determined") || (a.date || null) !== (b.date || null)) return false;
  if (x.length && y.length) return [...new Set(x)].sort().join() === [...new Set(y)].sort().join();
  return count(a.number, x) === count(b.number, y) && (x.length || y.length ? true : words(a.text) === words(b.text));
}

export function agreement(agents: LiveAgent[]) {
  const answers = agents.filter((a) => a.status === "submitted" && a.answer).map((a) => a.answer!), all = answers.length === agents.length;
  if (!answers.length) return "None of the agents gave an answer.";
  if (answers.length === 1) return "Only one agent gave an answer.";
  const pairs = answers.flatMap((a, i) => answers.slice(i + 1).map((b) => same(a, b)));
  if (pairs.every(Boolean)) return all ? "All three gave the same answer." : "The two that answered gave the same answer.";
  if (!pairs.some(Boolean)) return all ? "All three gave different answers." : "The two that answered disagree.";
  return "Two agree and one doesn’t.";
}
