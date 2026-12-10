// Injected into the app page for the POC film: caption bar with chapter progress, pointer,
// click ripple, spotlight, chapter cards and fact cards. Rembrand colours, Montserrat.
(() => {
  if (window.__d) return;
  const style = document.createElement("style");
  style.textContent = `
    html { background: #0d0616 !important; }
    #root { zoom: 0.9; width: 100%; height: calc(964px / 0.9) !important; overflow: hidden; }
    .d-font { font-family: Montserrat, Inter, "DejaVu Sans", system-ui, sans-serif; }

    /* ---- caption bar */
    #d-bar { position: fixed; left: 0; right: 0; bottom: 0; height: 116px; z-index: 2147483000; display: flex; align-items: center;
      gap: 26px; padding: 0 44px; color: #fff; border-top: 1px solid rgba(255,255,255,.12);
      background: linear-gradient(90deg, #150926 0%, #2a1458 55%, #4b2f95 100%); }
    #d-bar::before { content: ""; position: absolute; left: 0; right: 0; top: -1px; height: 3px;
      background: linear-gradient(90deg, #b51686, #f59ad0 40%, rgba(245,154,208,0)); width: var(--d-progress, 0%);
      transition: width .9s cubic-bezier(.3,.1,.2,1); }
    #d-step { flex: none; width: 64px; height: 64px; border-radius: 18px; display: grid; place-items: center;
      background: linear-gradient(140deg, #d21e9c, #8a1070); font-size: 27px; font-weight: 700;
      box-shadow: 0 8px 24px rgba(181,22,134,.45); }
    #d-text { display: flex; flex-direction: column; gap: 6px; transition: opacity .35s ease, transform .35s ease; }
    #d-title { font-size: 27px; font-weight: 700; line-height: 1.15; letter-spacing: -.005em; }
    #d-sub { font-size: 17.5px; color: #d9cfe8; line-height: 1.3; max-width: 1180px; }
    #d-right { margin-left: auto; flex: none; display: flex; flex-direction: column; align-items: flex-end; gap: 11px; }
    #d-dots { display: flex; gap: 7px; }
    #d-dots i { width: 26px; height: 5px; border-radius: 3px; background: rgba(255,255,255,.2); transition: background .5s ease; }
    #d-dots i.on { background: #f59ad0; }
    #d-brand { text-align: right; font-size: 13px; color: #b9abd0; line-height: 1.45; }
    #d-brand b { color: #f59ad0; font-size: 12px; letter-spacing: .14em; margin-right: 10px; }

    /* ---- pointer, ripple, spotlight */
    #d-cur { position: fixed; left: 0; top: 0; z-index: 2147483600; width: 27px; height: 27px; pointer-events: none;
      transform: translate(960px, 480px); transition: transform .6s cubic-bezier(.3,.1,.2,1);
      filter: drop-shadow(0 3px 4px rgba(0,0,0,.65)); }
    .d-ripple { position: fixed; z-index: 2147483500; width: 16px; height: 16px; margin: -8px 0 0 -8px; border-radius: 50%;
      pointer-events: none; border: 3px solid #f59ad0; background: rgba(245,154,208,.25); animation: d-rip .6s ease-out forwards; }
    @keyframes d-rip { to { transform: scale(4.4); opacity: 0; } }
    #d-hl { position: fixed; z-index: 2147482000; border: 3px solid #f59ad0; border-radius: 14px; pointer-events: none; opacity: 0;
      box-shadow: 0 0 0 4000px rgba(10, 5, 20, .55), 0 0 34px rgba(245,154,208,.55);
      transition: opacity .45s ease, left .45s ease, top .45s ease, width .45s ease, height .45s ease; }
    #d-note { position: fixed; z-index: 2147482100; max-width: 470px; padding: 14px 18px; border-radius: 12px; opacity: 0;
      background: #fff; color: #1a0b2e; font-size: 18px; font-weight: 600; line-height: 1.35; pointer-events: none;
      box-shadow: 0 14px 40px rgba(0,0,0,.45); border-left: 6px solid #b51686; transition: opacity .4s ease; }

    /* ---- full-screen cards */
    .d-card { position: fixed; inset: 0; z-index: 2147483640; display: flex; flex-direction: column; justify-content: center;
      padding: 0 150px; color: #fff; opacity: 0; pointer-events: none; transition: opacity .55s ease; overflow: hidden;
      background: radial-gradient(1100px 700px at 82% 18%, rgba(181,22,134,.55), rgba(181,22,134,0) 60%),
                  radial-gradient(900px 800px at 8% 100%, rgba(98,64,200,.6), rgba(98,64,200,0) 62%),
                  linear-gradient(135deg, #120722, #3a2178); }
    .d-card.on { opacity: 1; }
    .d-card .d-in { transform: translateY(26px); opacity: 0; transition: transform .7s cubic-bezier(.2,.7,.2,1), opacity .7s ease; }
    .d-card.on .d-in { transform: none; opacity: 1; }
    .d-card.on .d-in:nth-child(2) { transition-delay: .12s; } .d-card.on .d-in:nth-child(3) { transition-delay: .24s; }
    .d-card.on .d-in:nth-child(4) { transition-delay: .36s; } .d-card.on .d-in:nth-child(5) { transition-delay: .48s; }
    .d-card small { color: #f59ad0; font-size: 19px; font-weight: 700; letter-spacing: .16em; text-transform: uppercase; }
    .d-card h1 { margin: 22px 0 0; font-size: 80px; line-height: 1.08; font-weight: 700; max-width: 1480px; letter-spacing: -.015em; }
    .d-card p { margin: 30px 0 0; font-size: 30px; color: #ddd3ec; max-width: 1320px; line-height: 1.4; }
    .d-card footer { position: absolute; left: 150px; bottom: 78px; color: #b9abd0; font-size: 20px; }
    .d-rule { width: 120px; height: 6px; border-radius: 3px; margin-top: 34px; background: linear-gradient(90deg, #d21e9c, #f59ad0); }
    #d-chap { flex-direction: row; align-items: center; justify-content: flex-start; gap: 64px; }
    #d-chap .d-num { font-size: 230px; font-weight: 700; line-height: 1; letter-spacing: -.04em;
      background: linear-gradient(160deg, #f59ad0, #b51686); -webkit-background-clip: text; color: transparent; }
    #d-chap h1 { margin: 0; font-size: 68px; }
    #d-chap p { margin-top: 20px; font-size: 28px; }
    #d-facts h1 { font-size: 56px; }
    #d-rows { margin-top: 40px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; max-width: 1620px; }
    #d-rows div { padding: 22px 26px; border-radius: 16px; background: rgba(255,255,255,.08); border: 1px solid rgba(255,255,255,.14); }
    #d-rows b { display: block; color: #f59ad0; font-size: 17px; letter-spacing: .1em; text-transform: uppercase; }
    #d-rows span { display: block; margin-top: 9px; font-size: 23px; line-height: 1.35; color: #fff; }
  `;
  document.head.appendChild(style);
  const font = document.createElement("link");
  font.rel = "stylesheet";
  font.href = "https://fonts.googleapis.com/css2?family=Montserrat:wght@400;500;600;700&display=swap";
  document.head.appendChild(font);
  document.body.insertAdjacentHTML("beforeend", `<div id="d-layer">
    <div id="d-bar" class="d-font"><div id="d-step"></div>
      <div id="d-text"><div id="d-title"></div><div id="d-sub"></div></div>
      <div id="d-right"><div id="d-dots"></div>
        <div id="d-brand"><b>REMBRAND AI</b>VP Pipeline Studio · proof of concept</div></div></div>
    <div id="d-hl"></div><div id="d-note" class="d-font"></div>
    <svg id="d-cur" viewBox="0 0 24 24"><path d="M3 2l7.5 19 2.6-7.4L20.5 11z" fill="#fff" stroke="#1a0b2e" stroke-width="1.5" stroke-linejoin="round"/></svg>
    <div id="d-card" class="d-card d-font"><small class="d-in"></small><h1 class="d-in"></h1><div class="d-rule d-in"></div><p class="d-in"></p><footer></footer></div>
    <div id="d-chap" class="d-card d-font"><div class="d-num d-in"></div><div class="d-in"><small></small><h1></h1><p></p></div></div>
    <div id="d-facts" class="d-card d-font"><small class="d-in"></small><h1 class="d-in"></h1><div id="d-rows" class="d-in"></div></div></div>`);
  // A modal dialog is drawn above everything else on the page, overlay included. While one
  // is open the overlay moves inside it, and back to the page when it closes.
  const layer = document.getElementById("d-layer");
  const nodes = {};
  layer.querySelectorAll("[id]").forEach((node) => { nodes[node.id] = node; });
  const $ = (id) => nodes[id];
  setInterval(() => {
    const home = document.querySelector("dialog[open]") || document.body;
    if (layer.parentNode !== home || !layer.isConnected) home.appendChild(layer);
  }, 60);
  const set = (root, selector, text) => { root.querySelector(selector).textContent = text; };
  window.__d = {
    chapters(total) { $("d-dots").innerHTML = "<i></i>".repeat(total); },
    caption(step, title, sub) {
      const text = $("d-text");
      text.style.opacity = 0; text.style.transform = "translateY(8px)";
      setTimeout(() => {
        $("d-step").textContent = step; $("d-title").textContent = title; $("d-sub").textContent = sub;
        const dots = [...$("d-dots").children];
        dots.forEach((dot, i) => dot.classList.toggle("on", i < Number(step)));
        $("d-bar").style.setProperty("--d-progress", dots.length ? (100 * Number(step)) / dots.length + "%" : "0%");
        text.style.opacity = 1; text.style.transform = "none";
      }, 320);
    },
    cursor(x, y) { $("d-cur").style.transform = `translate(${x - 3}px, ${y - 2}px)`; },
    ripple(x, y) {
      const r = document.createElement("div"); r.className = "d-ripple"; r.style.left = x + "px"; r.style.top = y + "px";
      layer.appendChild(r); setTimeout(() => r.remove(), 750);
    },
    card(on, small = "", h1 = "", p = "", foot = "") {
      const c = $("d-card");
      if (on) { set(c, "small", small); set(c, "h1", h1); set(c, "p", p); set(c, "footer", foot); }
      c.classList.toggle("on", on);
    },
    chapter(on, num = "", small = "", h1 = "", p = "") {
      const c = $("d-chap");
      if (on) { set(c, ".d-num", num); set(c, "small", small); set(c, "h1", h1); set(c, "p", p); }
      c.classList.toggle("on", on);
    },
    facts(on, small = "", h1 = "", rows = []) {
      const c = $("d-facts");
      if (on) {
        set(c, "small", small); set(c, "h1", h1);
        const box = $("d-rows"); box.textContent = "";
        for (const [label, text] of rows) {
          const cell = document.createElement("div"), b = document.createElement("b"), s = document.createElement("span");
          b.textContent = label; s.textContent = text; cell.append(b, s); box.appendChild(cell);
        }
      }
      c.classList.toggle("on", on);
    },
    highlight(el, note = "") {
      const h = $("d-hl"), n = $("d-note");
      if (!el) { h.style.opacity = 0; n.style.opacity = 0; return; }
      const r = el.getBoundingClientRect();
      Object.assign(h.style, { left: r.x - 7 + "px", top: r.y - 7 + "px", width: r.width + 14 + "px", height: r.height + 14 + "px", opacity: 1 });
      if (!note) { n.style.opacity = 0; return; }
      n.textContent = note;
      const below = r.bottom + 150 < innerHeight - 130;
      Object.assign(n.style, {
        left: Math.max(24, Math.min(r.x, innerWidth - 500)) + "px",
        top: below ? r.bottom + 22 + "px" : "", bottom: below ? "" : innerHeight - r.y + 22 + "px", opacity: 1,
      });
    },
    text(tag, t, exact = true) {
      return [...document.querySelectorAll(tag)].find((e) => exact ? e.textContent.trim() === t : e.textContent.includes(t));
    },
  };
})();
