// Renders the drawn scenes of the POC film (film_scenes.html) frame by frame.
//
//   node render_scenes.mjs <intro|outro> <work folder> [first frame] [last frame]
//
// The work folder holds film_data.json and the clips it names. Frames are written to
// <work>/<part>/f000001.jpg ..., 1920 x 1080, 25 a second. The page draws exactly the frame
// it is asked for, so every frame of every clip is in the film whatever the browser's speed.
import { createReadStream, mkdirSync, statSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join, normalize, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { launch, sleep } from "./cdp.mjs";

const [part = "intro", workArg = ".", firstArg, lastArg] = process.argv.slice(2);
const work = resolve(workArg);
const here = fileURLToPath(new URL(".", import.meta.url));
const TYPES = { ".html": "text/html", ".json": "application/json", ".mp4": "video/mp4", ".jpg": "image/jpeg", ".png": "image/png" };

// A small file server with byte ranges: a browser cannot step through a video without them.
const server = createServer((request, response) => {
  const path = decodeURIComponent(new URL(request.url, "http://x").pathname);
  const file = path === "/film_scenes.html" ? join(here, "film_scenes.html") : join(work, normalize(path));
  if (!file.startsWith(work) && !file.startsWith(here)) return response.writeHead(403).end();
  let size;
  try { size = statSync(file).size; } catch { return response.writeHead(404).end(); }
  const type = TYPES[extname(file)] || "application/octet-stream";
  const range = /^bytes=(\d*)-(\d*)$/.exec(request.headers.range || "");
  if (!range) {
    response.writeHead(200, { "Content-Type": type, "Content-Length": size, "Accept-Ranges": "bytes" });
    return createReadStream(file).pipe(response);
  }
  const start = range[1] ? Number(range[1]) : 0;
  const end = range[2] ? Math.min(Number(range[2]), size - 1) : size - 1;
  response.writeHead(206, {
    "Content-Type": type, "Content-Length": end - start + 1, "Accept-Ranges": "bytes",
    "Content-Range": `bytes ${start}-${end}/${size}`,
  });
  createReadStream(file, { start, end }).pipe(response);
});
await new Promise((done) => server.listen(0, "127.0.0.1", done));
const origin = `http://127.0.0.1:${server.address().port}`;

const out = join(work, part);
mkdirSync(out, { recursive: true });
const browser = await launch({ port: 9334, profile: join(work, "profile-scenes") });
try {
  await browser.page("Page.navigate", { url: `${origin}/film_scenes.html?part=${part}&data=${origin}/film_data.json` });
  await sleep(1500);
  const total = await browser.evaluate("window.ready");
  const first = firstArg ? Number(firstArg) : 0;
  const last = lastArg ? Number(lastArg) : total - 1;
  for (let frame = first; frame <= last; frame++) {
    await browser.evaluate(`renderAt(${frame})`);
    const shot = await browser.page("Page.captureScreenshot", { format: "jpeg", quality: 94 });
    writeFileSync(join(out, `f${String(frame + 1).padStart(6, "0")}.jpg`), Buffer.from(shot.data, "base64"));
    if (frame % 50 === 0) console.log(`${part}: frame ${frame + 1} of ${total}`);
  }
  console.log(`${part}: ${last - first + 1} frames in ${out}`);
} finally {
  browser.close();
  server.close();
}
