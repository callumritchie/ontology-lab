// expands each board to plain HTML, then measures it in headless Chrome at three sizes
const fs=require('fs'),{execFileSync}=require('child_process');
const T=fs.mkdtempSync(require('os').tmpdir()+'/pages-');
const out=require('./expand.js');
const page=`<body><script>const P=${JSON.stringify(out).replace(/<\//g,'<\\/')};(async()=>{const R=[];for(const [n,h] of Object.entries(P))for(const [w,H] of [[1100,650],[1440,800],[390,844]]){const f=document.createElement('iframe');f.style.cssText='border:0;width:'+w+'px;height:'+H+'px';f.srcdoc=h;document.body.append(f);await new Promise(r=>f.onload=r);const d=f.contentDocument;await d.fonts.ready;await new Promise(r=>setTimeout(r,60));const root=d.body.firstElementChild.tagName==='DIV'?d.body.firstElementChild:d.querySelector('body > div');
const t=[...root.children].filter(e=>e.tagName!=='HEADER').map(e=>e.innerText).join(' ').replace(root.querySelector('.code')?.innerText||'\u0000','');const words=t.split(/\\s+/).filter(x=>/[\\p{L}\\d]/u.test(x)).length;
const small=[...root.querySelectorAll('*')].filter(e=>[...e.childNodes].some(c=>c.nodeType===3&&c.data.trim())&&parseFloat(getComputedStyle(e).fontSize)<16).length;
const clip=[...root.querySelectorAll('*')].filter(e=>e.getBoundingClientRect().right>w+1).length;
R.push([n,w+'x'+H,'height',d.documentElement.scrollHeight,'words',words,'headings',root.querySelectorAll('h1,h2,h3').length,'small',small,'offside',clip,'font',d.fonts.check('16px Overpass')].join(' '));f.remove()}document.body.innerHTML='<pre>'+R.join('\\n')+'</pre>'})()</script>`;
fs.writeFileSync(T+'/limits.html',page);
const o=execFileSync('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',['--headless=new','--disable-gpu','--user-data-dir='+T+'/chrome','--window-size=1600,1000','--virtual-time-budget=20000','--dump-dom','file://'+T+'/limits.html'],{encoding:'utf8',stdio:['ignore','pipe','ignore'],timeout:55000,maxBuffer:1e8});
console.log((o.match(/<pre>([\s\S]*?)<\/pre>/)||[,'no result'])[1]);
