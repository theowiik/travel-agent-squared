#!/usr/bin/env python3
"""Build the run's HTML report from its data. Stdlib only.

  python3 tools/report.py runs/<RUN>

Reads   RUN/request.json      what the user asked for (title, adults, currency, places, ...)
        RUN/itineraries.json  from tools/itineraries.py
        RUN/review.json       the agent's expert review (optional but expected)
        RUN/sweep*.jsonl      one-way price-by-date searches (optional)
Writes  RUN/site/index.html     the full interactive report, self-contained, opens from disk
        RUN/site/page.html      the same without the <!doctype>/<html> wrapper (for hosts that add their own)
        RUN/site/calendar.html  the day-by-day table of the top pick and shortlist alone, to send to others

Days off and vacation days follow the Swedish work calendar (tools/swecal.py).
Don't hand-edit the output: fix the data or the review and rebuild.
"""
import datetime as dt
import html
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import swecal  # noqa: E402


def load(run):
    req = json.loads((run / "request.json").read_text()) if (run / "request.json").exists() else {}
    its = json.loads((run / "itineraries.json").read_text())
    rev = json.loads((run / "review.json").read_text()) if (run / "review.json").exists() else {"items": []}
    review = {r["id"]: r for r in rev.get("items", [])}
    unknown = [k for k in review if k not in {i["id"] for i in its}]
    if unknown:
        print(f"warning: review.json has ids not in itineraries.json: {unknown[:5]}", file=sys.stderr)
    missing = [i["id"] for i in its if review and i["id"] not in review]
    if missing:
        print(f"warning: {len(missing)} itineraries have no verdict in review.json", file=sys.stderr)
    sweep = defaultdict(dict)
    for f in sorted(run.glob("sweep*.jsonl")):
        for line in f.read_text().splitlines():
            r = json.loads(line) if line.strip() else {}
            if r.get("no_results") or not r.get("price_per_person") or len(r.get("legs", [])) != 1:
                continue
            l = r["legs"][0]
            key = f"{l['from']}→{l['to']}"
            if l["date"] not in sweep[key] or r["price_per_person"] < sweep[key][l["date"]]["p"]:
                sweep[key][l["date"]] = {"p": r["price_per_person"], "a": r.get("airline"), "s": r.get("stops")}
    return req, its, review, rev, {k: dict(sorted(v.items())) for k, v in sweep.items()}


def shortlist(its, review):
    by = {i["id"]: i for i in its}
    top = [k for k, r in review.items() if r.get("verdict") == "top" and k in by]
    sl = sorted((k for k, r in review.items() if r.get("verdict") == "shortlist" and k in by),
                key=lambda k: review[k].get("rank", 99))
    if top or sl:
        return top[:1] + sl
    # no review yet: cheapest option per distinct set of travel dates
    seen, out = set(), []
    for i in sorted(its, key=lambda i: i["price_per_person"] or 1e12):
        k = tuple(l["depart"][:10] for l in i["legs"])
        if k not in seen:
            seen.add(k)
            out.append(i["id"])
        if len(out) == 5:
            break
    return out


def calendar(its):
    dates = [d for i in its for d in (i["legs"][0]["depart"], i.get("home") or i["legs"][-1]["arrive"]) if d]
    if not dates:
        return {}
    a, b = dt.date.fromisoformat(min(dates)[:10]), dt.date.fromisoformat(max(dates)[:10])
    out, d = {}, a - dt.timedelta(days=1)
    while d <= b + dt.timedelta(days=1):
        i = swecal.day_info(d)
        out[d.isoformat()] = {"off": i["off"], "k": i["kind"], "n": i["name"]}
        d += dt.timedelta(days=1)
    return out


