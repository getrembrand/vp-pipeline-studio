"""Writes bekasi-demo.html from demo_content.json, reusing presentation.html's styles and script."""
import html, json, sys
from pathlib import Path

walk = Path(sys.argv[1])
D = json.loads(Path(__file__).with_name("demo_content.json").read_text())
base = (walk / "presentation.html").read_text()
e = lambda s: html.escape(s, quote=False)
a = lambda s: html.escape(s, quote=True)

head = base[: base.index("</style>")]
head = head.replace("<title>VP Pipeline Studio: walkthrough</title>", "<title>VP Pipeline Studio: two Rumah Bekasi shots</title>")
head += """
  /* ---------- Two-shot demo ---------- */
  .dots { display: flex; gap: 6px; }
  .dots span { width: 34px; height: 24px; border-radius: 6px; border: 1px solid var(--border); background: var(--surface); color: var(--faint); font-family: var(--mono); font-size: 11px; font-weight: 700; display: grid; place-items: center; }
  .dots .on { background: var(--accent); border-color: var(--accent); color: #fff; }
  .pic { display: block; width: 100%; aspect-ratio: 16 / 9; object-fit: cover; border: 1px solid var(--border); border-radius: 6px; }
  .shots { display: grid; grid-template-columns: 1fr 1fr; gap: 26px; margin-top: 26px; }
  .shots .card { padding: 16px; }
  .shots .kind { color: var(--accent); font-size: 11px; font-weight: 700; text-transform: uppercase; margin-top: 14px; }
  .shots h3 { font-family: var(--mono); font-size: 19px; margin-top: 4px; }
  .tiles { display: grid; grid-template-columns: repeat(3, 310px); gap: 16px 26px; justify-content: center; margin-top: 22px; }
  .tiles figure { margin: 0; }
  .tiles figcaption { margin-top: 6px; color: var(--muted); font-size: 12px; }
  .tiles b { color: var(--text); margin-right: 6px; }
  .compare { display: grid; grid-template-columns: 130px 400px 400px; gap: 14px 20px; justify-content: center; align-items: center; margin-top: 20px; }
  .compare .row { color: var(--accent); font-size: 11px; font-weight: 700; text-transform: uppercase; }
  .compare figure { position: relative; margin: 0; }
  .compare figcaption { position: absolute; top: 9px; left: 9px; padding: 3px 9px; border-radius: 5px; background: rgba(26, 14, 46, 0.78); color: #fff; font-size: 11px; font-weight: 600; }
  .ok { display: inline-block; margin-top: 18px; padding: 6px 14px; border-radius: 14px; background: color-mix(in srgb, var(--green) 14%, transparent); color: var(--green); font-size: 12.5px; font-weight: 700; align-self: flex-start; }
  td.v { font-family: var(--mono); font-size: 12.5px; }
</style>
</head>
<body>
<div id="stage">
"""

out = [head]
t = D["title"]
out.append(f'''
  <section class="slide title">
    <p class="eyebrow">{e(t["eyebrow"])}</p>
    <h1>{e(t["h1"])}</h1>
    <p class="lead">{e(t["lead"])}</p>
    <p class="meta">{e(t["meta"])}</p>
  </section>
''')

s = D["shots"]
cards = "".join(
    f'''
      <div class="card"><img class="pic" src="demo/{i["id"]}_comp_v1.jpg" alt="{a("On-set comp of " + i["id"])}" />
        <p class="kind">{e(i["kind"])}</p><h3>{e(i["id"])}</h3><p>{e(i["text"])} Timecode {e(i["tc"])}.</p></div>'''
    for i in s["items"]
)
out.append(f'''
  <section class="slide">
    <p class="eyebrow">{e(s["eyebrow"])}</p>
    <h2>{e(s["title"])}</h2>
    <div class="shots">{cards}
    </div>
    <p class="source">{e(s["common"])}</p>
  </section>
''')

