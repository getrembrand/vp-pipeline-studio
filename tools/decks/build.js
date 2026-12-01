// Builds presentation.pptx from the same content as presentation.html.
const path = require("path");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(path.join(process.env.PPTX_SKILL_DIR, "scripts/apply_theme.js"));

const SHOTS = process.env.SHOTS_DIR;
const OUT = process.env.OUT_FILE;

// Colours, fonts and proportions follow the Rembrand decks in doc/ (27 Oct update, 10 Nov response).
const THEME = {
  name: "Rembrand",
  headFontFace: "Montserrat",
  bodyFontFace: "Montserrat",
  colors: {
    dk1: "1A0E2E", // titles and strong text
    lt1: "FAF7FD", // content slide background
    dk2: "4A3D5E", // body text
    lt2: "FFFFFF", // cards
    accent1: "B51686", // Rembrand magenta: labels and numbers
    accent2: "7F19C2", // Rembrand purple: steps inside Resolve, links
    accent3: "0F766E", // steps behind the scenes
    accent4: "B45309", // marked / proposal
    accent5: "15803D", // approved / fact
    accent6: "BE123C", // sent back / not yet
    hlink: "7F19C2",
    folHlink: "B51686",
  },
};
// Fixed colours of the sample decks that have no theme slot.
const BORDER = "D9CFE8", TITLE_EYEBROW = "F59AD0", TITLE_SUB = "D9CFE8", TITLE_FOOT = "B9ABD0";
const TITLE_BG = path.join(__dirname, "title-bg.png");

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "VP Pipeline Studio: walkthrough";
pres.subject = "From a marked shot to an approved result";

const S = pres.SchemeColor;
const C = {
  text: S.text1, muted: S.text2, bg: S.background1, surface: S.background2,
  brand: S.accent1, resolve: S.accent2, backstage: S.accent3,
  orange: S.accent4, green: S.accent5, pink: S.accent6,
};
const W = 13.333, MARGIN = 0.8, RIGHT = W - MARGIN, CONTENT_W = W - 2 * MARGIN;
const FOOTER = "Rembrand AI  ·  VP Pipeline Studio walkthrough  ·  Simulation";

// ------------------------------------------------------------------ layouts
const footerObjects = [
  { text: { text: FOOTER, options: { x: MARGIN, y: 7.0, w: 8, h: 0.3, fontSize: 9, color: C.muted, margin: 0 } } },
];
const slideNumber = { x: RIGHT - 0.8, y: 7.0, w: 0.8, h: 0.3, fontSize: 9, color: C.muted, align: "right" };

pres.defineSlideMaster({
  title: "TITLE",
  background: { path: TITLE_BG },
  objects: [
    { placeholder: { options: { name: "eyebrow", type: "body", x: 0.89, y: 2.3, w: 11.6, h: 0.35, fontSize: 12, bold: true, color: TITLE_EYEBROW, margin: 0 }, text: "Eyebrow" } },
    { placeholder: { options: { name: "title", type: "title", x: 0.89, y: 2.7, w: 10.6, h: 1.6, fontSize: 44, bold: true, color: C.surface, valign: "top", margin: 0 }, text: "Title" } },
    { placeholder: { options: { name: "subtitle", type: "body", x: 0.89, y: 4.45, w: 10.0, h: 0.9, fontSize: 18, color: TITLE_SUB, valign: "top", margin: 0 }, text: "Subtitle" } },
  ],
});

pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: THEME.colors.lt1 },
  objects: [
    { placeholder: { options: { name: "eyebrow", type: "body", x: MARGIN, y: 0.62, w: CONTENT_W, h: 0.3, fontSize: 12, bold: true, color: C.brand, margin: 0 }, text: "Eyebrow" } },
    { placeholder: { options: { name: "title", type: "title", x: MARGIN, y: 0.95, w: CONTENT_W, h: 0.7, fontSize: 28, bold: true, color: C.text, valign: "top", margin: 0 }, text: "Title" } },
    ...footerObjects,
  ],
  slideNumber,
});

const STEP_W = 4.55;
pres.defineSlideMaster({
  title: "STEP",
  background: { color: THEME.colors.lt1 },
  objects: [
    { placeholder: { options: { name: "eyebrow", type: "body", x: MARGIN, y: 1.3, w: STEP_W, h: 0.3, fontSize: 12, bold: true, color: C.brand, margin: 0 }, text: "Step" } },
    { placeholder: { options: { name: "title", type: "title", x: MARGIN, y: 1.63, w: STEP_W, h: 1.05, fontSize: 28, bold: true, color: C.text, valign: "top", margin: 0 }, text: "Title" } },
    { placeholder: { options: { name: "body", type: "body", x: MARGIN, y: 2.85, w: STEP_W, h: 2.55, fontSize: 13, color: C.muted, valign: "top", margin: 0 }, text: "Body" } },
    ...footerObjects,
  ],
  slideNumber,
});

