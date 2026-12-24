"""VisualSpec -> a self-contained HTML slide with a word-timed animation track.

One renderer, two consumers: the browser stage plays it live, and Playwright
records it for the video artefact. Both read the same `cues` array, so what the
judge sees in the video is what the student sees in the app.

Elements start hidden and are revealed by `revealAt(ms)`, driven by word timings
from edge-tts. A graph draws its line progressively rather than appearing whole,
because the point of the V-I plot is watching proportionality emerge.
"""

from __future__ import annotations

import html
import json
import re

from services.llm.schemas import Beat
from services.speech.tts import WordTiming

CDN_KATEX = "https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9"
CDN_MERMAID = "https://cdnjs.cloudflare.com/ajax/libs/mermaid/10.9.1/mermaid.min.js"


_RE_NUM = re.compile(
    r"(\d+(?:\.\d+)?)\s*"
    r"(V\b|A\b|W\b|\u03a9|ohms?\b|volts?\b|amperes?\b|amps?\b|watts?\b)",
    re.IGNORECASE,
)


def strip_markdown(text: str) -> str:
    """Remove markdown the model emits into spoken text.

    `*twice the length*` is both read aloud and printed literally in captions.
    Applied before TTS and before display so the two stay in sync.
    """
    s = text or ""
    # Markers must hug the text, so `I * R * t` keeps its multiplication signs.
    s = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", lambda m: m.group(1), s)
    s = re.sub(r"(?<!\*)\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?!\*)", lambda m: m.group(1), s)
    s = re.sub(r"__(.+?)__", lambda m: m.group(1), s)
    s = re.sub(r"`(.+?)`", lambda m: m.group(1), s)
    s = re.sub(r"^\s{0,3}#{1,6}\s+", "", s, flags=re.MULTILINE)
    return s.strip()


def key_numbers(script: str, limit: int = 4) -> list[str]:
    """Quantities from a beat's script, for when its visual has no payload.

    A worked example that renders only a title wastes the whole frame. Its
    numbers are the content, so show those large rather than nothing.
    """
    unit = r"(?:V|A|W|\u03a9|ohms?|volts?|amperes?|amps?|watts?)"
    out, seen = [], set()
    for m in _RE_NUM.finditer(script or ""):
        val = f"{m.group(1)} {m.group(2)}"
        if val.lower() not in seen:
            seen.add(val.lower())
            out.append(val)
        if len(out) >= limit:
            break
    return out


def element_ids(kind: str, payload: dict) -> list[str]:
    """DOM ids the renderer actually emits, in reveal order."""
    p = payload or {}
    if kind == "equation":
        return ["eq"] + [f"term-{t.get('id', i)}" for i, t in enumerate(p.get("terms") or [])]
    if kind == "graph":
        pts = (p.get("series") or [{}])[0].get("points") or []
        return ["line"] + [f"pt-{i}" for i in range(len(pts))]
    if kind == "diagram":
        return ["diagram"]
    if kind == "code":
        ids = [f"cl-{i}" for i in range(len(str(p.get("source", "")).splitlines() or [""]))]
        return ids + (["output"] if p.get("expected_output") else [])
    if kind == "bullets":
        head = ["heading"] if p.get("heading") else []
        return head + [f"b-{i}" for i in range(len(p.get("items") or []))]
    return []


