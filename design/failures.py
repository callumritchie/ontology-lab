"""Works out who each failure on page 3 affected, by two methods that must agree. Run from the repo root."""
import sys,json; from pathlib import Path; sys.path.insert(0,'.')
from pipeline.graph import ROOT, Knowledge
from evals.team_reference import WORLDS
from evals.reference import Unknown
import evals.team_graph as tg
db=ROOT/'worlds/ambiguity/company.sqlite'; k=Knowledge(db,ontology=ROOT/'worlds/ambiguity/ontology'); W=WORLDS['Customer Promises'](db); G=tg.Shared(k); out=[]
for i,feat,want in (('INC-0402-17','Timesheet approval','Hotels'),('INC-0714-36','Leave requests','Hotels'),('INC-0802-39','Staff document vault','Tarn Hotels')):
    g=set(G.hit(i)); py=set(); un=[]
    for a in W.accounts:
        try:
            if W.is_customer(a) and W.affected(a,i): py.add(a)
        except Unknown: un.append(a)
    assert g==py
    day=W.incidents[i]['started_at'][:10]
    rows=k.rows(f"""SELECT DISTINCT ?id ?n ?p ?s ?rl {{ ?i mp:recordId '{i}' ; mp:failed ?sv ; mp:impairs ?x ; mp:inRegion ?rr . ?sv rdfs:label ?s . ?x mp:requires ?sv ; rdfs:label '{feat}' . ?pr mp:includes ?x ; rdfs:label ?p . ?a a mp:Customer ; mp:recordId ?id ; rdfs:label ?n ; mp:holds ?sub ; mp:hasWorkspace ?w . ?w a mp:LiveWorkspace ; mp:homeRegion ?rr . ?rr rdfs:label ?rl . ?sub a mp:UsableSubscription ; mp:startedOn ?st ; mp:forProduct ?pr . FILTER(?st <= '{day}'^^xsd:date) FILTER NOT EXISTS {{ ?sub mp:endedOn ?en FILTER(?en < '{day}'^^xsd:date) }} }}""")
    c=sorted({(r['n'].value,r['p'].value,r['s'].value,r['rl'].value) for r in rows if r['id'].value in g})
    print(i,W.incidents[i]['title'],W.incidents[i]['regions'],day,len(g),'undecided',len(un),'paths',len(c)); [print('  ',x) for x in c if 'Hotels' in x[0] or 'Kitchens' in x[0]]
    out.append(dict(id=i,n=len(g),undecided=len(un),feature=feat,regions=W.incidents[i]['regions'],paths=c))
json.dump(out,open(Path(__file__).with_name('failures.json'),'w'),indent=1)
