"""Builds the four page designs into design/pages, and the words and figures the app shows (ui/src/story.json) from the same source.
Needs the app running (python -m server), which supplies the figures."""
import json,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
P=str(HERE/'pages')+'/'
INK,SOFT,PANEL,M,EDGE='#0d1b2a','#405062','#e6ecf2','#b8339a','#aab7c5'
MONO="'Overpass Mono', Menlo, monospace"
NAV=[('Problem.dc.html','Problem'),('Ontology.dc.html','Ontology'),('Payoff.dc.html','Payoff'),('Verdict.dc.html','Verdict')]
STORY=[]
def page(file,claim,picture,sowhat,script,extra='',sub='',**content):
    STORY.append(dict(name=dict(NAV)[file],claim=claim,sub=re.sub(r'<a [^>]*>(.*?)</a>',r'[\1]',sub),sowhat=sowhat,**content))
    sub=f'<p style="margin: -8px 0 0; font-size: 20px; color: {SOFT}">{sub}</p>' if sub else ''
    i=[f for f,_ in NAV].index(file)
    head=claim.replace('“How many customers do we have?”','<span style="display: inline-block">“How many customers do we have?”</span>')
    nav=''.join(f'<a href="{f}" {"aria-current=page" if j==i else ""} style="display: inline-flex; align-items: center; min-height: 44px; text-decoration: none; color: {INK if j==i else SOFT}; font-weight: {700 if j==i else 400}">{j+1}. {n}</a>' for j,(f,n) in enumerate(NAV))
    go=(NAV[i+1][0],'Next') if i<3 else ('Problem.dc.html','Explore the detail')
    html=f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{claim}</title>
