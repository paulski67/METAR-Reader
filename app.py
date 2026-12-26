"""Flask app: the page at / and the data behind it at /api/metar?ids=KHIO"""
import json

from flask import Flask, jsonify, render_template, request

import metar

app = Flask(__name__)


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/metar")
def api_metar():
    try:
        return jsonify(metar.lookup(request.args.get("ids", "")))
    except metar.InvalidStation as e:
        return jsonify(error=str(e)), 400
    except (OSError, json.JSONDecodeError) as e:  # URLError and timeouts are OSErrors
        app.logger.error("Weather service error: %s", e)
        return jsonify(error="Could not reach the weather service. Try again shortly."), 502


if __name__ == "__main__":
    app.run()
