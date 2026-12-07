# Travel Agent^2

A travel agent, run by an agent. ✈️🤖

This is a small kit that lets a coding agent (Claude Code) search Google Flights for a trip. You write down the trip's constraints and the agent works through a repeatable procedure: it sweeps prices by date, prices multi-city / open-jaw tickets, counts vacation days, and writes a report for each run.

## What's in here
| Path | What it is |
|---|---|
| `spec/tools/gflights.py` | Google Flights scraper for one-way and multi-city searches. fast-flights builds the URL and headless Chromium reads the result cards. Runs in Docker. |
| `spec/vacation_days.py` | Lists trip windows and how many vacation days each one uses (Swedish public holidays, stdlib only). |
| `spec/env/` | Pinned Docker image (`Dockerfile.gflights`) and Nix shell (`shell.nix`). |
| `CLAUDE.example.md` | Entry point for the agent. |
| `spec/CONTEXT.example.md` | Template for **your trip**: travellers, airports, dates, vacation days, preferences. |
| `spec/INSTRUCTIONS.example.md` | Template for **the procedure** the agent follows. |
| `runs/` | One folder per search run. Ignored by git. |

## Setup
1. Copy the templates and fill them in:
   ```
   cp CLAUDE.example.md CLAUDE.md
   cp spec/CONTEXT.example.md spec/CONTEXT.md
   cp spec/INSTRUCTIONS.example.md spec/INSTRUCTIONS.md
   ```
   Your copies are git-ignored, so your trip stays private.
2. Install the [`fli`](https://github.com/punitarani/fli) MCP server in Claude Code for the one-way price sweep.
3. Build the scraper image:
   ```
   docker build -f spec/env/Dockerfile.gflights -t flights-gf spec/env
   ```
4. Open Claude Code in this folder and tell it to run the search.

## Using the tools directly
```
# multi-city, 2 adults, 1 bag each, expand the 3 cheapest outbound options to see their returns
docker run --rm -v "$PWD":/work -w /work flights-gf python -I spec/tools/gflights.py \
    --leg 2027-03-01:ARN:NRT --leg 2027-03-15:BKK:ARN --adults 2 --bags 1 --expand 3 --out runs/test.jsonl

# trip windows of 14–16 days using at most 8 vacation days
python3 spec/vacation_days.py --start 2027-06-01 --end 2027-08-31 --min-len 14 --max-len 16 --max-vac 8
```

## Caveats
- This scrapes Google Flights' web page, so it breaks whenever Google changes the layout. Look at the `raw` field when it does.
- The card parser currently expects prices in SEK.
- It only searches. Nothing gets booked. Always check prices and baggage rules on the airline's site before you pay.
