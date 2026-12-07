#!/usr/bin/env python3
"""Google Flights search (one-way / multi-city) via fast-flights URL + headless Chromium.

fast-flights only builds the `tfs` URL; its own parser fails because Google loads
results asynchronously. Playwright renders the page and we read the result cards.

Normally run through the tools/search wrapper in the repo root (it handles Docker / a local venv):
  tools/search --leg 2027-03-01:ARN:NRT --leg 2027-03-15:BKK:ARN --adults 2 --bags 1 --out runs/x/flights.jsonl
  tools/search --leg 2027-03-01..2027-03-14:ARN:NRT --out runs/x/sweep.jsonl     # one-way date sweep

Each --leg is DATE:FROM:TO. One leg = one-way, two or more = multi-city.
For a single one-way leg, DATE may be a range FIRST..LAST: every date in it is searched in turn
(a price-by-date sweep).
Output: one JSON object per result card (JSON Lines) on stdout, or appended to --out.

For multi-city, Google's first page lists OUTBOUND options with the cheapest
"for entire trip" price. The return leg is chosen on a later page, so its details are not included.
"""
import argparse
import datetime as dt
import json
import re
import sys
import time
import urllib.parse

from fast_flights import FlightQuery, Passengers, create_query
from playwright.sync_api import sync_playwright

# Google EU consent cookie (accepts the cookie wall).
SOCS = "CAESEwgDEgk0ODE3Nzk3MjQaAmVuIAEaBgiA_LyaBg"


def build_url(legs, adults, bags, currency):
    q = create_query(
        flights=[FlightQuery(date=d, from_airport=a, to_airport=b) for d, a, b in legs],
        trip="one-way" if len(legs) == 1 else "multi-city",
        seat="economy",
        passengers=Passengers(adults=adults),
        currency=currency,
        language="en",
        checked_bags=bags,
    )
    return "https://www.google.com/travel/flights?" + urllib.parse.urlencode(q.params())


# A price line on a result card: "SEK 11,425", "€1,234", "$980", "US$980", "₩1,234,000".
PRICE_RE = re.compile(r"^(?:[A-Z]{1,3}\s?[$€£¥₩₹]?|[$€£¥₩₹])\s?(\d[\d,.\u00a0\u202f]*)$")


def price_of(line):
    m = PRICE_RE.match(line.strip())
    return int(re.sub(r"\D", "", m.group(1))) if m else None


def card_texts(pg):
    out = []
    for li in pg.query_selector_all("ul li"):
        try:
            t = li.inner_text()
        except Exception:
            continue
        # a result card starts with a departure time and has a price line
        # (one-way cards don't say "one way"; multi-city ones say "entire trip")
        if re.match(r"\s*\d{1,2}:\d{2}\s?[AP]M", t) and any(price_of(x) for x in t.split("\n")):
            out.append(t)
    return out


def grab(pg, url, wait_s=30, attempts=4):
    for attempt in range(attempts):
        pg.goto(url, wait_until="domcontentloaded")
        for _ in range(wait_s):
            time.sleep(1)
            if pg.query_selector("text=Oops, something went wrong"):
                break
            if "/sgsync" in pg.url:  # Google sometimes bounces through a sync page: just reload
                break
            if "consent.google" in pg.url:
                raise RuntimeError("Hit consent page; SOCS cookie not accepted")
            if card_texts(pg):
                time.sleep(2)
                return card_texts(pg), attempt + 1
            if pg.query_selector("text=No results returned"):
                return [], attempt + 1
        time.sleep(3 + attempt * 3)
    return [], attempts


def expand_return(pg, url, idx, wait_s=30):
    """Click outbound card #idx and read the return-leg options on the next page."""
    pg.goto(url, wait_until="domcontentloaded")
    for _ in range(wait_s):
        time.sleep(1)
        if card_texts(pg):
            break
    time.sleep(2)
    lis = [li for li in pg.query_selector_all("ul li")
           if re.search(r"entire trip", li.inner_text() or "")
           and any(price_of(x) for x in (li.inner_text() or "").split("\n"))]
    if idx >= len(lis):
        return []
    first_outbound = lis[0].inner_text()
    lis[idx].click()
    for _ in range(wait_s):
        time.sleep(1)
        cards = card_texts(pg)
        if cards and cards[0] != first_outbound:
            time.sleep(2)
            return [parse_card(c) for c in card_texts(pg)]
    return []


