// Records the app part of the POC film: one shot taken through the real pipeline, live.
//
//   node record_film.mjs <work folder>        ONLY=2 stops after chapter 2, for a check
//
// It drives Microsoft Edge headlessly through the app (APP, by default the tunnel to the
// POC machine) with the caption overlay of overlay_poc.js, and writes
// <work>/app/f000001.jpg ... with <work>/app.txt for ffmpeg. The two waits for the models
// are shown as time-lapse, with a badge that says so; the times the film states are read
// from the job itself, never typed in here.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { launch, sleep } from "./cdp.mjs";

const work = resolve(process.argv[2] || ".");
const here = fileURLToPath(new URL(".", import.meta.url));
const APP = process.env.APP || "http://127.0.0.1:5273";
const SHOT = process.env.SHOT || "A_A002_0024";
const CHAPTERS = 5;
const ONLY = process.env.ONLY ? Number(process.env.ONLY) : 0;
const J = JSON.stringify;
const api = async (path, body, method = "POST") => {
  const response = await fetch(`${APP}/api${path}`, {
    method, headers: { "Content-Type": "application/json" }, body: body ? J(body) : undefined,
  });
  const text = await response.text();
  return text ? JSON.parse(text) : null;
};
const get = (path) => api(path, undefined, "GET");

await api("/reset"); // the folder stays open; marks, jobs and chosen frames are cleared

const out = join(work, "app");
mkdirSync(out, { recursive: true });
const b = await launch({ port: 9335, profile: join(work, "profile-app") });
const ev = b.evaluate;
await b.page("Page.navigate", { url: `${APP}/timeline?present=1` });
await sleep(4000);
await ev(readFileSync(join(here, "overlay_poc.js"), "utf8"));
// What this film adds to the overlay: a badge that says a stretch is shown faster.
await ev(`(() => {
  const badge = document.createElement("div");
  badge.id = "d-fast";
  badge.className = "d-font";
  badge.style.cssText = "position:fixed;right:44px;top:34px;z-index:2147483200;padding:12px 22px;border-radius:26px;" +
    "font-size:19px;font-weight:700;letter-spacing:.04em;color:#fff;background:linear-gradient(100deg,#d21e9c,#8a1070);" +
    "box-shadow:0 10px 28px rgba(181,22,134,.5);opacity:0;transition:opacity .4s ease;pointer-events:none";
  document.getElementById("d-layer").appendChild(badge);
  __d.fast = (text) => { badge.textContent = text || badge.textContent; badge.style.opacity = text ? 1 : 0; };
  document.querySelector("#d-brand").innerHTML = "<b>REMBRAND AI</b>Virtual production · proof of concept";
  // The app is drawn a little larger than life, so its text can be read in the film.
  const fit = document.createElement("style");
  fit.textContent = "#root{zoom:1.15 !important;height:calc(964px / 1.15) !important}";
  document.head.appendChild(fit);
})()`);
// Left off screen: the two options that have no model behind them on the POC machine
// (relighting the foreground, changing the time of day). Nothing else is hidden.
await ev(`setInterval(() => {
  const hide = (node) => { if (node && node.style.display !== "none") node.style.display = "none"; };
  for (const button of document.querySelectorAll("button")) if (button.textContent.includes("Relight the foreground")) hide(button);
  for (const legend of document.querySelectorAll("legend")) if (legend.textContent.includes("Lighting and time of day")) hide(legend.closest("fieldset"));
  for (const label of document.querySelectorAll("label")) if (label.textContent.includes("Relight the foreground")) hide(label);
  for (const step of document.querySelectorAll('ol[aria-label="Steps of this shot"] li')) if (step.textContent.includes("Relight foreground")) hide(step);
  for (const node of document.querySelectorAll("#root *")) {
    if (node.children.length) continue;
    const text = node.textContent.trim();
    if (text.startsWith("Relight foreground")) {
      const step = node.closest("li") || node.parentElement;
      hide(step);
      // The line that led to it goes too.
      if (step.previousElementSibling && !step.previousElementSibling.textContent.trim()) hide(step.previousElementSibling);
    }
    if (text.includes("the actors do not")) node.textContent = "The result is on V2.";
  }
}, 80)`);
await ev(`__d.chapters(${CHAPTERS})`);
await sleep(1800); // let the web font load