// ------------------------------------------------------------------ helpers
const text = (slide, value, options) => slide.addText(value, { isTextBox: true, margin: 0, ...options });

function card(slide, x, y, w, h, { tone = C.surface, transparency = 0, name } = {}) {
  slide.addShape(pres.ShapeType.roundRect, {
    x, y, w, h, rectRadius: 0.09, fill: { color: tone, transparency }, objectName: name,
    line: tone === C.surface ? { color: BORDER, width: 0.75 } : { type: "none" },
  });
}

/** A small rounded label, tinted with its own colour. */
function pill(slide, label, x, y, w, tone, { solid = false } = {}) {
  card(slide, x, y, w, 0.32, { tone, transparency: solid ? 0 : 88 });
  text(slide, label, {
    x, y, w, h: 0.32, fontSize: 10, bold: true, align: "center", valign: "middle",
    color: solid ? C.bg : tone,
  });
}

function addContentSlide(section, eyebrow, title) {
  const slide = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  slide.addText(eyebrow.toUpperCase(), { placeholder: "eyebrow" });
  slide.addText(title, { placeholder: "title" });
  return slide;
}

// ------------------------------------------------------------------ Whisper's flow
const LANES = [
  { name: "IN DAVINCI RESOLVE", tone: C.resolve, boxes: [
    ["Offline edit done", "Post producer runs QC and decides which shots need work.", "Timeline: viewer and Inspector"],
    ["Select shots", "The user labels, marks or selects the shots to fix.", "Timeline: Mark for fix, clip turns orange"],
    ["Panel starts the job", "Toggles, then confirm. From here it runs behind the scenes.", "Timeline: Send panel and its toggles"],
  ] },
  { name: "BEHIND THE SCENES", tone: C.backstage, boxes: [
    ["Pick up the V1 comp", "Find its layers: camera raw, background and matte.", "Jobs: stages 1 and 2, read shot and locate layers"],
    ["AI toolchain", "Generates background and beauty pass. On-prem or cloud: open.", "Jobs: stages 3 to 7, Lumen to delivery checks"],
    ["Recomposite", "New background behind the original foreground. Method: open.", "Jobs: stages 8 and 9, comp and quality score"],
  ] },
  { name: "BACK IN RESOLVE", tone: C.resolve, boxes: [
    ["Target directory", "The finished composite lands in a predetermined folder.", "Jobs: output path on the job"],
    ["Back on the timeline", "Finished comp on V2. Original comp kept on V1.", "Timeline: stage 10, clip appears on V2"],
    ["Notification", "The user is told when the V2 comp has arrived.", "Everywhere: ready for review message"],
  ] },
];

/** Draws the nine-box figure. `mapped` swaps Whisper's wording for the app's equivalent. */
function drawFlow(slide, { mapped }) {
  const labelW = 1.95, gap = 0.3, x0 = MARGIN + labelW;
  const boxW = (RIGHT - x0 - 2 * gap) / 3, boxH = 1.22, rowGap = 0.2, y0 = 1.85;

  LANES.forEach((lane, row) => {
    const y = y0 + row * (boxH + rowGap);
    text(slide, lane.name, { x: MARGIN, y, w: labelW - 0.2, h: boxH, fontSize: 10, bold: true, color: lane.tone, valign: "middle" });

    lane.boxes.forEach(([title, whisperText, appText], col) => {
      const x = x0 + col * (boxW + gap);
      const number = row * 3 + col + 1;
      card(slide, x, y, boxW, boxH, { name: `Flow box ${number}` });
      text(slide, title, { x: x + 0.2, y: y + 0.14, w: boxW - 0.7, h: 0.34, fontSize: 14, bold: true, color: C.text });
      text(slide, String(number), { x: x + boxW - 0.5, y: y + 0.14, w: 0.3, h: 0.3, fontSize: 12, bold: true, color: lane.tone, align: "right" });
      text(slide, mapped ? appText : whisperText, {
        x: x + 0.2, y: y + 0.52, w: boxW - 0.4, h: 0.62, fontSize: 11.5, valign: "top",
        color: mapped ? C.text : C.muted,
      });
      if (col < 2) {
        slide.addShape(pres.ShapeType.line, {
          x: x + boxW + 0.05, y: y + boxH / 2, w: gap - 0.1, h: 0,
          line: { color: "8A7CA3", width: 1.25, endArrowType: "triangle" },
        });
      }
    });
  });
  return y0 + 3 * boxH + 2 * rowGap; // bottom edge of the figure
}

// ------------------------------------------------------------------ mini-map on step slides
const EXTRAS = [["dashboard", "Dashboard"], ["review", "Review gate"], ["qc", "QC gate"]];