def main():
    run = Path(sys.argv[1])
    req, its, review, rev, sweep = load(run)
    if not its:
        sys.exit("itineraries.json is empty: nothing to report")
    data = {
        "req": req, "its": its, "review": review, "criteria": rev.get("criteria", []),
        "short": shortlist(its, review), "cal": calendar(its), "sweep": sweep,
        "searched": [min(i["searched_at"] for i in its if i.get("searched_at")),
                     max(i["searched_at"] for i in its if i.get("searched_at"))],
        "built": dt.datetime.now().astimezone().isoformat(timespec="minutes"),
    }
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    title = html.escape(req.get("title") or "Flight options")
    body = BODY.replace("__TITLE__", title).replace("__DATA__", blob)
    site = run / "site"
    site.mkdir(exist_ok=True)
    (site / "page.html").write_text(f"<title>{title}</title>\n{STYLE}\n{body}\n<script>{JS}</script>\n")
    (site / "index.html").write_text(f"<!doctype html>\n<html lang=en><head><meta charset=utf-8>"
                                     f"<meta name=viewport content='width=device-width,initial-scale=1'>"
                                     f"<title>{title}</title>{STYLE}</head><body>{body}<script>{JS}</script></body></html>\n")
    cal_body = CAL_BODY.replace("__TITLE__", title).replace("__DATA__", blob)
    (site / "calendar.html").write_text(f"<!doctype html>\n<html lang=en><head><meta charset=utf-8>"
                                        f"<meta name=viewport content='width=device-width,initial-scale=1'>"
                                        f"<title>{title}: day by day</title>{STYLE}</head><body class=calpage>{cal_body}"
                                        f"<script>{JS}</script></body></html>\n")
    print(f"wrote {site}/index.html, page.html, calendar.html ({len(its)} itineraries, shortlist {len(data['short'])})")


STYLE = r"""<style>
:root{--bg:#f7f7f5;--card:#fff;--ink:#1d2329;--muted:#5d6872;--line:#dde1e4;--accent:#0b62a4;--off:#a3122a;--off-ink:#fff;
 --travel:#c9d1d8;--good:#1a7f4b;--bad:#a3122a;--warn:#8a5a00;--chip:#eef1f3;
 --p0:#0072B2;--p1:#E69F00;--p2:#009E73;--p3:#CC79A7;--p4:#56B4E9;--p5:#D55E00;color-scheme:light}
@media (prefers-color-scheme:dark){:root{--bg:#121619;--card:#1b2126;--ink:#e6eaed;--muted:#9aa6b0;--line:#2e373e;--accent:#6cb4ee;
 --off:#ff7a8c;--off-ink:#2b0710;--travel:#3a4651;--good:#5fd39a;--bad:#ff7a8c;--warn:#f0b85a;--chip:#252d33;
 --p0:#4fa3e0;--p1:#f0b040;--p2:#3fc49a;--p3:#e09ac4;--p4:#8ccff2;--p5:#f07a3a;color-scheme:dark}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1180px;margin:0 auto;padding:20px 16px 60px}
h1{font-size:26px;margin:4px 0 6px;line-height:1.2} h2{font-size:19px;margin:34px 0 10px} h3{font-size:16px;margin:0 0 6px}
a{color:var(--accent)} .muted{color:var(--muted)} .small{font-size:13px} .num{text-align:right;font-variant-numeric:tabular-nums}
.eyebrow{color:var(--muted);font-size:13px;text-transform:uppercase;letter-spacing:.04em}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px}
.hero{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:18px}
@media (max-width:760px){.hero{grid-template-columns:minmax(0,1fr)}}
.price{font-size:30px;font-weight:700;font-variant-numeric:tabular-nums}
.tag{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px;font-weight:600;background:var(--chip);margin-right:4px}
.v-top{background:var(--accent);color:var(--card)} .v-shortlist{background:var(--good);color:var(--card)}
.v-consider{background:var(--chip)} .v-reject{background:var(--chip);color:var(--bad)}
.legs{margin:10px 0;padding:0;list-style:none} .legs li{padding:6px 0;border-top:1px solid var(--line)}
.legs b{font-variant-numeric:tabular-nums}
ul.pc{margin:4px 0 0;padding-left:18px} .pros li::marker{content:"+ ";color:var(--good)} .cons li::marker{content:"− ";color:var(--bad)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px}
.links a{margin-right:10px;white-space:nowrap}
.scroll{overflow-x:auto;max-width:100%;border:1px solid var(--line);border-radius:10px;background:var(--card)}
table{border-collapse:collapse;width:100%} th,td{padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top;font-size:14px}
th{font-size:12px;color:var(--muted);text-align:left;font-weight:600;white-space:nowrap;position:sticky;top:0;background:var(--card)}
th button{all:unset;cursor:pointer} th button:focus-visible{outline:2px solid var(--accent)}
tr.rej td{opacity:.6} tr.is-top td{background:color-mix(in srgb,var(--accent) 9%,transparent)}
.filters{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin:8px 0 10px;font-size:14px}
select,input{font:inherit;color:inherit;background:var(--card);border:1px solid var(--line);border-radius:6px;padding:3px 6px}
/* day-by-day calendar */
.cal{border-collapse:separate;border-spacing:0;width:auto}
.cal th,.cal td{padding:3px 2px;border:0;text-align:center;font-size:12px}
.cal th.lab,.cal td.lab{text-align:left;padding-right:10px;white-space:nowrap;position:sticky;left:0;background:var(--card);z-index:1}
.cal .dh{min-width:26px;line-height:1.15;color:var(--muted)} .cal .dh b{display:block;color:var(--ink);font-size:12px}
.cal .dh.off b{background:var(--off);color:var(--off-ink);border-radius:4px}
.cal .dh.bridge b{outline:1.5px dashed var(--off);border-radius:4px}
.blk{height:22px;border-radius:4px;position:relative;background:transparent}
.blk.travel{background:var(--travel)} .blk .vac{position:absolute;left:50%;bottom:-6px;width:5px;height:5px;margin-left:-2.5px;border-radius:50%;background:var(--ink)}
.blk.offday{box-shadow:inset 0 -4px 0 var(--off)}
.key{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:13px;color:var(--muted);margin:8px 0}
.key i{display:inline-block;width:14px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
svg text{fill:var(--muted);font-size:11px} svg .axis{stroke:var(--line)}
.note{font-size:13px;color:var(--muted)} .warn{color:var(--warn)}
body.calpage main{max-width:none}
</style>"""

