// Record the demo scenes from the running dev server with the local Chrome (puppeteer-core screencast).
// node tools/video/record.mjs <outDir> [baseUrl] [onlyScene]
// Each scene is a separate clip at least as long as its narration (outputs/video/audio/durations.json).
import puppeteer from "puppeteer-core";
import { mkdirSync, readFileSync } from "node:fs";

const out = process.argv[2] || "outputs/video";
const base = process.argv[3] || "http://localhost:5173";
const only = process.argv[4];
const FFMPEG = process.env.FFMPEG || "ffmpeg";
const durs = JSON.parse(readFileSync(`${out}/audio/durations.json`, "utf8"));
mkdirSync(`${out}/clips`, { recursive: true });

const W = 1920, H = 1080;
const browser = await puppeteer.launch({
  executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe",
  headless: "new",
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--hide-scrollbars", `--window-size=${W},${H}`],
  defaultViewport: { width: W, height: H, deviceScaleFactor: 1 },
});
const page = await browser.newPage();
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

// A visible cursor (headless has none) that follows mouse events, with a click ripple.
await page.evaluateOnNewDocument(() => {
  addEventListener("DOMContentLoaded", () => {
    const c = document.createElement("div");
    c.id = "__cursor";
    c.style.cssText = "position:fixed;left:0;top:0;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;" +
      "background:rgba(16,48,46,.25);border:2px solid #10302e;z-index:2147483647;pointer-events:none;" +
      "transition:transform .12s ease;transform:translate(-100px,-100px)";
    document.body.appendChild(c);
    let x = -100, y = -100;
    addEventListener("mousemove", (e) => { x = e.clientX; y = e.clientY; c.style.transform = `translate(${x}px,${y}px)`; }, true);
    addEventListener("mousedown", () => {
      c.style.transform = `translate(${x}px,${y}px) scale(.7)`;
      const r = document.createElement("div");
      r.style.cssText = `position:fixed;left:${x - 20}px;top:${y - 20}px;width:40px;height:40px;border-radius:50%;` +
        "border:2px solid #10302e;z-index:2147483646;pointer-events:none;transition:all .45s ease-out;opacity:.8";
      document.body.appendChild(r);
      requestAnimationFrame(() => { r.style.transform = "scale(1.8)"; r.style.opacity = "0"; });
      setTimeout(() => r.remove(), 600);
    }, true);
    addEventListener("mouseup", () => { c.style.transform = `translate(${x}px,${y}px)`; }, true);
  });
});

let mx = W / 2, my = H / 2;
async function moveXY(x, y, ms = 700) {
  // time-based so a slow browser never stretches the move
  const x0 = mx, y0 = my, t0 = Date.now();
  for (;;) {
    const t = Math.min(1, (Date.now() - t0) / ms), e = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
    await page.mouse.move(x0 + (x - x0) * e, y0 + (y - y0) * e);
    if (t >= 1) break;
    await wait(12);
  }
  mx = x; my = y;
}
async function box(sel, text, nth = 0) {
  const h = await page.evaluateHandle((sel, text, nth) => {
    const els = [...document.querySelectorAll(sel)].filter((e) => !text || e.textContent.trim().toLowerCase().includes(text.toLowerCase()));
    const el = els[nth];
    if (el) el.scrollIntoView({ block: "nearest", behavior: "instant" });
    return el || null;
  }, sel, text, nth);
  const el = h.asElement();
  if (!el) throw new Error(`not found: ${sel} ${text ?? ""} ${nth}`);
  await wait(60);
  return el.boundingBox();
}
async function hover(sel, text, nth = 0, ms = 700) {
  const b = await box(sel, text, nth);
  await moveXY(b.x + b.width / 2, b.y + b.height / 2, ms);
}
async function click(sel, text, nth = 0, ms = 700) {
  await hover(sel, text, nth, ms);
  await wait(150);
  await page.mouse.down(); await wait(90); await page.mouse.up();
}
async function scrollSide(dy, ms = 1200) {
  await page.evaluate(async (dy, ms) => {
    const s = document.querySelector(".side-scroll");
    if (!s) return;
    const y0 = s.scrollTop, t0 = performance.now();
    await new Promise((res) => {
      const f = (t) => {
        const k = Math.min(1, (t - t0) / ms), e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
        s.scrollTop = y0 + dy * e;
        k < 1 ? requestAnimationFrame(f) : res();
      };
      requestAnimationFrame(f);
    });
  }, dy, ms);
}

async function scene(id, fn) {
  if (only && !only.split(",").includes(id)) { await fn(); return; } // replay for state, no recording
  const min = (durs[id] + 1.4) * 1000;
  const rec = await page.screencast({ path: `${out}/clips/${id}.webm`, ffmpegPath: FFMPEG, fps: 30, quality: 18 });
  const t0 = Date.now();
  await wait(300);
  await fn();
  const left = min - (Date.now() - t0);
  if (left > 0) {
    // keep frames coming while idle so the clip has real length
    const end = Date.now() + left;
    while (Date.now() < end) { await page.mouse.move(mx + (Math.random() - 0.5) * 0.6, my); await wait(120); }
  }
  await rec.stop();
  console.log(id, ((Date.now() - t0) / 1000).toFixed(1), "s (narration", durs[id], ")");
}

