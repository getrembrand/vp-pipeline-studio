// Records the proof-of-concept film: real stage takes and finished shots, step by step.
import { launch, sleep } from "./cdp.mjs";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";

const APP = "http://localhost:5173";
const FOLDER = process.env.POC_FOLDER
  || "/media/workspace2/visual_production/vp-pipeline-studio/samples/Whisper_POC_Bekasi";
const TAKE = "A_CAM1_t4", MEDIUM = "B_CAM1_t2", DAY = "A_A002_0024", NIGHT = "B_B001_0004";
const CHAPTERS = 8;
const ONLY = process.env.ONLY ? Number(process.env.ONLY) : 0; // dry run: stop after this chapter
const api = (path, body, method = "POST") =>
  fetch(`http://localhost:8000/api${path}`, { method, headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });

await api("/reset"); await api("/package/load", { path: FOLDER });

mkdirSync("frames", { recursive: true });
const b = await launch({ profile: process.cwd() + "/profile" });
const ev = b.evaluate;
await b.page("Page.navigate", { url: `${APP}/timeline?present=1` });
await sleep(3500);
await ev(readFileSync("overlay_poc.js", "utf8"));
await ev(`__d.chapters(${CHAPTERS})`);
await sleep(1800); // let the web font load

const frames = []; let n = 0;
b.on("Page.screencastFrame", (p) => {
  const file = `frames/f${String(++n).padStart(6, "0")}.jpg`;
  writeFileSync(file, Buffer.from(p.data, "base64"));
  frames.push([file, p.metadata.timestamp]);
  b.page("Page.screencastFrameAck", { sessionId: p.sessionId }).catch(() => {});
});

// ---- helpers
const J = JSON.stringify;
const point = (js) => ev(`(()=>{const e=${js}; if(!e) return null; e.scrollIntoView({block:'nearest'}); const r=e.getBoundingClientRect(); return {x:r.x+r.width/2, y:r.y+r.height/2};})()`);
async function moveTo(p) {
  await ev(`__d.cursor(${p.x},${p.y})`);
  await sleep(660);
  await b.page("Input.dispatchMouseEvent", { type: "mouseMoved", x: p.x, y: p.y });
}
async function click(js, { wait = 700 } = {}) {
  const p = await point(js);
  if (!p) throw new Error("not found: " + js);
  await moveTo(p);
  await ev(`__d.ripple(${p.x},${p.y})`);
  await b.page("Input.dispatchMouseEvent", { type: "mousePressed", x: p.x, y: p.y, button: "left", clickCount: 1 });
  await b.page("Input.dispatchMouseEvent", { type: "mouseReleased", x: p.x, y: p.y, button: "left", clickCount: 1 });
  await sleep(wait);
}
async function type(text, delay = 9) { for (const ch of text) { await b.page("Input.insertText", { text: ch }); await sleep(delay); } }
const highlight = (js, note = "") => ev(`__d.highlight(${js || "null"}, ${J(note)})`);
async function spot(js, note, ms) { await highlight(js, note); await sleep(ms); await highlight(); await sleep(350); }
const T = (tag, text, exact = true) => `__d.text(${J(tag)},${J(text)},${exact})`;
const tab = (name) => `[...document.querySelectorAll('[role=tab]')].find(t=>t.textContent===${J(name)})`;
const clip = (name) => `[...document.querySelectorAll('button')].find(x=>x.textContent.trim().startsWith(${J(name)}))`;
const nav = (name) => `[...document.querySelectorAll('nav a')].find(a=>a.textContent.trim().startsWith(${J(name)}))`;
const row = (name) => `[...document.querySelectorAll('tr')].find(r=>r.textContent.includes(${J(name)}))`;
const play = () => ev(`(()=>{document.querySelectorAll('video').forEach(v=>{v.muted=true; v.play().catch(()=>{})}); return 1})()`);
const jobs = async () => (await (await fetch("http://localhost:8000/api/jobs")).json());
const jobOf = async (shot) => (await jobs()).find((j) => j.clip_name === shot);
const stageOf = async (shot, key) => (await jobOf(shot))?.stages.find((s) => s.key === key);
async function until(fn, ms = 60000) { const end = Date.now() + ms; while (Date.now() < end) { if (await fn()) return true; await sleep(150); } return false; }
const scrollStage = (name) => ev(`(()=>{const body=[...document.querySelectorAll('*')].find(e=>/_panelBody_/.test(e.className)&&e.textContent.includes('Read shot from Resolve')&&e.scrollHeight>e.clientHeight+20); if(!body) return 0; body.style.scrollBehavior='smooth'; const li=[...body.querySelectorAll('li')].find(l=>l.textContent.startsWith(${J(name)})); if(!li) return 0; const r=li.getBoundingClientRect(), b=body.getBoundingClientRect(); body.scrollTop += (r.top-b.top)-8; return 1;})()`);
const send = `[...document.querySelectorAll('button')].find(x=>/^Send \\d shot/.test(x.textContent.trim()))`;
const done = (k) => ONLY && k >= ONLY;
// Marks or unmarks a shot without the pointer: a shot whose job stopped stays marked, and
// would otherwise be sent again with the next batch.
async function setMarked(shot, marked) {
  const timeline = await (await fetch("http://localhost:8000/api/timeline")).json();
  const id = timeline.clips.find((c) => c.name === shot)?.id;
  if (id) await api(`/timeline/clips/${id}/mark`, { marked });
}

