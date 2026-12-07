#!/usr/bin/env python3
"""Enumerate candidate trip windows and count Swedish vacation days used.

Usage:
    python3 vacation_days.py --start 2027-06-01 --end 2027-08-31   # table of candidate windows
    python3 vacation_days.py --start 2027-06-01 --end 2027-08-31 --json > windows.json

Rules:
  * Trip = departure date from home .. arrival date back home (inclusive), --min-len..--max-len days.
  * A vacation day is a Mon-Fri that is not a Swedish public holiday (röd dag)
    and falls inside the trip.
  * Departure day counts as a vacation day if it is a workday, unless the home
    departure is >= 17:00 (pass --evening-departure to model that).
  * Arrival day back home counts as a vacation day if it is a workday.
  * Bridge days (klämdagar) are NOT assumed free.
"""
import argparse
import datetime as dt
import json


def easter(year: int) -> dt.date:
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return dt.date(year, month, day)


def swedish_holidays(year: int) -> dict:
    e = easter(year)
    hol = {
        dt.date(year, 1, 1): "Nyårsdagen",
        dt.date(year, 1, 6): "Trettondedag jul",
        e - dt.timedelta(days=2): "Långfredagen",
        e + dt.timedelta(days=1): "Annandag påsk",
        dt.date(year, 5, 1): "Första maj",
        e + dt.timedelta(days=39): "Kristi himmelsfärdsdag",
        dt.date(year, 6, 6): "Sveriges nationaldag",
        dt.date(year, 12, 25): "Juldagen",
        dt.date(year, 12, 26): "Annandag jul",
    }
    # Midsommarafton (Fri between 19-25 June) is a de-facto day off.
    for d in range(19, 26):
        x = dt.date(year, 6, d)
        if x.weekday() == 4:
            hol[x] = "Midsommarafton (de facto)"
    return hol


def vacation_days(dep: dt.date, ret: dt.date, hol: dict, evening_departure=False) -> int:
    n = 0
    d = dep
    while d <= ret:
        workday = d.weekday() < 5 and d not in hol
        if workday and not (d == dep and evening_departure):
            n += 1
        d += dt.timedelta(days=1)
    return n


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--start", required=True, help="first departure date to consider (YYYY-MM-DD)")
    p.add_argument("--end", required=True, help="last departure date to consider (YYYY-MM-DD)")
    p.add_argument("--min-len", type=int, default=15)
    p.add_argument("--max-len", type=int, default=17)
    p.add_argument("--max-vac", type=int, default=10)
    p.add_argument("--evening-departure", action="store_true")
    p.add_argument("--json", action="store_true")
    a = p.parse_args()

    start = dt.date.fromisoformat(a.start)
    end = dt.date.fromisoformat(a.end)
    hol = {}
    for y in {start.year, end.year}:
        hol.update(swedish_holidays(y))

    rows = []
    d = start
    while d <= end:
        for length in range(a.min_len, a.max_len + 1):
            ret = d + dt.timedelta(days=length - 1)
            v = vacation_days(d, ret, hol, a.evening_departure)
            if v <= a.max_vac:
                rows.append({
                    "depart_home": d.isoformat(),
                    "depart_dow": d.strftime("%a"),
                    "arrive_home": ret.isoformat(),
                    "arrive_dow": ret.strftime("%a"),
                    "trip_days": length,
                    "vacation_days": v,
                    "holidays_inside": [f"{h.isoformat()} {n}" for h, n in sorted(hol.items()) if d <= h <= ret],
                })
        d += dt.timedelta(days=1)

    if a.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
    else:
        print(f"{'depart':<16}{'arrive home':<16}{'days':>5}{'vac':>5}  holidays")
        for r in rows:
            print(f"{r['depart_home']} {r['depart_dow']:<5}{r['arrive_home']} {r['arrive_dow']:<5}"
                  f"{r['trip_days']:>5}{r['vacation_days']:>5}  {', '.join(r['holidays_inside'])}")


if __name__ == "__main__":
    main()