function drawMiniMap(slide, activeBoxes, activeExtra) {
  const y = 0.55, dotW = 0.42, dotGap = 0.06, groupGap = 0.26;
  text(slide, "WHISPER FLOW", { x: MARGIN, y, w: 1.4, h: 0.32, fontSize: 9, bold: true, color: C.muted, valign: "middle" });

  let x = MARGIN + 1.45;
  LANES.forEach((lane, group) => {
    for (let i = 0; i < 3; i++) {
      const number = group * 3 + i + 1;
      const on = activeBoxes.includes(number);
      card(slide, x, y, dotW, 0.32, { tone: on ? lane.tone : C.surface });
      text(slide, String(number), { x, y, w: dotW, h: 0.32, fontSize: 10, bold: true, align: "center", valign: "middle", color: on ? C.bg : C.muted });
      x += dotW + dotGap;
    }
    x += groupGap - dotGap;
  });

  EXTRAS.forEach(([key, label]) => {
    const on = key === activeExtra;
    card(slide, x, y, 1.25, 0.32, { tone: on ? C.orange : C.surface });
    text(slide, label, { x, y, w: 1.25, h: 0.32, fontSize: 10, bold: true, align: "center", valign: "middle", color: on ? C.bg : C.muted });
    x += 1.33;
  });
}

// ------------------------------------------------------------------ step slides
const STEPS = [
  { title: "Inspect the shot", image: "01-inspect-shot.png", alt: "Timeline screen showing the Lumen render of A_A002_0024, the day shot", on: [1],
    bullets: ["Click a clip on the timeline to select it. Here: A_A002_0024, the day shot.", "The Inspector shows timecode, length, format and the seven inputs the shot needs.", "The tabs play the shot's own files: plate, matte, Lumen, depth, normals. Here: Lumen."],
    link: ["WHISPER FLOW · BOX 1", "\"Post producer runs QC and decides which shots need work.\"", C.resolve] },
  { title: "Mark it, then set the panel", image: "02-mark-shots.png", alt: "Both shots marked orange and the Send panel with its options", on: [2, 3],
    bullets: ["\"Mark for fix\" turns a clip orange. Both A_A002_0024 and B_B001_0004 are marked.", "Options: the keyframe, keep the lighting or change the time of day, relight the foreground.", "Only marked clips can be sent. Everything else is left alone."],
    link: ["WHISPER FLOW · BOXES 2 AND 3", "\"Possible toggles: keep lighting and time of day or change it; relight the foreground. Confirm.\"", C.resolve] },
  { title: "Send, then watch the queue", image: "03-jobs-running.png", alt: "Jobs screen with both shots running, one on each worker", on: [3, 4, 5, 6], extra: "dashboard",
    bullets: ["Press \"Send 2 shots\". From here it runs behind the scenes.", "Two GPU workers take one shot each, so both run at once.", "Each job shows its ten stages live, with what each stage takes in and makes."],
    link: ["WHISPER FLOW · BOXES 3 TO 6 AND THE DASHBOARD", "\"AI toolchain: generates background + beauty pass.\" The beauty pass is left out until its method is defined.", C.backstage] },
  { title: "Results land on V2", image: "04-results-on-v2.png", alt: "Timeline with two purple result clips on V2, above both shots", on: [7, 8, 9],
    bullets: ["Each finished shot gets an \"AI v01\" clip on V2, exactly above its original.", "The viewer now shows the V2 result of A_A002_0024. The original stays on V1.", "A message says each shot is ready for review."],
    link: ["WHISPER FLOW · BOXES 7 TO 9", "\"The original comp on V1 stays untouched, and the finished composite arrives beside it on V2.\"", C.resolve] },
  { title: "Compare and approve", image: "05-review-compare.png", alt: "Review screen for A_A002_0024 with the player, the version list and a before and after wipe", on: [], extra: "review",
    bullets: ["Play the shot or step one frame at a time. Both sides stay on the same frame.", "Drag the handle to wipe between the original and the result of A_A002_0024.", "\"Approve\" turns the clip green. All seven delivery checks passed."],
    link: ["FROM WHISPER'S KEYING TOOL · REVIEW SIDE BY SIDE", "\"Compare with the production comp. Approve, or send back with a note.\"", C.orange] },
  { title: "Send one back with a note", image: "06-send-back-with-note.png", alt: "Review screen for B_B001_0004 with a note typed before sending it back", on: [], extra: "review",
    bullets: ["Sending back requires a note, so the next attempt has something to act on.", "B_B001_0004, the night shot: \"Background plants are too bright compared with the Lumen grade.\"", "The result is removed from V2. The original shows again."],
    link: ["ECHOES REAL FEEDBACK · 10 NOV DECK", "Reviewers noted that the path tracer turns the background trees bright where Lumen has them dark.", C.orange] },
  { title: "The timeline tells the story", image: "07-timeline-after-review.png", alt: "Timeline after review: A_A002_0024 green, B_B001_0004 pink with its note", on: [8], extra: "review",
    bullets: ["Green: A_A002_0024 is approved and its result stays on V2.", "Pink: B_B001_0004 was sent back. Its note shows in the Inspector.", "Purple, seen in step 4, means on V2 and waiting for a decision."],
    link: ["WHISPER FLOW · BOX 8", "Orange and yellow are Whisper's colours. Blue, purple, green and pink are this app's own choice.", C.resolve] },
  { title: "A bad output is stopped", image: "08-failure-caught-by-checks.png", alt: "Jobs screen: the retry of B_B001_0004 fails the frame-count check", on: [5], extra: "qc",
    bullets: ["B_B001_0004 is sent again with \"Test a failure\": the model returns one frame too few.", "The delivery checks fail: \"Frame count: expected 125, got 124\".", "Nothing reaches V2. The dashboard asks for a technical decision: retry or drop."],
    link: ["FROM WHISPER'S KEYING TOOL · AUTOMATIC QC", "\"Frame counts and timecode. Pass or warn goes to review; a fail is stopped.\"", C.orange] },
  { title: "Go back to an earlier version", image: "09-restore-version.png", alt: "Review screen: B_B001_0004 v01 restored to V2, v02 marked failed", on: [8], extra: "review",
    bullets: ["Every job is a version. The Review screen lists them and marks the one on V2.", "The retry of B_B001_0004 failed, so \"Restore\" puts v01 back on V2 with one click.", "A restored version waits for a fresh review, whatever was decided before."],
    link: ["NOT IN WHISPER'S DOCUMENTS · ADDED BY REMBRAND", "A suggestion from us, so an editor can step back when a newer attempt is worse or fails.", C.orange] },
  { title: "The dashboard names the problem", image: "10-dashboard-states.png", alt: "Jobs screen: B_B001_0004 stalled, A_A002_0024 an outlier, and the success criteria", on: [], extra: "dashboard",
    bullets: ["Stalled: B_B001_0004 v03 reported no progress for six seconds.", "Outlier: A_A002_0024 v02 scores far worse than its first version.", "Success criteria sit beside it: first-pass acceptance, turnaround, quality, GPU time."],
    link: ["WHISPER DOCUMENT · SECTIONS 2.1 AND 3", "\"In progress, stalled, needs a creative or technical decision, broken, outlier.\" The stall and the outlier here are forced by test switches.", C.backstage] },
];

