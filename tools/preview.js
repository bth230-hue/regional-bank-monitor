// Regenerates the share-card image and PNG icons in site/ from the built page.
// Run after `python3 build.py`:  node tools/preview.js
// Needs Node.js with Playwright and Chromium installed (npm i -D playwright && npx playwright install chromium).
const path = require("path");
const { chromium } = require("playwright");
const site = path.join(__dirname, "..", "site");

(async () => {
  const browser = await chromium.launch();
  // 1200x630 is the size LinkedIn, X and Facebook use for large link previews.
  const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
  await page.goto("file://" + path.join(site, "index.html"));
  await page.selectOption("#metric", "dep");
  await page.addStyleTag({ content: "#edgar,#pending{display:none!important}.top{padding-top:22px!important}" });
  await page.screenshot({ path: path.join(site, "preview.png") });
  for (const [name, size] of [["favicon-32.png", 32], ["apple-touch-icon.png", 180]]) {
    const icon = await browser.newPage({ viewport: { width: size, height: size }, deviceScaleFactor: 1 });
    const svg = require("fs").readFileSync(path.join(site, "favicon.svg"), "utf8");
    await icon.setContent("<style>html,body{margin:0;background:transparent}svg{width:100vw;height:100vh;display:block}</style>" + svg);
    await icon.screenshot({ path: path.join(site, name), omitBackground: true });
  }
  await browser.close();
  console.log("Saved site/preview.png, site/favicon-32.png and site/apple-touch-icon.png");
})();
