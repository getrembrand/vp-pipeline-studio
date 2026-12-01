// Records a guided tour of VP Pipeline Studio on the two Bekasi shots.
import { launch, sleep } from "./cdp.mjs";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";

const APP = "http://localhost:5173";
const FOLDER = "/media/workspace2/visual_production/vp-pipeline-studio/samples/Bekasi_BPJS_2shots_20261130";
const ONLY = process.env.ONLY ? Number(process.env.ONLY) : 0; // dry run: stop after this scene
const api = (path, body, method = "POST") =>
  fetch(`http://localhost:8000/api${path}`, { method, headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });

// ---- a clean start: the two shots on the timeline, nothing processed
await api("/reset"); await api("/package/load", { path: FOLDER });

mkdirSync("frames", { recursive: true });
const b = await launch({ profile: process.cwd() + "/profile" });
const ev = b.evaluate;
await b.page("Page.navigate", { url: `${APP}/timeline?present=1` });
await sleep(3500);
await ev(readFileSync("overlay.js", "utf8"));
await sleep(1500); // let the web font load

// ---- recording
const frames = []; let n = 0;
b.on("Page.screencastFrame", (p) => {
  const file = `frames/f${String(++n).padStart(6, "0")}.jpg`;
  writeFileSync(file, Buffer.from(p.data, "base64"));
  frames.push([file, p.metadata.timestamp]);
  b.page("Page.screencastFrameAck", { sessionId: p.sessionId }).catch(() => {});
});

// ---- helpers
let mouse = { x: 960, y: 480 };
const point = (js) => ev(`(()=>{const e=${js}; if(!e) return null; e.scrollIntoView({block:'nearest'}); const r=e.getBoundingClientRect(); return {x:r.x+r.width/2, y:r.y+r.height/2};})()`);
async function moveTo(p) {
  await ev(`__d.cursor(${p.x},${p.y})`);
  await sleep(620);
  await b.page("Input.dispatchMouseEvent", { type: "mouseMoved", x: p.x, y: p.y });
  mouse = p;
}
async function click(js, { wait = 700, offset } = {}) {
  let p = await point(js);
  if (!p) throw new Error("not found: " + js);
  if (offset) p = { x: p.x + offset[0], y: p.y + offset[1] };
  await moveTo(p);
  await ev(`__d.ripple(${p.x},${p.y})`);
  await b.page("Input.dispatchMouseEvent", { type: "mousePressed", x: p.x, y: p.y, button: "left", clickCount: 1 });
  await b.page("Input.dispatchMouseEvent", { type: "mouseReleased", x: p.x, y: p.y, button: "left", clickCount: 1 });
  await sleep(wait);
}
async function type(text, delay = 14) { for (const ch of text) { await b.page("Input.insertText", { text: ch }); await sleep(delay); } }
const caption = async (step, title, sub) => { await ev(`__d.caption(${JSON.stringify(step)},${JSON.stringify(title)},${JSON.stringify(sub)})`); await sleep(500); };
const highlight = (js) => ev(`__d.highlight(${js || "null"})`);
const T = (tag, text, exact = true) => `__d.text(${JSON.stringify(tag)},${JSON.stringify(text)},${exact})`;
const tab = (name) => `[...document.querySelectorAll('[role=tab]')].find(t=>t.textContent===${JSON.stringify(name)})`;
const clip = (name) => `[...document.querySelectorAll('button')].find(x=>x.textContent.trim().startsWith(${JSON.stringify(name)}))`;
const nav = (name) => `[...document.querySelectorAll('nav a')].find(a=>a.textContent.trim().startsWith(${JSON.stringify(name)}))`;
const play = () => ev(`(()=>{document.querySelectorAll('video').forEach(v=>{v.muted=true; v.play().catch(()=>{})}); return 1})()`);
const jobs = async () => (await (await fetch("http://localhost:8000/api/jobs")).json());
const stageOf = async (shot, key) => (await jobs()).find((j) => j.clip_name === shot)?.stages.find((s) => s.key === key);
async function until(fn, ms = 60000) { const end = Date.now() + ms; while (Date.now() < end) { if (await fn()) return true; await sleep(150); } return false; }
const scrollStage = (name) => ev(`(()=>{const body=[...document.querySelectorAll('*')].find(e=>/_panelBody_/.test(e.className)&&e.textContent.includes('Read shot from Resolve')&&e.scrollHeight>e.clientHeight+20); if(!body) return 0; body.style.scrollBehavior='smooth'; const li=[...body.querySelectorAll('li')].find(l=>l.textContent.startsWith(${JSON.stringify(name)})); const r=li.getBoundingClientRect(), b=body.getBoundingClientRect(); body.scrollTop += (r.top-b.top)-8; return 1;})()`);
const done = (k) => ONLY && k >= ONLY;