// The film's speed over time: 1 is real time, 25 is twenty-five times faster. It is kept as
// a list of changes with their times, because a still picture can last through a change:
// each frame's time on screen is then worked out stretch by stretch.
const frames = [];
let n = 0;
const speeds = [[0, 1]]; // [time in seconds, speed from then on]
const setSpeed = (value) => speeds.push([Date.now() / 1000, value]);
b.on("Page.screencastFrame", (p) => {
  const file = `f${String(++n).padStart(6, "0")}.jpg`;
  writeFileSync(join(out, file), Buffer.from(p.data, "base64"));
  frames.push([file, p.metadata.timestamp]);
  b.page("Page.screencastFrameAck", { sessionId: p.sessionId }).catch(() => {});
});

// ---- helpers
const point = (js) => ev(`(()=>{const e=${js}; if(!e) return null; e.scrollIntoView({block:'nearest'}); const r=e.getBoundingClientRect(); return {x:r.x+r.width/2, y:r.y+r.height/2, left:r.x, width:r.width};})()`);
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
const highlight = (js, note = "") => ev(`__d.highlight(${js || "null"}, ${J(note)})`);
async function spot(js, note, ms) { await highlight(js, note); await sleep(ms); await highlight(); await sleep(350); }
const T = (tag, text, exact = true) => `__d.text(${J(tag)},${J(text)},${exact})`;
const tab = (name) => `[...document.querySelectorAll('[role=tab]')].find(t=>t.textContent===${J(name)})`;
const clip = (name) => `[...document.querySelectorAll('button[aria-pressed]')].find(x=>x.textContent.trim().startsWith(${J(name)}))`;
const nav = (name) => `[...document.querySelectorAll('nav a')].find(a=>a.textContent.trim().startsWith(${J(name)}))`;
const row = (name) => `[...document.querySelectorAll('tr')].find(r=>r.textContent.includes(${J(name)}))`;
const stage = (title) => `[...document.querySelectorAll('li')].find(l=>l.querySelector('[class*=stageTitle]')?.textContent.trim()===${J(title)})`;
const caption = (k, title, sub) => ev(`__d.caption(${J(String(k))}, ${J(title)}, ${J(sub)})`);
const jobOf = async () => (await get("/jobs")).find((job) => job.clip_name === SHOT);
const detail = (job, key, label) => job.stages.find((s) => s.key === key)?.details.find((d) => d.label === label)?.value;
async function until(fn, ms = 600000) { const end = Date.now() + ms; while (Date.now() < end) { if (await fn()) return true; await sleep(400); } return false; }
const done = (k) => ONLY && k >= ONLY;

/** Start every video on the page from its first frame, once it has loaded. The loading is
 *  the recording link's own delay, so it is not part of the film. */
async function play() {
  setSpeed(40);
  await until(() => ev(`[...document.querySelectorAll('video')].every(v=>v.readyState>=4)`), 60000);
  await ev(`(()=>{document.querySelectorAll('video').forEach(v=>{v.muted=true; v.loop=true; v.currentTime=0; v.play().catch(()=>{})}); return 1})()`);
  setSpeed(1);
}
/** The same for pictures: wait until the ones on screen are there. */
async function pictures() {
  setSpeed(40);
  await until(() => ev(`[...document.querySelectorAll('main img, figure img')].every(i=>i.complete&&i.naturalWidth>0)`), 60000);
  setSpeed(1);
  await sleep(300);
}
/** A stretch shown faster, with a badge saying so. */
async function timeLapse(factor, waitFor) {
  await ev(`__d.fast(${J(`Time-lapse · ${factor}× faster`)})`);
  await sleep(500);
  setSpeed(factor);
  await waitFor();
  setSpeed(1);
  await ev(`__d.fast("")`);
  await sleep(400);
}
async function chapter(k, title, sub, cardLine) {
  const num = String(k).padStart(2, "0");
  await ev(`__d.chapter(true, ${J(num)}, ${J(`Step ${k} of ${CHAPTERS}`)}, ${J(title)}, ${J(cardLine)})`);
  await sleep(700);
  await caption(k, title, sub);
  await sleep(2200);
  await ev(`__d.chapter(false)`);
  await sleep(750);
}
const scrollStage = (title) => ev(`(()=>{const item=${stage(title)}; if(item) item.scrollIntoView({block:'start', behavior:'smooth'}); return !!item})()`);

