// expands each design into plain HTML, once per option
const fs=require('fs');
const out={};
for(const f of ['Problem','Ontology','Payoff','Verdict']){
 const s=fs.readFileSync(`${__dirname}/pages/${f}.dc.html`,'utf8'),js=s.match(/data-dc-script[^>]*>\n([\s\S]*?)<\/script>/)[1];
 const C=new Function('class DCLogic{constructor(p){this.state={}}setState(s){Object.assign(this.state,s)}}\n'+js+';return Component')();
 for(const alt of [0,1,2,3]){const c=new C({});let v=c.renderVals();if(alt){if(alt>2&&!(v.words&&v.words[alt]))continue;if(alt>1&&!(v.asks||v.words))continue;if(v.words)v.words[alt].pick();else if(v.flip)v.flip();else if(v.asks)v.asks[alt].pick();else continue;v=c.renderVals()}
 const val=x=>typeof x==='function'?'':String(x);
 let b=s.split('<x-dc>')[1].split('</x-dc>')[0].replace(/<\/?helmet>/g,'');
 b=b.replace(/<sc-for list="\{\{ (\w+) \}\}" as="(\w+)"[^>]*>([\s\S]*?)<\/sc-for>/g,(_,l,a,t)=>v[l].map(x=>t.replace(new RegExp(`\\{\\{ ${a}\\.(\\w+) \\}\\}`,'g'),(_,k)=>val(x[k]))).join('')).replace(/\{\{ (\w+) \}\}/g,(_,k)=>val(v[k]));
 out[f+(alt?' ('+alt+')':'')]='<!doctype html><meta name=viewport content="width=device-width">'+b}}
module.exports=out;
