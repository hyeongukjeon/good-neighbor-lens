// Render the cover (PNG) and the slide deck (PDF) from the running dev server with the local Chrome.
// node tools/render.mjs [outDir] [baseUrl]
import puppeteer from "puppeteer-core";
import { mkdirSync, copyFileSync } from "node:fs";

const out = process.argv[2] || "outputs";
const base = process.argv[3] || "http://localhost:5173";
mkdirSync(out, { recursive: true });
const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--hide-scrollbars"],
});
const page = await browser.newPage();
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 1 });
await page.goto(`${base}/cover.html?site=L19&img=IMG_0317_f0010`, { waitUntil: "networkidle0" });
await wait(2500);
await page.screenshot({ path: `${out}/cover.png` });
copyFileSync(`${out}/cover.png`, "web/public/cover.png");
console.log("cover");

await page.goto(`${base}/slides.html`, { waitUntil: "networkidle0" });
await wait(3500);
await page.pdf({ path: `${out}/slides.pdf`, width: "1920px", height: "1080px", printBackground: true, pageRanges: "1-12" });
console.log("slides");
await browser.close();