// ================================================================== the film
await ev(`__d.chapter(true, "01", "Step 1 of ${CHAPTERS}", "Open the shot folder", "Five shots from the stage, as they were filmed.")`);
await caption(1, "Open the shot folder", "Each shot brings its plate, its matte and the Lumen background the stage showed.");
await sleep(600);
await b.page("Page.startScreencast", { format: "jpeg", quality: 92, everyNthFrame: 1 });
await sleep(2600);
await ev(`__d.chapter(false)`);
await sleep(750);

scenes: {
  // ---- 1. the shots and their layers
  await click(clip(SHOT), { wait: 600 });
  await play(); await sleep(3400);
  await caption(1, "One shot, layer by layer", "The original composite is the filmed plate over the Lumen background, through the matte.");
  for (const [name, ms] of [["Lumen", 3000], ["Foreground", 2600], ["Matte", 2400]]) {
    await click(tab(name), { wait: 300 }); await play(); await sleep(ms);
  }
  await click(tab("Viewer"), { wait: 300 }); await play(); await sleep(1600);
  await spot(`[...document.querySelectorAll('ul')].find(u=>u.textContent.includes('Background video'))`, "Every input is checked before the shot can be sent.", 3600);
  if (done(1)) break scenes;

  // ---- 2. the keyframe frame, chosen on the timeline
  await chapter(2, "Choose the keyframe", "The Keyframe row has one marker per shot. Drag along a shot to choose the frame its look is made from.", "One frame carries the look.");
  const lane = `[...document.querySelectorAll('[class*=keyframeLane]')].find(l=>l.title.startsWith(${J(SHOT)}))`;
  await spot(`document.querySelector('[class*=keyframeTrack]')`, "One marker per shot: the frame its keyframe is made from.", 3400);
  const box = await point(lane);
  const at = (share) => ({ x: box.left + box.width * share, y: box.y });
  const glide = async (from, to, steps, pause) => {
    for (let i = 1; i <= steps; i++) {
      const p = at(from + (to - from) * (i / steps));
      await ev(`(()=>{const c=document.querySelector('#d-cur'); c.style.transition='none'; __d.cursor(${p.x},${p.y});})()`);
      await b.page("Input.dispatchMouseEvent", { type: "mouseMoved", x: p.x, y: p.y, button: "left", buttons: 1 });
      await sleep(55);
    }
    await pictures(); await sleep(pause);
  };
  await moveTo(at(0.02));
  await b.page("Input.dispatchMouseEvent", { type: "mousePressed", ...at(0.02), button: "left", clickCount: 1 });
  await caption(2, "The frame under the pointer is shown", "The original background at that frame appears while you drag, with its frame number and timecode.");
  await glide(0.02, 0.36, 22, 1500);
  await glide(0.36, 0.72, 22, 1500);
  await glide(0.72, 0.004, 34, 1300);
  await b.page("Input.dispatchMouseEvent", { type: "mouseReleased", ...at(0.004), button: "left", clickCount: 1 });
  await ev(`document.querySelector('#d-cur').style.transition=''`);
  await caption(2, "This shot: the first frame", "The marker is left on frame 0, the first frame of the shot.");
  await sleep(2600);
  if (done(2)) break scenes;

  // ---- 3. the AI keyframe
  await chapter(3, "AI keyframe", "The keyframe model is given one Lumen frame and returns it with a path-traced look.", "Model 1 gives one frame its look.");
  await click(T("button", "Mark for fix", false), { wait: 900 });
  const send = `[...document.querySelectorAll('button')].find(x=>/^Create keyframe for/.test(x.textContent.trim()))`;
  await click(send, { wait: 1500 });
  await moveTo({ x: 1500, y: 640 });
  await timeLapse(8, () => until(async () => (await jobOf())?.status === "keyframe_review"));
  await pictures();
  const keyTime = detail(await jobOf(), "keyframe", "Generation time");
  await caption(3, `The keyframe, generated in ${keyTime}`, "Left: the Lumen frame. Right: the same frame as the model returned it. Nothing was path traced.");
  await spot(`document.querySelector('[class*=pair]')`, "", 5200);
  await spot(`[...document.querySelectorAll('[class*=question]')][0]`, `Made by the keyframe model in ${keyTime}. You decide: propagate it, or replace it.`, 4600);
  if (done(3)) break scenes;

  // ---- 4. propagation
  await chapter(4, "Propagation", "The video model is given the keyframe and the Lumen video, and carries the look over every frame.", "Model 2 carries the look over the shot.");
  await click(T("button", "Good: propagate", false), { wait: 1500 });
  await moveTo({ x: 1500, y: 640 });
  await timeLapse(25, () => until(async () => ["awaiting_review", "failed"].includes((await jobOf())?.status)));
  const job = await jobOf();
  if (job.status !== "awaiting_review") throw new Error("the shot did not finish: " + job.error);
  const propTime = detail(job, "propagate", "Processing time");
  const perFrame = (parseFloat(propTime) / 125).toFixed(2);
  const keyNow = detail(job, "keyframe", "Generation time");
  await pictures(); await play();
  await caption(4, `125 frames in ${propTime}: ${perFrame} s per frame`, "Measured on the model's own work for this shot. The result is now on V2, above the original.");
  await sleep(3800);
  await ev(`__d.facts(true, "Measured on this run", "One shot, two models", ${J([
    ["AI keyframe", `${keyNow} for one frame.`],
    ["Propagation", `${propTime} for all 125 frames.`],
    ["Per frame", `${perFrame} s of propagation per frame.`],
  ])})`);
  await sleep(6200);
  await ev(`__d.facts(false)`);
  await sleep(800);
  if (done(4)) break scenes;

  // ---- 5. the result
  await chapter(5, "Check and review", "The new background, the actors over it, and a person's decision.", "The result, on the timeline.");
  await click(nav("Timeline"), { wait: 1600 });
  await click(clip(SHOT), { wait: 600 });
  await click(tab("AI background"), { wait: 300 }); await play();
  await caption(5, "The new background", "Every frame of the Lumen video, with the keyframe's look.");
  await sleep(5200);
  await click(tab("Viewer"), { wait: 300 }); await play();
  await caption(5, "The actors over the new background", "The filmed plate, through the matte, over the new background.");
  await sleep(5200);
  await click(nav("Review"), { wait: 1800 });
  const queue = `[...document.querySelectorAll('a')].find(a=>a.textContent.includes(${J(SHOT)})&&a.getAttribute('href')?.includes('/review/'))`;
  await click(queue, { wait: 1500 });
  await play();
  await caption(5, "Review side by side", "Original on one side, result on the other, frame for frame.");
  await sleep(4600);
  await caption(5, "Seven delivery checks on the new video", "Frame count, start timecode, frame rate, resolution, colourspace, codec and bit depth all match the shot.");
  await spot(`[...document.querySelectorAll('table')].find(t=>t.textContent.includes('Frame count'))`, "", 5200);
  await caption(5, "A person decides", "Approve the result, or send it back with a note.");
  await sleep(1400);
  await click(T("button", "Approve", false), { wait: 1800 });
  await click(nav("Timeline"), { wait: 1600 });
  await click(clip(SHOT), { wait: 600 }); await play();
  await caption(5, "Approved: the result stays on V2", "Above the untouched original, at the same timecode and length.");
  await sleep(4200);
}
await b.page("Page.stopScreencast"); await sleep(400);

// Each frame stays on screen until the next one. That stretch of real time is divided by
// the speed in force, piece by piece where the speed changed in between.
const shownFor = (from, to) => {
  let total = 0;
  for (let i = 0; i < speeds.length; i++) {
    const start = Math.max(from, speeds[i][0]);
    const end = Math.min(to, i + 1 < speeds.length ? speeds[i + 1][0] : Infinity);
    if (end > start) total += (end - start) / speeds[i][1];
  }
  return total;
};
let list = "", seconds = 0;
for (let i = 0; i < frames.length; i++) {
  const shown = i + 1 < frames.length ? Math.max(shownFor(frames[i][1], frames[i + 1][1]), 0.001) : 1.2;
  seconds += shown;
  list += `file 'app/${frames[i][0]}'\nduration ${shown.toFixed(4)}\n`;
}
list += `file 'app/${frames.at(-1)[0]}'\n`;
writeFileSync(join(work, "app.txt"), list);
const job = await jobOf();
writeFileSync(join(work, "app_job.json"), J(job ?? null));
console.log("frames", frames.length, "film seconds", seconds.toFixed(1), "real seconds", (frames.at(-1)[1] - frames[0][1]).toFixed(1));
b.close();