function addStepSlide(step, index, steps = STEPS, section = "Walkthrough", word = "STEP") {
  const slide = pres.addSlide({ masterName: "STEP", sectionTitle: section });
  drawMiniMap(slide, step.on, step.extra);
  slide.addText(`${word} ${index + 1} OF ${steps.length}`, { placeholder: "eyebrow" });
  slide.addText(step.title, { placeholder: "title" });
  slide.addText(
    step.bullets.map((bullet, i) => ({
      text: bullet,
      options: { bullet: true, breakLine: i < step.bullets.length - 1, paraSpaceAfter: 8 },
    })),
    { placeholder: "body" },
  );

  const [label, quote, tone] = step.link;
  const linkY = 5.55, linkH = 1.25;
  card(slide, MARGIN, linkY, STEP_W, linkH, { tone, transparency: 90, name: "Link to Whisper flow" });
  text(slide, label, { x: MARGIN + 0.2, y: linkY + 0.14, w: STEP_W - 0.4, h: 0.26, fontSize: 9, bold: true, color: tone });
  text(slide, quote, { x: MARGIN + 0.2, y: linkY + 0.42, w: STEP_W - 0.4, h: 0.74, fontSize: 11.5, color: C.text, valign: "top" });

  // Screenshot (800 x 500 px), framed on a card.
  const imgX = MARGIN + STEP_W + 0.45, imgW = RIGHT - imgX - 0.1, imgH = imgW * (500 / 800);
  const imgY = 1.3 + (5.5 - imgH) / 2;
  card(slide, imgX - 0.1, imgY - 0.1, imgW + 0.2, imgH + 0.2, { name: "Screenshot frame" });
  slide.addImage({ path: path.join(SHOTS, step.image), x: imgX, y: imgY, w: imgW, h: imgH, altText: step.alt });
  slide.addNotes(`${step.title}. ${step.bullets.join(" ")} Link to Whisper's flow: ${quote}`);
}

// ================================================================== slides
// 1. Title
{
  pres.addSection({ title: "Introduction" });
  const slide = pres.addSlide({ masterName: "TITLE", sectionTitle: "Introduction" });
  slide.addText("VIRTUAL PRODUCTION · VP PIPELINE STUDIO", { placeholder: "eyebrow" });
  slide.addText("From a marked shot to an approved result", { placeholder: "title" });
  slide.addText("A working simulator of Whisper's Resolve round trip, shown on two Rumah Bekasi shots.", { placeholder: "subtitle" });
  text(slide, "Rembrand AI   ·   29 November 2026   ·   Simulation: the model, Resolve and Unreal are stand-ins", {
    x: 0.89, y: 6.75, w: 11.6, h: 0.35, fontSize: 12, color: TITLE_FOOT,
  });
  slide.addNotes("Opening slide. The app simulates the round trip a shot takes from the Resolve timeline to an approved result. Nothing outside the app is real yet.");
}

