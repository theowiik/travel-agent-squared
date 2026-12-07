# Trip: <name of the trip>

Copy this file to `trips/<name>.md` (git-ignored) and fill it in. Then ask the agent to "search for <name>".
Anything left out falls back to the defaults in `CLAUDE.md`.

## Travellers
- **<N> adults**
- **<N> checked bag(s) per person.** Prices must include the bags, or say clearly that they don't.
- Home airport: **<IATA>**. Currency: **<SEK/EUR/…>**.

## Shape of the trip
```
HOME ──► A               [searched: outbound]
         A ──► B         [not searched: booked separately, only its timing matters]
               B ──► HOME  [searched: return]
```
- One ticket (round trip / open-jaw) or separate one-ways?
- Order of the stops, and how to split the time between them.

## Length and vacation days
- Total trip: **<min>–<max> days**, from leaving home to landing back home, both days included.
- **At most <N> vacation days.**
- Does a workday departure after 17:00 count as a free day?
- Long-haul returns often land the **next calendar day**. Always use the actual arrival date.
- List public holidays in the window and whether they save a day.
  `spec/vacation_days.py --start … --end …` lists windows and the vacation days they use (Swedish holidays).

## Date window
- Earliest departure: <date>. Latest return: <date>.
- Hard no-go dates, if any.

## Preferences (in priority order)
1. Price per person
2. Vacation days used
3. Total travel time / number of stops
4. Arrival and departure times (e.g. no 04:00 departures)
5. Anything else that matters: weekends at a destination, events, festivals, crowds

## Output wanted
- Top options, with exact flights and how to find them on Google Flights.
- What to watch out for (basic fares without bags, tight layovers, self-transfers).
