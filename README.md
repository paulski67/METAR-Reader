# METAR Reader

Type in an airport code and get its current weather in plain English.

Airports publish their weather as METARs, a standard format that is hard to read unless you know the code:

```
KJFK 222351Z 16005KT 10SM BKN250 05/M01 A3034
```

METAR Reader turns that into:

> **Mostly cloudy night, 41 degrees, wind 6 mph from the south.**

![METAR Reader showing weather reports for several airports](docs/screenshot.png)

## Install

You need [Python](https://www.python.org/downloads/) 3.10 or newer and an internet connection. No account or API key is needed.

Download the code with the green **Code** button on GitHub (clone it, or download and unzip it), then open a terminal in the project folder.

**Windows (PowerShell)**

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

**macOS or Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## Use

1. Start the app:
   - Windows: `.venv\Scripts\python app.py`
   - macOS or Linux: `.venv/bin/python app.py`
2. Open http://127.0.0.1:5000 in your browser.
3. Enter an airport code, such as `KHIO`, and select **Get weather**.
4. Press **Ctrl+C** in the terminal to stop the app.

Tips:

- Three-letter codes are treated as airports in the mainland US, so `JFK` means `KJFK`. Elsewhere, including Alaska and Hawaii, use the four-letter code: `PHNL` for Honolulu, `EGLL` for London Heathrow.
- Enter up to 10 codes at once, separated by commas or spaces.
- Your search is saved in the page address, so you can bookmark it.
- Open **Pilot details and original METAR** for the flight category, wind in knots, dew point, altimeter and raw report.

The app runs on Flask's development server, which is meant for your own computer. To host it for others, use a production WSGI server.

## Test

The unit tests are in `test_metar.py`. They use Python's built-in `unittest`, so there is nothing extra to install, and they work offline because the weather service is replaced with sample data.

- Windows: `.venv\Scripts\python -m unittest`
- macOS or Linux: `.venv/bin/python -m unittest`

Add `-v` to list each test. To run one group, add its name, such as `test_metar.Friendly`.

| Group | What it checks |
|---|---|
| `ParseIds` | Airport codes are read correctly (`jfk` becomes `KJFK`, duplicates are removed), and invalid codes or more than 10 are rejected |
| `Fetch` | The right airports are requested, an empty reply is handled, and repeat lookups are cached for one minute |
| `Describe` | Wind, weather codes, clouds, temperature and pressure are decoded, including reports with missing information |
| `Friendly` | The plain-English sentence is right: sky, day or night, temperature, wind direction and visibility. Also checks that each kind of weather gets its colors and icon |
| `Routes` | The page loads, and the app responds properly to good requests, bad codes and weather service failures |
| `Lookup` | Reports appear in the order requested, and airports without a report are listed |

The tests do not cover how the page looks and behaves in a browser, or whether the live weather service is working. Check those by running the app.

## Contribute

Bug reports and pull requests are welcome. If a report is decoded wrongly, please include the airport code and the original METAR.

To make a change:

1. Fork the repository and create a branch.
2. Make your change, and add or update a test in `test_metar.py` if it affects decoding.
3. [Run the tests](#test) and make sure they pass.
4. Open a pull request that says what changed and why.

Where things are:

| File | Purpose |
|---|---|
| `metar.py` | Fetches reports and turns them into plain English |
| `app.py` | Flask routes |
| `templates/`, `static/` | The web page, its styles and its script |
| `test_metar.py` | Tests |

The main report is written for the general public, so please keep aviation terms in the pilot details section.

## Data source

Weather comes from the [Aviation Weather Center](https://aviationweather.gov/) of the US National Weather Service. This project is not affiliated with it. **Do not use METAR Reader for flight planning.**