def cues_for(beat: Beat, timings: list[WordTiming]) -> list[dict]:
    """Map each timeline cue onto a millisecond offset AND a real DOM id.

    The model invents element ids ("series[0]", "x_label") that the renderer
    does not emit. Rather than let those cues silently do nothing, resolve them:
    exact match first, then a `term-`/`b-` prefixed match, then by ordinal, so
    the Nth cue reveals the Nth revealable element.
    """
    real = element_ids(beat.visual.kind, beat.visual.payload)
    out = []
    for n, cue in enumerate(beat.visual.timeline):
        i = max(0, min(cue.word_index, len(timings) - 1)) if timings else 0
        raw = str(cue.element_id)
        if raw in real:
            el = raw
        elif f"term-{raw}" in real:
            el = f"term-{raw}"
        elif real:
            el = real[min(n, len(real) - 1)]
        else:
            el = raw
        out.append({
            "element": el,
            "requested": raw,
            "action": cue.action,
            "at_ms": timings[i].start_ms if timings else 0,
            "word_index": i,
        })
    out.sort(key=lambda c: c["at_ms"])

    # A slide must never sit blank while the teacher talks over it. If the
    # model's first cue lands late, show the primary element early anyway.
    duration = timings[-1].end_ms if timings else 0
    floor = int(duration * 0.08)
    if real and (not out or out[0]["at_ms"] > floor):
        out.insert(0, {"element": real[0], "requested": "__floor__",
                       "action": "show", "at_ms": floor, "word_index": 0})
    return out


def _equation(p: dict) -> str:
    terms = p.get("terms") or []
    chips = "".join(
        f'<span class="term" id="term-{html.escape(str(t.get("id", i)))}">'
        f'<span class="tex">{html.escape(str(t.get("tex", "")))}</span>'
        f'<span class="lbl">{html.escape(str(t.get("label", "")))}</span></span>'
        for i, t in enumerate(terms)
    )
    return (
        f'<div class="eq" id="eq"></div>'
        f'<script>window.__latex={json.dumps(p.get("latex", ""))};</script>'
        f'<div class="terms">{chips}</div>'
    )


def _graph(p: dict) -> str:
    """Inline SVG. No plotting library, and the line draws progressively."""
    series = p.get("series") or [{}]
    pts = series[0].get("points") or [[0, 0]]
    schematic = bool(p.get("schematic"))
    xs = [float(x) for x, _ in pts] or [0.0]
    ys = [float(y) for _, y in pts] or [0.0]
    x_max, y_max = max(xs) or 1.0, max(ys) or 1.0
    W, H, PAD = 720, 420, 62

    def sx(x: float) -> float:
        return PAD + (x / x_max) * (W - 2 * PAD)

    def sy(y: float) -> float:
        return H - PAD - (y / y_max) * (H - 2 * PAD)

    path = " ".join(
        f"{'M' if i == 0 else 'L'}{sx(float(x)):.1f},{sy(float(y)):.1f}"
        for i, (x, y) in enumerate(pts)
    )
    dots = "".join(
        f'<circle class="pt" id="pt-{i}" cx="{sx(float(x)):.1f}" '
        f'cy="{sy(float(y)):.1f}" r="6"/>'
        for i, (x, y) in enumerate(pts)
    )
    # A schematic line asserts shape, not values, so it carries no numeric ticks.
    ticks = ""
    if not schematic:
        ticks = "".join(
            f'<text class="tick" x="{sx(float(x)):.1f}" y="{H - PAD + 22}">{x:g}</text>'
            f'<text class="tick" x="{PAD - 12}" y="{sy(float(y)):.1f}" '
            f'text-anchor="end">{y:g}</text>'
            for x, y in pts if float(x) or float(y)
        )
    badge = ('<text class="schematic" x="%d" y="28">schematic, not to scale</text>'
             % (W - PAD)) if schematic else ""
    return f"""<svg id="graph" viewBox="0 0 {W} {H}" role="img">
  <line class="axis" x1="{PAD}" y1="{H-PAD}" x2="{W-PAD}" y2="{H-PAD}"/>
  <line class="axis" x1="{PAD}" y1="{PAD}" x2="{PAD}" y2="{H-PAD}"/>
  <text class="axlbl" x="{W/2}" y="{H-14}">{html.escape(str(p.get('x_label','')))}</text>
  <text class="axlbl" transform="translate(18,{H/2}) rotate(-90)">{html.escape(str(p.get('y_label','')))}</text>
  {ticks}{badge}
  <path id="line" d="{path}" fill="none"/>
  {dots}
</svg>"""


