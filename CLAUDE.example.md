# Flight search: <HOME> → <DESTINATION> (<MONTH YEAR>)

Before doing anything, read `spec/CONTEXT.md` (the constraints) and `spec/INSTRUCTIONS.md` (the procedure).
Flights are searched only through flight tools: `spec/tools/gflights.py` (multi-city, in Docker) and the `fli` MCP (one-way price sweep). Never use web search for flights.
Non-stdlib tooling runs in Docker or Nix (`spec/env/`), never installed on the host.
`spec/` holds inputs only and must not be written to during a run. Each run writes all of its artifacts to its own folder, `runs/<YYYY-MM-DD_HHMM>/`.
