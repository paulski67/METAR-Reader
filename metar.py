"""Fetch METARs from aviationweather.gov and turn them into display-ready text."""
import json
import math
import re
import time
import urllib.parse
import urllib.request
from fractions import Fraction

API_URL = "https://aviationweather.gov/api/data/metar"
CACHE_SECONDS = 60  # matches the API's own max-age
MAX_STATIONS = 10

COVER = {
    "FEW": "Few clouds", "SCT": "Scattered clouds", "BKN": "Broken clouds",
    "OVC": "Overcast", "OVX": "Sky obscured",
}
CLEAR = {"CLR": "No clouds reported", "SKC": "Clear sky", "CAVOK": "Ceiling and visibility OK",
         "NSC": "No significant clouds", "NCD": "No clouds detected"}

SKY = {"FEW": "Mostly clear", "SCT": "Partly cloudy", "BKN": "Mostly cloudy", "OVC": "Cloudy",
       **dict.fromkeys(CLEAR, "Clear")}
COMPASS = ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"]

DESCRIPTORS = {
    "MI": "shallow", "PR": "partial", "BC": "patches of", "DR": "low drifting",
    "BL": "blowing", "SH": "showers", "TS": "thunderstorm", "FZ": "freezing",
}
PHENOMENA = {
    "DZ": "drizzle", "RA": "rain", "SN": "snow", "SG": "snow grains", "IC": "ice crystals",
    "PL": "ice pellets", "GR": "hail", "GS": "small hail", "UP": "unknown precipitation",
    "BR": "mist", "FG": "fog", "FU": "smoke", "VA": "volcanic ash", "DU": "dust",
    "SA": "sand", "HZ": "haze", "PY": "spray", "PO": "dust whirls", "SQ": "squalls",
    "FC": "funnel cloud", "SS": "sandstorm", "DS": "dust storm",
}

_cache = {}


class InvalidStation(ValueError):
    pass


def parse_ids(text):
    """Split user input into ICAO codes. Three-letter codes are taken as US (JFK -> KJFK)."""
    ids = []
    for code in re.split(r"[\s,]+", text.strip().upper()):
        if re.fullmatch(r"[A-Z]{3}", code):
            code = "K" + code
        if not re.fullmatch(r"[A-Z][A-Z0-9]{3}", code):
            raise InvalidStation(f"'{code}' is not an airport code. Use codes like KJFK or EGLL.")
        if code not in ids:
            ids.append(code)
    if len(ids) > MAX_STATIONS:
        raise InvalidStation(f"Enter at most {MAX_STATIONS} airports at a time.")
    return ids


def fetch(ids):
    """Return raw API records. Stations with no current report are simply absent."""
    key = tuple(ids)
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
        return hit[1]
    query = urllib.parse.urlencode({"ids": ",".join(ids), "format": "json"})
    with urllib.request.urlopen(f"{API_URL}?{query}", timeout=15) as resp:
        body = resp.read()  # 204 with an empty body when nothing matches
    records = json.loads(body) if body.strip() else []
    if len(_cache) > 200:
        _cache.clear()
    _cache[key] = (time.monotonic(), records)
    return records


def describe_wind(r):
    speed, direction, gust = r.get("wspd"), r.get("wdir"), r.get("wgst")
    if speed is None:
        return None
    if speed == 0:
        return "Calm"
    if direction is None:
        origin = "Direction not reported,"
    elif direction == "VRB":
        origin = "Variable at"
    else:
        origin = f"From {int(direction):03d}° at"
    text = f"{origin} {speed} kt"
    return f"{text}, gusting {gust} kt" if gust else text


def describe_weather(code):
    """Decode a present-weather string such as '-SHRA BR'. Unknown groups pass through as is."""
    return ", ".join(_weather_group(g) for g in code.split()).capitalize() if code else None


def _weather_group(group):
    m = re.fullmatch(r"(\+|-)?(VC)?((?:[A-Z]{2})+)", group)
    if not m:
        return group
    sign, vicinity, rest = m.groups()
    codes = [rest[i:i + 2] for i in range(0, len(rest), 2)]
    if any(c not in DESCRIPTORS and c not in PHENOMENA for c in codes):
        return group
    if codes == ["FC"] and sign == "+":
        return "tornado or waterspout"
    precip = " and ".join(PHENOMENA[c] for c in codes if c in PHENOMENA)
    intensity = {"+": "heavy ", "-": "light "}.get(sign, "")
    if "TS" in codes:
        text = f"thunderstorm with {intensity}{precip}" if precip else f"{intensity}thunderstorm"
    elif "SH" in codes:
        text = f"{intensity}{precip} showers" if precip else f"{intensity}showers"
    else:
        words = [DESCRIPTORS[c] for c in codes if c in DESCRIPTORS] + [precip]
        text = intensity + " ".join(w for w in words if w)
    return text + (" in the vicinity" if vicinity else "")


def describe_clouds(r):
    layers = []
    for layer in r.get("clouds") or []:
        cover, base = layer.get("cover"), layer.get("base")
        if cover in CLEAR:
            layers.append(CLEAR[cover])
        elif cover == "OVX" and base is not None:
            layers.append(f"Sky obscured, vertical visibility {base:,} ft")
        else:
            name = COVER.get(cover, cover or "Clouds")
            layers.append(f"{name} at {base:,} ft" if base is not None else name)
    if not layers and r.get("cover"):
        layers.append(CLEAR.get(r["cover"]) or COVER.get(r["cover"], r["cover"]))
    return layers