def _diagram(p: dict, fallback: list[str] | None = None) -> str:
    """Mermaid, sanitised, with a bullets fallback carried on the element.

    Mermaid renders its own parse failure as an SVG error card, so "an svg
    exists" is not proof of success. The runtime check in _JS looks for the
    error text and swaps in the fallback, because an error card must never
    reach the video.
    """
    from services.visual import mermaid as mm

    src = mm.sanitize(str(p.get("mermaid", "")))
    fb = html.escape(json.dumps(fallback or [], ensure_ascii=False), quote=True)
    return (
        '<pre class="mermaid" id="diagram" data-fallback="' + fb + '">'
        + html.escape(src) + "</pre>"
    )


def _code(p: dict) -> str:
    src = html.escape(str(p.get("source", "")))
    lines = "".join(
        f'<div class="cl" id="cl-{i}">{l or "&nbsp;"}</div>'
        for i, l in enumerate(src.split("\n"))
    )
    out = p.get("expected_output")
    tail = (f'<div class="out" id="output"><span class="olbl">output</span>'
            f'<pre>{html.escape(str(out))}</pre></div>') if out else ""
    return f'<div class="code"><div class="lang">{html.escape(str(p.get("language","")))}</div>{lines}</div>{tail}'


def _bullets(p: dict, fallback: list[str] | None = None) -> str:
    if not (p.get("items") or []):
        p = {**p, "items": fallback or []}
    items = "".join(
        f'<li class="bullet" id="b-{i}">{html.escape(str(it))}</li>'
        for i, it in enumerate(p.get("items") or [])
    )
    head = p.get("heading")
    h = f'<h2 id="heading">{html.escape(str(head))}</h2>' if head else ""
    return f'{h}<ul class="bullets">{items}</ul>'


def _fallback_content(script: str, limit: int = 4) -> list[str]:
    """Sentences from the beat itself, so the stage always says something."""
    parts = re.split(r"(?<=[.\u0964?!])\s+", (script or "").strip())
    return [s.strip() for s in parts if len(s.strip()) > 14][:limit]


def _has_content(visual, body: str) -> bool:
    """Does the rendered body actually carry something to look at?

    A bullets payload with a heading and no items renders a title into an
    otherwise empty 1280x720 frame, which is the worst thing the camera can see.
    """
    p = visual.payload or {}
    if visual.kind == "bullets":
        return bool(p.get("items"))
    if visual.kind == "equation":
        return bool(p.get("latex"))
    if visual.kind == "graph":
        s = p.get("series") or [{}]
        return bool(s and s[0].get("points"))
    if visual.kind == "diagram":
        return bool(str(p.get("mermaid", "")).strip())
    if visual.kind == "code":
        return bool(p.get("source"))
    return bool(body.strip())


def _numbers(values: list[str]) -> str:
    """Large figures, used when a beat's visual carries nothing to draw."""
    return ('<div class="figures">'
            + "".join('<span class="fig reveal" id="b-%d">%s</span>'
                      % (i, html.escape(v)) for i, v in enumerate(values))
            + "</div>")


_RENDERERS = {
    "equation": _equation, "graph": _graph, "diagram": _diagram,
    "code": _code, "bullets": _bullets,
}

