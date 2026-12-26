# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

METAR Reader is a Flask web app: enter an airport code, get a friendly weather report such as "Clear day, 79 degrees, wind 5 mph from the south." It is for the general public, so the main view avoids aviation jargon; pilot terms and the raw METAR go in the collapsed details section.

## Commands

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python app.py                                             # run at http://127.0.0.1:5000
.venv\Scripts\python -m unittest                                        # all tests (offline)
.venv\Scripts\python -m unittest test_metar.Describe.test_wind          # one test
```

## Architecture

Browser (`static/app.js`) → `/api/metar?ids=...` (`app.py`) → `metar.lookup()` → aviationweather.gov

- The browser goes through Flask because aviationweather.gov sends no CORS headers and cannot be called from a page.
- All decoding and unit formatting is in `metar.py`. The frontend only lays out the strings it receives, so wording changes belong in Python, where they are tested.
- The API already parses most of the METAR into JSON; `metar.py` works from those fields, not from the raw text.
- METAR wind direction is where the wind comes from. Keep "from the" in the wording.
- `metar.theme()` picks each card's color scheme from the weather. A new theme needs an entry in `ICONS` (`app.js`) and a class in `style.css`.

## Upstream API behavior

- No matching station returns 204 with an empty body, not an empty list. When only some match, the others are silently left out; `lookup()` reports them as `missing`.
- Results do not come back in the order requested.
- `altim` is hPa even for US stations; `visib` is statute miles and may be a string (`"10+"`); `wdir` may be `"VRB"`. Absent values are omitted from the record.
