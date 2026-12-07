#!/usr/bin/env python3
"""Write RUN/dossier.md: every itinerary as plain, readable facts, for the agent's expert review.

  python3 tools/dossier.py runs/<RUN>

Facts only, no judgement: times with weekdays, stops, connection airports and waits, carriers, CO2,
Swedish vacation days, how home-coming lines up with the work week, and price per person relative to
the cheapest option with the same number of vacation days. Grouped by travel dates.
"""
import datetime as dt
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import swecal  # noqa: E402


def wd(iso):
    if not iso:
        return "?"
    d = dt.datetime.fromisoformat(iso) if "T" in iso else dt.date.fromisoformat(iso)
    s = d.strftime("%a %d %b")
    return s + (d.strftime(" %H:%M") if isinstance(d, dt.datetime) else "")


def hm(m):
    return f"{m // 60}h{m % 60:02d}" if m is not None else "?"


def main():
    run = Path(sys.argv[1])
    req = json.loads((run / "request.json").read_text()) if (run / "request.json").exists() else {}
    its = json.loads((run / "itineraries.json").read_text())
    place = req.get("places", {})
    name = lambda c: f"{c} ({place[c]})" if c in place else c
    cur = req.get("currency") or (its[0]["currency"] if its else "")
    best_by_vac = {}
    for i in its:
        k = i.get("vacation_days")
        if i["price_per_person"] and (k not in best_by_vac or i["price_per_person"] < best_by_vac[k]):
            best_by_vac[k] = i["price_per_person"]
    groups = defaultdict(list)
    for i in its:
        groups[tuple(l["depart"][:10] for l in i["legs"])].append(i)

    out = [f"# Dossier: {req.get('title', run.name)}", "",
           f"{len(its)} itineraries, {req.get('adults', '?')} adults, prices in {cur}. "
           "Times are local at each airport. Vacation days follow the Swedish work calendar "
           f"(evening cut-off {req.get('evening_cutoff', '17:00')}). Facts only: judge them against the request.", "",
           "## The request (from the chat)", "", req.get("asked", "(not recorded)"), ""]
    for key in sorted(groups):
        rs = sorted(groups[key], key=lambda i: i["price_per_person"] or 1e12)
        out.append(f"## {' / '.join(wd(d) for d in key)}  ({len(rs)} options, from {rs[0]['price_per_person']:,} pp)")
        for i in rs:
            v = i.get("vacation_days")
            delta = i["price_per_person"] - best_by_vac.get(v, i["price_per_person"])
            out.append(f"### {i['id']}: {i['price_per_person']:,} {cur} pp ({i['price_total']:,} total)"
                       + (f", +{delta:,} vs cheapest with {v} vacation days" if delta else
                          f", cheapest with {v} vacation days" if v is not None else ""))
            for l in i["legs"]:
                conn = "nonstop" if l["stops"] == 0 else f"{l['stops']} stop(s) via {l['via'] or '?'}" + \
                       (f", wait {hm(l['layover_min'])}" if l["layover_min"] is not None else "")
                out.append(f"- {name(l['from'])} {wd(l['depart'])} → {name(l['to'])} {wd(l['arrive'])}: "
                           f"{l['airline']}, {hm(l['duration_min'])}, {conn}"
                           + (f", {l['co2_kg']:,} kg CO2 ({l['co2_vs_typical_pct']:+d}% vs typical)" if l["co2_kg"] else ""))
            for s in i.get("stays", []):
                out.append(f"- Stay: {s['nights']} nights from {name(s['at'])}"
                           + (f" until leaving {name(s['leave_from'])} (getting there is separate)" if s["separate_transport"] else ""))
            if v is not None:
                home = dt.datetime.fromisoformat(i["home"])
                nxt = swecal.day_info(home.date() + dt.timedelta(days=1))
                out.append(f"- Trip: {i['trip_days']} days, {v} vacation days"
                           + (f" (saved by {', '.join(i['days_off_used'])})" if i["days_off_used"] else "")
                           + ("; leaves after work" if i.get("departs_after_work") else "")
                           + f"; home {wd(i['home'])}, next day is a {'workday' if not nxt['off'] else nxt['kind']}")
            out.append(f"- Bags: {i['bags_included']} ({i['bags_note']})")
            if i["flags"] or i["notes"]:
                out.append("- Flags: " + "; ".join(i["flags"] + i["notes"]))
            out.append("")
    (run / "dossier.md").write_text("\n".join(out))
    print(f"wrote {run / 'dossier.md'}: {len(its)} itineraries in {len(groups)} date groups")


if __name__ == "__main__":
    main()
