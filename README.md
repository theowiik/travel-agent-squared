# Travel Agent^2

A travel agent, run by an agent. ✈️🤖

Open this folder in [Claude Code](https://claude.com/claude-code) (or another coding agent that reads `CLAUDE.md`) and just say what you want:

> We're 3 adults, flying from Stockholm to Tokyo and home from Bangkok, sometime in March 2027, about two weeks, at most 8 vacation days, a checked bag each.

The agent asks for anything important that's missing, then:
1. finds the date windows that use the fewest vacation days
2. sweeps one-way prices by date to spot cheap days
3. prices the promising dates as **one combined ticket** (multi-city / open-jaw), which is usually cheaper than separate flights
4. reviews every option like a travel agent would: price, stops, layovers, clock times, bags, vacation days
5. writes a report: a Markdown summary plus an interactive HTML page with a day-by-day calendar, price charts, and links to each option on Google Flights and momondo (to check fare class and bag rules)

There's nothing to configure. Everything comes from the chat, and each search gets its own folder in `runs/`.

> **🇸🇪 Built for the Swedish calendar.** Vacation days are counted the Swedish way: Mon–Fri that isn't a röd dag or a de facto day off (midsommarafton, julafton, nyårsafton). Klämdagar are flagged but not assumed free, and leaving after 17:00 on a workday doesn't cost the day. If you work under another country's calendar, the vacation-day numbers won't be right.

## Requirements
- **Docker** (recommended). The first search builds a pinned image (Python, [fast-flights](https://github.com/AWeirdDev/flights), Playwright Chromium) by itself.
- Without Docker, `tools/search` falls back to a local `.venv` (needs `python3` ≥ 3.10 or `uv`). This may not work on NixOS.
- `python3` for the stdlib-only tools.

Nothing is installed globally.

## What's inside
| Path | What it does |
|---|---|
| `CLAUDE.md` | The agent's playbook: rules, search strategy, expert review, report. |
| `tools/search` | Runs the flight search (Docker or venv, set up automatically). `--check RUN` render-checks a report. |
| `tools/gflights.py` | Google Flights scraper: one-way, date sweeps, and multi-city priced as one ticket. |
| `tools/swecal.py` | Swedish work calendar: holidays, klämdagar, vacation-day counting, trip windows. |
| `tools/itineraries.py` | Raw results → bookable itineraries with vacation days, bag status, flags, Google/momondo links. |
| `tools/dossier.py` | Every itinerary as readable facts, for the agent's expert review. |
| `tools/report.py` | Builds the HTML report (`index.html`, `calendar.html`). |
| `tools/check_site.py` | Headless render check of the report (console errors, layout). |
| `runs/` | One folder per search session. Git-ignored. |

## Using the tools by hand
```
tools/search --leg 2027-03-01..2027-03-14:ARN:NRT --currency SEK              # one-way, every date
tools/search --leg 2027-03-01:ARN:NRT --leg 2027-03-15:BKK:ARN \
             --adults 2 --bags 1 --currency SEK --expand 3                      # one combined ticket
python3 tools/swecal.py windows --start 2027-06-01 --end 2027-08-31 --min-len 14 --max-len 16 --max-vac 8
python3 tools/swecal.py holidays 2027
```

## Caveats
- This scrapes Google Flights' web page, so it breaks when Google changes the layout (the `raw` field shows what the page said).
- Google doesn't confirm checked bags. Use the momondo link to see fare class and bag rules.
- It only searches. Prices move and seats aren't held: re-check before you pay.