// ================================================================== the tour
await ev(`__d.card(true, "Virtual production · VP Pipeline Studio", "From a marked shot to an approved result", "A guided tour of the app on two Rumah Bekasi shots: one by day with a moving camera, one by night.", "Rembrand AI · November 2026")`);
await caption("1 / 9", "Open the shot folder", "One folder path brings in both shots. Nothing is uploaded or copied.");
await sleep(600);
await b.page("Page.startScreencast", { format: "jpeg", quality: 88, everyNthFrame: 1 });
await sleep(4500);
await ev(`__d.card(false)`); await sleep(1200);

scenes: {
  // ---- 1. open the folder
  await click(T("button", "Open shot folder", false), { wait: 900 });
  await click(`document.querySelector('dialog input')`, { wait: 300 });
  await type(FOLDER);
  await sleep(500);
  await click(T("button", "Check folder", false), { wait: 2600 });
  await highlight(`document.querySelector('dialog table')`); await sleep(3200); await highlight();
  await click(T("button", "Open on timeline", false), { wait: 3500 });
  if (done(1)) break scenes;

  // ---- 2. look at a shot
  await caption("2 / 9", "Every layer of the shot, in one viewer", "Original, filmed foreground, Lumen render, depth, normals and matte, all on the same frames.");
  await play(); await sleep(2600);
  for (const name of ["Foreground", "Lumen", "Depth", "Normals", "Matte"]) { await click(tab(name), { wait: 500 }); await play(); await sleep(2100); }
  await click(clip("B_B001_0004"), { wait: 700 });
  await click(tab("Original"), { wait: 400 }); await play(); await sleep(2200);
  await click(tab("Lumen"), { wait: 400 }); await play(); await sleep(2200);
  await click(tab("Viewer"), { wait: 600 });
  if (done(2)) break scenes;

  // ---- 3. inputs
  await caption("3 / 9", "Seven inputs are checked before a shot can go", "Plate, matte, Unreal take, camera track, path-traced keyframe, frame range and format.");
  await highlight(`[...document.querySelectorAll('ul')].find(u=>u.textContent.includes('PT keyframe'))`);
  await sleep(4800); await highlight();
  if (done(3)) break scenes;

  // ---- 4. mark and send
  await caption("4 / 9", "Mark the shots, choose the options, send", "Keyframe, lighting, and an optional AI relight of the foreground. Only marked shots are sent.");
  await click(T("button", "Mark for fix", false), { wait: 900 });
  await click(clip("A_A002_0024"), { wait: 700 });
  await click(T("button", "Mark for fix", false), { wait: 1100 });
  const send = `[...document.querySelectorAll('button')].find(x=>/^Send \\d shot/.test(x.textContent.trim()))`;
  await point(send); await sleep(900);
  await highlight(`(${send}).closest('section,div[class*=panel]')`); await sleep(2600); await highlight();
  await click(`[...document.querySelectorAll('label')].find(l=>l.textContent.includes('Relight the foreground')).querySelector('input')`, { wait: 1500 });
  await click(send, { wait: 1200 });
  if (done(4)) break scenes;

  // ---- 5. the look arrives
  await caption("5 / 9", "Watch the new background arrive, frame by frame", "The model is given the Lumen video, depth, normals and one path-traced keyframe, shown on the right.");
  await ev(`document.querySelector('main')?.scrollTo?.(0,0)`);
  await until(async () => (await stageOf("A_A002_0024", "propagate"))?.status === "running");
  await moveTo({ x: 1500, y: 620 });
  await until(async () => ((await stageOf("A_A002_0024", "propagate"))?.progress ?? 0) > 0.45, 30000);
  await click(clip("B_B001_0004"), { wait: 500 });
  await moveTo({ x: 1500, y: 620 });
  await until(async () => ((await stageOf("B_B001_0004", "propagate"))?.progress ?? 0) > 0.8, 30000);
  if (done(5)) break scenes;

  // ---- 6. every stage
  await caption("6 / 9", "Every stage shows its progress, what went in and what came out", "Ten stages per shot. The optional relight runs here because it was switched on.");
  await click(nav("Jobs"), { wait: 1200 });
  await click(`[...document.querySelectorAll('tr')].find(r=>r.textContent.includes('A_A002_0024'))`, { wait: 900 });
  await scrollStage("Propagate look"); await moveTo({ x: 1380, y: 520 });
  await until(async () => (await stageOf("A_A002_0024", "relight_foreground"))?.status === "running", 30000);
  await scrollStage("Delivery checks"); await sleep(2600);
  await until(async () => (await stageOf("A_A002_0024", "recomposite"))?.status === "running", 30000);
  await scrollStage("Relight foreground"); await sleep(2400);
  await until(async () => (await jobs()).every((j) => j.status === "awaiting_review"), 40000);
  await scrollStage("Quality score"); await sleep(2800);
  await scrollStage("Read shot from Resolve"); await sleep(1800);
  await scrollStage("Render Lumen"); await sleep(2600);
  if (done(6)) break scenes;

  // ---- 7. results on V2
  await caption("7 / 9", "Results land on V2, above the untouched original", "Same timecode, same length. The viewer now plays the new composite.");
  await click(nav("Timeline"), { wait: 1500 });
  await highlight(`[...document.querySelectorAll('*')].find(e=>e.children.length===0&&e.textContent.trim()==='AI v01')?.parentElement?.parentElement`);
  await sleep(2600); await highlight();
  await play(); await sleep(3200);
  await click(tab("AI background"), { wait: 500 }); await play(); await sleep(2600);
  await click(tab("Viewer"), { wait: 600 });
  if (done(7)) break scenes;

  // ---- 8. review
  await caption("8 / 9", "Compare side by side, then approve or send back", "Drag the wipe between the original and the result. A send-back needs a note.");
  await click(nav("Review"), { wait: 1800 });
  const queue = (shot) => `[...document.querySelectorAll('a')].find(a=>a.textContent.includes(${JSON.stringify(shot)})&&a.getAttribute('href')?.includes('/review/'))`;
  await click(queue("A_A002_0024"), { wait: 1500 });
  const slider = await point(`document.querySelector('input[type=range]')`);
  const box = await ev(`(()=>{const r=document.querySelector('input[type=range]').getBoundingClientRect(); return {x:r.x,w:r.width,y:r.y+r.height/2}})()`);
  const drag = async (from, to) => {
    const steps = 26;
    await moveTo({ x: box.x + box.w * from, y: box.y });
    await b.page("Input.dispatchMouseEvent", { type: "mousePressed", x: box.x + box.w * from, y: box.y, button: "left", clickCount: 1 });
    for (let i = 1; i <= steps; i++) {
      const x = box.x + box.w * (from + (to - from) * (i / steps));
      await ev(`(()=>{const c=document.getElementById('d-cur'); c.style.transition='none'; __d.cursor(${x},${box.y});})()`);
      await b.page("Input.dispatchMouseEvent", { type: "mouseMoved", x, y: box.y, button: "left", buttons: 1 });
      await sleep(45);
    }
    await b.page("Input.dispatchMouseEvent", { type: "mouseReleased", x: box.x + box.w * to, y: box.y, button: "left", clickCount: 1 });
    await ev(`document.getElementById('d-cur').style.transition=''`);
  };
  void slider;
  await drag(0.5, 0.18); await sleep(500); await drag(0.18, 0.82); await sleep(500); await drag(0.82, 0.5);
  await click(T("button", "Play", false), { wait: 3400 });
  await click(T("button", "Approve", false), { wait: 1600 });
  await click(queue("B_B001_0004"), { wait: 1500 });
  await click(`document.querySelector('textarea')`, { wait: 300 });
  await type("Background plants are too bright compared with the Lumen grade.", 22);
  await sleep(900);
  await click(T("button", "Send back", false), { wait: 1800 });
  if (done(8)) break scenes;

  // ---- 9. the timeline, then the ten stages
  await caption("9 / 9", "The timeline tells the story", "Green: approved, the result stays on V2. Pink: sent back with its note, ready to be sent again.");
  await click(nav("Timeline"), { wait: 1600 });
  await click(clip("B_B001_0004"), { wait: 900 });
  await highlight(`[...document.querySelectorAll('p')].find(p=>p.textContent.includes('too bright'))`); await sleep(3200); await highlight();
  await caption("Overview", "The ten stages, and how proven each one is", "Each card names the system, what goes in, what comes out, and the decisions still open.");
  await click(nav("Pipeline"), { wait: 2200 });
  await ev(`(()=>{const m=[...document.querySelectorAll('*')].find(e=>e.scrollHeight>e.clientHeight+80&&['auto','scroll'].includes(getComputedStyle(e).overflowY)); if(m){m.style.scrollBehavior='smooth'; m.scrollTo(0,420);} return 1})()`);
  await sleep(4200);
}

await ev(`__d.card(true, "VP Pipeline Studio", "Your feedback on every stage is welcome", "What should each stage take in and give out, who owns it, and what must be true before a result reaches the timeline?", "Rembrand AI · Rumah Bekasi · two shots")`);
await sleep(5200);
await b.page("Page.stopScreencast"); await sleep(400);

// ---- frame list for ffmpeg, with real durations
let list = "";
for (let i = 0; i < frames.length; i++) {
  const d = i + 1 < frames.length ? Math.max(frames[i + 1][1] - frames[i][1], 0.001) : 0.5;
  list += `file '${frames[i][0]}'\nduration ${d.toFixed(4)}\n`;
}
list += `file '${frames[frames.length - 1][0]}'\n`;
writeFileSync("frames.txt", list);
console.log("frames", frames.length, "seconds", (frames.at(-1)[1] - frames[0][1]).toFixed(1));
b.close();
await api("/reset"); await api("/package/load", { path: FOLDER });
