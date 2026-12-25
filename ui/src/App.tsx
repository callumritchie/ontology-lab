import { useEffect, useRef } from "react";
import Explore, { DETAIL } from "./Explore";
import { useRoute } from "./parts";
import Run from "./Run";
import Story, { PAGES } from "./Story";

/** Addresses from before the four pages, so old links still open the right screen. */
function moved([screen, a, b]: string[]) {
  const to = { what: a ? `explore/terms/${a}` : "explore/account", how: "explore/outage", worth: "explore/results", agent: a === "ask" ? `explore/ask/${b ?? ""}` : `explore/agents/${a ?? ""}` }[screen];
  return to && "#/" + to.split("/").map(encodeURIComponent).join("/").replace(/\/$/, "");
}

export default function App() {
  const at = useRoute(), [screen = "1", ...rest] = at, to = moved(at);
  const detail = screen === "explore" || screen === "run", page = detail ? 0 : +screen >= 1 && +screen <= 4 ? Math.floor(+screen) : 1;
  const place = screen === "run" ? "run/" + rest.join("/") : detail ? "explore/" + (rest[0] ?? "") : String(page);
  const main = useRef<HTMLElement>(null), first = useRef(true);
  useEffect(() => {
    if (to) window.location.replace(to);
  }, [to]);
  useEffect(() => {
    document.title = `${page ? PAGES[page - 1].claim : screen === "run" ? "A recorded run" : (DETAIL.find((d) => d.id === rest[0])?.name ?? "Explore")} · Ontology lab`;
    if (first.current) first.current = false;
    else {
      window.scrollTo(0, 0);
      main.current?.focus({ preventScroll: true });
    }
  }, [place]);
  if (to) return null;
  return (
    <div className={detail ? "page" : "page one"}>
      <header>
        <strong>Ontology lab</strong>
        <nav aria-label="Pages">
          {PAGES.map((p, i) => <a key={p.name} href={`#/${i + 1}`} aria-current={page === i + 1 ? "page" : undefined}>{i + 1}. {p.name}</a>)}
          <a className="more" href="#/explore" aria-current={detail ? "page" : undefined}>Explore</a>
        </nav>
      </header>
      <main ref={main} tabIndex={-1}>
        {page ? <Story page={page} choice={+rest[0]} /> : screen === "run" ? <Run at={rest.join("/")} key={rest.join("/")} /> : <Explore at={rest} />}
      </main>
    </div>
  );
}
