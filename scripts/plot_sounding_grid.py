"""Siatka diagramów skew-T: jeden panel na dzień, w każdym sondaż 00 i 12 UTC.

Użycie:
    python scripts/plot_sounding_grid.py wroclaw/data
    python scripts/plot_sounding_grid.py wroclaw/data --out report/img

Bez legendy i wiatru – opis linii należy do podpisu rysunku w raporcie
(kolor: T / Td, styl linii: termin). Panele mają wspólne osie, opisy tylko
na brzegach siatki. Parametry: plot_config.yaml, sekcja sounding.grid
(brakujące klucze diagramu brane są z sounding.skewt).
"""

import argparse
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt

from plot_sounding import load_sounding, skewt_background, skewt_profile
from plot_style import RZYMSKIE, figsize, load_plot_config


def by_day(data_dir):
    """{data: {godzina UTC: plik}} z plików <stacja>_RRRRMMDD_HHZ.csv."""
    days = defaultdict(dict)
    for f in sorted((Path(data_dir) / "sounding").glob("*_??Z.csv")):
        d, h = f.stem.split("_")[1:3]
        days[d][int(h[:2])] = f
    return dict(sorted(days.items()))


def plot_grid(data_dir, cfg):
    g = cfg["grid"]
    c = {**cfg["skewt"], **{k: v for k, v in g.items() if k in cfg["skewt"]}}
    rows, cols = g["shape"]
    days = list(by_day(data_dir).items())[: rows * cols]

    fig, axes = plt.subplots(rows, cols, sharex=True, sharey=True,
                             figsize=figsize(g["size_cm"]),
                             gridspec_kw={"wspace": g.get("wspace", 0.05),
                                          "hspace": g.get("hspace", 0.05)})
    axes = axes.ravel()
    for ax, (day, files) in zip(axes, days):
        sx, _ = skewt_background(ax, c, mr_labels=g.get("mixing_ratio_labels", False))
        for hour, f in sorted(files.items()):
            df, _ = load_sounding(f)
            skewt_profile(ax, df, sx, cfg, c, lw=g.get("line_width", 1.1),
                          ls=g["linestyles"].get(f"{hour:02d}", "-"))
        label = g["day_label"].format(day=int(day[6:]), month=RZYMSKIE[int(day[4:6]) - 1])
        ax.text(*g.get("label_xy", [0.96, 0.96]), label, transform=ax.transAxes,
                ha="right", va="top", fontsize=g.get("label_size", 10),
                bbox=dict(boxstyle="square,pad=0.15", fc="white", ec="none", alpha=0.85),
                zorder=10)
    for ax in axes[len(days):]:
        ax.set_visible(False)

    # opisy tylko na brzegach; skrajne etykiety osi x nie zachodzą na sąsiada
    for i, ax in enumerate(axes):
        ax.tick_params(labelleft=i % cols == 0, labelbottom=i // cols == rows - 1)
    xt = [x for x in axes[0].get_xticks() if c["t_min"] < x < c["t_max"]]
    axes[0].set_xticks(xt)
    fig.subplots_adjust(**g.get("margins", {}))
    fig.supxlabel(c["xlabel"], y=g.get("xlabel_y", 0.02))
    fig.supylabel(c["ylabel"], x=g.get("ylabel_x", 0.02))
    return fig


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data_dir", help="katalog data/ z podkatalogiem sounding/")
    ap.add_argument("--plot-config", help="plik parametrów wykresów (domyślnie plot_config.yaml)")
    ap.add_argument("--out", help="katalog na rysunki (domyślnie <miejsce>/figures)")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()

    pcfg = load_plot_config(a.plot_config)
    cfg = pcfg["sounding"]
    data = Path(a.data_dir)
    out = Path(a.out) if a.out else data.parent / "figures"
    out.mkdir(parents=True, exist_ok=True)
    fig = plot_grid(data, cfg)
    path = out / f"{cfg['grid']['name']}.{pcfg['style']['format']}"
    fig.savefig(path)
    print(path)
    if a.show:
        plt.show()


if __name__ == "__main__":
    main()