// 2. What this is
{
  const slide = addContentSlide("Introduction", "What this is", "A rehearsal space for the round trip");
  text(slide, "The app follows Whisper's 11 Nov document, with every outside system replaced by a stand-in.", { x: MARGIN, y: 1.72, w: CONTENT_W, h: 0.4, fontSize: 14, color: C.muted });
  const cards = [
    ["4", "Screens", "Timeline, Jobs, Review and Pipeline. The training-data screen is built, but hidden from the menu."],
    ["10", "Pipeline stages", "From reading the shot in Resolve to placing the result on V2. Each one is labelled by how proven it is."],
    ["1", "Model plug-in point", "One interface with four methods. The rest of the code does not know which model is behind it."],
  ];
  const gap = 0.35, w = (CONTENT_W - 2 * gap) / 3;
  cards.forEach(([number, title, body], i) => {
    const x = MARGIN + i * (w + gap), y = 2.4, h = 3.3;
    card(slide, x, y, w, h, { name: `Fact card ${i + 1}` });
    text(slide, number, { x: x + 0.35, y: y + 0.25, w: w - 0.7, h: 1.2, fontSize: 60, bold: true, color: C.brand });
    text(slide, title, { x: x + 0.35, y: y + 1.45, w: w - 0.7, h: 0.4, fontSize: 18, bold: true, color: C.text });
    text(slide, body, { x: x + 0.35, y: y + 1.95, w: w - 0.7, h: 1.55, fontSize: 13, color: C.muted, valign: "top" });
  });
  text(slide, "On the demo timeline no footage is read; its pictures are stills cut from the project decks. A shot folder's files are read and copied for the browser. No frame is generated.", { x: MARGIN, y: 5.95, w: CONTENT_W, h: 0.3, fontSize: 9, color: C.muted });
  slide.addNotes("Four screens, ten stages, one integration point for the real model. The app follows Whisper's 11 Nov document section by section.");
}

// 3. Whisper's flow
{
  pres.addSection({ title: "Whisper's flow" });
  const slide = addContentSlide("Whisper's flow", "Whisper's flow", "One shot's path, as Whisper drew it");
  const bottom = drawFlow(slide, { mapped: false });
  card(slide, MARGIN, bottom + 0.22, CONTENT_W, 0.5, { name: "Dashboard" });
  text(slide, [
    { text: "Dashboard ", options: { bold: true, color: C.text } },
    { text: "watches every job: in progress, stalled, needs a decision, broken, outlier.", options: { color: C.muted } },
  ], { x: MARGIN + 0.2, y: bottom + 0.22, w: CONTENT_W - 0.4, h: 0.5, fontSize: 12.5, valign: "middle" });
  text(slide, "Source: \"Path traced realism for virtual production\", Akshat Singh, 11 Nov 2026, Figure 1. Status: Whisper's plan for the AI path, not built.", { x: MARGIN, y: 6.68, w: CONTENT_W, h: 0.3, fontSize: 9, color: C.muted });
  slide.addNotes("Redrawn from Figure 1 of Akshat Singh's 11 Nov 2026 document. Purple is inside Resolve, teal is behind the scenes. Boxes 5 and 6 still carry open decisions in the source.");
}

// 4. The link
{
  const slide = addContentSlide("Whisper's flow", "The link", "Where each box lives in the app");
  const bottom = drawFlow(slide, { mapped: true });
  card(slide, MARGIN, bottom + 0.22, CONTENT_W, 0.78, { name: "Dashboard and review" });
  text(slide, [
    { text: "Dashboard ", options: { bold: true, color: C.text } },
    { text: "is the Jobs screen. The ", options: { color: C.muted } },
    { text: "Review ", options: { bold: true, color: C.text } },
    { text: "screen is not in this figure: it is borrowed from Whisper's keying tool, which already has \"approve or send back\".", options: { color: C.muted } },
  ], { x: MARGIN + 0.2, y: bottom + 0.22, w: CONTENT_W - 0.4, h: 0.78, fontSize: 12.5, valign: "middle" });
  slide.addNotes("Same nine boxes, now showing which app screen and pipeline stage covers each one.");
}