_CSS = """
:root{--bg:#0A0A0B;--fg:#EDEAE4;--muted:#8A857C;--accent:#F2A65A;--line:#232326}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);
  font:16px/1.6 "Segoe UI",system-ui,"Nirmala UI","Noto Sans Devanagari",sans-serif}
.slide{width:1280px;height:720px;padding:34px 72px 18px;display:flex;flex-direction:column;
  gap:14px;position:relative;overflow:hidden}
.kicker{color:var(--accent);font-size:14px;letter-spacing:.14em;text-transform:uppercase}
h2{margin:0 0 18px;font-size:46px;font-weight:600;line-height:1.15;letter-spacing:-.02em}
.stage{flex:1;display:flex;flex-direction:column;align-items:center;
  justify-content:center;min-height:0;width:100%}
.figures{display:flex;gap:44px;flex-wrap:wrap;justify-content:center;align-items:baseline}
.fig{font-size:76px;font-weight:600;letter-spacing:-.03em;color:var(--accent)}
.mermaid svg{max-height:480px}
.reveal{opacity:0;transform:translateY(10px);transition:opacity .45s ease,transform .45s ease}
.reveal.on{opacity:1;transform:none}
.reveal.hl{color:var(--accent)}
.eq{font-size:62px;text-align:center}
.terms{display:flex;gap:14px;flex-wrap:wrap;justify-content:center;margin-top:8px}
.term{border:1px solid var(--line);border-radius:10px;padding:8px 14px;text-align:center}
.term .tex{display:block;font-size:22px;color:var(--accent)}
.term .lbl{display:block;font-size:13px;color:var(--muted)}
svg{width:100%;height:100%;max-height:520px}
.axis{stroke:var(--line);stroke-width:2}
.axlbl{fill:var(--muted);font-size:15px;text-anchor:middle}
.tick{fill:var(--muted);font-size:12px;text-anchor:middle}
.schematic{fill:var(--muted);font-size:13px;text-anchor:end;font-style:italic}
#line{stroke:var(--accent);stroke-width:3.5;stroke-linecap:round}
.pt{fill:var(--accent)}
.bullets{list-style:none;padding:0;margin:0;font-size:32px;display:flex;
  flex-direction:column;gap:22px;max-width:1000px;line-height:1.35}
.bullet{padding-left:32px;position:relative}
.bullet:before{content:"";position:absolute;left:0;top:.58em;width:10px;height:10px;
  border-radius:2px;background:var(--accent)}
.code{background:#08080A;border:1px solid var(--line);border-radius:12px;padding:26px 30px;
  font-family:"Cascadia Code",Consolas,monospace;font-size:24px;position:relative}
.lang{position:absolute;top:8px;right:14px;font-size:12px;color:var(--muted)}
.cl{white-space:pre}
.out{margin-top:14px;border-left:3px solid var(--accent);padding-left:14px;color:var(--muted)}
.olbl{font-size:12px;text-transform:uppercase;letter-spacing:.1em}
.mermaid{background:transparent;display:flex;justify-content:center;
  width:100%;font-size:19px}
.mermaid svg{max-width:100%;height:auto;max-height:420px}
.mermaid .nodeLabel,.mermaid .edgeLabel{fill:#EDEAE4!important;color:#EDEAE4!important}
.mermaid .edgeLabel{background:#0A0A0B!important}
.why{flex:0 0 auto;font-size:13px;color:var(--muted);
  border-top:1px solid var(--line);padding-top:8px}
/* Two lines, scrolled to follow the spoken word. A full transcript would cover
   the visual it is meant to support. */
.caption{flex:0 0 auto;height:76px;overflow:hidden;font-size:23px;line-height:38px;
  position:relative}
.caption .w{opacity:.35;transition:opacity .2s}
.caption .w.spoken{opacity:1}
.caption .w.current{color:var(--accent);opacity:1}
"""

