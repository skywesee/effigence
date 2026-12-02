#!/usr/bin/env bash
# Starts both Effigence processes:
#   brain.py            :5000  - ESP32 boards ONLY (hardcoded in firmware)
#   dashboard_server.py :5001  - the React/shadcn dashboard
# Ctrl-C stops both.
cd "$(dirname "$0")" || exit 1

if [ ! -f web/dist/index.html ]; then
  echo "Dashboard isn't built yet — building (first run only)..."
  (cd web && npm install && npm run build) || { echo "build failed"; exit 1; }
fi

cleanup() { echo; echo "stopping..."; kill "$BRAIN" "$DASH" 2>/dev/null; wait 2>/dev/null; }
trap cleanup INT TERM

python3 brain.py &            BRAIN=$!
sleep 3
python3 dashboard_server.py & DASH=$!

cat <<MSG

  brain.py   -> http://0.0.0.0:5000   (ESP32: /reading, /socket/*, /switch/*)
  dashboard  -> http://localhost:5001
  on your LAN-> http://10.70.138.18:5001

  Ctrl-C to stop both.
MSG
wait
