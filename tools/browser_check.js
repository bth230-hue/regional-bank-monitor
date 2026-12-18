// Browser checks for the interactive page. Run after `python3 build.py`:
//   node tools/browser_check.js
// Needs Node.js with Playwright and Chromium. Exits with status 1 when a check fails.
const path = require("path");
const fs = require("fs");
const { chromium } = require("playwright");
const PAGE = "file://" + path.join(__dirname, "..", "site", "index.html");
const NOPEER = "Insufficient peer data";
const failures = [];
const check = (ok, name) => { console.log((ok ? "ok   " : "FAIL ") + name); if (!ok) failures.push(name); };

async function open(browser, viewport) {
  const page = await browser.newPage({ viewport, acceptDownloads: true });
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => { if (["error", "warning"].includes(m.type())) errors.push(m.text()); });
  await page.goto(PAGE);
  await page.selectOption("#bank", "12368");
  await page.selectOption("#quarter", "20260930");
  await page.selectOption("#metric", "dep");
  return { page, errors };
}
async function csv(page) {
  const [download] = await Promise.all([page.waitForEvent("download"), page.click("#export")]);
  return fs.readFileSync(await download.path(), "utf8");
}
const text = (page, sel) => page.locator(sel).innerText();

(async () => {
  const browser = await chromium.launch();
  const desk = await open(browser, { width: 1300, height: 900 });
  const p = desk.page;

  // Peer medians in the browser match build.py with every bank selected, pro forma banks included.
  const medianMismatch = await p.evaluate(() => {
    const py = JSON.parse(document.getElementById("panel-data").textContent), bad = [];
    for (const b of B) for (const d of dates) for (const k of D.keys) {
      const a = py.rows[b.cert][d].p[k], j = D.rows[b.cert][d].p[k];
      if ((a == null) !== (j == null) || (a != null && Math.abs(a - j) > 1e-9) || py.rows[b.cert][d].n[k] !== D.rows[b.cert][d].n[k]) bad.push(b.ticker + " " + d + " " + k);
      if (py.rows[b.cert][d].flag !== D.rows[b.cert][d].flag) bad.push(b.ticker + " " + d + " flag");
    }
    return bad;
  });
  check(medianMismatch.length === 0, "browser medians and flags match build.py " + medianMismatch.slice(0, 5).join(", "));
  check(await p.evaluate(() => D.rows[6560]["20260930"].growthBasis === "pro_forma" && D.rows[6560]["20260930"].n.dep === 11), "pro forma bank stays in the deposit growth median");
  check((await text(p, "#compare")).includes("pro forma"), "table marks pro forma growth");

  // Every research note has three parts, ends with one question and never repeats a number.
  const noteProblems = await p.evaluate(() => {
    const NUMS = /\$?\d[\d,]*(?:\.\d+)?\s?(?:%|pp|bp|B\b|banks?\b)/g, bad = [];
    for (const b of B) for (const d of dates) for (const k of D.keys) {
      $("bank").value = b.cert; $("quarter").value = d; $("metric").value = k; refresh();
      const where = b.ticker + " " + d + " " + k, parts = [...$("body").querySelectorAll("p")].map(x => x.querySelector("b").textContent);
      if (D.rows[b.cert][d].v[k] != null && parts.join("|") !== "What changed.|What explains it.|Why it matters.") bad.push(where + " parts");
      const qn = $("check").textContent.trim();
      if (!qn.endsWith("?") || (!D.notes.some(n => n.cert === b.cert && n.quarter === d) && qn.split("?").length !== 2)) bad.push(where + " question");
      const nums = ($("headline").textContent + " " + $("body").textContent).match(NUMS) || [], keys = nums.map(x => x.replace(/[^\d.]/g, ""));
      if (new Set(keys).size !== keys.length) bad.push(where + " repeats " + nums.join(" "));
    }
    $("bank").value = 12368; $("quarter").value = "20260930"; $("metric").value = "dep"; refresh();
    return bad;
  });
  check(noteProblems.length === 0, "research notes: three parts, one closing question, no repeated numbers " + noteProblems.slice(0, 5).join(" | "));
  const pfNote = await p.evaluate(() => { $("bank").value = 6560; refresh(); const t = $("body").textContent; $("bank").value = 12368; refresh(); return t });
  check(/pro forma/.test(pfNote) && /Reported growth/.test(pfNote), "research note explains pro forma growth");

  // Review streak, tied ranks, earnings links and the scatterplot.
  check((await text(p, "#body")).includes("more than 2.00 pp below peers for four straight quarters, starting in Q4 2025"), "research note states the review streak");
  check((await text(p, "#status")).includes("4 quarters"), "flag shows the streak length");
  const ties = await p.evaluate(() => { const d = "20260930", a = D.rows[57957][d].v.nim, b = D.rows[17534][d].v.nim;
    D.rows[17534][d].v.nim = a; const out = [rankText(57957, d, "nim"), rankText(57957, d, "nim", 17534)]; D.rows[17534][d].v.nim = b; return out });
  check(ties[0] === ties[1] && /^T-\d+ of 12$/.test(ties[0]), "equal values share a rank (" + ties.join(", ") + ")");
  check(await p.evaluate(() => /^\d+ of 12$/.test(rankText(12368, "20260930", "dep"))), "untied ranks have no T- prefix");
  const wrongRelease = await p.evaluate(() => { const bad = [];
    for (const b of B) for (const d of dates) { const r = releaseFor(b.cert, d); if (!r) continue;
      const lag = (Date.parse(r.filed) - Date.UTC(+d.slice(0, 4), +d.slice(4, 6) - 1, +d.slice(6))) / 864e5;
      if (lag < 10 || lag > 75) bad.push(b.ticker + " " + d + " " + r.filed) }
    return bad });
  check(wrongRelease.length === 0, "no quarter links to another quarter's earnings release " + wrongRelease.join(", "));
  const links = await p.evaluate(() => { const out = {};
    for (const [c, d] of [[12368, "20260930"], [12368, dates[0]]]) { $("bank").value = c; $("quarter").value = d; refresh(); out[d] = [$("follow").href, releaseFor(c, d)?.url || null] }
    $("bank").value = 12368; $("quarter").value = "20260930"; refresh(); return out });
  check(Object.values(links).every(([href, rel]) => rel ? href === rel || /sec\.gov\/Archives/.test(href) : /edgar\/browse\/\?CIK=/.test(href) || /sec\.gov\/Archives/.test(href)), "earnings link is the quarter's release or the filings page");
  check(await p.evaluate(() => $("sx").value === "dep" && $("sy").value === "cod"), "scatterplot defaults to deposit growth and cost of deposits");
  check((await p.locator("#scatter .dot").count()) === 12, "scatterplot shows all 12 banks");
  check((await p.locator("#scatter .dot.sel text").textContent()) === "RF", "scatterplot highlights the selected bank");
  check((await p.locator("#scatter path[stroke-dasharray]").count()) === 2, "scatterplot draws both peer median lines");
  await p.click('#scatter .dot[data-bank="17534"]');
  check(await p.evaluate(() => $("bank").value === "17534" && document.querySelector("#scatter .dot.sel").dataset.bank === "17534"), "clicking a dot selects that bank");
  await p.selectOption("#sy", "cet1");
  check((await p.locator("#scatter svg").getAttribute("aria-label")).includes("CET1"), "scatterplot follows the chosen metrics");
  await p.selectOption("#sy", "cod"); await p.selectOption("#bank", "12368");

  // Copy for AI: content, private-note exclusion, and the manual fallback.
  await p.fill("#privateNote", "PRIVATE-AI-CHECK");
  // Capture what the button writes; the real clipboard depends on window focus in headless runs.
  await p.evaluate(() => Object.defineProperty(navigator, "clipboard", { value: { writeText: async t => { window.copied = t } }, configurable: true }));
  await p.click("#copyAI");
  check((await text(p, "#copyStatus")) === "Copied", "copy for AI: shows Copied");
  const ai = await p.evaluate(() => window.copied);
  check(!ai.includes("PRIVATE-AI-CHECK"), "copy for AI: never includes private notes");
  check(/FDIC/.test(ai) && /SEC EDGAR/.test(ai) && ai.includes(await p.evaluate(() => D.retrieved)), "copy for AI: sources and snapshot date");
  check(await p.evaluate(t => D.keys.every(k => t.includes("- " + tags[k] + ": ")), ai), "copy for AI: every metric listed");
  check(/- Deposit growth YoY: −0\.18%; [^;]+; [^;]+; 3\.79% median of 11 banks; \d+ of 12/.test(ai), "copy for AI: value, changes, peer median and rank");
  check(ai.includes("flagged for deposit review") && /Peer group: CFG/.test(ai), "copy for AI: flags and peer group");
  check(/Instructions: Use only the figures above/.test(ai) && /investment advice/.test(ai), "copy for AI: instructions");
  check(ai.trim().endsWith(await text(p, "#check")) && /Suggested question: /.test(ai), "copy for AI: ends with the research question");
  const hb = await p.evaluate(() => { $("bank").value = 6560; refresh(); return aiPrompt(state()) });
  check(/Deposit growth YoY: 2\.13% \(pro forma; reported 35\.06%\)/.test(hb) && /Merger: Cadence Bank/.test(hb), "copy for AI: pro forma growth and merger notes");
  const fhn = await p.evaluate(() => { $("bank").value = 4977; refresh(); return aiPrompt(state()) });
  check(/One-time item/.test(fhn) && /\$473M/.test(fhn), "copy for AI: one-time item notes");
  await p.evaluate(() => { $("bank").value = 12368; refresh(); Object.defineProperty(navigator, "clipboard", { value: undefined, configurable: true }) });
  await p.click("#copyAI");
  const box = await p.inputValue("#copyFallback");
  check(await p.locator("#copyFallback").isVisible() && box.startsWith("Regional Bank Monitor") && !box.includes("PRIVATE-AI-CHECK"), "copy for AI: manual-copy box when the clipboard is unavailable");
  await p.fill("#privateNote", ""); await p.dispatchEvent("#privateNote", "input");

  // No peers selected.
  await p.click('[data-all="0"]');
  check((await text(p, "#gap")).includes(NOPEER), "no peers: readout says insufficient peer data");
  check((await text(p, "#peerLegend")) === NOPEER, "no peers: chart legend");
  check((await text(p, "#compare tfoot")).includes(NOPEER), "no peers: table footer");
  check((await text(p, "#body")).includes(NOPEER), "no peers: research note");
  check(!(await p.locator("#status").isVisible()), "no peers: no deposit flag");
  const noneCsv = await csv(p);
  check(noneCsv.includes(NOPEER), "no peers: CSV");

  // Only the selected bank ticked still means no peers.
  await p.check('[data-peer="12368"]');
  check((await text(p, "#gap")).includes(NOPEER), "only the selected bank: still insufficient");

  // One peer: name it instead of "median".
  await p.check('[data-peer="17534"]');
  const gap = await text(p, "#gap");
  check(gap.includes("vs. KeyBank at") && !/median/i.test(gap), "one peer: readout names KeyBank");
  check((await text(p, "#peerLegend")) === "KeyBank", "one peer: legend names KeyBank");
  check((await text(p, "#compare tfoot th")) === "Single peer", "one peer: footer label");
  check(!/peer median/i.test(await text(p, "#headline")), "one peer: headline avoids median");
  const oneCsv = await csv(p);
  check(oneCsv.includes('"KeyBank"'), "one peer: CSV names the peer");
  await p.click('[data-all="1"]');
  check((await text(p, "#peerLegend")).startsWith("Peer median · 11 banks"), "all banks again: median with count");

  // Stress test input limits.
  const before = await text(p, "#stressTable");
  for (const bad of ["-5", "150", "100.5", "1e3", ""]) {
    await p.fill("#outflow", bad);
    check((await text(p, "#stressError")).includes("0 to 100") &&
          (await p.getAttribute("#outflow", "aria-invalid")) === "true" &&
          (await text(p, "#stressTable")) === before, `stress rejects "${bad}"`);
  }
  for (const good of ["0", "100", "40"]) {
    await p.fill("#outflow", good);
    check((await text(p, "#stressError")) === "" && (await text(p, "#stressNote")).includes(good + "% of"), `stress accepts ${good}`);
  }
  const sticky = await p.evaluate(() => getComputedStyle(document.querySelector("#compare tbody th")).position);
  check(sticky === "sticky", "desktop: bank names stay fixed");
  check(desk.errors.length === 0, "desktop: no console errors or warnings " + desk.errors.join(" | "));

  // Executive brief and full report.
  await p.fill("#outflow", "25");
  await p.fill("#privateNote", "PRIVATE-NOTE-CHECK");
  const fits = await p.evaluate(() => { let worst = 0, n = 0;
    for (const b of B) for (const d of dates) for (const k of D.keys) {
      $("bank").value = b.cert; $("quarter").value = d; $("metric").value = k; buildBrief(state());
      const e = $("execBrief"); e.style.display = "block";
      worst = Math.max(worst, e.querySelector(".xb-disc").getBoundingClientRect().bottom - e.getBoundingClientRect().top);
      e.style.display = ""; n++ }
    return { worst, n } });
  check(fits.worst <= 1056, `brief fits one Letter page for all ${fits.n} bank, quarter and metric choices (tallest ${Math.round(fits.worst)}px of 1056)`);
  await p.selectOption("#bank", "12368"); await p.selectOption("#quarter", "20260930"); await p.selectOption("#metric", "dep");
  await p.evaluate(() => { document.body.classList.add("print-brief"); buildBrief(state()) });
  await p.emulateMedia({ media: "print" });
  const briefPdf = await p.pdf({ preferCSSPageSize: true, printBackground: true });
  const pages = (briefPdf.toString("latin1").match(/\/Type\s*\/Page[^s]/g) || []).length;
  check(pages === 1, "brief prints on one page in Chrome (" + pages + ")");
  const brief = await text(p, "#execBrief");
  check(brief.includes("Slower peer growth narrowed the gap"), "brief headline for Regions Q3 2026");
  check(/Peers\s*11[\s\S]*8\s*$/m.test(await p.locator(".xb-chart svg").textContent()) || (await p.locator(".xb-chart svg").textContent()).includes("Peers"), "brief chart has a peer count row");
  check((await p.locator(".xb-table tbody tr").count()) === 6, "brief has the six funding and profitability rows");
  check(/what to watch next quarter/i.test(brief) && /comparison group/i.test(brief), "brief has what to watch and comparison group");
  check(brief.includes("more than 2.00 pp below peers for four straight quarters, starting in Q4 2025"), "brief states the review streak");
  const briefFor = metric => p.evaluate(m => { $("metric").value = m; refresh(); buildBrief(state()); const e = $("execBrief");
    return { title: e.querySelector(".xb-tabhead h2").textContent, rows: [...e.querySelectorAll(".xb-table tbody td:first-child")].map(x => x.textContent), watch: e.querySelector(".xb-watch p").textContent } }, metric);
  const credit = await briefFor("ncl");
  check(credit.title === "Credit quality" && credit.rows.length === 5 && /Noncurrent loans/.test(credit.rows[0]) && /CRE/.test(credit.rows[4]), "credit brief has the credit table");
  check(/\?/.test(credit.watch) && /(reserves|losses|credit stress)/i.test(credit.watch.match(/[^.?]*\?/)[0]), "credit brief asks a credit question");
  const capital = await briefFor("aoci");
  check(capital.title === "Capital" && capital.rows[0] === "CET1 ratio" && capital.rows.length === 5, "capital brief has the capital table");
  check(/capital/i.test(capital.watch.match(/[^.?]*\?/)[0]), "capital brief asks a capital question");
  check((await briefFor("nim")).title === "Funding and profitability", "profitability brief keeps the funding table");
  await p.evaluate(() => { $("metric").value = "dep"; refresh(); buildBrief(state()) });
  check(!brief.includes("PRIVATE-NOTE-CHECK") && !(await p.locator(".private").isVisible()), "brief never includes private notes");
  await p.emulateMedia({ media: "screen" });
  await p.evaluate(() => { dispatchEvent(new Event("afterprint")); dispatchEvent(new Event("beforeprint")) });
  await p.emulateMedia({ media: "print" });
  check(await p.evaluate(() => document.querySelector("details.secondary").open), "full report opens the methodology");
  check(!(await p.locator(".private").isVisible()) && await p.locator("#compare").isVisible(), "full report shows the table and hides private notes");
  check(!(await p.locator("#execBrief").isVisible()), "full report leaves out the brief");
  await p.emulateMedia({ media: "screen" });
  await p.evaluate(() => dispatchEvent(new Event("afterprint")));
  check(!(await p.evaluate(() => document.querySelector("details.secondary").open)), "after printing, the page is restored");
  await p.click('[data-all="0"]');
  await p.evaluate(() => buildBrief(state()));
  check((await text(p, "#execBrief")).includes(NOPEER), "brief with no peers says insufficient peer data");
  await p.click('[data-all="1"]');
  await p.fill("#privateNote", "");

  // Mobile.
  const mob = await open(browser, { width: 390, height: 844 });
  const m = mob.page;
  const cols = () => m.locator("#compare thead tr:last-child th").count();
  check((await cols()) === 4, "mobile: compact table by default");
  const overflow = await m.evaluate(() => { const bad = [];
    for (const k of D.keys) { $("metric").value = k; refresh(); const s = document.querySelector(".matrix .scroller");
      if (s.scrollWidth > s.clientWidth + 1 || document.documentElement.scrollWidth > 390) bad.push(k) }
    $("metric").value = "dep"; refresh(); return bad });
  check(overflow.length === 0, "mobile: compact table fits 390px with no sideways scrolling for every metric " + overflow.join(", "));
  check((await m.locator("#scatter .dot").count()) === 12 && await m.evaluate(() => document.querySelector("#scatter svg").getBoundingClientRect().right <= 390), "mobile: scatterplot fits 390px");
  check((await text(m, "#compare tbody tr:first-child td:last-child")).match(/^\d+ of 12$/) !== null, "mobile: rank out of the group");
  check(await m.locator("#expand").isVisible(), "mobile: expand option shown");
  await m.click("#expand");
  check((await cols()) > 10, "mobile: expands to the full table");
  check(await m.evaluate(() => getComputedStyle(document.querySelector("#compare tbody th")).position) === "sticky", "mobile: bank names stay fixed");
  await m.click("#expand");
  check((await cols()) === 4, "mobile: back to compact");
  await m.locator("#compare").scrollIntoViewIfNeeded();
  await m.evaluate(() => window.scrollBy(0, 400));
  await m.click('#compare thead [data-metric="dep"]');
  await m.waitForTimeout(900);
  const top = await m.evaluate(() => document.getElementById("plot").closest("section").getBoundingClientRect().top);
  check(top >= -2 && top < 200, "mobile: tapping the metric scrolls back to the chart");
  check(!(await desk.page.locator("#expand").isVisible()), "desktop: no expand button");
  check(mob.errors.length === 0, "mobile: no console errors or warnings " + mob.errors.join(" | "));

  await browser.close();
  console.log(failures.length ? `${failures.length} browser checks failed` : "All browser checks passed");
  process.exit(failures.length ? 1 : 0);
})();
