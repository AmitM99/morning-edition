#!/usr/bin/env bash
# Local alternative to GitHub Actions (home PC / Raspberry Pi / NAS).
# crontab -e  →  30 7 * * * /path/to/morning-edition/scripts/run_daily.sh >> /tmp/edition.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d .venv ] && source .venv/bin/activate
python -m src.build
