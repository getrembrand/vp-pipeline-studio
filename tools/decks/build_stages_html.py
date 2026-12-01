"""Writes bekasi-stages.html from stages_content.json, reusing presentation.html's styles and script."""
import html, json, sys
from pathlib import Path

walk = Path(sys.argv[1])
D = json.loads(Path(__file__).with_name("stages_content.json").read_text())
base = (walk / "presentation.html").read_text()
e = lambda s: html.escape(s, quote=False)
a = lambda s: html.escape(s, quote=True)
IMG = "stages/"

head = base[: base.index("</style>")]
head = head.replace("<title>VP Pipeline Studio: walkthrough</title>", "<title>VP Pipeline Studio: the ten stages on two Rumah Bekasi shots</title>")
head += """
  /* ---------- Ten stages ---------- */
  .pic { display: block; width: 100%; aspect-ratio: 16 / 9; object-fit: cover; border: 1px solid var(--border); border-radius: 6px; }
  .shots { display: grid; grid-template-columns: 1fr 1fr; gap: 26px; margin-top: 26px; }
  .shots .card { padding: 16px; }
  .shots .kind { color: var(--accent); font-size: 11px; font-weight: 700; text-transform: uppercase; margin-top: 14px; }
  .shots h3 { font-family: var(--mono); font-size: 19px; margin-top: 4px; }
  .sys-resolve { --tone: var(--resolve); } .sys-pipeline { --tone: var(--backstage); } .sys-unreal { --tone: var(--orange); } .sys-model { --tone: var(--accent); }
  .st-fact { --tone: var(--green); } .st-reported { --tone: var(--resolve); } .st-proposal { --tone: var(--orange); } .st-plan { --tone: var(--muted); }
  .ov { display: grid; grid-template-columns: repeat(5, 1fr); gap: 16px; margin-top: 20px; }
  .ov .box2 { position: relative; display: flex; flex-direction: column; gap: 5px; padding: 14px 15px; border: 1px solid var(--border); border-radius: 10px; background: var(--surface); }
  .ov .box2.optional { border: 1.5px dashed var(--orange); }
  .ov .box2:not(:nth-child(5n))::after { content: "→"; position: absolute; right: -14px; top: 50%; transform: translateY(-50%); color: var(--faint); font-size: 14px; }
  .ov .num { display: grid; place-items: center; width: 28px; height: 28px; border-radius: 50%; background: var(--tone); color: #fff; font-size: 12px; font-weight: 700; }
  .ov .opt { position: absolute; top: 14px; right: 14px; padding: 2px 8px; border-radius: 10px; background: color-mix(in srgb, var(--orange) 14%, transparent); color: var(--orange); font-size: 10px; font-weight: 700; }
  .ov b { font-size: 13.5px; line-height: 1.25; margin-top: 6px; min-height: 34px; }
  .ov .sys { color: var(--tone); font-size: 10.5px; font-weight: 700; }
  .ov .tag { align-self: flex-start; height: 22px; font-size: 11px; }
  .legend { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 40px; margin-top: 22px; font-size: 12.5px; color: var(--muted); }
  .legend div { display: flex; align-items: center; gap: 12px; }
  .stage-grid { display: grid; grid-template-columns: 310px minmax(0, 1fr) 132px; gap: 20px; margin-top: 14px; align-items: start; }
  .stage-grid h4 { margin: 14px 0 6px; color: var(--accent); font-size: 10.5px; font-weight: 700; text-transform: uppercase; }
  .stage-grid ul { display: flex; flex-direction: column; gap: 4px; }
  .stage-grid li { position: relative; padding-left: 14px; color: var(--text); font-size: 13px; line-height: 1.4; }
  .stage-grid li::before { content: ""; position: absolute; left: 0; top: 8px; width: 5px; height: 5px; border-radius: 50%; background: var(--accent); }
  .pills { display: flex; gap: 8px; flex-wrap: wrap; }
  .ui { margin: 0; }
  .ui img { display: block; width: 100%; max-width: 100%; max-height: 400px; object-fit: contain; object-position: left top; border: 1px solid var(--border); border-radius: 8px; box-shadow: 0 6px 20px rgba(26, 14, 46, 0.18); }
  .ui figcaption { margin-top: 8px; color: var(--muted); font-size: 11.5px; }
  .strip figure { margin: 0 0 10px; }
  .strip figcaption { margin-top: 3px; color: var(--muted); font-size: 10px; line-height: 1.25; }
  .screens { display: grid; grid-template-columns: 1fr 1fr; gap: 30px; margin-top: 18px; }
  .screens .ui img { width: auto; max-height: 360px; }
  .q { margin-top: auto; padding: 11px 18px; border-radius: 10px; border: 1px solid color-mix(in srgb, var(--accent) 22%, var(--border)); background: color-mix(in srgb, var(--accent) 7%, var(--surface)); }
  .q small { display: block; color: var(--accent); font-size: 10px; font-weight: 700; text-transform: uppercase; }
  .q p { margin-top: 3px; color: var(--text); font-size: 13px; line-height: 1.5; }
  .desc { margin-top: 6px; color: var(--muted); font-size: 14px; line-height: 1.45; }
</style>
</head>
<body>
<div id="stage">
"""

