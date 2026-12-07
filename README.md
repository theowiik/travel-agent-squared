# Travel Agent^2

A travel agent, run by an agent. ✈️🤖

Open this repo in [Claude Code](https://claude.com/claude-code) and ask for flights in plain words:

> Find the cheapest way to fly Stockholm → Tokyo and back from Bangkok in March 2027, 2 adults with a bag each, about two weeks.

The agent works out the searches, runs them against Google Flights, compares the results, and writes a report with the best options and how to find each one. It never books anything.

## Requirements
- **Docker** (recommended). On the first search, `./search` builds a pinned image with Python, [fast-flights](https://github.com/AWeirdDev/flights) and Playwright's Chromium.
- Without Docker, `./search` falls back to a project-local `.venv` (needs `python3` ≥ 3.10 or `uv`) and downloads Chromium into it. This may not work on NixOS.

Nothing is installed globally either way.

## How it works
| Path | What it is |
|---|---|
| `CLAUDE.md` | The agent's instructions: rules, search strategy, report format. |
| `./search` | Entry point. Picks Docker or the venv, builds/sets up on first use, runs the scraper. |
| `spec/tools/gflights.py` | The scraper. fast-flights builds the Google Flights URL, headless Chromium renders it, and the result cards are parsed into JSON Lines. |
| `spec/vacation_days.py` | Lists trip windows and the workdays each one uses (Swedish public holidays). |
| `spec/env/` | Pinned Dockerfile and a Nix shell for analysis. |
| `trips/` | Your saved trips, git-ignored. `trips/example.md` is the template. |
| `runs/` | One folder per search session with raw results and the report, git-ignored. |

## Using the scraper yourself
```
# one-way, every date from 1 to 14 March (a price-by-date sweep)
./search --leg 2027-03-01..2027-03-14:ARN:NRT --currency EUR --out runs/test/sweep.jsonl

# open-jaw as one ticket, 2 adults, 1 bag each, show the returns for the 3 cheapest outbounds
./search --leg 2027-03-01:ARN:NRT --leg 2027-03-15:BKK:ARN --adults 2 --bags 1 \
         --currency EUR --expand 3 --out runs/test/trip.jsonl
```
Force a runtime with `TA2_RUNTIME=docker` or `TA2_RUNTIME=venv`.

## Saving a trip
For a trip with many constraints (vacation days, a group, a split between two destinations), copy `trips/example.md` to `trips/<name>.md`, fill it in, and ask the agent to "search for <name>". Your trip files never leave your machine.

## Caveats
- This scrapes Google Flights' web page. When Google changes the layout, parsing breaks; the `raw` field in the output shows what the page said.
- Google doesn't confirm that a checked bag is included, so check basic-economy fares yourself.
- Prices move. Always re-check on the airline's or agency's site before you pay.