n = D["inputs"]
tiles = "".join(
    f'''
      <figure><img class="pic" src="demo/{n["shot"]}_{view}.jpg" alt="{a(label + " of " + n["shot"])}" /><figcaption><b>{e(label)}</b>{e(hint)}</figcaption></figure>'''
    for view, label, hint in n["tiles"]
)
out.append(f'''
  <section class="slide">
    <p class="eyebrow">{e(n["eyebrow"])}</p>
    <h2>{e(n["title"])}</h2>
    <div class="tiles">{tiles}
    </div>
    <p class="source">{e(n["note"])}</p>
  </section>
''')

steps = D["steps"]
for index, step in enumerate(steps):
    dots = "".join(f'<span class="{"on" if k == index else ""}">{k + 1}</span>' for k in range(len(steps)))
    bullets = "".join(f"\n          <li>{e(b)}</li>" for b in step["bullets"])
    label, detail = step["detail"]
    out.append(f'''
  <section class="slide step">
    <div class="dots">{dots}</div>
    <div class="step-body">
      <div class="step-text">
        <p class="step-num">Step {index + 1} of {len(steps)}</p>
        <h2>{e(step["title"])}</h2>
        <ul>{bullets}
        </ul>
        <div class="link" style="--tone: var(--resolve)"><small>{e(label)}</small><p>{e(detail)}</p></div>
      </div>
      <figure class="shot"><div class="bar"><i></i><i></i><i></i><span>VP Pipeline Studio</span></div><img src="demo/{step["image"]}" alt="{a(step["alt"])}" /></figure>
    </div>
  </section>
''')

c = D["compare"]
for shot, kind in c["shots"]:
    rows = "".join(
        f'''
      <p class="row">{e(row)}</p>
      <figure><img class="pic" src="demo/{shot}_{before}.jpg" alt="{a(before_label + " of " + shot)}" /><figcaption>Before · {e(before_label)}</figcaption></figure>
      <figure><img class="pic" src="demo/{shot}_{after}.jpg" alt="{a(after_label + " of " + shot)}" /><figcaption>After · {e(after_label)}</figcaption></figure>'''
        for row, before, before_label, after, after_label in c["rows"]
    )
    out.append(f'''
  <section class="slide">
    <p class="eyebrow">{e(c["eyebrow"])}</p>
    <h2>{e(shot)}: {e(kind.lower())}</h2>
    <div class="compare">{rows}
    </div>
  </section>
''')

k = D["checks"]
head_cells = "".join(f"<th>{e(h)}</th>" for h in k["head"])
body_rows = "".join(
    "\n        <tr><td>" + e(name) + "</td>" + "".join(f'<td class="v">{e(v)}</td>' for v in values) + "</tr>"
    for name, *values in k["rows"]
)
out.append(f'''
  <section class="slide">
    <p class="eyebrow">{e(k["eyebrow"])}</p>
    <h2>{e(k["title"])}</h2>
    <p class="lead">{e(k["lead"])}</p>
    <table class="dense">
      <thead><tr>{head_cells}</tr></thead>
      <tbody>{body_rows}
      </tbody>
    </table>
    <p class="ok">All seven match on both shots</p>
  </section>
''')

x = D["next"]
next_cards = "".join(
    f'\n      <div class="card"><p class="idx">0{i}</p><h3>{e(title)}</h3><p>{e(body)}</p></div>'
    for i, (title, body) in enumerate(x["cards"], start=1)
)
out.append(f'''
  <section class="slide">
    <p class="eyebrow">{e(x["eyebrow"])}</p>
    <h2>{e(x["title"])}</h2>
    <div class="grid cols-3">{next_cards}
    </div>
  </section>
''')

out.append(base[base.index('  <div id="counter"></div>'):])
(walk / "bekasi-demo.html").write_text("".join(out))
print("wrote", walk / "bekasi-demo.html")