def parse_card(text):
    L = [x.strip() for x in text.split("\n") if x.strip() and x.strip() != "–"]
    price = next((p for p in map(price_of, L) if p), None)
    stops_txt = next((x for x in L if re.fullmatch(r"(Nonstop|\d+ stops?)", x)), "")
    stops = 0 if stops_txt == "Nonstop" else int(stops_txt.split()[0]) if stops_txt else None
    dur = next((x for x in L if re.fullmatch(r"(\d+ hr)?\s?(\d+ min)?", x) and x), "")
    m = re.match(r"(?:(\d+) hr)?\s?(?:(\d+) min)?", dur)
    dur_min = (int(m.group(1) or 0) * 60 + int(m.group(2) or 0)) if dur else None
    # Stop line is either "SIN, HEL" (2+ stops) or "2 hr 15 min AUH" (1 stop: layover + airport).
    # The via line comes right after the stops line; searching the whole card would match an airline
    # name that looks like an IATA code (e.g. "KLM").
    si = next((i for i, x in enumerate(L) if re.fullmatch(r"(Nonstop|\d+ stops?)", x)), None)
    cand = L[si + 1] if si is not None and si + 1 < len(L) else ""
    via_line = cand if re.fullmatch(r"(?:(?:\d+ hr)?\s?(?:\d+ min)?\s)?[A-Z]{3}(, [A-Z]{3})*", cand) else ""
    via = ",".join(re.findall(r"[A-Z]{3}", via_line))
    lm = re.match(r"(?:(\d+) hr)?\s?(?:(\d+) min)?\s[A-Z]{3}$", via_line)
    layover_min = (int(lm.group(1) or 0) * 60 + int(lm.group(2) or 0)) if lm and (lm.group(1) or lm.group(2)) else None
    return {
        "price_total": price,
        "depart_time": L[0] if L else None,
        "arrive_time": L[1] if len(L) > 1 else None,
        "airline": re.split(r"Operated by", L[2])[0].strip() if len(L) > 2 else None,
        "duration_text": dur,
        "duration_min": dur_min,
        "stops": stops,
        "via": via,
        "layover_min": layover_min,
        "route": next((x for x in L if re.fullmatch(r"[A-Z]{3}–[A-Z]{3}", x)), None),
        "raw": text,
    }


def expand_dates(spec):
    if ".." not in spec:
        return [spec]
    a, b = (dt.date.fromisoformat(x) for x in spec.split(".."))
    return [(a + dt.timedelta(days=i)).isoformat() for i in range((b - a).days + 1)]


def search(pg, legs, a):
    url = build_url(legs, a.adults, a.bags, a.currency)
    cards, tries = grab(pg, url)
    returns = {}
    if len(legs) > 1 and a.expand:
        for i in range(min(a.expand, len(cards))):
            returns[i] = expand_return(pg, url, i)
    searched_at = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    base = {"searched_at": searched_at, "tool": "gflights-playwright",
            "trip": "one-way" if len(legs) == 1 else "multi-city",
            "legs": [{"date": d, "from": f, "to": t} for d, f, t in legs],
            "adults": a.adults, "checked_bags_requested": a.bags, "currency": a.currency,
            "url": url, "attempts": tries}
    rows = []
    for i, c in enumerate(cards):
        r = parse_card(c)
        r.update(base)
        r["price_per_person"] = round(r["price_total"] / a.adults) if r["price_total"] else None
        r["rank"] = i
        if i in returns:
            r["return_options"] = returns[i]
        rows.append(r)
    return rows or [dict(base, no_results=True)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--leg", action="append", required=True,
                    help="DATE:FROM:TO, repeatable. One-way only: DATE may be FIRST..LAST to sweep dates")
    ap.add_argument("--adults", type=int, default=1)
    ap.add_argument("--bags", type=int, default=0, help="checked bags per person")
    ap.add_argument("--currency", default="EUR")
    ap.add_argument("--out", help="append JSON Lines here instead of stdout")
    ap.add_argument("--pause", type=float, default=3.0, help="seconds between searches")
    ap.add_argument("--expand", type=int, default=0,
                    help="multi-city: click the first N outbound cards and record return-leg options")
    a = ap.parse_args()
    raw = [l.split(":") for l in a.leg]
    if any(len(x) != 3 for x in raw):
        ap.error("each --leg must be DATE:FROM:TO")
    if len(raw) > 1 and any(".." in x[0] for x in raw):
        ap.error("date ranges (FIRST..LAST) only work with a single one-way --leg")
    searches = [[(d, raw[0][1], raw[0][2])] for d in expand_dates(raw[0][0])] if len(raw) == 1 else [[tuple(x) for x in raw]]

    fh = open(a.out, "a") if a.out else sys.stdout
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(locale="en-US", viewport={"width": 1400, "height": 2400})
        ctx.add_cookies([{"name": "SOCS", "value": SOCS, "domain": ".google.com", "path": "/"}])
        pg = ctx.new_page()
        for n, legs in enumerate(searches):
            if n:
                time.sleep(a.pause)
            rows = search(pg, legs, a)
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            fh.flush()
            cheapest = min((r["price_total"] for r in rows if r.get("price_total")), default=None)
            print(" + ".join(f"{d} {f}-{t}" for d, f, t in legs), f"{len(rows) if cheapest else 0} cards,",
                  f"cheapest {cheapest} {a.currency}" if cheapest else "no results", file=sys.stderr)
        browser.close()
    if a.out:
        fh.close()


if __name__ == "__main__":
    main()
