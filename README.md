# Ontology lab

What is an ontology, and is one worth building? This builds a real one for an invented software company, lets agents use it, and measures whether it helps against a written document and ordinary database code.

- [What I learned](docs/what-i-learned.md): the short version
- [The experiment](docs/experiment.md): method, results and limits

## Run the app

```sh
uv sync
.venv/bin/python -m conditions.build   # writes the three versions of the company, including their databases
(cd ui && npm install && npm run build)
.venv/bin/python -m server        # then open http://127.0.0.1:8770
```

Everything works without an API key except "Ask your own question". For that, set `ANTHROPIC_API_KEY` before starting the server. A question usually costs about 8¢. Each agent stops at 20¢, and live questions stop when the whole project has spent $23.50.

## Where things are

| Folder | What's in it |
|---|---|
| `worlds/` | The company's data, written rules (the "handbook"), database code and ontology, in three versions |
| `pipeline/` | Turns the database into a graph and works out new facts from the ontology |
| `agent/` | The agents, their tools and the spending cap |
| `evals/` | Questions, marking, and every recorded run |
| `server/`, `ui/` | The app: four short pages, then an Explore area with the detail |
| `design/` | The designs for the four pages, and the check that the app matches them |

## Check it

```sh
.venv/bin/python -m pytest -q
(cd ui && npm test)
```

## Licence

[MIT](LICENSE). Marlpit, its customers and its data are invented.
