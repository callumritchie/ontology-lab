import { useEffect, useRef } from "react";
import AgentScreen from "./Agent";
import How from "./How";
import { useRoute } from "./parts";
import Run from "./Run";
import What from "./What";
import Worth from "./Worth";

const NAV = [["what", "What it is"], ["how", "How it works"], ["agent", "An agent using it"], ["worth", "Is it worth it?"]] as const;

export default function App() {
  const [screen = "what", ...rest] = useRoute();
  const main = useRef<HTMLElement>(null), first = useRef(true), page = screen === "run" ? "run/" + rest.join("/") : screen;
  useEffect(() => {
    document.title = `${NAV.find(([id]) => id === screen)?.[1] ?? (screen === "run" ? "A recorded run" : "What it is")} · Ontology lab`;
    if (first.current) first.current = false;
    else {
      window.scrollTo(0, 0);
      main.current?.focus({ preventScroll: true });
    }
  }, [page]);
  return (
    <div className="page">
      <header>
        <strong>Ontology lab</strong>
        <nav aria-label="Sections">
          {NAV.map(([id, name]) => <a key={id} href={`#/${id}`} aria-current={id === screen ? "page" : undefined}>{name}</a>)}
        </nav>
      </header>
      <main ref={main} tabIndex={-1}>
        {screen === "how" ? <How /> : screen === "agent" ? <AgentScreen at={rest} /> : screen === "worth" ? <Worth /> : screen === "run" ? <Run at={rest.join("/")} key={rest.join("/")} /> : <What term={rest[0]} />}
      </main>
    </div>
  );
}
