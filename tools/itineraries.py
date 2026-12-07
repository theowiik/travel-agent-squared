#!/usr/bin/env python3
"""Turn raw search results into priced, comparable itineraries. Stdlib only.

  python3 tools/itineraries.py runs/<RUN>                       # reads RUN/flights*.jsonl
  python3 tools/itineraries.py runs/<RUN> --in RUN/a.jsonl ...  # or name the inputs

Reads RUN/request.json (written by the agent from the chat) for: adults, currency, home airports,
evening_cutoff, bridge_days_off. Writes RUN/itineraries.json and prints a summary.

One itinerary per bookable combination:
  * one-way search            -> each card is a 1-leg itinerary
  * multi-city / round trip   -> each expanded outbound card x each of its return_options is a 2-leg
                                 itinerary priced as ONE ticket. Unexpanded cards only carry a "from"
                                 price and are counted, not turned into itineraries.
Vacation days use the Swedish work calendar (tools/swecal.py).
"""
import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import swecal  # noqa: E402

FULL_SERVICE = re.compile(
    r"etihad|qatar|emirates|turkish|finnair|klm|air france|lufthansa|swiss|austrian|brussels|scandinavian|sas\b|"
    r"singapore|cathay|korean air|asiana|thai|japan airlines|ana\b|all nippon|british airways|iberia|"
    r"american|delta|united|air canada|qantas|eva air|china airlines|garuda|malaysia|vietnam airlines|"
    r"lot\b|tap\b|aegean|ethiopian|saudia|oman air|air india|air china|china eastern|china southern", re.I)
LOW_COST = re.compile(
    r"jetstar|scoot|airasia|norwegian|lion air|batik|citilink|vietjet|t'way|jeju air|jin air|air busan|"
    r"pegasus|wizz|ryanair|easyjet|air premia|flydubai|air arabia|indigo|cebu|peach|zipair|vueling|"
    r"transavia|eurowings|volotea|play\b|spirit|frontier|flyadeal|akasa|spicejet", re.I)


def to_dt(base, s):
    """'10:50 AM+1' relative to the leg's departure date -> naive local datetime."""
    m = re.match(r"\s*(\d{1,2}):(\d{2})\s*([AP]M)(?:\+(\d+))?", (s or "").replace(" ", " ").replace("\xa0", " "))
    if not m:
        return None
    h = int(m.group(1)) % 12 + (12 if m.group(3) == "PM" else 0)
    return dt.datetime.combine(base + dt.timedelta(days=int(m.group(4) or 0)), dt.time(h, int(m.group(2))))


def emissions(raw):
    kg = re.search(r"([\d,]+)\s*kg CO2e", raw or "")
    pct = re.search(r"([+-]\d+)% emissions", raw or "")
    return (int(kg.group(1).replace(",", "")) if kg else None), (int(pct.group(1)) if pct else 0 if kg else None)


def bag_status(airline_names):
    names = ", ".join(airline_names)
    if LOW_COST.search(names):
        return "unknown", "low-cost carrier involved"
    if all(FULL_SERVICE.search(n) for n in airline_names if n):
        return "likely", "full-service carriers; basic fares may still exclude the bag"
    return "unknown", "carrier not known as full-service"


def leg_of(card, leg_spec):
    d = dt.date.fromisoformat(leg_spec["date"])
    dep, arr = to_dt(d, card.get("depart_time")), to_dt(d, card.get("arrive_time"))
    kg, pct = emissions(card.get("raw"))
    return {
        "from": leg_spec["from"], "to": leg_spec["to"],
        "depart": dep.isoformat(timespec="minutes") if dep else None,
        "arrive": arr.isoformat(timespec="minutes") if arr else None,
        "airline": card.get("airline"), "stops": card.get("stops"), "via": card.get("via") or "",
        "layover_min": card.get("layover_min"), "duration_min": card.get("duration_min"),
        "co2_kg": kg, "co2_vs_typical_pct": pct,
    }


def flags_of(legs):
    out = []
    for l in legs:
        tag = f"{l['from']}→{l['to']}"
        if (l["duration_min"] or 0) > 30 * 60:
            out.append(f"{tag}: over 30 h")
        if (l["stops"] or 0) >= 2:
            out.append(f"{tag}: {l['stops']} stops")
        if l["layover_min"] is not None and l["layover_min"] < 75:
            out.append(f"{tag}: tight connection ({l['layover_min']} min)")
        if (l["layover_min"] or 0) > 6 * 60:
            out.append(f"{tag}: long layover ({l['layover_min'] // 60} h {l['layover_min'] % 60} min)")
        if l["depart"] and int(l["depart"][11:13]) < 6:
            out.append(f"{tag}: departs {l['depart'][11:]}")
    return out


def momondo_url(legs, adults):
    segs = "".join(f"/{l['from']}-{l['to']}/{l['depart'][:10]}" for l in legs if l["depart"])
    return f"https://www.momondo.se/flight-search{segs}/{adults}adults?sort=price_a"


