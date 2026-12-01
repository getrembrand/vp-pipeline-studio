// Injected into the app page: caption bar, pointer, click ripple and full-screen cards.
(() => {
  if (window.__d) return;
  const style = document.createElement("style");
  style.textContent = `
    html { background: #0f0719 !important; }
    #root { zoom: 0.9; width: 100%; height: calc(972px / 0.9) !important; overflow: hidden; }
    #d-bar { position: fixed; left: 0; right: 0; bottom: 0; height: 108px; z-index: 2147483000; display: flex; align-items: center; gap: 28px;
      padding: 0 44px; background: linear-gradient(90deg, #1a0b2e, #4b2f95); border-top: 1px solid rgba(255,255,255,.14);
      font-family: Montserrat, Inter, "DejaVu Sans", system-ui, sans-serif; color: #fff; }
    #d-step { flex: none; min-width: 92px; height: 52px; padding: 0 16px; border-radius: 26px; display: grid; place-items: center;
      background: #b51686; font-size: 17px; font-weight: 700; letter-spacing: .04em; }
    #d-text { display: flex; flex-direction: column; gap: 5px; transition: opacity .35s ease; }
    #d-title { font-size: 26px; font-weight: 700; line-height: 1.15; }
    #d-sub { font-size: 17.5px; color: #d9cfe8; line-height: 1.3; }
    #d-brand { margin-left: auto; flex: none; text-align: right; font-size: 13px; color: #b9abd0; line-height: 1.5; }
    #d-brand b { display: block; color: #f59ad0; font-size: 12px; letter-spacing: .12em; }
    #d-cur { position: fixed; left: 0; top: 0; z-index: 2147483600; width: 26px; height: 26px; pointer-events: none;
      transform: translate(960px, 480px); transition: transform .55s cubic-bezier(.3,.1,.2,1); filter: drop-shadow(0 2px 3px rgba(0,0,0,.6)); }
    .d-ripple { position: fixed; z-index: 2147483500; width: 14px; height: 14px; margin: -7px 0 0 -7px; border-radius: 50%; pointer-events: none;
      border: 3px solid #f59ad0; animation: d-rip .55s ease-out forwards; }
    @keyframes d-rip { to { transform: scale(4.2); opacity: 0; } }
    #d-card { position: fixed; inset: 0; z-index: 2147483640; display: flex; flex-direction: column; justify-content: center; padding: 0 150px;
      background: linear-gradient(135deg, #1a0b2e, #4b2f95); color: #fff; opacity: 0; pointer-events: none; transition: opacity .6s ease;
      font-family: Montserrat, Inter, "DejaVu Sans", system-ui, sans-serif; }
    #d-card.on { opacity: 1; }
    #d-card small { color: #f59ad0; font-size: 19px; font-weight: 700; letter-spacing: .14em; text-transform: uppercase; }
    #d-card h1 { margin: 22px 0 0; font-size: 78px; line-height: 1.1; font-weight: 700; max-width: 1400px; }
    #d-card p { margin: 30px 0 0; font-size: 30px; color: #d9cfe8; max-width: 1300px; line-height: 1.4; }
    #d-card footer { position: absolute; left: 150px; bottom: 80px; color: #b9abd0; font-size: 20px; }
    #d-hl { position: fixed; z-index: 2147482000; border: 3px solid #f59ad0; border-radius: 12px; pointer-events: none; opacity: 0;
      box-shadow: 0 0 0 4000px rgba(10, 5, 20, .45); transition: opacity .4s ease, left .4s ease, top .4s ease, width .4s ease, height .4s ease; }
  `;
  document.head.appendChild(style);
  const font = document.createElement("link");
  font.rel = "stylesheet"; font.href = "https://fonts.googleapis.com/css2?family=Montserrat:wght@400;500;600;700&display=swap";
  document.head.appendChild(font);
  document.body.insertAdjacentHTML("beforeend", `
    <div id="d-bar"><div id="d-step"></div><div id="d-text"><div id="d-title"></div><div id="d-sub"></div></div>
      <div id="d-brand"><b>REMBRAND AI</b>VP Pipeline Studio<br>Rumah Bekasi · two shots</div></div>
    <div id="d-hl"></div>
    <svg id="d-cur" viewBox="0 0 24 24"><path d="M3 2l7.5 19 2.6-7.4L20.5 11z" fill="#fff" stroke="#1a0b2e" stroke-width="1.5" stroke-linejoin="round"/></svg>
    <div id="d-card"><small></small><h1></h1><p></p><footer></footer></div>`);
  const $ = (id) => document.getElementById(id);
  window.__d = {
    caption(step, title, sub) {
      $("d-text").style.opacity = 0;
      setTimeout(() => { $("d-step").textContent = step; $("d-title").textContent = title; $("d-sub").textContent = sub; $("d-text").style.opacity = 1; }, 300);
    },
    cursor(x, y) { $("d-cur").style.transform = `translate(${x - 3}px, ${y - 2}px)`; },
    ripple(x, y) { const r = document.createElement("div"); r.className = "d-ripple"; r.style.left = x + "px"; r.style.top = y + "px"; document.body.appendChild(r); setTimeout(() => r.remove(), 700); },
    card(on, small = "", h1 = "", p = "", foot = "") {
      const c = $("d-card");
      if (on) { c.querySelector("small").textContent = small; c.querySelector("h1").textContent = h1; c.querySelector("p").textContent = p; c.querySelector("footer").textContent = foot; }
      c.classList.toggle("on", on);
    },
    highlight(el) {
      const h = $("d-hl");
      if (!el) { h.style.opacity = 0; return; }
      const r = el.getBoundingClientRect();
      Object.assign(h.style, { left: r.x - 6 + "px", top: r.y - 6 + "px", width: r.width + 12 + "px", height: r.height + 12 + "px", opacity: 1 });
    },
    text(tag, t, exact = true) { return [...document.querySelectorAll(tag)].find((e) => exact ? e.textContent.trim() === t : e.textContent.includes(t)); },
  };
})();
