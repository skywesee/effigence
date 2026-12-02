"""
Effigence dashboard — standalone server.

Runs on its own port (5001 by default) so brain.py keeps port 5000 entirely to
itself for the ESP32 boards. This process never writes to database.db and never
touches brain.py: it reads the database read-only and pulls brain's live state
over HTTP from /health.

    python3 dashboard_server.py              # -> http://localhost:5001
    EFFIGENCE_DASHBOARD_PORT=8080 python3 dashboard_server.py

Both the pages and the /api/* routes are served from this one process, so the
frontend's relative URLs resolve here and no CORS setup is needed.
"""

from flask import Flask

from dashboard_api import (
    BRAIN_URL, DASHBOARD_PORT, DB_PATH, DIST_DIR, brain_health, register_dashboard,
)

app = Flask(__name__)
register_dashboard(app)


if __name__ == "__main__":
    print("=========================================")
    print("Effigence Dashboard")
    print("  dashboard  : http://localhost:%d" % DASHBOARD_PORT)
    print("  database   : %s (read-only)" % DB_PATH)
    print("  brain.py   : %s  [%s]" % (
        BRAIN_URL, "reachable" if brain_health() else "NOT reachable — start brain.py"))
    import os
    print("  dashboard UI: %s" % ("built" if os.path.isfile(os.path.join(DIST_DIR, "index.html"))
                                  else "NOT BUILT - run: cd web && npm run build"))
    print("  brain.py keeps port 5000 for the ESP32 boards; nothing here binds it.")
    print("=========================================")
    # threaded: each SSE client holds a connection open
    app.run(host="0.0.0.0", port=DASHBOARD_PORT, debug=False, threaded=True)
