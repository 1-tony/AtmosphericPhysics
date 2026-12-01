"""Szeregi czasowe zanieczyszczeń (GIOŚ) – osobne, poziome wykresy dla PM, CO i NOx.

Użycie:
    python scripts/plot_pollution.py wroclaw/data
    python scripts/plot_pollution.py wroclaw/data --out wroclaw/figures --no-soundings

Czas na osi: CET (tak podaje GIOŚ). Cienkie pionowe linie = terminy sondaży
(00 i 12 UTC), żeby łatwo zestawić stężenia z profilami.
"""

import argparse
import json
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

from plot_sounding import MIESIACE  # noqa: F401 – import ustawia też wspólny styl

GROUPS = {
    "PM": {
        "title": "Pył zawieszony",
        "unit": "µg/m³",
        "series": [("PM10", "PM$_{10}$", "#8c510a"), ("PM2.5", "PM$_{2.5}$", "#d8b365")],
    },
    "CO": {
        "title": "Tlenek węgla",
        "unit": "mg/m³",
        "series": [("CO", "CO", "#4d4d4d")],
    },
    "SO2": {
        "title": "Dwutlenek siarki",
        "unit": "µg/m³",
        "series": [("SO2", "SO2", "#757515")],
    },
    "NOx": {
        "title": "Tlenki azotu",
        "unit": "µg/m³",
        "series": [("NOx", "NO$_x$", "#542788"), ("NO2", "NO$_2$", "#b2182b"),
                   ("NO", "NO", "#2166ac")],
    },
}
RZYMSKIE = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]


def load_series(data_dir, code):
    files = sorted((Path(data_dir) / "pollution").glob(f"*_{code}.csv"))
    if not files:
        return None
    df = pd.read_csv(files[0])
    t = pd.to_datetime(df["time_cet"])
    return pd.Series(df["value"].values, index=t, name=code).sort_index()


def sounding_times(data_dir):
    out = []
    for f in sorted((Path(data_dir) / "sounding").glob("*_??Z.csv")):
        d, h = f.stem.split("_")[1:3]
        out.append(pd.Timestamp(f"{d} {h[:2]}:00") + pd.Timedelta(hours=1))  # UTC → CET
    return out


def plot_group(key, data_dir, place, soundings=True):
    g = GROUPS[key]
    fig, ax = plt.subplots(figsize=(11, 3.4))
    drawn = []
    for code, label, color in g["series"]:
        s = load_series(data_dir, code)
        if s is None:
            print(f"  brak danych {code}")
            continue
        ax.plot(s.index, s.values, color=color, lw=1.2, label=label)
        drawn.append(s)
    if not drawn:
        plt.close(fig)
        return None

    t0 = min(s.index.min() for s in drawn).floor("D")
    t1 = max(s.index.max() for s in drawn).ceil("D")
    ax.set_xlim(t0, t1)
    ax.set_ylim(bottom=0)

    if soundings:
        for i, ts in enumerate(sounding_times(data_dir)):
            if t0 <= ts <= t1:
                ax.axvline(ts, color="0.55", lw=0.6, ls=":", zorder=0,
                           label="termin sondażu (00/12 UTC)" if i == 0 else None)

    ax.xaxis.set_major_locator(mdates.DayLocator())
    ax.xaxis.set_minor_locator(mdates.HourLocator(byhour=range(0, 24, 3)))
    ax.xaxis.set_major_formatter(plt.FuncFormatter(
        lambda x, _: (lambda d: f"{d.day} {RZYMSKIE[d.month - 1]}")(mdates.num2date(x))))
    ax.grid(True, which="major", axis="both")
    ax.grid(True, which="minor", axis="x", color="0.93", lw=0.4)

    ax.set_xlabel(f"czas [CET], {t0.year}")
    ax.set_ylabel(f"stężenie [{g['unit']}]")
    ax.set_title(f"{g['title']} – {place}")
    ax.legend(loc="upper left", ncol=len(g["series"]) + 1, fontsize=8.5)
    return fig


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data_dir", help="katalog data/ z podkatalogami pollution/ i sounding/")
    ap.add_argument("--out", help="katalog na rysunki (domyślnie <miejsce>/figures)")
    ap.add_argument("--groups", nargs="+", default=list(GROUPS), choices=list(GROUPS))
    ap.add_argument("--no-soundings", action="store_true", help="bez linii terminów sondaży")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()

    data = Path(a.data_dir)
    out = Path(a.out) if a.out else data.parent / "figures"
    out.mkdir(parents=True, exist_ok=True)

    place = data.parent.name
    man = data / "manifest.json"
    if man.exists():
        place = json.loads(man.read_text())["place"]["name"]
        sta = pd.read_csv(next((data / "pollution").glob("*.csv")))["station"].iloc[0]
        place = sta if sta else place

    for key in a.groups:
        fig = plot_group(key, data, place, soundings=not a.no_soundings)
        if fig is None:
            continue
        fig.savefig(out / f"zanieczyszczenia_{key}.pdf")
        print(out / f"zanieczyszczenia_{key}.pdf")
    if a.show:
        plt.show()


if __name__ == "__main__":
    main()
