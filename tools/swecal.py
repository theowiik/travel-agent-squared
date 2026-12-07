#!/usr/bin/env python3
"""Swedish work calendar: public holidays, de facto days off, bridge days, and vacation-day counting.

Travel Agent^2 assumes the travellers work in Sweden. A vacation day (semesterdag) is a day you would
otherwise work: Monday-Friday that is not a public holiday (röd dag) and not a de facto day off.

  python3 tools/swecal.py holidays 2027
  python3 tools/swecal.py windows --start 2027-04-01 --end 2027-05-31 --min-len 14 --max-len 16 --max-vac 9
  python3 tools/swecal.py windows ... --evening-departure --json > runs/<RUN>/windows.json

Rules:
  * Röda dagar: nyårsdagen, trettondedag jul, långfredagen, annandag påsk, första maj, Kristi himmelsfärd,
    nationaldagen, juldagen, annandag jul (påskdagen, pingstdagen, midsommardagen and alla helgons dag
    are always on a weekend).
  * De facto days off for most employees: midsommarafton, julafton, nyårsafton.
  * Klämdagar (bridge days: a workday between a day off and a weekend) are flagged but NOT assumed free,
    unless bridge_days_off=True.
  * The departure day counts as a vacation day if it's a workday, unless the flight from home leaves at
    or after the evening cut-off (default 17:00, after work).
  * The day you land back home counts if it's a workday.

Importable: day_info(), vacation_days(), days_off_between().
"""
import argparse
import datetime as dt
import json
from functools import lru_cache

D = dt.timedelta


