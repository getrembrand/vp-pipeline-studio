// Builds bekasi-stages.pptx from stages_content.json (the same content as bekasi-stages.html).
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
pres.title = "VP Pipeline Studio: the ten stages on two Rumah Bekasi shots";
pres.subject = "What goes into each stage, what comes out, and what we need decided";

const S = pres.SchemeColor;
const C = {
  text: S.text1, muted: S.text2, bg: S.background1, surface: S.background2,
  brand: S.accent1, resolve: S.accent2, backstage: S.accent3,
  orange: S.accent4, green: S.accent5, pink: S.accent6,
};
const W = 13.333, MARGIN = 0.8, RIGHT = W - MARGIN, CONTENT_W = W - 2 * MARGIN;
const FOOTER = "Rembrand AI  ·  VP Pipeline Studio  ·  Rumah Bekasi demo";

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



const D = require(path.join(__dirname, "stages_content.json"));
const img = (name) => path.join(SHOTS, name);
const TONE = {
  "DaVinci Resolve": C.resolve, Pipeline: C.backstage, "Unreal Engine": C.orange, "Rembrand model": C.brand,
};
const STATUS_TONE = { Fact: C.green, "Rembrand-reported": C.resolve, "Rembrand proposal": C.orange, Planned: C.muted };
const fs = require("fs");
/** Width and height of a PNG, read from its header. */
function pngSize(file) {
  const head = fs.readFileSync(img(file)).subarray(0, 24);
  return { w: head.readUInt32BE(16), h: head.readUInt32BE(20) };
}

function picture(slide, file, x, y, w, alt) {
  const h = w * 9 / 16;
  slide.addImage({ path: img(file), x, y, w, h, altText: alt });
  slide.addShape(pres.ShapeType.rect, { x, y, w, h, fill: { type: "none" }, line: { color: BORDER, width: 0.75 } });
  return h;
}

/** Places a screenshot at its own proportions, no wider than `w` and no taller than `maxH`. */
function screenshot(slide, file, x, y, w, alt, maxH = 3.8) {
  const size = pngSize(file);
  let width = w, height = w * size.h / size.w;
  if (height > maxH) { height = maxH; width = maxH * size.w / size.h; }
  card(slide, x - 0.07, y - 0.07, width + 0.14, height + 0.14, { name: "Screenshot frame" });
  slide.addImage({ path: img(file), x, y, w: width, h: height, altText: alt });
  return { w: width, h: height };
}

function questionCard(slide, lines, y = 6.12, h = 0.82) {
  card(slide, MARGIN, y, CONTENT_W, h, { tone: C.brand, transparency: 92, name: "Question for the team" });
  text(slide, "QUESTION FOR THE TEAM", { x: MARGIN + 0.25, y: y + 0.1, w: 4, h: 0.24, fontSize: 9, bold: true, color: C.brand });
  text(slide, lines.map((line, i) => ({ text: line, options: { breakLine: i < lines.length - 1 } })), {
    x: MARGIN + 0.25, y: y + 0.36, w: CONTENT_W - 0.5, h: h - 0.42, fontSize: 11.5, color: C.text, valign: "top",
  });
}

function bulletList(slide, items, x, y, w, h) {
  text(slide, items.map((item, i) => ({ text: item, options: { bullet: true, breakLine: i < items.length - 1, paraSpaceAfter: 4 } })), {
    x, y, w, h, fontSize: 12, color: C.text, valign: "top",
  });
}

// 1. Title
{
  pres.addSection({ title: "Introduction" });
  const slide = pres.addSlide({ masterName: "TITLE", sectionTitle: "Introduction" });
  slide.addText(D.title.eyebrow.toUpperCase(), { placeholder: "eyebrow" });
  slide.addText(D.title.h1, { placeholder: "title" });
  slide.addText(D.title.lead, { placeholder: "subtitle" });
  text(slide, D.title.meta, { x: 0.89, y: 6.75, w: 11.6, h: 0.35, fontSize: 12, color: TITLE_FOOT });
  slide.addNotes(`${D.title.h1}. ${D.title.lead}`);
}