def build(card, legs_cards, req):
    adults = card.get("adults") or req.get("adults", 1)
    legs = [leg_of(c, spec) for c, spec in zip(legs_cards, card["legs"])]
    price = legs_cards[-1].get("price_total") or card.get("price_total")
    home = set(req.get("home") or [legs[0]["from"]])
    first, last = legs[0], legs[-1]
    notes = []
    if last["to"] not in home and len(legs) > 1:
        notes.append(f"ends at {last['to']}, not at home: add the ground trip home")
    stays = []
    for a, b in zip(legs, legs[1:]):
        if a["arrive"] and b["depart"]:
            nights = (dt.date.fromisoformat(b["depart"][:10]) - dt.date.fromisoformat(a["arrive"][:10])).days
            stays.append({"at": a["to"], "leave_from": b["from"], "from": a["arrive"], "to": b["depart"],
                          "nights": nights, "separate_transport": a["to"] != b["from"]})
    trip = {}
    if first["depart"] and last["arrive"]:
        dep, arr = dt.datetime.fromisoformat(first["depart"]), dt.datetime.fromisoformat(last["arrive"])
        home_date = arr.date() if len(legs) > 1 else None
        if home_date:
            v, counted, saved = swecal.vacation_days(dep, home_date, req.get("evening_cutoff", "17:00"),
                                                     req.get("bridge_days_off", False))
            trip = {"leave_home": dep.isoformat(timespec="minutes"), "home": arr.isoformat(timespec="minutes"),
                    "trip_days": (home_date - dep.date()).days + 1, "vacation_days": v,
                    "vacation_dates": [d.isoformat() for d in counted],
                    "days_off_used": [f"{d.isoformat()} {swecal.day_info(d)['name']}" for d in saved],
                    "departs_after_work": dep.date().weekday() < 5 and not swecal.day_info(dep.date())["off"]
                                          and dep.time() >= dt.time.fromisoformat(req.get("evening_cutoff", "17:00")),
                    "home_next_day_is_workday": not swecal.day_info(home_date + dt.timedelta(days=1))["off"]}
    airlines = sorted({a.strip() for l in legs for a in re.split(r",|\n", l["airline"] or "") if a.strip()})
    bags, bag_note = bag_status(airlines)
    sig = json.dumps([[l["from"], l["to"], l["depart"], l["arrive"], l["airline"]] for l in legs] + [price])
    return {
        "id": "", "_sig": sig, "searched_at": card.get("searched_at"),
        "pricing_basis": "one_ticket" if len(legs) > 1 else "one_way",
        "currency": card.get("currency") or req.get("currency"), "adults": adults,
        "price_total": price, "price_per_person": round(price / adults) if price else None,
        "legs": legs, "stays": stays, **trip, "airlines": airlines,
        "bags_requested": card.get("checked_bags_requested"), "bags_included": bags, "bags_note": bag_note,
        "flags": flags_of(legs), "notes": notes,
        "google_url": card.get("url"), "momondo_url": momondo_url(legs, adults),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run")
    ap.add_argument("--in", dest="inputs", nargs="*", help="JSONL files (default: RUN/flights*.jsonl)")
    a = ap.parse_args()
    run = Path(a.run)
    req = json.loads((run / "request.json").read_text()) if (run / "request.json").exists() else {}
    files = [Path(p) for p in a.inputs] if a.inputs else sorted(run.glob("flights*.jsonl"))
    if not files:
        sys.exit(f"no input: put multi-city/one-way results in {run}/flights*.jsonl or pass --in")
    stats = {"files": [str(f) for f in files], "cards": 0, "no_result_searches": 0,
             "unexpanded_multicity_cards": 0, "itineraries": 0, "duplicates": 0}
    out, seen = [], set()
    for f in files:
        for line in f.read_text().splitlines():
            if not line.strip():
                continue
            card = json.loads(line)
            if card.get("no_results"):
                stats["no_result_searches"] += 1
                continue
            stats["cards"] += 1
            if len(card["legs"]) == 1:
                combos = [[card]]
            elif card.get("return_options") and len(card["legs"]) == 2:
                combos = [[card, r] for r in card["return_options"]]
            else:
                stats["unexpanded_multicity_cards"] += 1
                continue
            for c in combos:
                it = build(card, c, req)
                if it["_sig"] in seen:
                    stats["duplicates"] += 1
                    continue
                seen.add(it["_sig"])
                out.append(it)
    out.sort(key=lambda i: (i["legs"][0]["depart"] or "", i["legs"][-1]["depart"] or "", i["price_total"] or 1e12))
    for it in out:
        h = hashlib.sha1(it.pop("_sig").encode()).hexdigest()[:4]
        it["id"] = f"{it['legs'][0]['depart'][5:10].replace('-', '')}" + \
                   (f"-{it['legs'][-1]['depart'][5:10].replace('-', '')}" if len(it["legs"]) > 1 else "") + f"-{h}"
    stats["itineraries"] = len(out)
    (run / "itineraries.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
