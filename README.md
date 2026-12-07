# Travel Agent^2

A travel agent, run by an agent. ✈️🤖

## How to use
1. Install [Docker](https://docs.docker.com/get-docker/) (recommended) and start it.
2. Open your coding agent of choice (Claude Code, Codex, …) in this folder.
3. Tell it where you want to fly:

   > We're 3 adults, Stockholm to Tokyo and home from Bangkok, sometime in March, about two weeks, max 8 vacation days, a bag each.

The agent handles the rest: setup, searching, comparing, and a report with the best options. Results are saved in `runs/`.

🇸🇪 Vacation days are counted with the **Swedish** calendar (röda dagar, midsommarafton, julafton, klämdagar…).

It only searches, it never books. Re-check prices before you pay.
