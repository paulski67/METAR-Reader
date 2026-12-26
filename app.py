"""Flask web app for METAR Reader.

Routes:
    /           The web page.
    /api/metar  Weather reports as JSON, for example /api/metar?ids=KHIO,KJFK

This module only handles web requests. Fetching and decoding the weather is
done in metar.py.
"""
import json

from flask import Flask, jsonify, render_template, request

import metar

app = Flask(__name__)


@app.get("/")
def index():
    """Serve the web page. Its script, static/app.js, then calls /api/metar."""
    return render_template("index.html")


@app.get("/api/metar")
def api_metar():
    """Return decoded weather for the airports in the "ids" query parameter.

    "ids" holds one or more airport codes separated by commas or spaces.

    Responses:
        200: {"reports": [...], "missing": [...]}, where "missing" lists the
            airports that have no current report.
        400: {"error": "..."} if a code is invalid or there are too many.
        502: {"error": "..."} if the weather service cannot be reached or
            sends back something unreadable.
    """
    try:
        # A missing "ids" becomes an empty string, which lookup() rejects as invalid.
        return jsonify(metar.lookup(request.args.get("ids", "")))
    except metar.InvalidStation as e:
        # These messages are written for users, so they are safe to show as is.
        return jsonify(error=str(e)), 400
    except (OSError, json.JSONDecodeError) as e:
        # urllib's URLError and timeouts are both kinds of OSError. Log the
        # technical cause, but show the user a simple message.
        app.logger.error("Weather service error: %s", e)
        return jsonify(error="Could not reach the weather service. Try again shortly."), 502


if __name__ == "__main__":
    # Flask's development server: fine on your own computer, not for public hosting.
    app.run()
