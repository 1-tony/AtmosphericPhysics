#!/usr/bin/env bash
# Wszystkie rysunki do sprawozdania jednym poleceniem → report/img (PDF).
#
#   ./make_figures.sh                 # dane z wroclaw/data
#   ./make_figures.sh inne/data       # inne miejsce
#   PY=python3 OUT=gdzies ./make_figures.sh
#
# Wygląd rysunków: plot_config.yaml. Kolejne rysunki dopisuj na końcu.
set -euo pipefail
cd "$(dirname "$0")"

PY=${PY:-/Users/leecher/anaconda3/bin/python}
DATA=${1:-wroclaw/data}
OUT=${OUT:-report/img}
mkdir -p "$OUT"

# Sondaże: skew-T 2×4, dzień po dniu, 00 i 12 UTC w panelu, do 100 hPa
"$PY" scripts/plot_sounding_grid.py "$DATA" --out "$OUT"

# Zanieczyszczenia i chmury – odkomentuj, gdy trafią do sprawozdania
# "$PY" scripts/plot_pollution.py "$DATA" --out "$OUT"
# "$PY" scripts/plot_clouds.py "$DATA" --out "$OUT"
