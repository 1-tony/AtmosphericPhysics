#!/usr/bin/env bash
# Rysunki do sprawozdania → report/img (skrót do `sondaz figures`).
set -euo pipefail
cd "$(dirname "$0")"
uv run sondaz figures "${1:-wroclaw}" --out "${OUT:-report/img}"
