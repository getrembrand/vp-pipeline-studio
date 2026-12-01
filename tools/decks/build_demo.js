// Builds bekasi-demo.pptx from demo_content.json (the same content as bekasi-demo.html).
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
pres.title = "VP Pipeline Studio: two Rumah Bekasi shots";
pres.subject = "From the shot folder to an approved result on V2";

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


const D = require(path.join(__dirname, "demo_content.json"));
const img = (name) => path.join(SHOTS, name);

/** A dark label laid over the corner of a picture. */
function overlayLabel(slide, label, x, y) {
  const w = 0.16 + label.length * 0.085;
  slide.addShape(pres.ShapeType.roundRect, { x: x + 0.1, y: y + 0.1, w, h: 0.28, rectRadius: 0.05, fill: { color: THEME.colors.dk1, transparency: 25 }, line: { type: "none" } });
  text(slide, label, { x: x + 0.1, y: y + 0.1, w, h: 0.28, fontSize: 10, bold: true, color: C.surface, align: "center", valign: "middle" });
}

function picture(slide, file, x, y, w, alt) {
  const h = w * 9 / 16;
  slide.addImage({ path: img(file), x, y, w, h, altText: alt });
  slide.addShape(pres.ShapeType.rect, { x, y, w, h, fill: { type: "none" }, line: { color: BORDER, width: 0.75 } });
  return h;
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
    const imgH = picture(slide, `${shot.id}_comp_v1.jpg`, x + 0.2, y + 0.2, w - 0.4, `On-set comp of ${shot.id}`);
    const ty = y + 0.2 + imgH + 0.18;
    text(slide, shot.kind.toUpperCase(), { x: x + 0.25, y: ty, w: w - 0.5, h: 0.24, fontSize: 10, bold: true, color: C.brand });
    text(slide, shot.id, { x: x + 0.25, y: ty + 0.26, w: w - 0.5, h: 0.36, fontSize: 18, bold: true, color: C.text, fontFace: "Courier New" });
    text(slide, `${shot.text} Timecode ${shot.tc}.`, { x: x + 0.25, y: ty + 0.66, w: w - 0.5, h: 0.5, fontSize: 12, color: C.muted, valign: "top" });
  });
  text(slide, D.shots.common, { x: MARGIN, y: 6.55, w: CONTENT_W, h: 0.3, fontSize: 11, color: C.muted });
  slide.addNotes(D.shots.items.map((shot) => `${shot.id}: ${shot.kind}. ${shot.text}`).join(" ") + ` ${D.shots.common}`);
}

// 3. Inputs
{
  const slide = addContentSlide("Introduction", D.inputs.eyebrow, D.inputs.title);
  const gap = 0.3, w = 3.4, rowH = w * 9 / 16 + 0.4, x0 = MARGIN + (CONTENT_W - 3 * w - 2 * gap) / 2;
  D.inputs.tiles.forEach(([view, label, hint], i) => {
    const x = x0 + (i % 3) * (w + gap), y = 1.8 + Math.floor(i / 3) * (rowH + 0.06);
    const h = picture(slide, `${D.inputs.shot}_${view}.jpg`, x, y, w, `${label} of ${D.inputs.shot}`);
    text(slide, [
      { text: label, options: { bold: true, color: C.text } },
      { text: `  ${hint}`, options: { color: C.muted } },
    ], { x, y: y + h + 0.06, w, h: 0.28, fontSize: 11, valign: "middle" });
  });
  text(slide, D.inputs.note, { x: MARGIN, y: 6.62, w: CONTENT_W, h: 0.28, fontSize: 10, color: C.muted });
  slide.addNotes(`${D.inputs.title}. ${D.inputs.tiles.map(([, label, hint]) => `${label}: ${hint}`).join(". ")}. ${D.inputs.note}`);
}

