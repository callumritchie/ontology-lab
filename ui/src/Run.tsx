import { type Agent, AGENTS, agentName, cents, type Recording, useApi } from "./api";
import { AnswerText, Steps, Waiting } from "./parts";

const TEST: Record<string, string> = { "main-base": "Standard test, 30 rules", "main-scale": "Test with about 300 rules", "main-ambiguity": "Test with team meanings" };

export default function Run({ at }: { at: string }) {
  const { data: r, error, retry } = useApi<Recording>("runs/" + at);
  if (!r) return <Waiting error={error} retry={retry} />;
  const [test, qid, , rep] = r.id.split("/"), money = qid.startsWith("fees") || qid.startsWith("credit");
  const v = r.correct.value;
  return (
    <>
      <div className="head">
        <p className="soft"><a href="#/explore/results">All results</a></p>
        <h1 className="smaller">{r.question}</h1>
        <p className="soft">{TEST[test]}. {r.family}. Attempt {rep}.</p>
        <div className="row" role="group" aria-label="Agents">{AGENTS.map((a) => <a key={a.id} className="chip" aria-current={a.id === r.setup || undefined} href={`#/run/${test}/${qid}/${a.id}/${rep}`}>{a.name}</a>)}</div>
      </div>
      <section className="panel two">
        <div>
          <h2>The {agentName(r.setup as Agent).toLowerCase()} agent got it {r.right ? "right" : "wrong"}</h2>
          {r.answer ? <><AnswerText answer={r.answer} money={money} /><p>{r.answer.explanation}</p></> : <p>It didn’t give an answer.</p>}
          <p className="soft">{cents(r.usd)}, {Math.round(r.seconds)} seconds</p>
        </div>
        <div>
          <h2>The correct answer</h2>
          <AnswerText money={money} answer={!r.correct.determinable ? { status: "cannot_be_determined" } : Array.isArray(v) ? { ids: v } : typeof v === "number" ? { number: v } : { text: v }} />
          {!r.right && <p>Marked wrong: {r.why}.</p>}
        </div>
      </section>
      <section><h2>What the agent did, step by step</h2><Steps steps={r.steps} /></section>
    </>
  );
}
