const fs=require('fs');for(const f of ['Problem','Ontology','Payoff','Verdict']){const s=fs.readFileSync(`${__dirname}/pages/${f}.dc.html`,'utf8');const js=s.match(/data-dc-script[^>]*>\n([\s\S]*?)<\/script>/)[1];
const c=new (new Function('class DCLogic{constructor(p){this.props=p||{};this.state={}}setState(s){Object.assign(this.state,s)}}\n'+js+';return Component')())({});let v=c.renderVals();
const h=[...s.split('data-dc-script')[0].matchAll(/\{\{\s*([\w.]+)\s*\}\}/g)].map(m=>m[1].split('.')[0]),l=[...s.matchAll(/as="(\w+)"/g)].map(m=>m[1]);
console.log(f,'missing',[...new Set(h)].filter(x=>!(x in v)&&!l.includes(x)));
if(v.asks)for(let i=0;i<3;i++){v.asks[i].pick();v=c.renderVals();console.log(v.asks[i].text,v.answers.map(x=>x.n).join(' / '))}
if(v.flip){v.flip();console.log(c.renderVals().steps.map(x=>x.n).join(' '))}}
