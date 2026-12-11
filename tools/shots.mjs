// Capture app screenshots with the locally installed Chrome (puppeteer-core).
// node tools/shots.mjs [outDir] [baseUrl]   (needs: npm i puppeteer-core, dev server running)
import puppeteer from "puppeteer-core";
import { mkdirSync } from "node:fs";

const out = process.argv[2] || "web/public/shots";
const base = process.argv[3] || "http://localhost:5173";
mkdirSync(out, { recursive: true });

const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--hide-scrollbars"],
  defaultViewport: { width: 1600, height: 900, deviceScaleFactor: 1 },
});
const page = await browser.newPage();
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function shot(name, hash, ms = 6000, after) {
  await page.goto(`${base}/${hash ? "#" + hash : ""}`, { waitUntil: "networkidle2" });
  await page.reload({ waitUntil: "networkidle2" });
  await wait(ms);
  if (after) { await after(); await wait(1500); }
  await page.screenshot({ path: `${out}/${name}.png` });
  console.log("shot", name);
}

await shot("overview", "");
await shot("site", "site=L19");
await shot("zones", "site=L19", 6000, async () => {
  const b = await page.$$("button");
  for (const x of b) if ((await x.evaluate((e) => e.textContent)) === "Zones") { await x.click(); break; }
});
await shot("evidence", "site=L19&tab=evidence&pt=IMG_0317_f0010", 7000);
await shot("checklist", "site=L19&tab=checklist");
await shot("brief", "site=L05&tab=brief", 6000);
await shot("brief_l19", "site=L19&tab=brief", 6000);
await browser.close();
