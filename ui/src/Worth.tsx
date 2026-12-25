import { cents, each, percent, type Results, useApi } from "./api";
import { Head, Waiting } from "./parts";

const TESTS: Record<string, [string, string]> = {
  "main-base": ["A few rules", "About 30, shared by the whole company"], "main-scale": ["Hundreds of rules", "About 300. The same questions, with far more to search"], "main-ambiguity": ["Teams use words differently", "Each question says whose meaning to use"],
};
const SYSTEMS = ["Analytics", "Billing", "Support desk", "AI agents"];

export default function Worth() {
  const { data, error, retry } = useApi<Results>("results");
  if (!data) return <Waiting error={error} retry={retry} />;
  const [base, scale, teams] = data.tests.map((t) => t.setups), span = (id: "E" | "D") => {
    const s = [base, scale, teams].map((t) => t[id].score);
    return `${percent(Math.min(...s))} to ${percent(Math.max(...s))}`;
  };
  return (
    <>
      <Head title="Every test result">
        No approach clearly won. Database code scored about the same as the ontology, for about a third of the cost. Every agent had the rules in some form, so this doesn’t show what happens without them.
      </Head>
      <section>
        <h2>Scores in each situation</h2>
        <div className="tests">
          {data.tests.map((t) => (
            <div className="panel" key={t.id}>
              <div><h3>{TESTS[t.id][0]}</h3><p className="soft">{TESTS[t.id][1]}</p></div>
              {each((id, name) => {
                const { score, range: [lo, hi] } = t.setups[id];
                return (
                  <div className={"score " + id} key={id} title={`${name}: ${percent(score)}. It could plausibly be anywhere from ${percent(lo)} to ${percent(hi)}`}>
                    <span>{name}</span>
                    <span className="track" aria-hidden="true"><i style={{ left: percent(lo), width: percent(hi - lo) }} /><b style={{ left: percent(score) }} /></span>
                    <strong>{percent(score)}</strong>
                  </div>
                );
              })}
            </div>
          ))}
        </div>
        <p className="narrow">Each line runs from 0 to 100%. Dots show the share of 24 questions answered exactly right. The bars show how far that could move with a different set of questions. They overlap in every test, so the gaps could be luck.</p>
        <p className="costs"><strong>Cost per question</strong>{each((id, name) => <span key={id} className={id}><i />{name} <b>{cents(data.cost[id])}</b></span>)}</p>
        <details>
          <summary>Show the numbers as a table</summary>
          <div className="scroller" tabIndex={0} role="region" aria-label="Scores">
            <table className="numbers">
              <thead><tr><th>Test</th><th>Approach</th><th>Score</th><th>Plausible range</th><th>Runs right</th><th>Average cost</th><th>Typical time</th></tr></thead>
              <tbody>{data.tests.flatMap((t) => each((id, name) => {
                const s = t.setups[id];
                return <tr key={t.id + id}><td>{TESTS[t.id][0]}</td><td>{name}</td><td>{percent(s.score)}</td><td>{percent(s.range[0])} to {percent(s.range[1])}</td><td>{s.right} of {s.runs}</td><td>{cents(s.usd)}</td><td>{Math.round(s.seconds)}s</td></tr>;
              }))}</tbody>
            </table>
          </div>
        </details>
      </section>
      <section>
        <h2>What might suit you?</h2>
        <div className="scroller" tabIndex={0} role="region" aria-label="Which to use">
          <table className="guide">
            <thead><tr><th>Use</th><th>When</th><th>What we tested</th><th>Our judgement, not tested</th></tr></thead>
            <tbody>
              <tr><th scope="row">A written document</th><td>You have a few dozen rules, and people need to read them too.</td><td>{percent(base.B.score)} with 30 rules, level with the best. {percent(scale.B.score)} with about 300, though that drop could be luck.</td><td>Easiest to start and keep up to date.</td></tr>
              <tr><th scope="row">Database code</th><td>Your data is in one database, and your team writes SQL.</td><td>{span("E")} in all three tests, at the lowest cost.</td><td>A sensible place to start if you already write SQL.</td></tr>
              <tr><th scope="row">An ontology</th><td>Several systems and teams have to share the same meanings.</td><td>{span("D")}, at the highest cost. We only tested it on one database.</td><td>Where we’d expect it to earn its cost.</td></tr>
            </tbody>
          </table>
        </div>
      </section>
      <section className="panel">
        <div><h2>Where an ontology should pay off: change a meaning once</h2><p className="lead">An illustration, not something we tested. Suppose the company decides that customers who are winding down no longer count.</p></div>
        <div className="two">
          <div className="whitebox"><h3>Each system keeps its own copy</h3><div className="systems edit">{SYSTEMS.map((s) => <div key={s}><strong>{s}</strong><span className="soft">Edit its rule</span></div>)}</div></div>
          <div className="whitebox"><h3>They all read one ontology</h3><p className="shared">“Customer” in the ontology: edited once</p><div className="systems">{SYSTEMS.map((s) => <div key={s}><strong>{s}</strong><span className="soft">Picks it up</span></div>)}</div></div>
        </div>
      </section>
      <section>
        <h2>Every run, by type of question</h2>
        <p className="narrow">Each mark is one run. Filled means right, hollow means wrong. Choose one to open its recording. <a className="skip" href="#/explore/results" onClick={(e) => (e.preventDefault(), document.getElementById("caveats")?.focus())}>Skip the 324 marks</a></p>
        <div className="scroller" tabIndex={0} role="region" aria-label="All runs">
          <table className="grid">
            <thead><tr><th>Type of question</th>{each((id, name) => <th key={id}>{name}</th>)}</tr></thead>
            <tbody>
              {data.grid.map((f) => (
                <tr key={f.id}>
                  <th scope="row">{f.name}</th>
                  {each((id, name) => (
                    <td key={id}><span className={"marks " + id}>{f.setups[id].map((m, i, all) => {
                      const label = `${name}, ${f.name.toLowerCase()}, ${TESTS[m.test][0].toLowerCase()}: ${m.right ? "right" : "wrong"}`;
                      return <a key={m.id} href={`#/run/${m.id}`} className={(m.right ? "right" : "") + (i && all[i - 1].test !== m.test ? " gap" : "")} title={label} aria-label={label}><i /></a>;
                    })}</span></td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="soft narrow">Each cell shows the three tests in order, with three runs in each: a few rules, hundreds of rules, then teams that use words differently. No agent did well when asked which customers’ uptime can’t be determined.</p>
      </section>
      <section className="caveats" id="caveats" tabIndex={-1}>
        <h2>Before you rely on this</h2>
        <ul>
          <li>We tested one small model (Claude Haiku 5.5), 24 questions and one invented company.</li>
          <li>One miss with the written document, repeated in all three tests, was bad arithmetic rather than a misread rule. Without it, the written document would score about 4 points higher each time.</li>
          <li>We didn’t measure the work of building or maintaining each approach.</li>
          <li>Some ontologies also set who can see things and what an agent may do. Ours covers meaning only.</li>
        </ul>
      </section>
    </>
  );
}
