// Compares every page and option in the running app with its design, at three sizes: words, position, size, weight and colour.
// Also checks that nothing on any screen, Explore included, runs off the side. Needs the app running and Google Chrome on a Mac.
const fs = require("fs"), http = require("http"), { execFile } = require("child_process");
const T = fs.mkdtempSync(require("os").tmpdir() + "/compare-"), APP = 8770;
const names = ["Problem", "Ontology", "Payoff", "Verdict"], designs = require("./expand.js");
const pairs = Object.entries(designs).map(([n, html]) => { const [, name, k] = n.match(/^(\w+)(?: \((\d)\))?$/); return { n, html, at: `#/${names.indexOf(name) + 1}/${+(k || 0) + 1}` }; });
const EXPLORE = ["", "/account", "/terms", "/terms/Customer", "/outage", "/agents", "/ask", "/results"].map((x) => "#/explore" + x);

async function inside() {
  const R = [], SIZES = [[1100, 650], [1440, 800], [390, 844]], wait = (t) => new Promise((r) => setTimeout(r, t));
  const show = async (w, h, how) => {
    const f = document.createElement("iframe");
    f.style.cssText = `border:0;width:${w}px;height:${h}px`;
    how(f);
    document.body.append(f);
    await new Promise((r) => (f.onload = r));
    for (let i = 0; i < 100 && (!f.contentDocument.querySelector("h1") || f.contentDocument.querySelector(".waiting")); i++) await wait(30);
    await f.contentDocument.fonts.ready;
    await wait(80);
    return f;
  };
  const read = (d) => {
    d.body.normalize(); // React splits a sentence into several pieces of text
    const out = [], walk = d.createTreeWalker(d.body, 5), hex = (c) => c.replace(/\s/g, "");
    for (let n = walk.currentNode; n; n = walk.nextNode()) {
      if (n.nodeType === 3) {
        const text = n.data.replace(/\s+/g, " ").trim(), p = n.parentElement;
        if (!text || /^(STYLE|SCRIPT|TITLE)$/.test(p.tagName)) continue;
        const r = d.createRange(); r.selectNodeContents(n);
        const b = r.getBoundingClientRect(), s = d.defaultView.getComputedStyle(p);
        if (b.width) out.push({ what: "“" + text + "”", at: [b.x, b.y, b.width, b.height], look: [s.fontSize, s.fontWeight, hex(s.color), s.fontFamily.split(",")[0].replace(/["']/g, ""), s.textDecorationLine].join(" ") });
      } else {
        const s = d.defaultView.getComputedStyle(n), b = n.getBoundingClientRect(), bg = hex(s.backgroundColor), line = parseFloat(s.borderBottomWidth);
        if (b.width && b.height && (line || (bg !== "rgba(0,0,0,0)" && bg !== "rgb(255,255,255)"))) out.push({ what: "box", at: [b.x, b.y, b.width, b.height], look: [bg, line && hex(s.borderBottomColor), line, s.borderTopWidth, s.borderBottomLeftRadius].join(" ") });
      }
    }
    return out;
  };
  let seen = 0, worst = 0;
  for (const p of PAIRS) for (const [w, h] of SIZES) {
    const a = await show(w, h, (f) => (f.srcdoc = p.html)), b = await show(w, h, (f) => (f.src = "/?" + Math.random() + p.at)), x = read(a.contentDocument), y = read(b.contentDocument), name = `${p.n} ${w}x${h}`;
    if (x.length !== y.length) R.push(`${name}: the design has ${x.length} parts, the app ${y.length}`);
    for (let i = 0; i < Math.min(x.length, y.length); i++) {
      seen++;
      const off = Math.max(...x[i].at.map((v, k) => Math.abs(v - y[i].at[k])));
      worst = Math.max(worst, off);
      if (x[i].what !== y[i].what || x[i].look !== y[i].look || off > 1.5) { R.push(`${name}: design ${x[i].what} ${x[i].look} @${x[i].at.map(Math.round)} | app ${y[i].what} ${y[i].look} @${y[i].at.map(Math.round)}`); if (R.length > 60) break; }
    }
    const tall = b.contentDocument.documentElement.scrollHeight, most = w > 760 ? h : 1266;
    if (tall > most) R.push(`${name}: the app is ${tall}px tall, limit ${most}`);
    a.remove(); b.remove();
  }
  for (const at of SCREENS) for (const [w, h] of SIZES) {
    const f = await show(w, h, (f) => (f.src = "/?" + Math.random() + at)), d = f.contentDocument;
    if (d.documentElement.scrollWidth > w + 1) R.push(`${at} ${w}x${h}: ${d.documentElement.scrollWidth}px wide`);
    f.remove();
  }
  document.body.innerHTML = "<pre></pre>";
  document.querySelector("pre").textContent = [`${PAIRS.length * 3} page views and ${seen} parts compared, largest shift ${worst.toFixed(1)}px. ${SCREENS.length * 3} Explore views checked.`, ...(R.length ? R : ["Everything matches."])].join("\n");
}

const page = `<!doctype html><meta charset=utf-8><body><script>const PAIRS=${JSON.stringify(pairs).replace(/<\//g, "<\\/")},SCREENS=${JSON.stringify(EXPLORE)};(${inside})().catch(e=>{document.body.innerHTML='<pre></pre>';document.querySelector('pre').textContent='failed '+e.stack})</script>`;
const server = http.createServer((q, r) => {
  if (q.url === "/compare") return r.setHeader("content-type", "text/html"), r.end(page);
  q.pipe(http.request({ host: "127.0.0.1", port: APP, path: q.url, method: q.method, headers: { ...q.headers, host: "127.0.0.1" } }, (a) => (r.writeHead(a.statusCode, a.headers), a.pipe(r))).on("error", () => r.destroy()));
}).listen(0, "127.0.0.1", () => {
  execFile("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", ["--headless=new", "--disable-gpu", "--user-data-dir=" + T, "--window-size=1600,1000", "--virtual-time-budget=120000", "--dump-dom", `http://127.0.0.1:${server.address().port}/compare`], { timeout: 110000, maxBuffer: 1e8 }, (e, o = "") => {
    const text = (o.match(/<pre>([\s\S]*?)<\/pre>/) || [, "no result " + (e || "")])[1];
    console.log(text);
    server.close(); server.closeAllConnections();
    process.exitCode = text.includes("Everything matches") ? 0 : 1;
  });
});