<script src="./support.js"></script>
</head>
<body>
<x-dc>
<helmet>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Overpass:wght@400;600;700;800&family=Overpass+Mono:wght@400;600&display=swap">
<style>
body{{margin:0;background:#ffffff}}
button{{font:inherit;color:inherit;cursor:pointer;transition:background-color 140ms ease,border-color 140ms ease}}
button:focus-visible,a:focus-visible{{outline:3px solid {INK};outline-offset:2px}}
.bar a:focus-visible{{outline-color:#ffffff}}
@media (hover:hover) and (pointer:fine){{.lift:hover{{background-color:#f3f6f9}}.bar a:hover{{background-color:{PANEL}}}}}
{extra}
</style>
</helmet>
<div style="min-height: 100vh; box-sizing: border-box; background: #ffffff; color: {INK}; font-family: Overpass, 'Helvetica Neue', Arial, sans-serif; font-size: 18px; line-height: 1.4; padding: 16px clamp(18px, 4vw, 56px) 28px; display: flex; flex-direction: column; gap: 20px">
<header style="display: flex; flex-wrap: wrap; gap: 0 32px; align-items: center; justify-content: space-between; font-size: 16px"><strong style="font-weight: 700">Ontology lab</strong><nav aria-label="Pages" style="display: flex; flex-wrap: wrap; gap: 0 26px">{nav}<a href="Problem.dc.html" style="display: inline-flex; align-items: center; min-height: 44px; color: {SOFT}; text-underline-offset: 4px">Explore</a></nav></header>
<h1 style="margin: 0; font-size: clamp(32px, 4.3vw, 58px); line-height: 1.05; font-weight: 800; letter-spacing: -0.035em; text-wrap: balance">{head}</h1>
{sub}
<div style="flex: 1; min-height: 0; display: flex; flex-direction: column; justify-content: center; gap: 22px">
{picture}
</div>
<div class="bar" style="background: {INK}; color: #ffffff; border-radius: 16px; padding: 18px 20px 18px 28px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 14px 32px"><p style="margin: 0; flex: 1 1 420px; font-size: 23px; line-height: 1.3; font-weight: 600; text-wrap: pretty"><span style="color: #f3a9e0">So what?</span> {sowhat}</p><a href="{go[0]}" style="display: inline-flex; align-items: center; min-height: 50px; padding: 0 28px; border-radius: 10px; background: #ffffff; color: {INK}; font-weight: 700; text-decoration: none">{go[1]}</a></div>
</div>
</x-dc>
<script type="text/x-dc" data-dc-script data-props='{{"$preview":{{"width":1280,"height":720}}}}'>
{script}
</script>
</body>
</html>
'''
    open(P+file,'w').write(html)

# 1. pick an example question; every answer carries the meaning behind it. Figures: q.py, q2.py, q3.py, each by two routes
import urllib.request
A=json.load(urllib.request.urlopen('http://127.0.0.1:8770/api/accounts'))
got=[sum(a['counts'][t] for a in A) for t in ('company','account_management','finance')]; assert got==[136,125,104]
ASKS=[
 ('How many customers do we have?','“Customer” means','customers',[
  ('Shared company rule','any open customer account, even if it’s leaving',136),('Account Management team','open customer accounts that aren’t leaving',125),('Finance team','any account with an active subscription',104)]),
 ('How many customers did the outage hit?','“Hit” means','customers',[
  ('Shared company rule','was in the failed region, with the broken feature',8),('Support team','was in the failed region, whatever they use',23),('Product team','the company rule, plus beta features and test workspaces',10)]),
 ('How many major incidents this year?','“Major incident” means','incidents',[
  ('Shared company rule','critical service down for an hour or more',15),('Support team','critical service down or slow for 30 minutes or more',24)])]
page('Problem.dc.html','A simple question can have several right answers',f'''<div role="group" aria-label="Example questions" style="display: flex; flex-wrap: wrap; gap: 10px"><sc-for list="{{{{ asks }}}}" as="q" hint-placeholder-count="3"><button class="lift" onClick="{{{{ q.pick }}}}" aria-pressed="{{{{ q.on }}}}" style="min-height: 52px; border: 3px solid {{{{ q.edge }}}}; border-radius: 12px; background: #ffffff; padding: 6px 13px; font-size: 17px; line-height: 1.25; font-weight: {{{{ q.weight }}}}; text-align: left">{{{{ q.text }}}}</button></sc-for></div>
<div class="answers" aria-live="polite" style="display: grid; gap: 16px"><sc-for list="{{{{ answers }}}}" as="a" hint-placeholder-count="3"><div style="background: {PANEL}; border-radius: 14px; padding: 13px 20px; display: flex; flex-direction: column; gap: 4px"><strong style="font-size: 21px; line-height: 1.25; font-weight: 700">{{{{ a.who }}}}</strong><p class="says" style="margin: 0; font-size: 19px; line-height: 1.35"><span style="color: #a82c8c; font-weight: 700">{{{{ a.term }}}}</span> {{{{ a.means }}}}</p><p style="margin: auto 0 0; line-height: 1.1"><span class="lab" style="display: block; font-size: 17px; margin-bottom: 2px">Answer:</span> <strong class="n" style="font-size: 40px; font-weight: 800; letter-spacing: -0.04em">{{{{ a.n }}}} {{{{ a.unit }}}}</strong></p></div></sc-for></div>''',
'An AI agent has to know whose meaning you want.',
'const Q = '+json.dumps(ASKS,ensure_ascii=False)+''';
class Component extends DCLogic {
  constructor(props) { super(props); this.state = { ask: 0 }; }
  renderVals() {
    const k = this.state.ask, [, term, unit, answers] = Q[k];
    return { answers: answers.map(([who, means, n]) => ({ who, term, means, n, unit })),
      asks: Q.map(([text], i) => ({ text, on: i === k, weight: i === k ? 700 : 400, edge: i === k ? '#b8339a' : '#c3cdd8', pick: () => this.setState({ ask: i }) })) };
  }
}''','.answers{grid-template-columns:repeat(3,minmax(0,1fr))}.says{min-height:4.05em}@media (max-width:760px){.answers{grid-template-columns:minmax(0,1fr);gap:10px!important}.says{min-height:0}.answers>div{padding:12px 16px!important}.n{font-size:34px!important}.lab{display:inline!important}}','Three examples from Marlpit, our invented company.',
asks=[dict(text=q,term=t,unit=u,answers=[dict(who=w,means=m,n=n) for w,m,n in a]) for q,t,u,a in ASKS])

# 2. each word as linked boxes; the code in a box is that term's real name in the files
O=str(HERE.parent/'worlds/ambiguity/ontology')+'/'
SRC=open(O+'core.ttl').read()+open(O+'extra.ttl').read()
def code(t):
    for n in re.findall(r'[A-Za-z]+',re.sub('"[^"]*"','',t)): assert re.search(rf'(mp|owl):{n}\b',SRC),n
    return f'<code style="font-family: {MONO}; font-size: 16px; line-height: 1.3; color: {SOFT}; overflow-wrap: anywhere">{t}</code>'
def bx(t,sub,c,edge=EDGE,big=22,row=''): return f'''<div style="border: 3px solid {edge}; border-radius: 14px; padding: 10px 16px; min-width: 0; box-sizing: border-box; display: flex; {row or 'flex-direction: column; justify-content: center'}; gap: 2px 20px"><strong style="font-size: {big}px; line-height: 1.25; font-weight: 700">{t}</strong>{f'<span>{sub}</span>' if sub else ''}{code(c)}</div>'''
def ar(t,c,a='→'): return f'''<div class="ln" style="display: flex; flex-direction: column; align-items: center; text-align: center; line-height: 1.25; min-width: 0"><span>{t}</span><span class="arrow" aria-hidden="true" style="font-size: 32px; line-height: 1; color: {M}">{a}</span>{code(c) if c else ''}</div>'''
stack=lambda *b: '<div style="display: flex; flex-direction: column; gap: 10px; min-width: 0">'+''.join(b)+'</div>'
LINE='flex-wrap: wrap; align-items: baseline; justify-content: space-between'
B=lambda t,c,sub='',edge='',big=False: dict(kind='box',t=t,c=c,sub=sub,edge=edge,big=big)
L=lambda t,c,back=False: dict(kind='link',t=t,c=c,back=back)
WORDS=[
 dict(text='Customer',shape='d1',parts=[B('Customer','AccountManagementCustomer','to Account Management','main',True),L('means','equivalentClass'),B('Live customer','LiveCustomer',edge='ink'),L('when both are true','intersectionOf'),[B('Kind is customer','accountKind "customer"'),B('Stage is live','lifecycle "L"')]]),
 dict(text='Hit',shape='d2',parts=[B('Customer','Customer',edge='ink'),L('has a','hasWorkspace'),B('Live workspace','LiveWorkspace'),L('based in','homeRegion'),B('Region','Region'),L('happened in','inRegion',True),B('Incident','Incident',edge='ink')],
  so=dict(t='So, to Support, the incident “hit” the customer',c='supportAffectedBy')),
 dict(text='Major incident',shape='d3',parts=[B('Major incident','SupportMajorIncident','to Support','main',True),L('when all three are true',''),[B('Takes down a critical service','takesDown CriticalService'),B('Is an outage or a slowdown','impact'),B('Lasts 30 minutes or more','startedAt endedAt')]])]
def draw(x,row=''):
    if isinstance(x,list): return stack(*[draw(y,LINE if len(x)>2 else '') for y in x])
    if x['kind']=='link': return ar(x['t'],x['c'],'←' if x['back'] else '→')
    return bx(x['t'],x['sub'],x['c'],dict(main=M,ink=INK).get(x['edge'],EDGE),30 if x['big'] else 22,row)
under=lambda x: f'''<div style="margin: 0 40px; border: 3px solid {M}; border-top: 0; border-radius: 0 0 14px 14px; padding: 12px 16px; text-align: center"><strong style="font-size: 22px; font-weight: 700">{x['t']}</strong> &nbsp;{code(x['c'])}</div>'''
MAPS=[(w['text'],w['shape'],''.join(map(draw,w['parts'])),under(w['so']) if 'so' in w else '') for w in WORDS]
maps=''.join(f'<div style="display: {{{{ show{n} }}}}; flex-direction: column; gap: 0"><div class="map {k}" style="display: grid; align-items: center; gap: 12px">{h}</div>{x}</div>' for n,(w,k,h,x) in enumerate(MAPS))
page('Ontology.dc.html','An ontology is a map of linked meanings',f'''<div role="group" aria-label="Words from page 1" style="display: flex; flex-wrap: wrap; gap: 10px"><sc-for list="{{{{ words }}}}" as="q" hint-placeholder-count="3"><button class="lift" onClick="{{{{ q.pick }}}}" aria-pressed="{{{{ q.on }}}}" style="min-height: 48px; border: 3px solid {{{{ q.edge }}}}; border-radius: 12px; background: #ffffff; padding: 4px 18px; font-size: 18px; font-weight: 600">{{{{ q.text }}}}</button></sc-for></div>
<div class="maps" style="display: flex; flex-direction: column; justify-content: center">{maps}</div>''',
'People can read it, and a computer can follow the links.',
'const W = '+json.dumps([m[0] for m in MAPS])+''';
class Component extends DCLogic {
  constructor(props) { super(props); this.state = { word: 0 }; }
  renderVals() {
    const k = this.state.word, out = {};
    W.forEach((w, i) => { out['show' + i] = i === k ? 'flex' : 'none'; });
    out.words = W.map((text, i) => ({ text, on: i === k, edge: i === k ? '#b8339a' : '#c3cdd8', pick: () => this.setState({ word: i }) }));
    return out;
  }
}''','.maps{min-height:200px}.d1{grid-template-columns:minmax(0,1.5fr) auto minmax(0,1fr) auto minmax(0,1.25fr)}.d2{grid-template-columns:minmax(0,1fr) auto minmax(0,1.15fr) auto minmax(0,.8fr) auto minmax(0,1fr)}.d3{grid-template-columns:minmax(0,1fr) 150px minmax(0,2fr)}@media (max-width:760px){.map{grid-template-columns:minmax(0,1fr);gap:6px!important}.arrow{transform:rotate(90deg);font-size:24px!important}.ln{flex-direction:row!important;justify-content:center;gap:12px}.maps{min-height:0}}',
f'Pick a word from page 1. The code is each term’s name in the <a href="https://github.com/callumritchie/ontology-lab/tree/app/worlds/ambiguity/ontology" target="_blank" rel="noopener" style="color: {INK}; font-weight: 600; text-underline-offset: 3px">ontology’s text files</a>.',words=WORDS)

# 3. one real customer followed through the links, then the total; paths and totals checked in failures.py
FAIL=json.load(open(HERE/'failures.json')); assert [f['n'] for f in FAIL]==[79,61,38]
TALE=[('Clocking in breaks','Clock-in system','in the UK and US','Timesheets','Ivybridge Hotels','uk','in the UK'),
 ('Holiday requests break','Holiday system','in Europe and Asia-Pacific','Holiday requests','Tarn Hotels','eu','in Europe'),
 ('File storage breaks','File storage','in Europe','Staff documents','Dunmore Kitchens','eu','in Europe')]
for f,t in zip(FAIL,TALE): assert any(x[0]==t[4] and x[3]==t[5] for x in f['paths']) and t[5] in f['regions'].split(',')
FD=[dict(what=t[0],sys=t[1],where='Broken '+t[2],feat=t[3],who=t[4],place='A customer '+t[6],n=f['n']) for f,t in zip(FAIL,TALE)]
def fb(t,sub,edge): return f'''<div style="border: 3px solid {edge}; border-radius: 14px; padding: 10px 16px; min-width: 0; min-height: 76px; box-sizing: border-box; display: flex; flex-direction: column; justify-content: center"><strong style="font-size: 22px; line-height: 1.25; font-weight: 700">{t}</strong><span>{sub}</span></div>'''
page('Payoff.dc.html','A computer can follow the links to an answer',f'''<div role="group" aria-label="What broke" style="display: flex; flex-wrap: wrap; gap: 10px"><sc-for list="{{{{ words }}}}" as="q" hint-placeholder-count="3"><button class="lift" onClick="{{{{ q.pick }}}}" aria-pressed="{{{{ q.on }}}}" style="min-height: 48px; border: 3px solid {{{{ q.edge }}}}; border-radius: 12px; background: #ffffff; padding: 4px 18px; font-size: 18px; font-weight: 600">{{{{ q.text }}}}</button></sc-for></div>
<div aria-live="polite"><div class="chain" style="display: grid; align-items: center; gap: 12px">{fb('{{ sys }}','{{ where }}',INK)}{ar('is needed for','')}{fb('{{ feat }}','Part of the app',EDGE)}{ar('paid for by','')}{fb('{{ who }}','{{ place }}',INK)}</div>
<div style="margin: 0 40px; border: 3px solid {M}; border-top: 0; border-radius: 0 0 14px 14px; padding: 12px 16px; text-align: center; font-size: 22px; line-height: 1.3; font-weight: 700">So {{{{ who }}}} has a problem</div>
<p style="margin: 18px 0 0; text-align: center; font-size: 22px; line-height: 1.3">Check every customer the same way: <strong class="n" style="font-size: 34px; font-weight: 800; letter-spacing: -0.03em; white-space: nowrap">{{{{ n }}}} have a problem</strong></p></div>''',
'Nobody has to check each customer by hand. The computer does it in one go.',
'const F = '+json.dumps(FD,ensure_ascii=False)+''';
class Component extends DCLogic {
  constructor(props) { super(props); this.state = { word: 0 }; }
  renderVals() {
    const k = this.state.word;
    return Object.assign({}, F[k], { words: F.map((f, i) => ({ text: f.what, on: i === k, edge: i === k ? '#b8339a' : '#c3cdd8', pick: () => this.setState({ word: i }) })) });
  }
}''','.chain{grid-template-columns:minmax(0,1.1fr) auto minmax(0,1fr) auto minmax(0,1fr)}@media (max-width:760px){.chain{grid-template-columns:minmax(0,1fr);gap:6px!important}.arrow{transform:rotate(90deg);font-size:24px!important}.ln{flex-direction:row!important;justify-content:center;gap:12px}}',
'Marlpit makes an app for planning staff shifts. Part of it breaks. Which customers have a problem?',
words=[dict(f,text=f['what'],undecided=x['undecided']) for f,x in zip(FD,FAIL)])

# 4. which situation is closest to yours; scores come live from /api/results
import urllib.request
RES={t['id']:t['setups'] for t in json.load(urllib.request.urlopen('http://127.0.0.1:8770/api/results'))['tests']}
KIND=[('B','A written document','The AI reads the rules'),('E','Database code','Rules built into the data'),('D','An ontology','A map of linked meanings')]
SIT=[('A few rules','main-base',[79,79,75],'Too close to call, so pick whichever is easiest for you.'),
 ('Hundreds of rules','main-scale',[65,83,75],'Database code did best, but that could be luck.'),
 ('Teams use words differently','main-ambiguity',[71,81,83],'Ontology and database code were about level. The ontology cost about three times as much.'),
 ('Many separate systems',None,None,'Not tested yet. We’d expect an ontology to help most here.')]
VD=[]
for t,k,want,say in SIT:
    row=[]
    for n,(c,_,_) in enumerate(KIND):
        if k: pc=int(RES[k][c]['score']*100+.5); assert pc==want[n],(t,c,pc)
        row.append(dict(pc=f'{pc}%',w=f'{pc}%',cost=f"{RES[k][c]['usd']*100:.1f}¢") if k else dict(pc='?',w='0%',cost='?'))
    VD.append(dict(text=t,say=say,**{f'{f}{n}':r[f] for n,r in enumerate(row) for f in r}))
def vrow(n,name,sub): return f'''<div class="vr" style="display: grid; align-items: center; gap: 4px 20px"><div><strong style="font-size: 20px; line-height: 1.25; font-weight: 700">{name}</strong><span class="sub" style="display: block; font-size: 16px; line-height: 1.3; color: {SOFT}">{sub}</span></div><div class="bar" style="height: 30px; border-radius: 4px; background: {PANEL}"><div style="height: 30px; width: {{{{ w{n} }}}}; border-radius: 4px; background: {M if n==2 else '#66788a'}"></div></div><strong style="font-size: 24px; font-weight: 800; letter-spacing: -0.03em">{{{{ pc{n} }}}}</strong><span style="font-size: 18px">{{{{ cost{n} }}}}</span></div>'''
head=f'<div class="vr vh" style="display: grid; gap: 4px 20px; font-size: 16px; color: {SOFT}"><span>How the AI gets the rules</span><span class="bar">Questions it got right</span><span class="hp"></span><span>Cost each</span></div>'
page('Verdict.dc.html','Do you need an ontology? It depends',f'''<div role="group" aria-label="Your situation" style="display: flex; flex-wrap: wrap; gap: 10px"><sc-for list="{{{{ words }}}}" as="q" hint-placeholder-count="4"><button class="lift" onClick="{{{{ q.pick }}}}" aria-pressed="{{{{ q.on }}}}" style="min-height: 48px; border: 3px solid {{{{ q.edge }}}}; border-radius: 12px; background: #ffffff; padding: 4px 18px; font-size: 18px; font-weight: 600">{{{{ q.text }}}}</button></sc-for></div>
<div aria-live="polite" style="display: flex; flex-direction: column; gap: 10px">{head}{''.join(vrow(n,a,b) for n,(_,a,b) in enumerate(KIND))}<p style="margin: 6px 0 0; font-size: 22px; line-height: 1.3; font-weight: 700">{{{{ say }}}}</p></div>''',
'Start simple. Consider an ontology when many teams and systems must share the same meanings.',
'const V = '+json.dumps(VD,ensure_ascii=False)+''';
class Component extends DCLogic {
  constructor(props) { super(props); this.state = { word: 0 }; }
  renderVals() {
    const k = this.state.word;
    return Object.assign({}, V[k], { words: V.map((v, i) => ({ text: v.text, on: i === k, edge: i === k ? '#b8339a' : '#c3cdd8', pick: () => this.setState({ word: i }) })) });
  }
}''','.vr{grid-template-columns:250px minmax(0,1fr) 62px 84px}@media (max-width:760px){.vr{grid-template-columns:minmax(0,1fr) auto auto;gap:4px 14px!important}.vr .bar{grid-column:1/-1;order:9;height:16px!important}.vr .bar div{height:16px!important}.vh .bar,.vh .hp{display:none}}',
'We asked an AI 24 questions, giving it the rules three ways. Which situation is closest to yours?',
kinds=[dict(name=a,sub=b) for _,a,b in KIND],words=[dict(text=v['text'],say=v['say'],rows=[dict(right=v[f'pc{n}'],width=v[f'w{n}'],cost=v[f'cost{n}']) for n in range(3)]) for v in VD])

(HERE.parent/'ui/src/story.json').write_text(json.dumps(STORY,ensure_ascii=False,indent=1)+'\n')
