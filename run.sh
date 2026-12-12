#!/usr/bin/env bash
# ============================================================
#  PayNudge - one-click setup and start for Mac / Linux
#  Run:  bash run.sh      (first run takes a few minutes)
# ============================================================
set -e
cd "$(dirname "$0")"
echo
echo "===== PayNudge: setting up and starting ====="

# 1. Find Python 3.11+
PY=""
for cand in python3 python; do
  if command -v "$cand" >/dev/null 2>&1 && "$cand" -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" 2>/dev/null; then
    PY="$cand"; break
  fi
done
if [ -z "$PY" ]; then
  echo "[X] Python 3.11 or newer was not found."
  echo "    Download it from https://www.python.org/downloads/ (Mac) or install python3 with your package manager (Linux)."
  exit 1
fi
echo "[OK] Found $($PY --version)"

# 2. Virtual environment
if [ ! -x ".venv/bin/python" ]; then
  echo "[..] Creating the virtual environment in .venv ..."
  "$PY" -m venv .venv
fi
VPY=".venv/bin/python"

# 3. Packages
echo "[..] Installing / checking packages. First time: 2-5 minutes..."
"$VPY" -m pip install --disable-pip-version-check -q -r requirements.txt
echo "[OK] Packages ready"

# 4. .env
if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "[OK] Created .env from .env.example. Open it in a text editor to add your keys - see HOW_TO_RUN.md."
fi

# 5. Key check (never prints keys). Exit code 2 = live key: stop.
set +e
"$VPY" check_setup.py
code=$?
set -e
if [ "$code" -eq 2 ]; then exit 2; fi

# 6. Start the app and open the browser
echo "[..] Starting PayNudge at http://localhost:8501  (press Ctrl+C to stop)"
( sleep 6; (command -v open >/dev/null && open http://localhost:8501) || (command -v xdg-open >/dev/null && xdg-open http://localhost:8501) || true ) &
"$VPY" -m streamlit run app/streamlit_app.py --server.port 8501 --server.headless true --browser.gatherUsageStats false