// 2. The two shots
{
  const slide = addContentSlide("Introduction", D.shots.eyebrow, D.shots.title);
  const gap = 0.35, w = (CONTENT_W - gap) / 2, y = 1.85, h = 4.55;
  D.shots.items.forEach((shot, i) => {
    const x = MARGIN + i * (w + gap);
    card(slide, x, y, w, h, { name: `Shot ${shot.id}` });
    const imgH = picture(slide, `${shot.id}_${shot.view}.jpg`, x + 0.2, y + 0.2, w - 0.4, `${shot.id}`);
    const ty = y + 0.2 + imgH + 0.18;
    text(slide, shot.kind.toUpperCase(), { x: x + 0.25, y: ty, w: w - 0.5, h: 0.24, fontSize: 10, bold: true, color: C.brand });
    text(slide, shot.id, { x: x + 0.25, y: ty + 0.26, w: w - 0.5, h: 0.36, fontSize: 18, bold: true, color: C.text, fontFace: "Courier New" });
    text(slide, `${shot.text} Timecode ${shot.tc}.`, { x: x + 0.25, y: ty + 0.66, w: w - 0.5, h: 0.5, fontSize: 12, color: C.muted, valign: "top" });
  });
  text(slide, D.shots.common, { x: MARGIN, y: 6.55, w: CONTENT_W, h: 0.3, fontSize: 11, color: C.muted });
  slide.addNotes(D.shots.items.map((shot) => `${shot.id}: ${shot.kind}. ${shot.text}`).join(" "));
}

// 3. Overview of the ten stages
pres.addSection({ title: "Stages" });
{
  const O = D.overview;
  const slide = addContentSlide("Stages", O.eyebrow, O.title);
  text(slide, O.note, { x: MARGIN, y: 1.52, w: CONTENT_W, h: 0.4, fontSize: 13, color: C.muted, valign: "top" });
  const gap = 0.27, w = (CONTENT_W - 4 * gap) / 5, h = 1.78;
  O.stages.forEach(([n, title, system, status], i) => {
    const row = Math.floor(i / 5), col = i % 5, x = MARGIN + col * (w + gap), y = 2.0 + row * (h + 0.2);
    const optional = n === "7", tone = TONE[system];
    slide.addShape(pres.ShapeType.roundRect, {
      x, y, w, h, rectRadius: 0.09, fill: { color: C.surface }, objectName: `Stage ${n}`,
      line: { color: optional ? C.orange : BORDER, width: optional ? 1.25 : 0.75, dashType: optional ? "dash" : "solid" },
    });
    slide.addShape(pres.ShapeType.ellipse, { x: x + 0.15, y: y + 0.15, w: 0.4, h: 0.4, fill: { color: tone }, line: { type: "none" } });
    text(slide, n, { x: x + 0.15, y: y + 0.15, w: 0.4, h: 0.4, fontSize: 11, bold: true, color: C.bg, align: "center", valign: "middle" });
    if (optional) pill(slide, "OPTIONAL", x + w - 1.0, y + 0.19, 0.85, C.orange);
    text(slide, title, { x: x + 0.15, y: y + 0.65, w: w - 0.3, h: 0.46, fontSize: 12.5, bold: true, color: C.text, valign: "top" });
    text(slide, system, { x: x + 0.15, y: y + 1.17, w: w - 0.3, h: 0.2, fontSize: 9.5, bold: true, color: tone });
    pill(slide, status, x + 0.15, y + h - 0.4, Math.min(w - 0.3, 0.4 + status.length * 0.085), STATUS_TONE[status]);
    if (col < 4) {
      slide.addShape(pres.ShapeType.line, { x: x + w + 0.03, y: y + h / 2, w: gap - 0.06, h: 0, line: { color: "8A7CA3", width: 1.25, endArrowType: "triangle" } });
    }
  });
  O.legend.forEach(([label, meaning], i) => {
    const x = MARGIN + (i % 2) * 6.0, y = 6.0 + Math.floor(i / 2) * 0.42;
    pill(slide, label, x, y, 1.95, STATUS_TONE[label]);
    text(slide, meaning, { x: x + 2.1, y, w: 3.8, h: 0.32, fontSize: 10.5, color: C.muted, valign: "middle" });
  });
  slide.addNotes(`${O.title}. ${O.stages.map(([n, t]) => `${n} ${t}`).join(". ")}.`);
}