// 4-11. Steps
pres.addSection({ title: "Walkthrough" });
D.steps.forEach((step, index) => {
  const slide = pres.addSlide({ masterName: "STEP", sectionTitle: "Walkthrough" });
  // Where this step sits among the others.
  D.steps.forEach((_, n) => {
    const on = n === index, x = MARGIN + n * 0.5;
    card(slide, x, 0.5, 0.4, 0.32, { tone: on ? C.brand : C.surface });
    text(slide, String(n + 1), { x, y: 0.5, w: 0.4, h: 0.32, fontSize: 10, bold: true, align: "center", valign: "middle", color: on ? C.bg : C.muted });
  });
  slide.addText(`STEP ${index + 1} OF ${D.steps.length}`, { placeholder: "eyebrow" });
  slide.addText(step.title, { placeholder: "title" });
  slide.addText(step.bullets.map((bullet, i) => ({ text: bullet, options: { bullet: true, breakLine: i < step.bullets.length - 1, paraSpaceAfter: 8 } })), { placeholder: "body" });

  const [label, detail] = step.detail;
  const linkY = 5.55, linkH = 1.25;
  card(slide, MARGIN, linkY, STEP_W, linkH, { tone: C.resolve, transparency: 92, name: "Detail" });
  text(slide, label.toUpperCase(), { x: MARGIN + 0.2, y: linkY + 0.14, w: STEP_W - 0.4, h: 0.26, fontSize: 9, bold: true, color: C.resolve });
  text(slide, detail, { x: MARGIN + 0.2, y: linkY + 0.42, w: STEP_W - 0.4, h: 0.74, fontSize: 11.5, color: C.text, valign: "top" });

  const imgX = MARGIN + STEP_W + 0.45, imgW = RIGHT - imgX - 0.1, imgH = imgW * (500 / 800);
  const imgY = 1.3 + (5.5 - imgH) / 2;
  card(slide, imgX - 0.1, imgY - 0.1, imgW + 0.2, imgH + 0.2, { name: "Screenshot frame" });
  slide.addImage({ path: img(step.image), x: imgX, y: imgY, w: imgW, h: imgH, altText: step.alt });
  slide.addNotes(`${step.title}. ${step.bullets.join(" ")} ${detail}`);
});

// 12-13. Before and after
pres.addSection({ title: "Results" });
D.compare.shots.forEach(([shot, kind]) => {
  const slide = addContentSlide("Results", D.compare.eyebrow, `${shot}: ${kind.toLowerCase()}`);
  const labelW = 1.55, gap = 0.22, w = 4.3, h = w * 9 / 16;
  const x0 = MARGIN + labelW + (CONTENT_W - labelW - 2 * w - gap) / 2;
  D.compare.rows.forEach(([rowLabel, before, beforeLabel, after, afterLabel], row) => {
    const y = 1.8 + row * (h + 0.16);
    text(slide, rowLabel.toUpperCase(), { x: MARGIN, y, w: labelW, h, fontSize: 10, bold: true, color: C.brand, valign: "middle" });
    [[before, `Before · ${beforeLabel}`], [after, `After · ${afterLabel}`]].forEach(([view, label], col) => {
      const x = x0 + col * (w + gap);
      picture(slide, `${shot}_${view}.jpg`, x, y, w, `${label} of ${shot}`);
      overlayLabel(slide, label, x, y);
    });
  });
  slide.addNotes(`${shot}, ${kind}. Top row: the Lumen background beside the path-traced look. Bottom row: the comp recorded on set beside the new comp.`);
});

// 14. Delivery checks
{
  const slide = addContentSlide("Results", D.checks.eyebrow, D.checks.title);
  text(slide, D.checks.lead, { x: MARGIN, y: 1.75, w: CONTENT_W, h: 0.55, fontSize: 13, color: C.muted, valign: "top" });
  const border = { type: "solid", pt: 0.75, color: BORDER };
  const cell = (value, extra = {}) => ({ text: value, options: { fontSize: 12, color: C.muted, valign: "middle", border: [{ type: "none" }, { type: "none" }, border, { type: "none" }], ...extra } });
  const first = 2.6, rest = (CONTENT_W - first) / 4;
  slide.addTable(
    [
      D.checks.head.map((value) => cell(value.toUpperCase(), { fontSize: 9.5, bold: true, color: C.brand })),
      ...D.checks.rows.map(([name, ...values]) => [cell(name, { color: C.text, bold: true }), ...values.map((value) => cell(value, { fontFace: "Courier New" }))]),
    ],
    { x: MARGIN, y: 2.5, w: CONTENT_W, colW: [first, rest, rest, rest, rest], rowH: 0.46, margin: [0, 8, 0, 8], objectName: "Delivery checks" },
  );
  pill(slide, "All seven match on both shots", MARGIN, 6.35, 3.2, C.green);
  slide.addNotes(`${D.checks.title}. ${D.checks.lead}`);
}

// 15. Next
{
  pres.addSection({ title: "Next" });
  const slide = addContentSlide("Next", D.next.eyebrow, D.next.title);
  const gap = 0.35, w = (CONTENT_W - 2 * gap) / 3;
  D.next.cards.forEach(([title, body], i) => {
    const x = MARGIN + i * (w + gap), y = 2.2, h = 2.9;
    card(slide, x, y, w, h, { name: `Next ${i + 1}` });
    text(slide, `0${i + 1}`, { x: x + 0.3, y: y + 0.3, w: w - 0.6, h: 0.3, fontSize: 12, bold: true, color: C.brand });
    text(slide, title, { x: x + 0.3, y: y + 0.7, w: w - 0.6, h: 0.75, fontSize: 18, bold: true, color: C.text, valign: "top" });
    text(slide, body, { x: x + 0.3, y: y + 1.5, w: w - 0.6, h: 1.2, fontSize: 13, color: C.muted, valign: "top" });
  });
  slide.addNotes(D.next.cards.map(([title, body]) => `${title}: ${body}`).join(" "));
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