/** A chapter card, then the caption bar for that chapter. */
async function chapter(k, title, sub, cardLine) {
  const num = String(k).padStart(2, "0");
  await ev(`__d.chapter(true, ${J(num)}, ${J(`Step ${k} of ${CHAPTERS}`)}, ${J(title)}, ${J(cardLine)})`);
  await sleep(700);
  await ev(`__d.caption(${J(String(k))}, ${J(title)}, ${J(sub)})`);
  await sleep(2300);
  await ev(`__d.chapter(false)`);
  await sleep(750);
}

// ================================================================== the film
await ev(`__d.card(true, "Virtual production · proof of concept", "From Whisper's stage footage to an approved shot", "Real takes from the Bekasi stage test of 1 December, and two finished shots, through every step of VP Pipeline Studio.", "Rembrand AI · December 2026")`);
await sleep(700);
await b.page("Page.startScreencast", { format: "jpeg", quality: 90, everyNthFrame: 1 });
await sleep(5200);
await ev(`__d.card(false)`);
await ev(`__d.facts(true, "What goes in", "One take, as it comes off the stage", ${J([
  ["Camera original", "The filmed plate of the actors on the blue stage, 3840 x 2160."],
  ["Stage matte", "The matte recorded live on stage."],
  ["Stage background", "The Lumen background the stage showed during the take."],
  ["Unreal take", "The recorded take with its own tracked camera."],
  ["Path-traced keyframe", "One frame of the same take, path traced in Unreal."],
  ["Timecode", "Every layer is lined up on the take's timecode."],
])})`);
await sleep(7600);
await ev(`__d.facts(false)`);
await sleep(700);

