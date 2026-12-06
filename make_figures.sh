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

# Sondaże dzień po dniu, 00 i 12 UTC w panelu: skew-T i T(z) do 3000 m nad gruntem
"$PY" scripts/plot_sounding_grid.py "$DATA" --out "$OUT"

# Zanieczyszczenia: kanapka PM / NOx / CO + SO2 ze wspólną osią czasu
"$PY" scripts/plot_pollution.py "$DATA" --stack --out "$OUT"

# Chmury: zachmurzenie i podstawa warstw z METAR i SYNOP
"$PY" scripts/plot_clouds.py "$DATA" --out "$OUT"
