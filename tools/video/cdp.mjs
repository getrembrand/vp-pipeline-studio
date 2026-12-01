// Minimal Chrome DevTools Protocol client over Node's built-in WebSocket.
import { spawn } from "node:child_process";
export async function launch({ port = 9333, profile, width = 1920, height = 1080 }) {
  const proc = spawn("/usr/bin/microsoft-edge", [
    "--headless=new", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`,
    `--window-size=${width},${height}`, "--hide-scrollbars", "--no-first-run", "--disable-gpu",
    "--autoplay-policy=no-user-gesture-required", "--force-device-scale-factor=1", "about:blank",
  ], { stdio: "ignore" });
  let info;
  for (let i = 0; i < 50; i++) {
    try { info = await (await fetch(`http://127.0.0.1:${port}/json/version`)).json(); break; } catch { await sleep(200); }
  }
  if (!info) throw new Error("browser did not start");
  const ws = new WebSocket(info.webSocketDebuggerUrl);
  await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
  let id = 0; const pending = new Map(); const handlers = new Map();
  ws.onmessage = (m) => {
    const msg = JSON.parse(m.data);
    if (msg.id && pending.has(msg.id)) { const { r, j } = pending.get(msg.id); pending.delete(msg.id); msg.error ? j(new Error(msg.error.message)) : r(msg.result); }
    else if (msg.method) (handlers.get(msg.method) || []).forEach((h) => h(msg.params, msg.sessionId));
  };
  const send = (method, params = {}, sessionId) => new Promise((r, j) => { const n = ++id; pending.set(n, { r, j }); ws.send(JSON.stringify({ id: n, method, params, sessionId })); });
  const on = (method, h) => handlers.set(method, [...(handlers.get(method) || []), h]);
  const { targetId } = await send("Target.createTarget", { url: "about:blank" });
  const { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
  const page = (method, params) => send(method, params, sessionId);
  await page("Page.enable"); await page("Runtime.enable");
  await page("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  const evaluate = async (expression) => {
    const r = await page("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };
  return { proc, page, on, evaluate, close: () => { try { ws.close(); } catch {} proc.kill(); } };
}
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
