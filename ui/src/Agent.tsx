import { each, cents, type Story, useApi } from "./api";
import Ask from "./Ask";
import { Head, Mark, Next, Waiting } from "./parts";

let latest: string | undefined; // the last question asked stays on screen while you look at the recorded ones

export default function AgentScreen({ at }: { at: string[] }) {
  const { data, error, retry } = useApi<Story[]>("stories");
  if (at[0] === "ask") latest = at[1];
  if (!data) return <Waiting error={error} retry={retry} />;
  const s = data.find((x) => x.qid === at[0]) ?? data[0];
  return (
    <>
      <Head title="Meanings only help when the agent uses them">
        Three agents got the same questions and the same database, but the company’s rules in different forms. In these six questions, most mistakes came from misreading a rule or not using it, and the ontology’s agent did that too.
      </Head>
      <div className="stories">
        <nav aria-label="Six recorded questions">
          <div className="storyhead" aria-hidden="true"><span>Question</span>{each((_, name) => <span key={name}>{name}</span>)}</div>
          {data.map((x) => (
            <a key={x.qid} className="story" href={`#/agent/${x.qid}`} aria-current={x === s || undefined} aria-label={`${x.name} ${each((id, name) => `${name} ${x.runs[id].right ? "right" : "wrong"}`).join(", ")}`}>
              <span>{x.name}</span>{each((id) => <Mark key={id} right={x.runs[id].right} />)}
            </a>
          ))}
          <p className="soft">✓ right, ✗ wrong. We picked these six to show different failures, so don’t read them as a score. <a href="#/worth">See the full results</a></p>
        </nav>
        <article>
          <h2>{s.ask}</h2>
          <p className="soft">{s.meta} Cost: {each((id, name) => `${name.toLowerCase()} ${cents(s.runs[id].usd)}`).join(", ")}.</p>
          <Lines story={s} />
          <section className="panel under">
            <div><h3 className="h2ish">{s.title}</h3><p className="lead">{s.point}</p></div>
            <div className="two">
              <div><h4>What the rule says</h4><p className="white">{s.rule}</p></div>
              <div><h4>{s.evidence.title}</h4>{s.evidence.code ? <pre className="white">{s.evidence.text}</pre> : <p className="white">{s.evidence.text}</p>}</div>
            </div>
            <div className="row"><strong>Open the full recording</strong>{each((id, name) => <a key={id} className="chip" href={`#/run/${s.runs[id].id}`}>{name}</a>)}</div>
          </section>
        </article>
      </div>
      <Ask job={latest} />
      <Next to="#/worth" lead="Six examples show how things go wrong. All 324 runs show how often.">See if it’s worth it</Next>
    </>
  );
}

/** One line per agent, from what it started with, through the choice that mattered, to its answer. */
function Lines({ story: s }: { story: Story }) {
  return (
    <div className="scroller" tabIndex={0} role="region" aria-label="Where the agents parted">
      <table className="lines">
        <thead><tr><td />{s.columns.map((c, i) => <th key={c} scope="col" className={i === 1 ? "fork" : ""}>{c}</th>)}</tr></thead>
        <tbody>
          {each((id, name) => {
            const right = s.runs[id].right;
            return (
              <tr key={id} className={`line ${id}${right ? "" : " off"}`}>
                <th scope="row">{name}</th>
                {s.cells[id].map((v, i) => <td key={i} className={i === 1 ? "fork" : ""}><span className="stop">{v}{i === 2 && <b aria-label={right ? "right" : "wrong"}>{right ? "✓" : "✗"}</b>}</span></td>)}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
