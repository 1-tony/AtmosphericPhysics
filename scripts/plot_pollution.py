"""Szeregi czasowe zanieczyszczeń (GIOŚ) – osobne, poziome wykresy dla grup z plot_config.yaml.

Użycie:
    python scripts/plot_pollution.py wroclaw/data
    python scripts/plot_pollution.py wroclaw/data --groups PM SO2

Grupy, serie, kolory, jednostki i dolną granicę osi y (`ymin`: liczba albo auto)
ustawia się w plot_config.yaml, sekcja pollution. Czas na osi: CET (GMT+1),
tak jak podaje GIOŚ. Linie terminów sondaży – opcjonalne, domyślnie wyłączone (soundings.show).
"""

import argparse
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

from plot_style import RZYMSKIE, figsize, load_plot_config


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


def station_name(data_dir):
    files = sorted((Path(data_dir) / "pollution").glob("*.csv"))
    return pd.read_csv(files[0])["station"].iloc[0] if files else Path(data_dir).parent.name


def plot_group(g, data_dir, place, cfg, soundings=True):
    fig, ax = plt.subplots(figsize=figsize(cfg["size_cm"]))
    drawn = []
    for s_cfg in g["series"]:
        s = load_series(data_dir, s_cfg["code"])
        if s is None:
            print(f"  brak danych {s_cfg['code']}")
            continue
        ax.plot(s.index, s.values, color=s_cfg["color"], label=s_cfg["label"])
        drawn.append(s)
    if not drawn:
        plt.close(fig)
        return None

    t0 = min(s.index.min() for s in drawn).floor("D")
    t1 = max(s.index.max() for s in drawn).ceil("D")
    ax.set_xlim(t0, t1)
    ymin = g.get("ymin", 0)
    if ymin != "auto" and ymin is not None:
        ax.set_ylim(bottom=ymin)
    lo, hi = ax.get_ylim()
    ax.set_ylim(lo, hi + cfg.get("headroom", 0) * (hi - lo))

    sc = cfg.get("soundings") or {}
    if soundings and sc.get("show", False):
        first = True
        for ts in sounding_times(data_dir):
            if t0 <= ts <= t1:
                ax.axvline(ts, color=sc.get("color", "0.55"), lw=0.6, ls=":", zorder=0,
                           label=sc.get("label") if first else None)
                first = False

    ax.xaxis.set_major_locator(mdates.DayLocator())
    ax.xaxis.set_minor_locator(mdates.HourLocator(byhour=range(0, 24, 3)))
    ax.xaxis.set_major_formatter(plt.FuncFormatter(
        lambda x, _: (lambda d: f"{d.day} {RZYMSKIE[d.month - 1]}")(mdates.num2date(x))))
    ax.grid(True, which="major", axis="both")
    ax.grid(True, which="minor", axis="x", color=plt.rcParams["grid.color"], lw=0.3, alpha=0.5)

    ax.set_xlabel(cfg["xlabel"].format(year=t0.year))
    ax.set_ylabel(cfg["ylabel"].format(unit=g["unit"]))
    ax.set_title(cfg["title"].format(title=g["title"], place=place))
    ax.legend(loc=cfg["legend_loc"], ncol=len(g["series"]) + 1)
    return fig


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data_dir", help="katalog data/ z podkatalogami pollution/ i sounding/")
    ap.add_argument("--plot-config", help="plik parametrów wykresów (domyślnie plot_config.yaml)")
    ap.add_argument("--out", help="katalog na rysunki (domyślnie <miejsce>/figures)")
    ap.add_argument("--groups", nargs="+", help="grupy z plot_config.yaml (domyślnie wszystkie)")
    ap.add_argument("--no-soundings", action="store_true", help="bez linii terminów sondaży")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()

    pcfg = load_plot_config(a.plot_config)
    cfg, ext = pcfg["pollution"], pcfg["style"]["format"]
    groups = cfg["groups"]
    unknown = set(a.groups or []) - set(groups)
    if unknown:
        ap.error(f"nieznane grupy: {', '.join(sorted(unknown))}; dostępne: {', '.join(groups)}")

    data = Path(a.data_dir)
    out = Path(a.out) if a.out else data.parent / "figures"
    out.mkdir(parents=True, exist_ok=True)
    place = station_name(data)

    for key in a.groups or groups:
        fig = plot_group(groups[key], data, place, cfg, soundings=not a.no_soundings)
        if fig is None:
            continue
        fig.savefig(out / f"zanieczyszczenia_{key}.{ext}")
        print(out / f"zanieczyszczenia_{key}.{ext}")
        if not a.show:
            plt.close(fig)
    if a.show:
        plt.show()


if __name__ == "__main__":
    main()