_JS = """
const CUES = window.__cues || [];
const KIND = window.__kind;
function els(id){return document.querySelectorAll('[id="'+id+'"]');}
function apply(c){
  const t = c.element==='*' ? document.querySelectorAll('.reveal') : els(c.element);
  t.forEach(e=>{
    if(c.action==='hide') e.classList.remove('on');
    else if(c.action==='highlight'){e.classList.add('on');e.classList.add('hl');}
    else e.classList.add('on');
  });
}
// A graph's line draws in rather than popping, so proportionality is watched
// emerging rather than presented finished.
function drawLine(pct){
  const p=document.getElementById('line'); if(!p) return;
  const L=p.getTotalLength();
  p.style.strokeDasharray=L; p.style.strokeDashoffset=L*(1-pct);
}
window.seek = function(ms){
  document.querySelectorAll('.reveal').forEach(e=>{e.classList.remove('on','hl');});
  CUES.filter(c=>c.at_ms<=ms).forEach(apply);
  if(KIND==='graph'){
    const cs=CUES.length?CUES:[{at_ms:0}];
    const span=Math.max(1,(cs[cs.length-1].at_ms||1)-(cs[0].at_ms||0));
    drawLine(Math.max(0,Math.min(1,(ms-(cs[0].at_ms||0))/span)));
  }
  const ws=document.querySelectorAll('.caption .w');
  let cur=null;
  ws.forEach(w=>{
    const on = Number(w.dataset.at)<=ms;
    w.classList.toggle('spoken', on);
    w.classList.remove('current');
    if(on) cur=w;
  });
  if(cur){
    cur.classList.add('current');
    const box=document.querySelector('.caption');
    const want=cur.offsetTop-box.offsetTop-38;   // keep the spoken line centred
    if(Math.abs(box.scrollTop-want)>4) box.scrollTop=Math.max(0,want);
  }
  if(window.__avatarFrame) window.__avatarFrame(ms);
  window.__seeked = ms;
};
window.play = function(){
  const t0=performance.now();
  (function tick(){
    const ms=performance.now()-t0;
    window.seek(ms);
    if(ms < (window.__duration||0)) requestAnimationFrame(tick);
  })();
};
if(KIND==='equation' && window.katex && window.__latex){
  katex.render(window.__latex, document.getElementById('eq'),
               {throwOnError:false, displayMode:true});
}
function mermaidFallback(){
  const el=document.getElementById('diagram');
  if(!el) return false;
  const txt=(el.textContent||'').toLowerCase();
  const broke = txt.includes('syntax error') || txt.includes('mermaid version')
             || !!el.querySelector('.error-icon, .error-text');
  if(!broke) return false;
  let items=[]; try{ items=JSON.parse(el.dataset.fallback||'[]'); }catch(e){}
  const ul=document.createElement('ul');
  ul.className='bullets';
  items.forEach((it,i)=>{
    const li=document.createElement('li');
    li.className='bullet reveal on'; li.id='b-'+i; li.textContent=it;
    ul.appendChild(li);
  });
  el.replaceWith(ul);
  window.__mermaidFellBack = true;
  return true;
}
if(KIND==='diagram' && window.mermaid){
  mermaid.initialize({startOnLoad:true, theme:'base', securityLevel:'loose',
    themeVariables:{
      background:'#0A0A0B', primaryColor:'#141416', primaryBorderColor:'#F2A65A',
      primaryTextColor:'#EDEAE4', secondaryColor:'#1A1A1D', tertiaryColor:'#141416',
      lineColor:'#F2A65A', textColor:'#EDEAE4', mainBkg:'#141416',
      nodeBorder:'#F2A65A', clusterBkg:'#0A0A0B', fontSize:'19px'}});
}
if(KIND==='diagram'){
  // Mermaid renders asynchronously; check after it has had a chance to fail.
  let tries=0;
  const check=setInterval(()=>{
    tries++;
    const done=document.querySelector('.mermaid svg')||document.querySelector('ul.bullets');
    if(done){ mermaidFallback(); clearInterval(check); window.__ready=true; }
    else if(tries>40){ mermaidFallback(); clearInterval(check); window.__ready=true; }
  }, 60);
} else {
  window.__ready = true;
}
window.seek(0);
"""


