"""Builds worlds/<condition>: the same company in three conditions, each with a handbook, an ontology and database code.

    python -m conditions.build
"""
import shutil
import sqlite3

from conditions import departments, teams
from pipeline.graph import ROOT

WORLDS = ROOT / "worlds"
EXTRA = {"base": None, "scale": departments, "ambiguity": teams}


def build(name, where=WORLDS):
    out, extra = where / name, EXTRA[name]
    if out.exists():
        shutil.rmtree(out)
    (out / "ontology").mkdir(parents=True)
    shutil.copytree(ROOT / "data" / "handbook", out / "handbook")
    for f in ("core.ttl", "rules.ttl", "mapping.yaml"):
        shutil.copy(ROOT / "ontology" / f, out / "ontology" / f)
    schema, views = (ROOT / "data" / "schema.sql").read_text(), (ROOT / "code" / "views.sql").read_text()
    if extra:
        for page, text in extra.handbook().items():
            (out / "handbook" / f"{page}.md").write_text(text)
        (out / "ontology" / "extra.ttl").write_text(extra.ontology())
        views += "\n" + extra.views()
    if name == "scale":
        schema += extra.schema()
        with (out / "ontology" / "mapping.yaml").open("a") as f:
            f.write(extra.mapping())
    (out / "schema.sql").write_text(schema)
    (out / "views.sql").write_text(views)
    for file, code in (("company.sqlite", ""), ("with-views.sqlite", views)):
        con = sqlite3.connect(out / file)
        sqlite3.connect(f"file:{ROOT / 'data' / 'marlpit.sqlite'}?mode=ro", uri=True).backup(con)
        if name == "scale":
            con.executescript(extra.schema())
            extra.fill(con)
        con.executescript(code)
        con.commit()
        con.close()


if __name__ == "__main__":
    for n in EXTRA:
        build(n)
        w = WORLDS / n
        print(n, len(list((w / "handbook").glob("*.md"))), "pages,", sum(len(p.read_text().split()) for p in (w / "handbook").glob("*.md")), "words of handbook,", (w / "views.sql").read_text().count("-- policy"), "documented views and guides")