def describe_temp(celsius):
    return None if celsius is None else f"{_fahrenheit(celsius)} °F ({celsius:g} °C)"


def _fahrenheit(celsius):
    return round(celsius * 9 / 5 + 32)


def _mph(knots):
    return round(knots * 1.15078)


def friendly_wind(r):
    """Everyday wind. METAR directions say where the wind comes FROM."""
    speed, direction, gust = r.get("wspd"), r.get("wdir"), r.get("wgst")
    if speed is None:
        return None
    if speed == 0:
        return "calm wind"
    text = f"wind {_mph(speed)} mph"
    if direction == "VRB":
        text += " from changing directions"
    elif direction is not None:
        text += f" from the {COMPASS[round(int(direction) / 45) % 8]}"
    return f"{text}, gusting to {_mph(gust)} mph" if gust else text


def friendly_visibility(value):
    """The API sends statute miles as a number, or a string such as '10+'."""
    if value in (None, ""):
        return None
    if isinstance(value, str):
        return f"{value.rstrip('+')} miles or more" if value.endswith("+") else f"{value} miles"
    if value >= 1:
        return "1 mile" if value == 1 else f"{value:g} miles"
    eighths = Fraction(round(value * 8), 8)
    return f"{eighths} mile" if eighths else "less than 1/8 mile"


def is_daytime(lat, lon, timestamp):
    """Whether the sun is up, from a standard approximation good to a few minutes."""
    t = time.gmtime(timestamp)
    declination = math.radians(-23.44 * math.cos(math.radians(360 / 365 * (t.tm_yday + 10))))
    hour_angle = math.radians(15 * (t.tm_hour + t.tm_min / 60 - 12) + lon)
    lat = math.radians(lat)
    elevation = (math.sin(lat) * math.sin(declination)
                 + math.cos(lat) * math.cos(declination) * math.cos(hour_angle))
    return elevation > math.sin(math.radians(-0.83))


def _daytime(r):
    """True or False, or None when the record lacks a position or time."""
    if None in (r.get("lat"), r.get("lon"), r.get("obsTime")):
        return None
    return is_daytime(r["lat"], r["lon"], r["obsTime"])


def theme(r):
    """Name of the card's color scheme. Each has a matching icon in app.js and class in style.css."""
    codes = set()
    for group in (r.get("wxString") or "").split():
        letters = group.lstrip("+-").removeprefix("VC")
        codes.update(letters[i:i + 2] for i in range(0, len(letters), 2))
    for name, matches in [
        ("storm", {"TS", "FC", "SQ"}),
        ("snow", {"SN", "SG", "PL", "IC", "GS", "GR"}),
        ("rain", {"RA", "DZ", "SH", "UP"}),
        ("dust", {"DU", "SA", "SS", "DS", "PO", "VA", "FU"}),
        ("fog", {"FG", "BR", "HZ"}),
    ]:
        if codes & matches:
            return name
    cover = r.get("cover")
    if cover == "OVX":
        return "fog"
    if cover in CLEAR or cover in ("FEW", "SCT"):
        kind = "partly" if cover == "SCT" else "clear"
        return f"{kind}-night" if _daytime(r) is False else f"{kind}-day"
    return "cloudy"


def friendly_summary(r):
    """One plain sentence, such as 'Clear day, 79 degrees, wind 5 mph from the south.'"""
    parts = []
    weather, sky = describe_weather(r.get("wxString")), SKY.get(r.get("cover"))
    if weather:
        parts.append(weather)
    elif sky:
        daytime = _daytime(r)
        if daytime is not None:
            sky += " day" if daytime else " night"
        parts.append(sky)
    if r.get("temp") is not None:
        degrees = _fahrenheit(r["temp"])
        parts.append(f"{degrees} degree{'' if abs(degrees) == 1 else 's'}")
    parts.append(friendly_wind(r))
    visibility = r.get("visib")
    if isinstance(visibility, (int, float)) and visibility < 3:
        parts.append(f"visibility {friendly_visibility(visibility)}")
    text = ", ".join(p for p in parts if p)
    return text[0].upper() + text[1:] + "." if text else "No weather details in this report."


def summarize(r):
    altim = r.get("altim")
    return {
        "id": r["icaoId"],
        "name": r.get("name"),
        "summary": friendly_summary(r),
        "theme": theme(r),
        "observed": r.get("obsTime"),
        "raw": r.get("rawOb"),
        "visibility": friendly_visibility(r.get("visib")),
        "clouds": describe_clouds(r),
        "temperature": describe_temp(r.get("temp")),
        "category": r.get("fltCat"),
        "wind": describe_wind(r),
        "dewpoint": describe_temp(r.get("dewp")),
        "altimeter": None if altim is None else f"{altim * 0.0295300:.2f} inHg ({altim:.0f} hPa)",
    }


def lookup(text):
    """User input -> reports in the order asked for, plus the codes that had no report."""
    ids = parse_ids(text)
    found = {r["icaoId"]: r for r in fetch(ids)}
    return {
        "reports": [summarize(found[i]) for i in ids if i in found],
        "missing": [i for i in ids if i not in found],
    }