SYS = {"DaVinci Resolve": "sys-resolve", "Pipeline": "sys-pipeline", "Unreal Engine": "sys-unreal", "Rembrand model": "sys-model"}
ST = {"Fact": "st-fact", "Rembrand-reported": "st-reported", "Rembrand proposal": "st-proposal", "Planned": "st-plan"}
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
cards = "".join(f'''
      <div class="card"><img class="pic" src="{IMG}{i["id"]}_{i["view"]}.jpg" alt="{a(i["id"])}" />
        <p class="kind">{e(i["kind"])}</p><h3>{e(i["id"])}</h3><p>{e(i["text"])} Timecode {e(i["tc"])}.</p></div>''' for i in s["items"])
out.append(f'''
  <section class="slide">
    <p class="eyebrow">{e(s["eyebrow"])}</p>
    <h2>{e(s["title"])}</h2>
    <div class="shots">{cards}
    </div>
    <p class="source">{e(s["common"])}</p>
  </section>
''')

o = D["overview"]
boxes = "".join(f'''
      <div class="box2 {SYS[system]}{" optional" if n == "7" else ""}">
        <span class="num">{n}</span>{'<span class="opt">OPTIONAL</span>' if n == "7" else ""}
        <b>{e(title)}</b><span class="sys">{e(system)}</span><span class="tag {ST[status]}">{e(status)}</span>
      </div>''' for n, title, system, status in o["stages"])
legend = "".join(f'<div><span class="tag {ST[l]}">{e(l)}</span><span>{e(m)}</span></div>' for l, m in o["legend"])
out.append(f'''
  <section class="slide">
    <p class="eyebrow">{e(o["eyebrow"])}</p>
    <h2>{e(o["title"])}</h2>
    <p class="desc">{e(o["note"])}</p>
    <div class="ov">{boxes}
    </div>
    <div class="legend">{legend}</div>
  </section>
''')

def question(lines):
    return '<div class="q"><small>Question for the team</small>' + "".join(f"<p>{e(l)}</p>" for l in lines) + "</div>"

for sl in D["slides"]:
    if sl["type"] == "screens":
        figs = "".join(f'<figure class="ui"><img src="{IMG}{f}" alt="{a(c)}" /><figcaption>{e(c)}</figcaption></figure>' for f, c in sl["screens"])
        out.append(f'''
  <section class="slide">
    <p class="eyebrow">{e(sl["eyebrow"])}</p>
    <h2>{e(sl["title"])}</h2>
    <div class="screens">{figs}</div>
    {question(sl["question"])}
  </section>
''')
        continue
    ins = "".join(f"<li>{e(x)}</li>" for x in sl["inputs"])
    outs = "".join(f"<li>{e(x)}</li>" for x in sl["outputs"])
    pics = "".join(f'<figure><img class="pic" src="{IMG}{shot}_{view}.jpg" alt="{a(cap + ", " + shot)}" /><figcaption>{e(cap)}</figcaption></figure>' for shot, view, cap in sl["pictures"])
    out.append(f'''
  <section class="slide">
    <p class="eyebrow">Stage {sl["n"]} of 10 · {e(sl["system"])}</p>
    <h2>{e(sl["title"])}</h2>
    <p class="desc">{e(sl["what"])}</p>
    <div class="stage-grid">
      <div>
        <div class="pills"><span class="tag {SYS[sl["system"]]}">{e(sl["system"])}</span><span class="tag {ST[sl["status"]]}">{e(sl["status"])}</span></div>
        <h4>Goes in</h4><ul>{ins}</ul>
        <h4>Comes out</h4><ul>{outs}</ul>
      </div>
      <figure class="ui"><img src="{IMG}{sl["screen"]}" alt="{a("The " + sl["title"] + " stage in the app")}" /><figcaption>In the app: {e(sl["caption"])}</figcaption></figure>
      <div class="strip">{pics}</div>
    </div>
    {question(sl["question"])}
  </section>
''')

k = D["summary"]
hc = "".join(f"<th>{e(h)}</th>" for h in k["head"])
rows = "".join(f"\n        <tr><td>{e(s_)}</td><td>{e(q)}</td><td><b>{e(w)}</b></td></tr>" for s_, q, w in k["rows"])
out.append(f'''
  <section class="slide">
    <p class="eyebrow">{e(k["eyebrow"])}</p>
    <h2>{e(k["title"])}</h2>
    <table class="dense">
      <thead><tr>{hc}</tr></thead>
      <tbody>{rows}
      </tbody>
    </table>
  </section>
''')
out.append(base[base.index('  <div id="counter"></div>'):])
(walk / "bekasi-stages.html").write_text("".join(out))
print("wrote", walk / "bekasi-stages.html")
