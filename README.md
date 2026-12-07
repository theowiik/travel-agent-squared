# Travel Agent^2

A travel agent, run by an agent. ✈️🤖

- [How to use](#how-to-use)
- [Under the hood](#under-the-hood)
  - [What the agent does](#what-the-agent-does)
  - [Tools](#tools)
  - [Running them by hand](#running-them-by-hand)
  - [Caveats](#caveats)

## How to use

> [!TIP]
> **This is all you need to read.**
>
> 1. Install [Docker](https://docs.docker.com/get-docker/) (recommended) and start it.
> 2. Open your coding agent of choice (Claude Code, Codex, …) in this folder.
> 3. Tell it where you want to fly, for example:
>    *"We're 3 adults, Stockholm to Tokyo and home from Bangkok, sometime in March, about two weeks, max 8 vacation days, a bag each."*
>
> The agent handles the rest: setup, searching, comparing, and a report with the best options. Results are saved in `runs/`.
>
> 🇸🇪 Vacation days are counted with the **Swedish** calendar (röda dagar, midsommarafton, julafton, klämdagar…).
>
> It only searches, it never books. Re-check prices before you pay.

---

## Under the hood
You don't need any of this to use it. It's here if you're curious or want to run the tools yourself.

### What the agent does
1. Takes your brief from the chat and asks only for what's missing.
2. Finds the date windows that use the fewest vacation days.
3. Sweeps one-way prices by date to spot cheap days.
4. Prices the promising dates as **one combined ticket** (multi-city / open-jaw), usually cheaper than separate flights.
5. Reviews every option like a travel agent: price, stops, layovers, clock times, bags, vacation days.
6. Writes `REPORT.md` and an HTML report (day-by-day calendar, price charts, every option with links to Google Flights and momondo).

The agent's full instructions are in [`AGENTS.md`](AGENTS.md) (`CLAUDE.md` links to it).

### Tools
| Path | What it does |
|---|---|
| `tools/search` | Runs the flight search in Docker (built automatically) or falls back to a local `.venv`. `--check RUN` render-checks a report. |
| `tools/gflights.py` | Google Flights scraper: one-way, date sweeps, and multi-city priced as one ticket. |
| `tools/swecal.py` | Swedish work calendar: holidays, klämdagar, vacation-day counting, trip windows. |
| `tools/itineraries.py` | Raw results → bookable itineraries with vacation days, bag status, flags and links. |
| `tools/dossier.py` | Every itinerary as readable facts, for the agent's expert review. |
| `tools/report.py` | Builds the HTML report (`index.html`, `calendar.html`). |
| `tools/check_site.py` | Headless render check of the report. |

### Running them by hand
```
tools/search --leg 2027-03-01..2027-03-14:ARN:NRT --currency SEK              # one-way, every date
tools/search --leg 2027-03-01:ARN:NRT --leg 2027-03-15:BKK:ARN \
             --adults 2 --bags 1 --currency SEK --expand 3                      # one combined ticket
python3 tools/swecal.py windows --start 2027-06-01 --end 2027-08-31 --min-len 14 --max-len 16 --max-vac 8
python3 tools/swecal.py holidays 2027
```
Without Docker, `tools/search` needs `python3` ≥ 3.10 or `uv`; this fallback may not work on NixOS.

### Caveats
- It scrapes Google Flights' web page, so it breaks when Google changes the layout (the `raw` field in the output shows what the page said).
- Google doesn't confirm checked bags. The momondo link shows fare class and bag rules.