_AVATAR_HTML = """
<div class="avatar" id="avatar">
  <svg viewBox="0 0 220 280" aria-hidden="true">
    <defs>
      <clipPath id="hairclip"><ellipse cx="110" cy="118" rx="66" ry="76"/></clipPath>
    </defs>
    <path class="av-torso" d="M34 280 q6-52 76-62 q70 10 76 62 z"/>
    <path class="av-collar" d="M92 218 l18 20 l18-20 l-8-6 h-20 z"/>
    <rect class="av-neck" x="96" y="186" width="28" height="34" rx="12"/>
    <ellipse class="av-head" cx="110" cy="118" rx="66" ry="76"/>
    <g clip-path="url(#hairclip)">
      <path class="av-hair" d="M44 116 q4-72 66-72 q62 0 66 72 q-10-34-66-34 q-56 0-66 34z"/>
    </g>
    <ellipse class="av-ear" cx="45"  cy="126" rx="8" ry="13"/>
    <ellipse class="av-ear" cx="175" cy="126" rx="8" ry="13"/>
    <rect class="av-brow" id="av-brow-l" x="72"  y="94"  width="30" height="6" rx="3"/>
    <rect class="av-brow" id="av-brow-r" x="118" y="94"  width="30" height="6" rx="3"/>
    <ellipse class="av-eyew" cx="87"  cy="118" rx="14" ry="9"/>
    <ellipse class="av-eyew" cx="133" cy="118" rx="14" ry="9"/>
    <circle  class="av-iris" id="av-iris-l" cx="87"  cy="118" r="6"/>
    <circle  class="av-iris" id="av-iris-r" cx="133" cy="118" r="6"/>
    <ellipse class="av-lid"  id="av-lid-l" cx="87"  cy="118" rx="15" ry="0"/>
    <ellipse class="av-lid"  id="av-lid-r" cx="133" cy="118" rx="15" ry="0"/>
    <path class="av-nose" d="M110 126 q-5 16 3 20"/>
    <ellipse class="av-mouth" id="av-mouth" cx="110" cy="164" rx="18" ry="4"/>
    <ellipse class="av-teeth" id="av-teeth" cx="110" cy="160" rx="12" ry="0"/>
  </svg>
</div>
"""

_AVATAR_CSS = """
.avatar{position:absolute;right:40px;bottom:150px;width:19%;max-width:210px;
  filter:drop-shadow(0 12px 30px rgba(0,0,0,.6));transform-origin:50% 95%}
.avatar svg{width:100%;height:auto;overflow:visible}
.av-torso{fill:#F2A65A}
.av-collar{fill:#e6edf3}
.av-neck{fill:#e8c4a2}
.av-head{fill:#f2d3b8}
.av-hair{fill:#2b2118}
.av-ear{fill:#e8c4a2}
.av-brow{fill:#2b2118}
.av-eyew{fill:#ffffff}
.av-iris{fill:#3d2b1f}
.av-lid{fill:#f2d3b8}
.av-nose{fill:none;stroke:#d9ab86;stroke-width:3;stroke-linecap:round}
.av-mouth{fill:#8c4a4a}
.av-teeth{fill:#ffffff}
"""

_AVATAR_JS = """
// Text-derived viseme approximation. A phoneme timeline would need a G2P model
// we do not ship, so mouth shape is taken from the vowel in the word currently
// being spoken: open for aa/ee, rounded for oo, narrow for consonant clusters.
// Honest about what it is, and it tracks the audio because the word timings do.
const VISEME = [
  [/[ाआaā]|ऐ|ऑ/, {rx:16, ry:15, teeth:6}],   // open
  [/[ीिइeिी]|ए/,  {rx:22, ry:8,  teeth:5}],   // wide
  [/[ूुउoओ]|औ/,   {rx:11, ry:13, teeth:0}],   // rounded
  [/[मबपmbp]/,    {rx:17, ry:2,  teeth:0}],   // closed
];
function visemeFor(word){
  for(const [re, sh] of VISEME) if(re.test(word)) return sh;
  return {rx:18, ry:9, teeth:3};
}
window.__avatarFrame = function(ms){
  const m=document.getElementById('av-mouth'); if(!m) return;
  const ws=window.__wordSpans||[];
  let cur=null;
  for(const w of ws){ if(w.at<=ms && ms<w.at+w.dur){ cur=w; break; } }

  let rx=18, ry=3, teeth=0;
  if(cur){
    const sh=visemeFor(cur.word);
    const p=(ms-cur.at)/Math.max(1,cur.dur);
    const amp=Math.sin(Math.PI*Math.min(1,Math.max(0,p)));   // open then close
    rx = 18 + (sh.rx-18)*amp;
    ry = 3  + (sh.ry-3)*amp;
    teeth = sh.teeth*amp;
  }
  m.setAttribute('rx', rx.toFixed(1));
  m.setAttribute('ry', ry.toFixed(1));
  const t=document.getElementById('av-teeth');
  if(t) t.setAttribute('ry', teeth.toFixed(1));

  // Idle: slow sway, breathing, eyes drifting toward the slide.
  const a=document.getElementById('avatar');
  if(a) a.style.transform='rotate('+(Math.sin(ms/1600)*1.4).toFixed(2)+'deg) '
                        +'translateY('+(Math.sin(ms/2300)*2).toFixed(1)+'px)';
  const gaze=Math.sin(ms/3100)*2.5;
  ['av-iris-l','av-iris-r'].forEach((id,i)=>{
    const e=document.getElementById(id);
    if(e) e.setAttribute('cx', ((i?133:87)+gaze).toFixed(1));
  });
  // Brows lift a little while speaking, which reads as emphasis.
  const lift = cur ? 2.5 : 0;
  ['av-brow-l','av-brow-r'].forEach(id=>{
    const e=document.getElementById(id); if(e) e.setAttribute('y', (94-lift).toFixed(1));
  });
  // Blink: ~every 4s, 120ms.
  const blink=(ms%4200)<120 ? 9 : 0;
  ['av-lid-l','av-lid-r'].forEach(id=>{
    const e=document.getElementById(id); if(e) e.setAttribute('ry', blink);
  });
};
"""