BODY = r"""<main id=app>
<p class=eyebrow id=eyebrow></p>
<h1>__TITLE__</h1>
<p class=muted id=asked></p>
<section id=top></section>
<h2>Shortlist</h2><div class=grid id=short></div>
<h2>Day by day</h2><div id=calwrap></div>
<h2>Price by travel date</h2><div class=card><div id=chart></div></div>
<div id=sweepwrap></div>
<h2>All options</h2>
<div class=filters id=filters></div>
<div class=scroll><table id=list></table></div>
<h2>How to read this</h2><div class="card note" id=notes></div>
</main>
<script type=application/json id=data>__DATA__</script>"""

CAL_BODY = r"""<main id=app>
<p class=eyebrow id=eyebrow></p>
<h1>__TITLE__: day by day</h1>
<div id=calwrap></div>
<p class=note id=calnote></p>
</main>
<script type=application/json id=data>__DATA__</script>"""

JS = r"""
const D = JSON.parse(document.getElementById("data").textContent);
const R = D.req || {}, CUR = R.currency || (D.its[0] || {}).currency || "", ADULTS = R.adults || (D.its[0] || {}).adults || 1;
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const money = n => n == null ? "?" : Math.round(n).toLocaleString("en-US").replace(/,/g, " ");
const MS = 864e5, pd = s => Date.parse(s.slice(0, 10) + "T00:00:00Z"), iso = t => new Date(t).toISOString().slice(0, 10);
const WD = ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"], MO = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
const day = s => { const d = new Date(pd(s)); return `${WD[d.getUTCDay()]} ${d.getUTCDate()} ${MO[d.getUTCMonth()]}`; };
const tm = s => s ? s.slice(11, 16) : "?";
const hm = m => m == null ? "?" : `${Math.floor(m / 60)}h${String(m % 60).padStart(2, "0")}`;
const P = R.places || {}, place = c => P[c] || c;
const BY = Object.fromEntries(D.its.map(i => [i.id, i]));
const RV = D.review || {}, HAS_RV = Object.keys(RV).length > 0;
const verdict = i => (RV[i.id] || {}).verdict || "";
const vtag = v => v ? `<span class="tag v-${v}">${v}</span>` : "";
const multi = D.its.some(i => i.legs.length > 1);

// place colours: one per stay airport, in order of first appearance
const PCOL = {}; let pc = 0;
D.its.forEach(i => (i.stays || []).forEach(s => [s.at, s.leave_from].forEach(a => { if (!(a in PCOL)) PCOL[a] = `var(--p${pc++ % 6})`; })));

function legLine(l) {
  const conn = l.stops === 0 ? "nonstop" : `${l.stops} stop${l.stops > 1 ? "s" : ""} via ${esc(l.via || "?")}` +
    (l.layover_min != null ? ` (${hm(l.layover_min)})` : "");
  return `<li><b>${esc(place(l.from))} ${tm(l.depart)}</b> ${day(l.depart)} → <b>${esc(place(l.to))} ${tm(l.arrive)}</b> ${l.arrive ? day(l.arrive) : ""}
    <div class="small muted">${esc(l.airline)} · ${hm(l.duration_min)} · ${conn}</div></li>`;
}
function stayLine(s) {
  return `<li class="small">${s.nights} nights: ${esc(place(s.at))}` +
    (s.separate_transport ? ` → ${esc(place(s.leave_from))} <span class=muted>(getting from ${esc(s.at)} to ${esc(s.leave_from)} is not in this ticket)</span>` : "") + `</li>`;
}
function facts(i) {
  const f = [];
  if (i.trip_days) f.push(`${i.trip_days} days`);
  if (i.vacation_days != null) f.push(`<b>${i.vacation_days} vacation days</b>`);
  f.push(`bag: ${i.bags_included}`);
  return f.join(" · ");
}
function links(i) {
  return `<span class=links><a href="${esc(i.google_url)}" target=_blank rel=noopener>Google Flights</a>` +
    `<a href="${esc(i.momondo_url)}" target=_blank rel=noopener>Cross-check on momondo</a></span>`;
}
function pc_(i) {
  const r = RV[i.id]; if (!r) return "";
  return `<p>${esc(r.summary || "")}</p>` +
    (r.pros && r.pros.length ? `<ul class="pc pros">${r.pros.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : "") +
    (r.cons && r.cons.length ? `<ul class="pc cons">${r.cons.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : "");
}

function header() {
  const s = D.searched.map(x => x.slice(0, 16).replace("T", " "));
  $("#eyebrow").textContent = `${ADULTS} traveller${ADULTS > 1 ? "s" : ""} · prices in ${CUR} · searched ${s[0]}${s[1] !== s[0] ? " – " + s[1] : ""}`;
  const a = $("#asked"); if (a) a.textContent = R.asked ? `Asked for: ${R.asked}` : "";
}

function hero() {
  const id = D.short[0]; if (!id) return;
  const i = BY[id];
  $("#top").innerHTML = `<div class="card hero">
    <div>${vtag(verdict(i) || "top")}<span class=muted>${HAS_RV ? "Top pick" : "Cheapest option (no expert review yet)"}</span>
      <div class=price>${money(i.price_per_person)} ${esc(CUR)} <span class="small muted">per person · ${money(i.price_total)} for ${ADULTS}</span></div>
      <div>${facts(i)}</div>
      <ul class=legs>${i.legs.map(legLine).join("")}${(i.stays || []).map(stayLine).join("")}</ul>
      ${links(i)}
    </div>
    <div>${pc_(i)}${(i.flags || []).concat(i.notes || []).map(f => `<div class="small warn">⚠ ${esc(f)}</div>`).join("")}</div>
  </div>`;
}

function shortCards() {
  const ids = D.short.slice(1);
  $("#short").innerHTML = ids.length ? ids.map(id => { const i = BY[id], r = RV[id] || {};
    return `<div class=card>${vtag(r.verdict)}${r.rank ? `<span class="small muted">#${r.rank}</span>` : ""}
      <h3>${day(i.legs[0].depart)} → ${i.home ? day(i.home) : day(i.legs[i.legs.length - 1].arrive)}</h3>
      <div class=price style="font-size:22px">${money(i.price_per_person)} <span class="small muted">${esc(CUR)} pp</span></div>
      <div class=small>${facts(i)}</div><div class="small muted">${esc(i.airlines.join(", "))}</div>
      <div class=small>${pc_(i)}</div><div class=small>${links(i)}</div></div>`; }).join("")
    : `<p class=muted>No shortlist beyond the top pick.</p>`;
}

// which place (or travel) each day of a trip is spent in
function dayPlaces(i) {
  const out = {}; if (!i.home) return out;
  const legs = i.legs, t0 = pd(legs[0].depart), tEnd = pd(i.home);
  for (let t = t0; t <= tEnd; t += MS) out[iso(t)] = { p: "travel" };
  (i.stays || []).forEach(s => {
    const a = pd(s.from), b = pd(s.to), n = Math.round((b - a) / MS);
    const split = s.separate_transport ? a + Math.ceil(n / 2) * MS : null;
    for (let t = a; t <= b; t += MS) {
      const p = split == null || t < split ? s.at : t === split ? "switch" : s.leave_from;
      out[iso(t)] = { p, s };
    }
  });
  (i.vacation_dates || []).forEach(d => { if (out[d]) out[d].vac = true; });
  return out;
}

function calTable(ids) {
  const its = ids.map(id => BY[id]).filter(i => i && i.home);
  if (!its.length) return `<p class=muted>Day-by-day view needs round trips or multi-city tickets.</p>`;
  const t0 = Math.min(...its.map(i => pd(i.legs[0].depart))), t1 = Math.max(...its.map(i => pd(i.home)));
  const days = []; for (let t = t0; t <= t1; t += MS) days.push(iso(t));
  const head = days.map(d => { const c = D.cal[d] || {}, x = new Date(pd(d));
    const cls = c.off ? "off" : c.k === "bridge" ? "bridge" : "";
    return `<th class="dh ${cls}" scope=col title="${esc(day(d))}${c.n ? " · " + esc(c.n) : c.k === "weekend" ? " · weekend" : ""}">${WD[x.getUTCDay()][0]}<b>${x.getUTCDate()}</b></th>`; }).join("");
  const rows = its.map(i => { const dp = dayPlaces(i), r = RV[i.id] || {};
    const cells = days.map(d => { const v = dp[d], c = D.cal[d] || {};
      if (!v) return `<td></td>`;
      let bg = v.p === "travel" ? "" : v.p === "switch" ? `background:linear-gradient(90deg,${PCOL[v.s.at]} 50%,${PCOL[v.s.leave_from]} 50%)` : `background:${PCOL[v.p]}`;
      const lab = v.p === "travel" ? "travelling" : v.p === "switch" ? `${place(v.s.at)} → ${place(v.s.leave_from)} (own transport, assumed day)` : place(v.p);
      return `<td><div class="blk ${v.p === "travel" ? "travel" : ""} ${c.off ? "offday" : ""}" style="${bg}" title="${esc(day(d))}: ${esc(lab)}${v.vac ? " · vacation day" : ""}${c.n ? " · " + esc(c.n) : ""}">${v.vac ? "<span class=vac></span>" : ""}</div></td>`; }).join("");
    return `<tr><td class=lab>${vtag(r.verdict)}<a href="${esc(i.google_url)}" target=_blank rel=noopener>${day(i.legs[0].depart)} → ${day(i.home)}</a><br>
      <span class=small><b>${money(i.price_per_person)}</b> ${esc(CUR)} pp · ${i.trip_days} d · ${i.vacation_days} vac</span></td>${cells}</tr>`; }).join("");
  const key = Object.keys(PCOL).map(a => `<span><i style="background:${PCOL[a]}"></i>${esc(place(a))}</span>`).join("");
  return `<div class=key><span><i style="background:var(--travel)"></i>Travelling</span>${key}
    <span><i style="background:var(--off)"></i>Day off in Sweden (weekend, röd dag, de facto)</span>
    <span><i style="outline:1.5px dashed var(--off);background:none"></i>Klämdag (not assumed free)</span>
    <span><i style="width:6px;height:6px;border-radius:50%;background:var(--ink)"></i>Uses a vacation day</span></div>
    <div class=scroll><table class=cal><thead><tr><th class=lab scope=col>Option</th>${head}</tr></thead><tbody>${rows}</tbody></table></div>`;
}

function scatter() {
  const pts = D.its.filter(i => i.price_per_person && i.legs[0].depart);
  if (!pts.length) return;
  const W = 1100, H = 300, L = 64, Rm = 14, T = 14, B = 34;
  const xs = pts.map(i => pd(i.legs[0].depart)), ys = pts.map(i => i.price_per_person);
  const x0 = Math.min(...xs) - MS, x1 = Math.max(...xs) + MS, y0 = Math.min(...ys) * 0.95, y1 = Math.max(...ys) * 1.03;
  const X = t => L + (t - x0) / (x1 - x0) * (W - L - Rm), Y = v => T + (1 - (v - y0) / (y1 - y0)) * (H - T - B);
  const vacs = [...new Set(pts.map(i => i.vacation_days))].filter(v => v != null).sort((a, b) => a - b);
  const vcol = v => `var(--p${Math.max(0, vacs.indexOf(v)) % 6})`;
  let g = "";
  for (let k = 0; k <= 4; k++) { const v = y0 + (y1 - y0) * k / 4;
    g += `<line class=axis x1=${L} x2=${W - Rm} y1=${Y(v)} y2=${Y(v)} /><text x=${L - 6} y=${Y(v) + 4} text-anchor=end>${money(v)}</text>`; }
  const step = Math.max(1, Math.ceil((x1 - x0) / MS / 14));
  for (let t = x0 + MS; t < x1; t += step * MS) g += `<text x=${X(t)} y=${H - 12} text-anchor=middle>${day(iso(t)).slice(4)}</text>`;
  const sh = new Set(D.short);
  const dots = pts.map(i => `<circle cx=${X(pd(i.legs[0].depart)).toFixed(1)} cy=${Y(i.price_per_person).toFixed(1)} r=${sh.has(i.id) ? 6 : 3.5}
    fill="${vcol(i.vacation_days)}" fill-opacity=${verdict(i) === "reject" ? 0.25 : 0.85} stroke="${sh.has(i.id) ? "var(--ink)" : "none"}" stroke-width=1.5>
    <title>${esc(i.id)}: ${money(i.price_per_person)} ${esc(CUR)} pp, ${day(i.legs[0].depart)}${i.home ? " → " + day(i.home) : ""}${i.vacation_days != null ? ", " + i.vacation_days + " vacation days" : ""}</title></circle>`).join("");
  $("#chart").innerHTML = `<div class=key>${vacs.map(v => `<span><i style="background:${vcol(v)}"></i>${v} vacation days</span>`).join("")}
    <span><i style="background:none;border:1.5px solid var(--ink);border-radius:50%;width:10px"></i>top pick / shortlist</span></div>
    <svg viewBox="0 0 ${W} ${H}" width=100% role=img aria-label="Price per person of every option by the date you leave">${g}${dots}</svg>
    <p class=note>Each dot is one bookable option, placed by the day you leave home. Hover for details.</p>`;
}

function sweepChart() {
  const routes = Object.keys(D.sweep || {}); if (!routes.length) return;
  const W = 1100, H = 240, L = 64, Rm = 14, T = 14, B = 34;
  const all = routes.flatMap(r => Object.entries(D.sweep[r]).map(([d, v]) => [pd(d), v.p]));
  const x0 = Math.min(...all.map(a => a[0])) - MS / 2, x1 = Math.max(...all.map(a => a[0])) + MS / 2;
  const y0 = Math.min(...all.map(a => a[1])) * 0.95, y1 = Math.max(...all.map(a => a[1])) * 1.03;
  const X = t => L + (t - x0) / (x1 - x0) * (W - L - Rm), Y = v => T + (1 - (v - y0) / (y1 - y0)) * (H - T - B);
  let g = "";
  for (let k = 0; k <= 3; k++) { const v = y0 + (y1 - y0) * k / 3;
    g += `<line class=axis x1=${L} x2=${W - Rm} y1=${Y(v)} y2=${Y(v)} /><text x=${L - 6} y=${Y(v) + 4} text-anchor=end>${money(v)}</text>`; }
  const step = Math.max(1, Math.ceil((x1 - x0) / MS / 14));
  for (let t = x0 + MS / 2; t < x1; t += step * MS) g += `<text x=${X(t)} y=${H - 12} text-anchor=middle>${day(iso(t)).slice(4)}</text>`;
  const lines = routes.map((r, k) => { const e = Object.entries(D.sweep[r]);
    const path = e.map(([d, v], j) => `${j ? "L" : "M"}${X(pd(d)).toFixed(1)},${Y(v.p).toFixed(1)}`).join("");
    return `<path d="${path}" fill=none stroke="var(--p${k % 6})" stroke-width=2 />` + e.map(([d, v]) =>
      `<circle cx=${X(pd(d)).toFixed(1)} cy=${Y(v.p).toFixed(1)} r=3 fill="var(--p${k % 6})"><title>${esc(r)} ${day(d)}: ${money(v.p)} ${esc(CUR)} pp, ${esc(v.a || "")}, ${v.s} stop(s)</title></circle>`).join(""); }).join("");
  $("#sweepwrap").innerHTML = `<h2>One-way prices by date</h2><div class=card>
    <div class=key>${routes.map((r, k) => `<span><i style="background:var(--p${k % 6})"></i>${esc(r.split("→").map(place).join(" → "))}</span>`).join("")}</div>
    <svg viewBox="0 0 ${W} ${H}" width=100% role=img aria-label="Cheapest one-way price per person by date">${g}${lines}</svg>
    <p class=note>Cheapest one-way per person for each date: a guide to cheap days only. A combined ticket (above) is usually priced differently, often lower.</p></div>`;
}

let sortKey = "price", sortDir = 1, showRej = false, maxVac = "all";
function listTable() {
  const vacs = [...new Set(D.its.map(i => i.vacation_days))].filter(v => v != null).sort((a, b) => a - b);
  $("#filters").innerHTML = (HAS_RV ? `<label><input type=checkbox id=f-rej ${showRej ? "checked" : ""}> show rejected</label>` : "") +
    (vacs.length > 1 ? `<label>Vacation days ≤ <select id=f-vac><option value=all>any</option>${vacs.map(v => `<option ${String(v) === maxVac ? "selected" : ""}>${v}</option>`).join("")}</select></label>` : "") +
    `<span class="muted small" id=f-count></span>`;
  const rows = D.its.filter(i => (showRej || verdict(i) !== "reject") && (maxVac === "all" || i.vacation_days <= +maxVac));
  const key = { price: i => i.price_per_person, leave: i => i.legs[0].depart, vac: i => i.vacation_days ?? 99, days: i => i.trip_days ?? 0,
    stops: i => i.legs.reduce((a, l) => a + (l.stops || 0), 0), verdict: i => ["top", "shortlist", "consider", "", "reject"].indexOf(verdict(i)) };
  rows.sort((a, b) => { const x = key[sortKey](a), y = key[sortKey](b); return (x < y ? -1 : x > y ? 1 : 0) * sortDir || a.price_per_person - b.price_per_person; });
  const th = (k, t, c = "") => `<th scope=col class="${c}"><button data-k=${k}>${t}${sortKey === k ? (sortDir > 0 ? " ▲" : " ▼") : ""}</button></th>`;
  $("#list").innerHTML = `<thead><tr>${HAS_RV ? th("verdict", "Verdict") : ""}${th("leave", "Leave")}${multi ? "<th scope=col>Home</th>" : ""}
    ${multi ? th("days", "Days", "num") + th("vac", "Vac.", "num") : ""}${th("price", `${esc(CUR)} pp`, "num")}<th scope=col class=num>Total</th>
    ${th("stops", "Flights")}<th scope=col>Bag</th><th scope=col>Notes</th><th scope=col>Open</th></tr></thead><tbody>` +
    rows.map(i => `<tr class="${verdict(i) === "reject" ? "rej" : ""} ${verdict(i) === "top" ? "is-top" : ""}">
      ${HAS_RV ? `<td>${vtag(verdict(i))}</td>` : ""}<td>${day(i.legs[0].depart)} ${tm(i.legs[0].depart)}</td>
      ${multi ? `<td>${i.home ? day(i.home) + " " + tm(i.home) : ""}</td><td class=num>${i.trip_days ?? ""}</td><td class=num>${i.vacation_days ?? ""}</td>` : ""}
      <td class=num><b>${money(i.price_per_person)}</b></td><td class="num muted">${money(i.price_total)}</td>
      <td class=small>${i.legs.map(l => `${esc(l.from)}→${esc(l.to)} ${tm(l.depart)}–${tm(l.arrive)} · ${l.stops === 0 ? "nonstop" : esc(l.via || l.stops + " stops")} · ${esc(l.airline)}`).join("<br>")}</td>
      <td class=small>${esc(i.bags_included)}</td>
      <td class=small>${esc((RV[i.id] || {}).summary || "")}${(i.flags || []).concat(i.notes || []).map(f => `<div class=warn>⚠ ${esc(f)}</div>`).join("")}</td>
      <td class=small><a href="${esc(i.google_url)}" target=_blank rel=noopener>Google</a><br><a href="${esc(i.momondo_url)}" target=_blank rel=noopener>momondo</a></td></tr>`).join("") + "</tbody>";
  $("#f-count").textContent = `${rows.length} of ${D.its.length} options`;
  document.querySelectorAll("#list th button").forEach(b => b.onclick = () => { const k = b.dataset.k; sortDir = sortKey === k ? -sortDir : 1; sortKey = k; listTable(); });
  const r = $("#f-rej"); if (r) r.onchange = () => { showRej = r.checked; listTable(); };
  const v = $("#f-vac"); if (v) v.onchange = () => { maxVac = v.value; listTable(); };
}

function notes() {
  $("#notes").innerHTML = `<p><b>Prices</b> are Google Flights quotes per person, for all ${ADULTS} traveller${ADULTS > 1 ? "s" : ""} on one booking.
    Options with more than one flight are priced as <b>one combined ticket</b> (multi-city / open-jaw), which is usually cheaper than separate one-ways.
    Seats at that fare aren't guaranteed and prices move: re-check before you book. The <i>momondo</i> link opens the same flights on momondo,
    which also shows fare class (e.g. "Economy Basic") and whether a checked bag is included.</p>
    <p><b>Checked bags:</b> Google Flights doesn't confirm that a bag is included. "likely" means full-service carriers; basic fares may still leave it out.</p>
    <p><b>Vacation days use the Swedish work calendar:</b> Monday–Friday that isn't a röd dag or a de facto day off (midsommarafton, julafton, nyårsafton).
    Leaving home on a workday at ${esc(R.evening_cutoff || "17:00")} or later doesn't cost that day; landing home on a workday does.
    Klämdagar are ${R.bridge_days_off ? "counted as free" : "<b>not</b> assumed free"}. Times are local at each airport.</p>
    ${D.criteria && D.criteria.length ? `<p><b>Expert review criteria:</b> ${D.criteria.map(esc).join(" · ")}</p>` : ""}
    <p class=small>Searched ${esc(D.searched[0])} – ${esc(D.searched[1])}. Built ${esc(D.built)} by Travel Agent^2.</p>`;
}

header();
if ($("#top")) { hero(); shortCards(); scatter(); sweepChart(); listTable(); notes(); }
$("#calwrap").innerHTML = calTable(D.short);
const cn = $("#calnote");
if (cn) cn.textContent = `Prices per person in ${CUR} for ${ADULTS} traveller${ADULTS > 1 ? "s" : ""} on one ticket, from Google Flights. Red = day off in Sweden. Re-check before booking.`;
"""

if __name__ == "__main__":
    main()
