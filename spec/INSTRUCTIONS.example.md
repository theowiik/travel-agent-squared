# Instructions: running the flight search

Follow these steps in a fresh session. Read `spec/CONTEXT.md` first; it holds all the constraints.
All paths are relative to the project root. Replace the `<…>` placeholders with your trip.

## Directory layout
```
CLAUDE.md                 entry point (copy of CLAUDE.example.md)
spec/                     inputs only, never written to during a run
  CONTEXT.md              constraints (copy of CONTEXT.example.md)
  INSTRUCTIONS.md         this file
  vacation_days.py        vacation-day calculator (Swedish holidays)
  env/                    pinned Docker/Nix environments
  tools/gflights.py       Google Flights one-way / multi-city scraper (runs in Docker)
runs/
  <YYYY-MM-DD_HHMM>/      one folder per run, holding ALL artifacts of that run
```
- At the start of a run: `RUN=runs/$(date +%Y-%m-%d_%H%M) && mkdir -p "$RUN"`.
- Every output of the run (data, scripts made during the run, the report) goes into `$RUN/`. Never write to `spec/` or touch earlier runs.
- Helper scripts go in `$RUN/scripts/`.

## 0. Ground rules
1. Flight data comes **only** from the flight tools: `spec/tools/gflights.py` and the `fli` MCP server. Never use web search or web fetch for flights or prices. If neither tool works, stop and say so.
2. Never book anything.
3. Write every result to disk as you go. Don't keep results only in the chat.
4. Record `searched_at` (ISO timestamp) on every row.
5. Run tooling in Docker or Nix, never on the host. Plain `python3` + stdlib is fine.
   ```
   docker build -f spec/env/Dockerfile.gflights -t flights-gf spec/env
   docker run --rm -v "$PWD":/work -w /work flights-gf python -I "$RUN"/scripts/<script>.py
   nix-shell spec/env/shell.nix --run 'python3 "$RUN"/scripts/analyse.py'
   ```

## 1. Know the tools (re-check: these may change)
### `fli` MCP
- One-way and round-trip only, **no multi-city / open-jaw**.
- `checked_bags` is accepted but ignored, so prices exclude bags.
- With several `passengers` the price is the **total for all**. Fewer fares come back for large groups.
- `search_dates` gives the cheapest price per date over a range (max ~93 dates) but can silently skip dates. Record the gaps.
- `get_booking_options` has been broken (Google rejects it).
- Some one-way routes return nothing in `fli` but work inside a multi-city search in `gflights.py`.

### `spec/tools/gflights.py`
fast-flights builds the Google Flights URL; headless Chromium (Playwright) renders it and reads the result cards.
```
docker run --rm -v "$PWD":/work -w /work flights-gf python -I spec/tools/gflights.py \
    --leg <DATE>:<FROM>:<TO> --leg <DATE>:<FROM>:<TO> --adults <N> --bags 1 --expand 3 --out "$RUN"/flights.jsonl
```
- One `--leg` = one-way, two or more = multi-city.
- JSON Lines output, one row per outbound card: `price_total` (all passengers, entire trip), `price_per_person`, times, airline, duration, stops, via, layover, the `raw` card text and the `url`.
- `--expand N` clicks the N cheapest outbound cards and adds `return_options`. You need this to get the real return times.
- Times are local, shown as `10:50 AM+1` (+N days after that leg's departure).
- Docker can't see a temp/scratch dir outside the project. Write output inside `$RUN/`.
- The card parser currently expects prices in **SEK**.
- Google sometimes shows "Oops, something went wrong"; the script retries. Keep `--pause` ≥ 3 s and never run searches in parallel.
- If parsing breaks (Google changed its layout), look at the `raw` field first.
- Bags: Google doesn't confirm whether a bag is included. Flag basic-economy and low-cost fares.

### Pre-flight check (first thing in every run)
1. `docker info` works.
2. Build the image.
3. Smoke test `gflights.py` with one real search of your trip → `$RUN/smoke.jsonl`. Expect ≥1 priced card.
4. Smoke test `fli` with a short `search_dates`.
5. Write results, tool versions (`docker run --rm flights-gf pip list`) and any deviations from §1 to `$RUN/run_meta.json`.

## 2. Candidate windows
```
python3 spec/vacation_days.py --start <first departure> --end <last departure> --min-len <d> --max-len <d> --max-vac <n> --json > "$RUN"/windows_daytime.json
python3 spec/vacation_days.py ... --evening-departure --json > "$RUN"/windows_evening.json
```
Later, recompute vacation days from the actual flight times.

## 3. Searches
### a) Broad sweep (cheap)
`fli` `search_dates` for each one-way leg across the whole window → `$RUN/oneway_sweep.csv`. A price-by-date guide only.

### b) The real prices
`gflights.py` for each date pair that fits CONTEXT.md, best windows first, `--expand 3`. Run sequentially from a script in `$RUN/scripts/` so it can be re-run; log failures and retry them once at the end.

Turn the results into `$RUN/itineraries.csv`: each expanded outbound card × each of its `return_options` = one row, with ISO datetimes, airlines, stops, layovers, trip days, vacation days and price per person.

## 4. Review
Sanity-check the shortlist against CONTEXT.md: overnight layovers, self-transfers, arrival times, missing bags, vacation-day math.

## 5. Report
Write `$RUN/REPORT.md`: the top options, how to find each one on Google Flights, the trade-offs, and what to double-check before booking. Optionally build an HTML page of the results in `$RUN/site/`.
