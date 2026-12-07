"""Siatki sondaży: jeden panel na dzień, w każdym sondaż 00 i 12 UTC.

Dwa rodzaje (--kind): skewT (diagram do p_top) i height (T, Td w funkcji
wysokości nad gruntem do zmax).

Użycie:
    sondaz grid wroclaw/data
    sondaz grid wroclaw/data --out report/img

Bez legendy i wiatru – opis linii należy do podpisu rysunku w raporcie
(kolory T / Td osobno dla terminu 00 i 12 UTC). Panele mają wspólne osie, opisy tylko
na brzegach siatki. Parametry: plot_config.yaml, sekcja sounding.grid
i sounding.grid.height (brakujące klucze diagramu skew-T brane są z sounding.skewt).
"""

import argparse
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from .plot_sounding import load_sounding, skewt_background, skewt_profile
from .plot_style import RZYMSKIE, figsize, load_plot_config


def by_day(data_dir):
    """{data: {godzina UTC: plik}} z plików <stacja>_RRRRMMDD_HHZ.csv."""
    days = defaultdict(dict)
    for f in sorted((Path(data_dir) / "sounding").glob("*_??Z.csv")):
        d, h = f.stem.split("_")[1:3]
        days[d][int(h[:2])] = f
    return dict(sorted(days.items()))


def day_label(ax, day, g):
    label = g["day_label"].format(day=int(day[6:]), month=RZYMSKIE[int(day[4:6]) - 1])
    ax.text(*g.get("label_xy", [0.96, 0.96]), label, transform=ax.transAxes,
            ha="right", va="top", fontsize=g.get("label_size", 10),
            bbox=dict(boxstyle="square,pad=0.15", fc="white", ec="none", alpha=0.85),
            zorder=10)


def term_colors(g, hour, cfg):
    return g.get("colors", {}).get(f"{hour:02d}", cfg["colors"])


def draw_skewt(ax, files, cfg, g, c):
    sx, _ = skewt_background(ax, c, mr_labels=g.get("mixing_ratio_labels", False))
    for hour, f in sorted(files.items()):
        df, _ = load_sounding(f)
        skewt_profile(ax, df, sx, cfg, c, colors=term_colors(g, hour, cfg),
                      lw=g.get("line_width", 1.1))


def draw_height(ax, files, cfg, g, h):
    """T i Td w funkcji wysokości nad gruntem; zwraca (min, max) temperatur w panelu."""
    lo, hi = [], []
    for hour, f in sorted(files.items()):
        df, _ = load_sounding(f)
        z = df["z"] - df["z"].iloc[0]
        d = df[z <= h["zmax"]].assign(zagl=z)
        col = term_colors(g, hour, cfg)
        for var in ("T", "Td"):
            ax.plot(d[var], d["zagl"], color=col[var], lw=g.get("line_width", 1.1), zorder=5)
        lo.append(d[["T", "Td"]].min().min())
        hi.append(d[["T", "Td"]].max().max())
    if h.get("zero_line", True):
        ax.axvline(0, color="0.35", lw=0.7, ls="--", zorder=1)
    ax.set_ylim(0, h["zmax"])
    ax.grid(True, which="major")
    # ax.minorticks_off()
    ax.tick_params(which="both", top=False, right=False)
    return min(lo), max(hi)


def plot_grid(data_dir, cfg, kind="skewT"):
    g = cfg["grid"]
    days = list(by_day(data_dir).items())
    if g["shape"] == "auto":
        cols = min(len(days), 4)
        rows = -(-len(days) // cols)
    else:
        rows, cols = g["shape"]
    days = days[: rows * cols]

    fig, axes = plt.subplots(rows, cols, sharex=True, sharey=True,
                             figsize=figsize(g["size_cm"]),
                             gridspec_kw={"wspace": g.get("wspace", 0.05),
                                          "hspace": g.get("hspace", 0.05)})
    axes = np.atleast_1d(axes).ravel()
    if kind == "skewT":
        c = {**cfg["skewt"], **{k: v for k, v in g.items() if k in cfg["skewt"]}}
        for ax, (day, files) in zip(axes, days):
            draw_skewt(ax, files, cfg, g, c)
            day_label(ax, day, g)
        xlim = (c["t_min"], c["t_max"])
        step = g.get("t_step", 10)
        axes[0].set_xticks(np.arange(np.ceil(xlim[0] / step) * step, xlim[1] + 0.1, step))
        xlabel, ylabel = c["xlabel"], c["ylabel"]
    else:
        h = g["height"]
        ranges = []
        for ax, (day, files) in zip(axes, days):
            ranges.append(draw_height(ax, files, cfg, g, h))
            day_label(ax, day, g)
        step = h.get("t_step", 5)
        if h.get("t_range", "auto") == "auto":
            xlim = (np.floor(min(r[0] for r in ranges) / step) * step,
                    np.ceil(max(r[1] for r in ranges) / step) * step)
        else:
            xlim = tuple(h["t_range"])
        axes[0].set_xlim(*xlim)
        axes[0].set_xticks(np.arange(xlim[0], xlim[1] + 0.1, step))
        xlabel, ylabel = h["xlabel"], h["ylabel"]
    for ax in axes[len(days):]:
        ax.set_visible(False)

    # opisy tylko na brzegach; skrajne etykiety osi x nie zachodzą na sąsiada
    for i, ax in enumerate(axes):
        ax.tick_params(labelleft=i % cols == 0, labelbottom=i // cols == rows - 1)
    axes[0].set_xticks([x for x in axes[0].get_xticks() if xlim[0] < x < xlim[1]])
    if kind != "skewT":   # górna etykieta wysokości zachodziłaby na 0 panelu wyżej
        yt = axes[0].get_yticks()
        axes[0].set_yticks([y for y in yt if 0 <= y < h["zmax"]])
    fig.subplots_adjust(**g.get("margins", {}))
    fig.supxlabel(xlabel, y=g.get("xlabel_y", 0.02))
    fig.supylabel(ylabel, x=g.get("ylabel_x", 0.02))
    return fig


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("data_dir", help="katalog data/ z podkatalogiem sounding/")
    ap.add_argument("--plot-config", help="plik parametrów wykresów (domyślnie plot_config.yaml)")
    ap.add_argument("--out", help="katalog na rysunki (domyślnie <miejsce>/figures)")
    ap.add_argument("--kind", nargs="+", choices=["skewT", "height"], default=["skewT", "height"],
                    help="rodzaj siatki (domyślnie obie)")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args(argv)

    pcfg = load_plot_config(a.plot_config)
    cfg = pcfg["sounding"]
    data = Path(a.data_dir)
    out = Path(a.out) if a.out else data.parent / "figures"
    out.mkdir(parents=True, exist_ok=True)
    for kind in a.kind:
        fig = plot_grid(data, cfg, kind)
        name = cfg["grid"]["name"] if kind == "skewT" else cfg["grid"]["height"]["name"]
        path = out / f"{name}.{pcfg['style']['format']}"
        fig.savefig(path, bbox_inches=fig.bbox_inches)   # dokładnie size_cm – marginesy z configu
        print(path)
        if not a.show:
            plt.close(fig)
    if a.show:
        plt.show()


if __name__ == "__main__":
    main()