scenes: {
  // ---- 1. open the folder
  await chapter(1, "Open the shot folder", "One folder path brings in the stage takes and the finished shots. Nothing is uploaded or copied.", "Stage takes and finished shots, in one folder.");
  await click(T("button", "Open shot folder", false), { wait: 900 });
  await click(`document.querySelector('dialog input')`, { wait: 300 });
  await type(FOLDER);
  await sleep(450);
  await click(T("button", "Check folder", false), { wait: 2600 });
  await spot(`document.querySelector('dialog table')`, "Every shot is checked before it is opened.", 3400);
  await spot(`[...document.querySelectorAll('dialog tr')].find(r=>r.textContent.includes(${J(MEDIUM)}))`, "This take has no path-traced keyframe yet.", 3200);
  await click(T("button", "Open on timeline", false), { wait: 3600 });
  if (done(1)) break scenes;

  // ---- 2. a real stage take
  await chapter(2, "A real stage take, layer by layer", "The app builds the original composite itself: the filmed plate over the Lumen background, through the stage matte.", "Plate, matte and background of the same instant.");
  await click(clip(TAKE), { wait: 900 });
  await play(); await sleep(3000);
  for (const name of ["Foreground", "Lumen", "Matte"]) { await click(tab(name), { wait: 500 }); await play(); await sleep(2500); }
  await click(tab("Viewer"), { wait: 500 }); await play(); await sleep(1800);
  if (done(2)) break scenes;

  // ---- 3. inputs
  await chapter(3, "Seven inputs are checked before a shot can go", "Plate, matte, Unreal take, camera track, path-traced keyframe, frame range and format.", "Nothing is sent with a gap in it.");
  const checks = `[...document.querySelectorAll('ul')].find(u=>u.textContent.includes('PT keyframe'))`;
  await spot(checks, "All seven are in place for this take. Its camera move is recorded inside the Unreal take.", 4600);
  await click(clip(MEDIUM), { wait: 1100 });
  await play(); await sleep(1400);
  await spot(`[...(${checks}).querySelectorAll('li')].find(l=>l.textContent.includes('PT keyframe'))`, "No path-traced keyframe: this take cannot be sent until one is imported.", 4600);
  if (done(3)) break scenes;

  // ---- 4. the stage take goes as far as the model
  await chapter(4, "Send the stage take", "Every step before the model runs on the real take: read the shot, find its layers, Lumen, keyframe.", "Real footage, up to the model.");
  await click(clip(TAKE), { wait: 800 });
  await click(T("button", "Mark for fix", false), { wait: 1000 });
  await point(send); await sleep(700);
  await click(send, { wait: 1300 });
  await click(nav("Jobs"), { wait: 1300 });
  await click(row(TAKE), { wait: 1000 });
  await moveTo({ x: 1380, y: 520 });
  await until(async () => ["passed", "running"].includes((await stageOf(TAKE, "keyframe"))?.status), 40000);
  await scrollStage("Path-traced keyframe"); await sleep(600);
  await until(async () => (await jobOf(TAKE))?.status === "failed", 40000);
  await sleep(900);
  await scrollStage("Propagate look"); await sleep(900);
  await ev(`__d.caption("4", "The take waits at the model step", "Its finished background arrives when the model is connected. Nothing is invented in its place.")`);
  await spot(`[...document.querySelectorAll('li')].find(l=>l.textContent.startsWith('Propagate look'))`, "", 5200);
  if (done(4)) break scenes;

  // ---- 5. the finished shots: watch the look arrive
  await chapter(5, "Two finished shots show the result", "The model is given the Lumen video, depth, normals and one path-traced keyframe, shown on the right.", "Watch the new background arrive, frame by frame.");
  await setMarked(TAKE, false);
  await click(nav("Timeline"), { wait: 3400 });
  await click(clip(DAY), { wait: 800 });
  await click(T("button", "Mark for fix", false), { wait: 900 });
  await click(clip(NIGHT), { wait: 800 });
  await click(T("button", "Mark for fix", false), { wait: 1000 });
  await point(send); await sleep(600);
  await click(`[...document.querySelectorAll('label')].find(l=>l.textContent.includes('Relight the foreground')).querySelector('input')`, { wait: 1300 });
  await click(send, { wait: 1200 });
  await setMarked(TAKE, true); // back to "marked": it is waiting for the model
  await click(clip(DAY), { wait: 500 });
  await ev(`document.querySelector('main')?.scrollTo?.(0,0)`);
  await until(async () => (await stageOf(DAY, "propagate"))?.status === "running");
  await moveTo({ x: 1500, y: 620 });
  await until(async () => ((await stageOf(DAY, "propagate"))?.progress ?? 0) > 0.45, 30000);
  await click(clip(NIGHT), { wait: 500 });
  await moveTo({ x: 1500, y: 620 });
  await until(async () => ((await stageOf(NIGHT, "propagate"))?.progress ?? 0) > 0.8, 30000);
  if (done(5)) break scenes;

  // ---- 6. every stage
  await chapter(6, "Every stage shows what went in and what came out", "Ten stages per shot, each with its progress. The optional foreground relight runs because it was switched on.", "Ten stages, nothing hidden.");
  await click(nav("Jobs"), { wait: 1200 });
  await click(row(DAY), { wait: 900 });
  await scrollStage("Propagate look"); await moveTo({ x: 1380, y: 520 });
  await until(async () => (await stageOf(DAY, "relight_foreground"))?.status === "running", 30000);
  await scrollStage("Delivery checks"); await sleep(2600);
  await until(async () => (await stageOf(DAY, "recomposite"))?.status === "running", 30000);
  await scrollStage("Relight foreground"); await sleep(2400);
  await until(async () => (await jobs()).filter((j) => j.clip_name !== TAKE).every((j) => j.status === "awaiting_review"), 40000);
  await scrollStage("Quality score"); await sleep(2600);
  await scrollStage("Read shot from Resolve"); await sleep(2000);
  if (done(6)) break scenes;

  // ---- 7. V2 and review
  await chapter(7, "Review side by side, then approve or send back", "The result lands on V2 above the untouched original. A send-back needs a note.", "A person decides, not the machine.");
  await click(nav("Timeline"), { wait: 1500 });
  await click(clip(DAY), { wait: 700 });
  await spot(`[...document.querySelectorAll('*')].find(e=>e.children.length===0&&e.textContent.trim()==='AI v01')?.parentElement?.parentElement`, "The result sits on V2, same timecode and length.", 3000);
  await play(); await sleep(2800);
  await click(nav("Review"), { wait: 1800 });
  const queue = (shot) => `[...document.querySelectorAll('a')].find(a=>a.textContent.includes(${J(shot)})&&a.getAttribute('href')?.includes('/review/'))`;
  await click(queue(DAY), { wait: 1500 });
  const box = await ev(`(()=>{const r=document.querySelector('input[type=range]').getBoundingClientRect(); return {x:r.x,w:r.width,y:r.y+r.height/2}})()`);
  const drag = async (from, to) => {
    const steps = 28;
    await moveTo({ x: box.x + box.w * from, y: box.y });
    await b.page("Input.dispatchMouseEvent", { type: "mousePressed", x: box.x + box.w * from, y: box.y, button: "left", clickCount: 1 });
    for (let i = 1; i <= steps; i++) {
      const x = box.x + box.w * (from + (to - from) * (i / steps));
      await ev(`(()=>{const c=document.querySelector('#d-cur'); c.style.transition='none'; __d.cursor(${x},${box.y});})()`);
      await b.page("Input.dispatchMouseEvent", { type: "mouseMoved", x, y: box.y, button: "left", buttons: 1 });
      await sleep(45);
    }
    await b.page("Input.dispatchMouseEvent", { type: "mouseReleased", x: box.x + box.w * to, y: box.y, button: "left", clickCount: 1 });
    await ev(`document.querySelector('#d-cur').style.transition=''`);
  };
  await drag(0.5, 0.16); await sleep(500); await drag(0.16, 0.84); await sleep(500); await drag(0.84, 0.5);
  await click(T("button", "Play", false), { wait: 3400 });
  await click(T("button", "Approve", false), { wait: 1600 });
  await click(queue(NIGHT), { wait: 1500 });
  await click(`document.querySelector('textarea')`, { wait: 300 });
  await type("Background plants are too bright compared with the Lumen grade.", 20);
  await sleep(900);
  await click(T("button", "Send back", false), { wait: 1800 });
  if (done(7)) break scenes;

  // ---- 8. the timeline tells the story
  await chapter(8, "The timeline tells the story", "Green: approved, the result stays on V2. Pink: sent back with its note. Orange: the stage take, waiting for the model.", "Every shot shows where it stands.");
  await click(nav("Timeline"), { wait: 1600 });
  await click(clip(NIGHT), { wait: 900 });
  await spot(`[...document.querySelectorAll('p')].find(p=>p.textContent.includes('too bright'))`, "", 3000);
  await click(clip(DAY), { wait: 700 }); await play(); await sleep(3200);
}

await ev(`__d.card(true, "VP Pipeline Studio · proof of concept", "Real stage footage in, a reviewed shot out", "Next: connect the model, so the stage takes finish the same way. Your feedback on every step is welcome.", "Rembrand AI · Bekasi stage test, 1 December 2026")`);
await sleep(6200);
await b.page("Page.stopScreencast"); await sleep(400);

let list = "";
for (let i = 0; i < frames.length; i++) {
  const d = i + 1 < frames.length ? Math.max(frames[i + 1][1] - frames[i][1], 0.001) : 4.5;
  list += `file '${frames[i][0]}'\nduration ${d.toFixed(4)}\n`;
}
list += `file '${frames[frames.length - 1][0]}'\n`;
writeFileSync("frames.txt", list);
console.log("frames", frames.length, "seconds", (frames.at(-1)[1] - frames[0][1]).toFixed(1));
b.close();
await api("/reset"); await api("/package/load", { path: FOLDER });