// 5. The example
{
  pres.addSection({ title: "Walkthrough" });
  const slide = addContentSlide("Walkthrough", "The example", "BPJS episode 2: two shots to fix");
  text(slide, "You are the post producer, with two backgrounds to fix.", { x: MARGIN, y: 1.72, w: CONTENT_W, h: 0.4, fontSize: 14, color: C.muted });

  const rows = [
    ["A_A002_0024", "Rumah Bekasi (day)", "125 frames · 5.0 s", "Marked, processed, approved", C.green],
    ["B_B001_0004", "Rumah Bekasi (night)", "125 frames · 5.0 s", "Sent back, failed on the retry, then v01 restored", C.pink],
  ];
  const cols = [[MARGIN + 0.35, 2.3], [3.55, 3.0], [6.7, 2.3], [9.1, 3.4]];
  const headers = ["SHOT", "SET", "LENGTH", "IN THIS WALKTHROUGH"];
  headers.forEach((header, i) => text(slide, header, { x: cols[i][0], y: 2.45, w: cols[i][1], h: 0.3, fontSize: 10, bold: true, color: C.brand }));
  rows.forEach(([shot, set, length, outcome, tone], r) => {
    const y = 2.9 + r * 1.12, h = 0.95;
    card(slide, MARGIN, y, CONTENT_W, h, { name: `Shot row ${r + 1}` });
    slide.addShape(pres.ShapeType.ellipse, { x: MARGIN + 0.12, y: y + h / 2 - 0.06, w: 0.12, h: 0.12, fill: { color: tone }, line: { type: "none" } });
    text(slide, shot, { x: cols[0][0], y, w: cols[0][1], h, fontSize: 14, bold: true, color: C.text, valign: "middle" });
    text(slide, set, { x: cols[1][0], y, w: cols[1][1], h, fontSize: 13, color: C.muted, valign: "middle" });
    text(slide, length, { x: cols[2][0], y, w: cols[2][1], h, fontSize: 13, color: C.muted, valign: "middle" });
    text(slide, outcome, { x: cols[3][0], y, w: cols[3][1], h, fontSize: 13, color: tone, valign: "middle" });
  });
  text(slide, "Both shots come from the two-shot Bekasi folder: plate, matte, Lumen, depth, normals, path trace and keyframe. Their place on the timeline is set by the app.", { x: MARGIN, y: 6.4, w: CONTENT_W, h: 0.3, fontSize: 9, color: C.muted });
  slide.addNotes("The two shots used in the walkthrough and what happens to each.");
}

// 6-13. Steps
STEPS.forEach((step, index) => addStepSlide(step, index));

// Real files: opening a shot folder and the pre-flight check.
const FILE_STEPS = [
  { title: "Start from a folder of files", image: "11-open-shot-folder.png", alt: "Dialog that checks the Bekasi folder and finds both shots ready", on: [1, 2],
    bullets: ["\"Open shot folder\" takes one folder path. Nothing is uploaded or copied.", "The app finds each shot's plate, matte, camera track, Lumen, path trace and keyframe by their folders.", "\"Check folder\" shows what was found. Here both A_A002_0024 and B_B001_0004 are ready."],
    link: ["REMBRAND SUGGESTION · FOLDER LAYOUT", "Until Resolve is connected, this is how real files get in. The folder is the two-shot Bekasi delivery.", C.orange] },
  { title: "Check the inputs before sending", image: "12-preflight-fix.png", alt: "Inspector for B_B001_0004 listing seven input checks, with the Unreal take and the path-traced keyframe missing", on: [4],
    bullets: ["Seven checks per shot: plate, matte, Unreal take, camera track, path-traced keyframe, frame range and format.", "To show the check, the take and the keyframe of B_B001_0004 were taken out.", "\"Fix\" lets the user pick the take in place; \"Import\" takes the keyframe."],
    link: ["WHISPER FLOW · BOX 4", "\"Find its layers: camera raw, background and matte.\" The keying tool lets the user confirm the match; this list does the same job.", C.backstage] },
  { title: "Give the path-traced keyframe", image: "14-import-keyframe.png", alt: "Inspector for B_B001_0004 with the keyframe import form and the shot's own path-traced still chosen", on: [4],
    bullets: ["The app is not connected to Unreal, so the user gives one path-traced still per shot.", "Here: B_B001_0004's own still. Its file name carries 09:21:12:15, so it lands on frame 63.", "The model then spreads that frame's look over the shot. The model is still simulated."],
    link: ["REMBRAND SUGGESTION · NO UNREAL YET", "A stand-in for rendering the keyframe in the pipeline. The app does not check that the picture is path traced or matches the Lumen frame.", C.orange] },
  { title: "Only the broken shot is held back", image: "13-blocked-shot.png", alt: "Send panel with A_A002_0024 ticked and B_B001_0004 unticked with the reason Missing: unreal take", on: [3],
    bullets: ["A_A002_0024 has all seven inputs. It is ticked and ready.", "B_B001_0004 still has no Unreal take. It is unticked, with the reason beside it.", "\"Send 1 shot\" sends the one that is ready."],
    link: ["REMBRAND SUGGESTION · NOT FROM WHISPER", "A gap in one shot should not stop a batch. The backend refuses a shot with a gap as well.", C.orange] },
];
pres.addSection({ title: "Real files" });
FILE_STEPS.forEach((step, index) => addStepSlide(step, index, FILE_STEPS, "Real files", "REAL FILES ·"));

