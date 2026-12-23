"""Runs the SHACL checks over the full graph and reports the records that break them."""
from functools import lru_cache
from io import BytesIO

import pyoxigraph as ox
import rdflib
from pyshacl import validate
from rdflib.namespace import RDF, SH

from pipeline.graph import G_INFERRED, G_ONT, G_STATED, ONT, REC, ROOT


def check(k):
    data = rdflib.Graph()
    for g in (G_STATED, G_INFERRED):
        buf = BytesIO()
        k.store.dump(buf, format=ox.RdfFormat.N_TRIPLES, from_graph=g)
        data.parse(data=buf.getvalue(), format="nt")
    shapes = rdflib.Graph().parse(ROOT / "ontology" / "rules.ttl")
    # only the checks: the derivation rules have already run
    for s in set(shapes.subjects(SH.rule, None)):
        shapes.remove((s, None, None))
    _, report, _ = validate(data, shacl_graph=shapes, inference="none", advanced=True)
    out = []
    for r in report.subjects(RDF.type, SH.ValidationResult):
        shape = report.value(r, SH.sourceShape)
        owner = shape if isinstance(shape, rdflib.URIRef) else next(shapes.subjects(SH.property, shape), shape)
        val = report.value(r, SH.value)
        out.append(dict(record=str(report.value(r, SH.focusNode)).removeprefix(REC), rule=str(owner).removeprefix(ONT),
                        message=str(report.value(r, SH.resultMessage)), value=str(val).removeprefix(REC) if val is not None else None))
    return sorted(out, key=lambda x: (x["rule"], x["record"], x["value"] or ""))
