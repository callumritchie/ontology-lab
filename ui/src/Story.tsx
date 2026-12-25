import type { ReactNode } from "react";
import story from "./story.json";

/* The four one-view pages. Words and figures come from story.json, which design/build.py writes along with the designs,
   and design/compare.js checks that what's drawn here matches them. */

type Box = { kind: "box"; t: string; c: string; sub: string; edge: string; big: boolean };
type Link = { kind: "link"; t: string; c: string; back: boolean };
type Part = Box | Link | Box[];
type Page<T> = { name: string; claim: string; sub: string; sowhat: string } & T;
const [problem, ontology, payoff, verdict] = story as unknown as [
  Page<{ asks: { text: string; term: string; unit: string; answers: { who: string; means: string; n: number }[] }[] }>,
  Page<{ words: { text: string; shape: string; parts: Part[]; so?: { t: string; c: string } }[] }>,
  Page<{ words: { text: string; sys: string; where: string; feat: string; who: string; place: string; n: number; undecided: number }[] }>,
  Page<{ kinds: { name: string; sub: string }[]; words: { text: string; say: string; rows: { right: string; width: string; cost: string }[] }[] }>,
];
export const PAGES = [problem, ontology, payoff, verdict] as const;
export const undecided = payoff.words.map((w) => w.undecided);
const FILES = "https://github.com/callumritchie/ontology-lab/tree/app/worlds/ambiguity/ontology";

/** Page 1 to 4, with the chosen example in the address so it can be linked to. */
export default function Story({ page, choice }: { page: number; choice: number }) {
  const p = PAGES[page - 1], options = page === 1 ? problem.asks : page === 2 ? ontology.words : page === 3 ? payoff.words : verdict.words;
  const k = options[choice - 1] ? choice - 1 : 0, [before, link, after] = p.sub.split(/[[\]]/);
  return (
    <>
      <h1>{p.claim}</h1>
      <p className="pg-sub">{before}{link && <a href={FILES} target="_blank" rel="noopener">{link}</a>}{after}</p>
      <div className="pg-picture">
        <div className={page === 1 ? "pg-pick asks" : "pg-pick"} role="group" aria-label={["Example questions", "Words from page 1", "What broke", "Your situation"][page - 1]}>
          {options.map((o, i) => <button key={o.text} aria-pressed={i === k} onClick={() => window.location.replace(`#/${page}/${i + 1}`)}>{o.text}</button>)}
        </div>
        {page === 1 ? <Answers k={k} /> : page === 2 ? <Meaning k={k} /> : page === 3 ? <Trail k={k} /> : <Scores k={k} />}
      </div>
      <div className="pg-so">
        <p><span>So what?</span> {p.sowhat}</p>
        <a href={page < 4 ? `#/${page + 1}` : "#/explore"}>{page < 4 ? "Next" : "Explore the detail"}</a>
      </div>
    </>
  );
}

function Answers({ k }: { k: number }) {
  const { term, unit, answers } = problem.asks[k];
  return (
    <div className="pg-answers" aria-live="polite">
      {answers.map((a) => (
        <div key={a.who}>
          <strong className="who">{a.who}</strong>
          <p className="means"><span>{term}</span> {a.means}</p>
          <p className="gives"><span>Answer:</span> <strong>{`${a.n} ${unit}`}</strong></p>
        </div>
      ))}
    </div>
  );
}

const Code = ({ children }: { children: string }) => <code>{children}</code>;
const Square = ({ t, c, sub, edge, big }: Partial<Box>) => <div className={["pg-box", edge, big && "head-word"].filter(Boolean).join(" ")}><strong>{t}</strong>{sub && <span>{sub}</span>}{c && <Code>{c}</Code>}</div>;
const Arrow = ({ t, c, back }: Partial<Link>) => <div className="pg-link"><span>{t}</span><span className="arrow" aria-hidden="true">{back ? "←" : "→"}</span>{c && <Code>{c}</Code>}</div>;
const Under = ({ children }: { children: ReactNode }) => <div className="pg-under">{children}</div>;

function Meaning({ k }: { k: number }) {
  const w = ontology.words[k];
  return (
    <div className="pg-maps" aria-live="polite">
      <div className={"pg-map " + w.shape}>
        {w.parts.map((x, i) => Array.isArray(x) ? <div key={i} className={x.length > 2 ? "pg-stack wide" : "pg-stack"}>{x.map((y) => <Square key={y.t} {...y} />)}</div> : x.kind === "box" ? <Square key={i} {...x} /> : <Arrow key={i} {...x} />)}
      </div>
      {w.so && <Under><strong>{w.so.t}</strong> &nbsp;<Code>{w.so.c}</Code></Under>}
    </div>
  );
}

function Trail({ k }: { k: number }) {
  const w = payoff.words[k];
  return (
    <div aria-live="polite">
      <div className="pg-map trail">
        <Square t={w.sys} sub={w.where} edge="ink" /><Arrow t="is needed for" />
        <Square t={w.feat} sub="Part of the app" /><Arrow t="paid for by" />
        <Square t={w.who} sub={w.place} edge="ink" />
      </div>
      <Under><strong>{`So ${w.who} has a problem`}</strong></Under>
      <p className="pg-total">Check every customer the same way: <strong>{`${w.n} have a problem`}</strong></p>
    </div>
  );
}

function Scores({ k }: { k: number }) {
  const w = verdict.words[k];
  return (
    <div className="pg-scores" aria-live="polite">
      <div className="pg-score heads"><span>How the AI gets the rules</span><span className="track">Questions it got right</span><span className="gap" /><span>Cost each</span></div>
      {verdict.kinds.map((v, i) => (
        <div className="pg-score" key={v.name}>
          <div><strong>{v.name}</strong><span className="sub">{v.sub}</span></div>
          <div className="track"><div className={i === 2 ? "ontology" : ""} style={{ width: w.rows[i].width }} /></div>
          <strong className="right">{w.rows[i].right}</strong><span className="cost">{w.rows[i].cost}</span>
        </div>
      ))}
      <p>{w.say}</p>
    </div>
  );
}