// Real shots: a delivered folder, with the path-traced video as the model's output.
const REAL_STEPS = [
  { title: "Watch the model's output arrive", image: "15-propagation-live.png", alt: "Viewer showing frame 54 of 125 of the model output arriving, with a progress strip, speed, time left and the keyframe inset", on: [5],
    bullets: ["The shot is B_B001_0004 from the two-shot Bekasi folder, opened as delivered.", "While the model works, the viewer shows each frame as it is reported done, with the count, speed and time left.", "The white mark on the strip is the keyframe, shown at the top right."],
    link: ["SIMULATED RUN · REAL FRAMES", "The frames are the path-traced video in the folder, which the model is being trained to produce. No frame is generated, and the pace is invented.", C.orange] },
  { title: "The result lands on V2 as video", image: "16-bekasi-result.png", alt: "Timeline with an AI v01 clip on V2 above the shot, and the viewer playing the new composite", on: [7, 8, 9],
    bullets: ["The path-traced video comes back as the model's output. The seven delivery checks are read from the file, and pass.", "The app puts the plate over it through the matte and places \"AI v01\" on V2.", "Every view of the shot now plays as video."],
    link: ["MADE BY THIS APP · A PLAIN COMPOSITE", "A green despill and nothing else: no edge work, no grade. Enough to judge the background, not a finished comp.", C.orange] },
  { title: "Review against the on-set comp", image: "17-bekasi-review.png", alt: "Review screen with a wipe between the on-set comp and the new composite, and the delivery checks beside it", on: [], extra: "review",
    bullets: ["The wipe compares the comp recorded on set with the new one, on the same frame.", "The delivery checks beside it show values read from both files.", "Approve, or send back with a note, as on the demo timeline."],
    link: ["READ WITH CARE", "\"V1 original\" here is the on-set comp, not the edit's V1. Both files carry no colour tags, so that check cannot tell them apart. The score is invented.", C.orange] },
];
pres.addSection({ title: "Real shots" });
REAL_STEPS.forEach((step, index) => addStepSlide(step, index, REAL_STEPS, "Real shots", "REAL SHOTS ·"));

// 14. Coverage
{
  pres.addSection({ title: "Assessment" });
  const slide = addContentSlide("Assessment", "Coverage", "What the app covers, and what it does not yet");
  const rows = [
    ["Mark shots, start from a panel", "Yes", "Toggles for keyframe, lighting, time of day and foreground."],
    ["One job per shot on a farm", "Yes", "Two stand-in workers; extra jobs queue."],
    ["Result on V2, original kept on V1", "Yes", "Same timecode and length, enforced by the delivery checks."],
    ["Approve or send back with a note", "Yes", "App reviews after placing on V2; the keying tool reviews before."],
    ["Play the shot, keep every version", "Partly", "Player and version list work. The clips are held stills, not footage."],
    ["Dashboard: the five states", "Yes", "In progress, stalled, decision needed, broken, outlier."],
    ["Success criteria, latency and cost", "Partly", "All shown, but scores and GPU prices are stand-ins."],
    ["Beauty pass, foreground relight", "Partly", "Present as a stage and a toggle. The method is not defined."],
    ["Confirm the layer match", "Partly", "Pre-flight lists what was found and holds back a shot with a gap."],
    ["Path-traced keyframe", "Partly", "Imported by the user as a still. Not rendered by the pipeline."],
    ["Self-healing and priority", "Not yet", "Retry is manual. No way to move a job to the front."],
    ["Training pairs, gate and light pattern", "Hidden", "Built, but left out of the menu: it is not part of a shot's path."],
  ];
  const TONE = { Yes: C.green, Partly: C.orange, "Not yet": C.pink, Hidden: C.muted };
  const border = { type: "solid", pt: 0.75, color: BORDER };
  const cell = (value, extra = {}) => ({ text: value, options: { fontSize: 11.5, color: C.muted, valign: "middle", border: [{ type: "none" }, { type: "none" }, border, { type: "none" }], ...extra } });
  const header = (value) => cell(value, { fontSize: 10, bold: true, color: C.brand });
  slide.addTable(
    [
      [header("FROM WHISPER'S DOCUMENTS"), header("IN THE APP"), header("DETAIL")],
      ...rows.map(([what, state, detail]) => [cell(what, { color: C.text, bold: true }), cell(state, { color: TONE[state], bold: true }), cell(detail)]),
    ],
    { x: MARGIN, y: 1.85, w: CONTENT_W, colW: [3.9, 1.2, CONTENT_W - 5.1], rowH: 0.37, margin: [0, 8, 0, 8], objectName: "Coverage table" },
  );
  slide.addNotes("Five parts of Whisper's document are covered, five partly, one not yet. The training-data screen is built but hidden. The review order differs from the keying tool and should be agreed.");
}