def easter(year):
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    return dt.date(year, (h + l - 7 * m + 114) // 31, (h + l - 7 * m + 114) % 31 + 1)


@lru_cache(maxsize=None)
def holidays(year):
    """{date: (name, kind)} with kind 'holiday' (röd dag) or 'defacto' (day off in practice)."""
    e = easter(year)
    h = {
        dt.date(year, 1, 1): "Nyårsdagen", dt.date(year, 1, 6): "Trettondedag jul",
        e - D(2): "Långfredagen", e: "Påskdagen", e + D(1): "Annandag påsk",
        dt.date(year, 5, 1): "Första maj", e + D(39): "Kristi himmelsfärdsdag", e + D(49): "Pingstdagen",
        dt.date(year, 6, 6): "Sveriges nationaldag",
        dt.date(year, 12, 25): "Juldagen", dt.date(year, 12, 26): "Annandag jul",
    }
    out = {d: (n, "holiday") for d, n in h.items()}
    midsummer_eve = next(dt.date(year, 6, d) for d in range(19, 26) if dt.date(year, 6, d).weekday() == 4)
    out[midsummer_eve] = ("Midsommarafton", "defacto")
    out[midsummer_eve + D(1)] = ("Midsommardagen", "holiday")
    all_saints = next(dt.date(year, 10, 31) + D(i) for i in range(7) if (dt.date(year, 10, 31) + D(i)).weekday() == 5)
    out[all_saints] = ("Alla helgons dag", "holiday")
    out[dt.date(year, 12, 24)] = ("Julafton", "defacto")
    out[dt.date(year, 12, 31)] = ("Nyårsafton", "defacto")
    return out


def _off(d):
    return d.weekday() >= 5 or d in holidays(d.year)


def _weekday_off(d):
    return d.weekday() < 5 and d in holidays(d.year)


def _is_bridge(d):
    """A lone workday squeezed between a weekday off and the weekend (e.g. the Friday after Ascension)."""
    p, n = d - D(1), d + D(1)
    return (_weekday_off(p) and n.weekday() == 5) or (_weekday_off(n) and p.weekday() == 6)


def day_info(d):
    """{'date', 'dow', 'off', 'kind', 'name'}: kind is weekend, holiday, defacto, bridge or workday."""
    name, kind = holidays(d.year).get(d, (None, None))
    if kind is None:
        if d.weekday() >= 5:
            kind = "weekend"
        elif _is_bridge(d):
            kind, name = "bridge", "Klämdag"
        else:
            kind = "workday"
    return {"date": d.isoformat(), "dow": d.strftime("%a"), "off": kind in ("weekend", "holiday", "defacto"),
            "kind": kind, "name": name}


def vacation_days(depart, arrive_home, evening_cutoff="17:00", bridge_days_off=False):
    """Count vacation days for a trip.

    depart / arrive_home: date or datetime (local). If depart is a datetime at or after evening_cutoff,
    a workday departure day is free. Returns (count, [dates counted], [free days off inside the trip])."""
    d0 = depart.date() if isinstance(depart, dt.datetime) else depart
    d1 = arrive_home.date() if isinstance(arrive_home, dt.datetime) else arrive_home
    cut = dt.time.fromisoformat(evening_cutoff) if evening_cutoff else None
    evening = isinstance(depart, dt.datetime) and cut is not None and depart.time() >= cut
    counted, saved = [], []
    d = d0
    while d <= d1:
        info = day_info(d)
        work = not info["off"] and not (info["kind"] == "bridge" and bridge_days_off)
        if work and not (d == d0 and evening):
            counted.append(d)
        elif info["kind"] in ("holiday", "defacto") and d.weekday() < 5:
            saved.append(d)
        d += D(1)
    return len(counted), counted, saved


def days_off_between(a, b):
    """Every non-weekend day off and bridge day from a to b (dates), for labelling calendars."""
    out, d = [], a
    while d <= b:
        i = day_info(d)
        if i["kind"] in ("holiday", "defacto", "bridge"):
            out.append(i)
        d += D(1)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("holidays", help="list days off and bridge days in a year")
    h.add_argument("year", type=int)
    w = sub.add_parser("windows", help="enumerate trip windows and the vacation days they use")
    w.add_argument("--start", required=True, help="first departure date (YYYY-MM-DD)")
    w.add_argument("--end", required=True, help="last departure date (YYYY-MM-DD)")
    w.add_argument("--min-len", type=int, required=True, help="trip days, leave-home to land-home inclusive")
    w.add_argument("--max-len", type=int, required=True)
    w.add_argument("--max-vac", type=int, default=99)
    w.add_argument("--evening-departure", action="store_true", help="assume the flight home leaves after the cut-off")
    w.add_argument("--bridge-days-off", action="store_true")
    w.add_argument("--json", action="store_true")
    a = ap.parse_args()

    if a.cmd == "holidays":
        rows = days_off_between(dt.date(a.year, 1, 1), dt.date(a.year, 12, 31))
        for r in rows:
            print(f"{r['date']} {r['dow']}  {r['kind']:<8} {r['name']}")
        return

    start, end = dt.date.fromisoformat(a.start), dt.date.fromisoformat(a.end)
    rows = []
    d = start
    while d <= end:
        for n in range(a.min_len, a.max_len + 1):
            home = d + D(n - 1)
            dep = dt.datetime.combine(d, dt.time(18)) if a.evening_departure else d
            v, _, saved = vacation_days(dep, home, bridge_days_off=a.bridge_days_off)
            if v <= a.max_vac:
                rows.append({"leave": d.isoformat(), "leave_dow": d.strftime("%a"), "home": home.isoformat(),
                             "home_dow": home.strftime("%a"), "trip_days": n, "vacation_days": v,
                             "days_off_inside": [f"{x.isoformat()} {day_info(x)['name']}" for x in saved]})
        d += D(1)
    if a.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
    else:
        print(f"{'leave':<16}{'home':<16}{'days':>5}{'vac':>5}  days off inside")
        for r in sorted(rows, key=lambda r: (r["vacation_days"], r["leave"])):
            print(f"{r['leave']} {r['leave_dow']:<5}{r['home']} {r['home_dow']:<5}{r['trip_days']:>5}{r['vacation_days']:>5}  "
                  + ", ".join(r["days_off_inside"]))


if __name__ == "__main__":
    main()
