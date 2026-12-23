import owlrl
import pyoxigraph as ox
import rdflib

from pipeline.graph import G_INFERRED, G_STATED, ONT, XSD, Knowledge


def to_rdflib(t):
    if isinstance(t, ox.NamedNode):
        return rdflib.URIRef(t.value)
    kind = t.datatype.value  # rdflib treats a plain string and an explicit xsd:string as different, so use the plain form
    return rdflib.Literal(t.value) if kind == XSD + "string" else rdflib.Literal(t.value, datatype=rdflib.URIRef(kind))


def test_engine_agrees_with_a_standard_owl_reasoner():
    """owlrl is slow and general; ours is fast and explains itself. On our vocabulary they must derive the same facts."""
    ours = Knowledge(off=[r.id for r in Knowledge().rules.values() if r.kind == "rule"])
    skip = "record/case/"  # hundreds of near-identical cases add minutes and no new axioms, so keep a handful
    keep = lambda s: skip not in s or s.endswith(("1", "2"))
    g = rdflib.Graph().parse("ontology/core.ttl")
    for q in ours.store.quads_for_pattern(None, None, None, G_STATED):
        if keep(q.subject.value):
            g.add(tuple(to_rdflib(x) for x in (q.subject, q.predicate, q.object)))
    before = set(g)
    owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(g)
    is_rec = lambda t: "marlpit.example/record/" in str(t)
    theirs = {(str(s), str(p), str(o)) for s, p, o in set(g) - before
              if is_rec(s) and (str(p).startswith(ONT) or (p == rdflib.RDF.type and str(o).startswith(ONT)))}
    mine = {(q.subject.value, q.predicate.value, q.object.value) for q in ours.store.quads_for_pattern(None, None, None, G_INFERRED) if keep(q.subject.value) and is_rec(q.subject.value)}
    assert sum("/case/" in s for s, _, _ in mine) > 100  # the sample really is in the comparison
    assert mine - theirs == set()
    assert theirs - mine == set()