// 15. Real vs simulated
{
  const slide = addContentSlide("Assessment", "Read with care", "What is real here, and what is not");
  const columns = [
    ["Real logic in the app", [
      ["Delivery checks. ", "Seven values are compared with the original. For a delivered folder they are read from the files."],
      ["State rules. ", "Only marked shots can be sent. A send-back needs a note and removes the result."],
      ["Dashboard rules. ", "Stalled, outlier and decision states are worked out from the jobs."],
      ["Pre-flight. ", "Files in an opened shot folder are checked on disk, and a shot waits for its keyframe."],
    ]],
    ["Simulated", [
      ["The Rembrand model. ", "Returns an answer after a delay. For a delivered folder it hands back the path-traced video; on the demo timeline, stills from the decks."],
      ["DaVinci Resolve. ", "An in-memory timeline. A real adapter is written, but not yet run against Resolve."],
      ["Unreal Engine. ", "A timed stand-in. Stage timings are quoted from the documents, not measured."],
      ["Scores. ", "Three shots show the LPIPS reported by Rembrand. The others are invented."],
    ]],
  ];
  const gap = 0.35, w = (CONTENT_W - gap) / 2;
  columns.forEach(([title, items], i) => {
    const x = MARGIN + i * (w + gap), y = 1.85, h = 3.0;
    card(slide, x, y, w, h, { name: title });
    text(slide, title, { x: x + 0.3, y: y + 0.2, w: w - 0.6, h: 0.4, fontSize: 18, bold: true, color: C.text });
    text(slide, items.flatMap(([lead, rest], n) => [
      { text: lead, options: { bold: true, color: C.text } },
      { text: rest, options: { color: C.muted, breakLine: n < items.length - 1, paraSpaceAfter: 7 } },
    ]), { x: x + 0.3, y: y + 0.7, w: w - 0.6, h: h - 0.85, fontSize: 12.5, valign: "top" });
  });
  const labels = [
    ["Fact", C.green, "Works today, independent of the proposal. Example: reading a clip from Resolve."],
    ["Rembrand-reported", C.brand, "Measured by Rembrand, not yet verified by Whisper. Example: render timings."],
    ["Rembrand proposal", C.orange, "The proposed method, not accepted yet. Example: propagating the keyframe look."],
    ["Planned", C.muted, "Planned integration, not built. Example: placing results on V2 from the AI path."],
  ];
  labels.forEach(([label, tone, meaning], i) => {
    const y = 5.1 + i * 0.44;
    pill(slide, label, MARGIN, y, 2.1, tone);
    text(slide, meaning, { x: MARGIN + 2.35, y, w: CONTENT_W - 2.35, h: 0.32, fontSize: 13, color: C.muted, valign: "middle" });
  });
  slide.addNotes("Delivery checks, state rules, and dashboard rules are real logic. The model, Resolve and Unreal are stand-ins. Everything from Rembrand is a proposal until Whisper accepts it.");
}

// 16. Next
{
  const slide = addContentSlide("Assessment", "Next", "From simulator to a real proof of concept");
  const main = [
    ["1", "Connect the model", "Fill in the four methods of the model adapter and switch one setting. No other code changes."],
    ["2", "Test with Resolve", "The adapter is written and tested against a fake. Run it on a machine with Resolve and fix what differs."],
    ["3", "Solve the mapping", "Resolve knows the filmed clip. The model needs the matching Unreal take and camera track. Still open."],
  ];
  const minor = [
    ["Remember naming rules", "After one fix in pre-flight, apply the same rule to the other shots."],
    ["Agree the review order", "Review before the result reaches Resolve, or after it lands on V2."],
    ["Get the missing files", "Two shots arrived. Still missing: model output, the edit's V1 comp and a Resolve timeline."],
  ];
  const gap = 0.35, w = (CONTENT_W - 2 * gap) / 3;
  main.forEach(([number, title, body], i) => {
    const x = MARGIN + i * (w + gap), y = 1.85, h = 2.65;
    card(slide, x, y, w, h, { name: `Next step ${number}` });
    text(slide, `0${number}`, { x: x + 0.3, y: y + 0.25, w: w - 0.6, h: 0.3, fontSize: 12, bold: true, color: C.brand });
    text(slide, title, { x: x + 0.3, y: y + 0.62, w: w - 0.6, h: 0.4, fontSize: 18, bold: true, color: C.text });
    text(slide, body, { x: x + 0.3, y: y + 1.15, w: w - 0.6, h: 1.35, fontSize: 13, color: C.muted, valign: "top" });
  });
  minor.forEach(([title, body], i) => {
    const x = MARGIN + i * (w + gap), y = 4.8, h = 1.7;
    card(slide, x, y, w, h, { tone: C.resolve, transparency: 92, name: `Follow-up ${i + 1}` });
    text(slide, title, { x: x + 0.3, y: y + 0.2, w: w - 0.6, h: 0.35, fontSize: 14, bold: true, color: C.text });
    text(slide, body, { x: x + 0.3, y: y + 0.62, w: w - 0.6, h: 0.95, fontSize: 13, color: C.muted, valign: "top" });
  });
  slide.addNotes("Three main steps to a real proof of concept, and three smaller decisions to settle with Whisper.");
}

// ------------------------------------------------------------------ write
(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