def render_slide(
    beat: Beat,
    timings: list[WordTiming] | None = None,
    *,
    title: str = "",
    with_caption: bool = True,
    avatar: bool = False,
) -> str:
    timings = timings or []
    cues = cues_for(beat, timings)
    clean = strip_markdown(beat.script)
    if beat.visual.kind == "diagram":
        from services.visual import mermaid as mm
        body = _diagram(beat.visual.payload or {}, mm.fallback_items(clean))
    elif beat.visual.kind == "bullets":
        body = _bullets(beat.visual.payload or {}, _fallback_content(clean))
    else:
        body = _RENDERERS[beat.visual.kind](beat.visual.payload or {})

    # Last resort: a stage with nothing in it is the worst outcome on camera.
    if not _has_content(beat.visual, body):
        nums = key_numbers(clean)
        body = (_numbers(nums) if nums
                else _bullets({}, _fallback_content(clean)))

    caption = ""
    if with_caption and timings:
        words = "".join(
            f'<span class="w" data-at="{t.start_ms}">{html.escape(strip_markdown(t.word))} </span>'
            for t in timings
        )
        caption = f'<div class="caption">{words}</div>'

    duration = (timings[-1].end_ms if timings else 0)
    word_spans = [{"at": t.start_ms, "dur": max(60, t.duration_ms), "word": t.word}
                  for t in timings]
    # The intent label and the "why this visual" line are internal metadata.
    # They belong in the trace panel, not on the learner's screen.
    head = ""
    reveal_class = "reveal"

    # Every animatable element carries .reveal so a cue can act on it.
    for marker in ('class="term"', 'class="bullet"', 'class="pt"', 'class="cl"',
                   'class="mermaid"', 'class="out"'):
        body = body.replace(marker, marker[:-1] + f' {reveal_class}"')
    if beat.visual.kind in {"equation", "diagram"}:
        body = body.replace('id="eq"', f'id="eq" class="{reveal_class}"')
        body = body.replace('id="diagram"', f'id="diagram" class="{reveal_class}"')

    return f"""<!doctype html>
<html lang="{html.escape(beat.language)}"><head><meta charset="utf-8">
<title>{html.escape(beat.id)}</title>
<link rel="stylesheet" href="{CDN_KATEX}/katex.min.css">
<style>{_CSS}{_AVATAR_CSS if avatar else ""}</style></head>
<body><div class="slide" id="slide">
  <div class="stage">{body}</div>
  {caption}
  {_AVATAR_HTML if avatar else ""}
</div>
<script src="{CDN_KATEX}/katex.min.js"></script>
<script src="{CDN_MERMAID}"></script>
<script>
window.__cues={json.dumps(cues)};
window.__kind={json.dumps(beat.visual.kind)};
window.__duration={duration};
window.__wordSpans={json.dumps(word_spans, ensure_ascii=False)};
</script>
<script>{_AVATAR_JS if avatar else ""}</script>
<script>{_JS}</script>
</body></html>"""
