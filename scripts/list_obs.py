"""Wylistowanie informacji z pobranych depesz METAR i SYNOP.

Użycie:
    python scripts/list_obs.py wroclaw/data
    python scripts/list_obs.py wroclaw/data --only synop --example "2026-11-05 06:00"

Dla każdej zmiennej: opis, jednostka, liczba depesz z tą informacją oraz zakres
wartości (liczby) albo najczęstsze wartości (tekst). Na końcu jedna przykładowa
depesza rozkodowana pole po polu.
"""

import argparse
from pathlib import Path

import pandas as pd

from decode_obs import METAR_COLUMNS, SYNOP_COLUMNS

SOURCES = {"metar": METAR_COLUMNS, "synop": SYNOP_COLUMNS}
SKIP = {"stacja", "czas_utc", "raw"}


def summary(s):
    s = s.dropna()
    if s.empty:
        return ""
    if s.dtype == bool or set(s.unique()) <= {True, False}:
        return f"tak: {int(s.astype(bool).sum())}"
    num = pd.to_numeric(s, errors="coerce")
    if num.notna().all():
        return f"{num.min():g} … {num.max():g}  (średnio {num.mean():.1f})"
    top = s.astype(str).value_counts().head(3)
    return "; ".join(f"{v} ×{n}" for v, n in top.items())


def list_source(kind, data_dir, example=None):
    cols = SOURCES[kind]
    files = [f for f in sorted((Path(data_dir) / kind).glob("*.csv")) if not f.stem.endswith("_raw")]
    if not files:
        print(f"brak danych {kind} w {data_dir}")
        return
    for f in files:
        df = pd.read_csv(f, parse_dates=["czas_utc"])
        print(f"\n{'=' * 100}\n{kind.upper()} {f.stem}: {len(df)} depesz, "
              f"{df['czas_utc'].min():%Y-%m-%d %H:%M} – {df['czas_utc'].max():%Y-%m-%d %H:%M} UTC\n"
              f"{'=' * 100}")
        print(f"{'zmienna':22} {'jedn.':6} {'n':>4}  {'zakres / najczęstsze':40}  opis")
        print("-" * 100)
        for c in [c for c in cols if c in df and c not in SKIP] + \
                 [c for c in df if c not in cols and c not in SKIP]:
            n = int(df[c].notna().sum())
            if n == 0:
                continue
            desc, unit = cols.get(c, ("", ""))
            print(f"{c:22} {unit:6} {n:4d}  {summary(df[c])[:40]:40}  {desc}")

        if example:
            row = df[df["czas_utc"] == pd.Timestamp(example)]
            row = row.iloc[0] if len(row) else df.iloc[0]
        else:
            row = df.iloc[len(df) // 2]
        print(f"\nPrzykład – {row['czas_utc']:%Y-%m-%d %H:%M} UTC:\n  {row['raw']}")
        for c in cols:
            if c in row and c not in SKIP and pd.notna(row[c]):
                desc, unit = cols[c]
                print(f"  {desc:55} {row[c]} {unit}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data_dir")
    ap.add_argument("--only", choices=list(SOURCES))
    ap.add_argument("--example", help="czas przykładowej depeszy, np. '2026-11-05 06:00'")
    a = ap.parse_args()
    for kind in [a.only] if a.only else SOURCES:
        list_source(kind, a.data_dir, a.example)


if __name__ == "__main__":
    main()