async function gotoApp(hash = "") {
  await page.goto(`${base}/${hash ? "#" + hash : ""}`, { waitUntil: "networkidle2" });
  await page.evaluate(() => { localStorage.removeItem("gnl.decisions.v1"); localStorage.setItem("gnl.basemap", "positron"); });
  await page.reload({ waitUntil: "networkidle2" });
  await wait(5000);
  await page.mouse.move(mx, my);
}

// 1 intro: cover with a slow push-in
await page.goto(`${base}/cover.html?site=L19&img=IMG_0317_f0010`, { waitUntil: "networkidle0" });
await wait(2500);
await page.evaluate(() => { document.body.style.transition = "transform 9s ease-out"; document.body.style.transformOrigin = "70% 50%"; });
await scene("01_intro", async () => {
  await page.evaluate(() => { document.body.style.transform = "scale(1.06)"; });
});

// 2 overview
await gotoApp();
await scene("02_overview", async () => {
  await hover(".stat", null, 0, 900); await wait(900);
  await hover(".stat", null, 2, 700); await wait(1200);
  for (const i of [0, 1, 2, 5, 9]) { await hover(".rank-row", null, i, 600); await wait(1100); }
  await moveXY(1250, 560, 1000); await wait(800);
});

// 3 L19 site overview + map metrics
await scene("03_site", async () => {
  await click(".rank-row", "L19"); await wait(3800);
  await click(".map-ui .seg button", "Blank wall"); await wait(2600);
  await hover(".cmp", null, 0, 800); await wait(2200);
  await click(".map-ui .seg button", "People"); await wait(3000);
  await click(".map-ui .seg button", "Zones"); await wait(2500);
});

// 4 evidence
await scene("04_evidence", async () => {
  await click(".tabs .tab", "evidence"); await wait(2500);
  await click(".thumb", null, 2); await wait(2200);
  await hover(".viewer", null, 0, 600); await wait(800);
  const tog = ".viewer-tools + .legend button";
  await click(tog, "Blank wall", 0, 500); await wait(1200);
  await click(tog, "Blank wall", 0, 300); await wait(700);
  await click(".thumb", null, 5, 600); await wait(2000);
});

// 5 checklist
await scene("05_checklist", async () => {
  await click(".tabs .tab", "checklist"); await wait(2500);
  await moveXY(260, 420, 700); await wait(1500);
  await scrollSide(380, 2200); await wait(2000);
  await scrollSide(400, 2200); await wait(1000);
});

// 6 brief + human approval
await scene("06_brief", async () => {
  await click(".tabs .tab", "brief"); await wait(3000);
  await hover(".brief-summary", null, 0, 800); await wait(1500);
  await click(".btn.primary", "Approve", 0); await wait(1500);
  await click(".iv .iv-actions .btn", "Edit", 1); await wait(600);
  await page.evaluate(() => { const t = document.querySelector("textarea.edit"); if (t) { t.selectionStart = t.selectionEnd = t.value.length; t.scrollTop = t.scrollHeight; } });
  await page.keyboard.type(" Coordinate with the district street-tree plan.", { delay: 35 });
  await wait(500);
  await click(".btn.primary", "Save edit"); await wait(2000);
  await click("details.trace summary"); await wait(800);
  await scrollSide(500, 2200); await wait(1500);
});

// 7 L05 comparison
await scene("07_compare", async () => {
  await click("button.back"); await wait(1800);
  await click(".rank-row", "L05"); await wait(4200);
  await hover(".cmp", null, 0, 800); await wait(2000);
});

// 8 closing slide
await page.goto(`${base}/slides.html`, { waitUntil: "networkidle0" });
await wait(2500);
await page.evaluate(() => { const s = document.querySelectorAll("section"); s[s.length - 1].scrollIntoView({ block: "start", behavior: "instant" }); document.body.style.overflow = "hidden";
  // the slide's bottom caption would sit under the burned-in subtitles
  [...s[s.length - 1].querySelectorAll("div")].filter((d) => d.textContent.startsWith("Faces and plates")).forEach((d) => (d.style.display = "none")); });
await page.mouse.move(-50, -50); mx = -50; my = -50;
await wait(800);
await page.evaluate(() => { const s = document.querySelectorAll("section"); const r = s[s.length - 1]; r.style.transition = "transform 10s ease-out"; r.style.transformOrigin = "50% 50%"; });
await scene("08_close", async () => {
  // a slow push-in keeps frames coming (the screencast only emits on change)
  await page.evaluate(() => { const s = document.querySelectorAll("section"); s[s.length - 1].style.transform = "scale(1.04)"; });
});

await browser.close();
