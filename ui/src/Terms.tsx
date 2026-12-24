import { useEffect, useRef, useState } from "react";
import { type Neighbour, type Term, type TermList, type TermRow, useApi } from "./api";
import { Waiting } from "./parts";

const KIND = { type: "Type of thing", link: "Link", attribute: "Attribute", value: "Named value or procedure" };
const FEW = 6;

export default function Terms({ at }: { at?: string }) {
  const list = useApi<TermList>("terms"), id = at ?? "Customer", one = useApi<Term>("terms/" + encodeURIComponent(id));
  const [q, type] = useState(""), box = useRef<HTMLElement>(null);
  useEffect(() => {
    if (at && box.current && box.current.getBoundingClientRect().top > window.innerHeight * 0.6) box.current.scrollIntoView(); // arrived from a link further up
  }, [at, !!list.data]);
  if (!list.data) return <Waiting error={list.error} retry={list.retry} />;
  const { terms, size } = list.data, words = q.trim().toLowerCase();
  const shown = terms.filter((t) => !words || [t.name, t.id, ...t.also].some((n) => n.toLowerCase().includes(words)));
  const areas = [...new Set(terms.map((t) => t.area))].sort((a, b) => +(a === "Other") - +(b === "Other") || a.localeCompare(b));
  return (
    <section className="terms" ref={box}>
      <div className="head2">
        <h2 className="h1ish">An ontology is all of a company’s meanings, linked together</h2>
        <p className="lead">Physically, it’s a few text files. Ours define {size.types} types of thing and {size.links} links and attributes, plus the rules. Pick a term to see what it means, what it links to and the lines that say so.</p>
      </div>
      <div className="browser">
        <div className="list">
          <input type="search" aria-label="Find a term" placeholder={`Find any of ${terms.length} terms`} value={q} onChange={(e) => type(e.target.value)} />
          <div className="scroll" tabIndex={0} role="region" aria-label="All terms">
            {areas.map((area) => <Area key={area} name={area} terms={shown.filter((t) => t.area === area)} at={id} />)}
            {!shown.length && <p>No term has that name.</p>}
          </div>
        </div>
        {one.error ? <div><Waiting error={one.error} retry={one.retry} /></div> : one.data ? <Detail key={one.data.id} term={one.data} /> : <Waiting />}
      </div>
    </section>
  );
}

function Area({ name, terms, at }: { name: string; terms: TermRow[]; at: string }) {
  if (!terms.length) return null;
  return (
    <>
      <h3>{name}</h3>
      <ul>{terms.map((t) => <li key={t.id}><a href={`#/what/${t.id}`} aria-current={t.id === at || undefined}>{t.name}</a></li>)}</ul>
    </>
  );
}

function Detail({ term }: { term: Term }) {
  return (
    <div className="detail">
      <div className="near">
        <Side items={term.before} into />
        <article className="centre">
          <p className="soft">{KIND[term.kind]}</p>
          <h3 className="term">{term.name}</h3>
          <p>{term.meaning || "The file has no written definition for this one, only its links and rules."}</p>
          {term.also.length > 0 && <p className="soft">Also called: {term.also.join(", ")}</p>}
          {term.attributes.length > 0 && <p className="soft">Attributes: {term.attributes.join(", ")}</p>}
        </article>
        <Side items={term.after} />
      </div>
      <details className="file">
        <summary>Show the lines of the file that define it</summary>
        {term.lines.map((l, i) => <figure key={i}><figcaption className="soft">{l.file}</figcaption><pre>{l.text}</pre></figure>)}
      </details>
    </div>
  );
}

function Side({ items, into }: { items: Neighbour[]; into?: boolean }) {
  const [all, showAll] = useState(false), shown = all ? items : items.slice(0, FEW);
  return (
    <div className="side">
      {!items.length && <p className="soft">{into ? "Nothing links to it." : "It links to nothing else."}</p>}
      {shown.map((n) => (
        <a key={n.id + n.via} className="neighbour" href={`#/what/${n.id}`}>
          {into ? <><strong>{n.name}</strong><span>{n.via} →</span></> : <><span>{n.via} →</span><strong>{n.name}</strong></>}
        </a>
      ))}
      {items.length > FEW && !all && <button className="plain" onClick={() => showAll(true)}>Show {items.length - FEW} more</button>}
    </div>
  );
}