// 4 onwards: screens and stage slides
D.slides.forEach((s) => {
  if (s.type === "screens") {
    const slide = addContentSlide("Stages", s.eyebrow, s.title);
    const gap = 0.3, w = (CONTENT_W - gap) / 2;
    const placed = s.screens.map(([file, caption], i) => {
      const x = MARGIN + i * (w + gap);
      return { x, caption, size: screenshot(slide, file, x, 1.8, w, caption, 3.6) };
    });
    const captionY = 1.8 + Math.max(...placed.map((q) => q.size.h)) + 0.17;
    placed.forEach((q) => text(slide, q.caption, { x: q.x, y: captionY, w, h: 0.6, fontSize: 11, color: C.muted, valign: "top" }));
    questionCard(slide, s.question);
    slide.addNotes(`${s.title}. ${s.screens.map((x) => x[1]).join(" ")} Question: ${s.question.join(" ")}`);
    return;
  }

  const slide = addContentSlide("Stages", `Stage ${s.n} of 10 · ${s.system}`, s.title);
  text(slide, s.what, { x: MARGIN, y: 1.5, w: CONTENT_W, h: 0.5, fontSize: 13, color: C.muted, valign: "top" });
  const y0 = 2.15, colW = 4.0;
  pill(slide, s.system, MARGIN, y0, 1.7, TONE[s.system]);
  pill(slide, s.status, MARGIN + 1.85, y0, 0.4 + s.status.length * 0.085, STATUS_TONE[s.status]);
  text(slide, "GOES IN", { x: MARGIN, y: y0 + 0.5, w: colW, h: 0.24, fontSize: 9.5, bold: true, color: C.brand });
  bulletList(slide, s.inputs, MARGIN, y0 + 0.78, colW, 1.55);
  text(slide, "COMES OUT", { x: MARGIN, y: y0 + 2.4, w: colW, h: 0.24, fontSize: 9.5, bold: true, color: C.brand });
  bulletList(slide, s.outputs, MARGIN, y0 + 2.68, colW, 1.1);

  const sx = 5.05, sw = 5.6;
  const shot = screenshot(slide, s.screen, sx, y0, sw, `The ${s.title} stage in the app`, 3.6);
  text(slide, `In the app: ${s.caption}`, { x: sx, y: y0 + shot.h + 0.14, w: sw, h: 0.5, fontSize: 10, color: C.muted, valign: "top" });

  const px = 10.85, pw = 1.68;
  s.pictures.forEach(([shotId, view, caption], i) => {
    const py = y0 + i * 1.2;
    const ph = picture(slide, `${shotId}_${view}.jpg`, px, py, pw, `${caption}, ${shotId}`);
    text(slide, caption, { x: px, y: py + ph + 0.03, w: pw, h: 0.2, fontSize: 8.5, color: C.muted, valign: "top" });
  });
  questionCard(slide, s.question);
  slide.addNotes(`Stage ${s.n}, ${s.title}. ${s.what} Goes in: ${s.inputs.join("; ")}. Comes out: ${s.outputs.join("; ")}. Question: ${s.question.join(" ")}`);
});

// Summary table
{
  const K = D.summary;
  pres.addSection({ title: "Feedback" });
  const slide = addContentSlide("Feedback", K.eyebrow, K.title);
  const border = { type: "solid", pt: 0.75, color: BORDER };
  const cell = (value, extra = {}) => ({ text: value, options: { fontSize: 11, color: C.muted, valign: "middle", border: [{ type: "none" }, { type: "none" }, border, { type: "none" }], ...extra } });
  slide.addTable(
    [
      K.head.map((value) => cell(value.toUpperCase(), { fontSize: 9.5, bold: true, color: C.brand })),
      ...K.rows.map(([stage, question, who]) => [cell(stage, { color: C.text, bold: true }), cell(question), cell(who, { bold: true, color: C.resolve })]),
    ],
    { x: MARGIN, y: 1.75, w: CONTENT_W, colW: [2.0, 8.2, CONTENT_W - 10.2], rowH: 0.4, margin: [0, 8, 0, 8], objectName: "Questions" },
  );
  slide.addNotes("One table with the question for every stage and who we think decides it.");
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
