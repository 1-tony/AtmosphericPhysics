"""Meteogram chmur z depesz METAR i SYNOP – dwa pasy ze wspólną osią czasu.

Użycie:
    sondaz clouds wroclaw/data
    sondaz clouds wroclaw/data --out report/img

Pasy (parametry w plot_config.yaml, sekcja clouds):
1. Zachmurzenie [okty]: ogólne (SYNOP N) i chmur niskich (SYNOP Nh).
2. Podstawa warstw chmur [m] do 1500 m – granicy, do której METAR podaje chmury.
   Warstwy METAR i SYNOP (sekcja 333) to jedna kreska w kolorze klasy pokrycia:
   FEW 1–2, SCT 3–4, BKN 5–7, OVC 8 okt. Gruba kreska na górnej krawędzi – brak
   chmur poniżej 1500 m (NSC/CAVOK).
W obu pasach tło: niebo niewidoczne / mgła (METAR VV albo SYNOP N=9).
Górna oś czasu – UTC (jak w depeszach), dolna – czas lokalny wg date.timezone miejsca.
"""

import argparse
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.legend_handler import HandlerTuple
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from .decode_obs import metar_layers, synop_layers
from .plot_style import RZYMSKIE, figsize, load_plot_config, utc_offset_h

COVER_CLASS = {"FEW": 0, "SCT": 1, "BKN": 2, "OVC": 3}


def octa_class(n):
    """Okty → klasa METAR: 1–2 FEW, 3–4 SCT, 5–7 BKN, 8 OVC (inne – brak)."""
    if n is None or not 1 <= n <= 8:
        return None
    return (n - 1) // 2 if n < 5 else 2 if n < 8 else 3


def load(data_dir, kind):
    files = [f for f in sorted((Path(data_dir) / kind).glob("*.csv")) if not f.stem.endswith("_raw")]
    if not files:
        raise SystemExit(f"brak danych {kind} w {data_dir} – uruchom fetch_data.py --only {kind}")
    return pd.read_csv(files[0], parse_dates=["czas_utc"])


def spans(times, half):
    """Scala chwile w przedziały [t-half, t+half] (sąsiednie się łączą)."""
    out = []
    for t in sorted(times):
        if out and t - half <= out[-1][1]:
            out[-1][1] = max(out[-1][1], t + half)
        else:
            out.append([t - half, t + half])
    return out


def hourly(s, col):
    """Seria godzinowa na pełnej siatce (brak depeszy = NaN, żeby nie łączyć dziur)."""
    x = s.set_index("t")[col]
    x = x[~x.index.duplicated()]
    return x.reindex(pd.date_range(x.index.min(), x.index.max(), freq="h"))


def panel_cover(ax, s, c):
    for key, col in (("n", "zachmurzenie_okty"), ("nh", "chmury_niskie_okty")):
        x = hourly(s, col)
        ax.fill_between(x.index, x.where(x <= 8), step="mid", color=c[key]["color"], lw=0,
                        zorder=1)
    ax.set_ylim(0, 8)
    ax.set_yticks([0, 2, 4, 6, 8])
    ax.yaxis.set_minor_locator(plt.NullLocator())
    ax.set_ylabel(c["ylabel"])
    return [Patch(color=c[k]["color"], label=c[k]["label"]) for k in ("n", "nh")]


def panel_base(ax, s, m, b, ymax):
    lay = [(t, COVER_CLASS.get(c), h) for t, raw in zip(m["t"], m["raw"])
           for c, h, _ in metar_layers(raw)]
    lay += [(t, octa_class(ns), h) for t, raw in zip(s["t"], s["raw"])
            for ns, _, h in synop_layers(raw)]
    lay = pd.DataFrame(lay, columns=["t", "k", "h"]).dropna()
    for k, color in enumerate(b["layer_colors"]):
        d = lay[(lay["k"] == k) & (lay["h"] <= ymax)]
        ax.plot(d["t"], d["h"], "_", color=color, ms=b["marker_size"], mew=1.6, zorder=3)

    nsc = m[m["cavok"].eq(True) | m["chmury"].fillna("").str.startswith("brak")]
    for a, z in spans(nsc["t"], pd.Timedelta(minutes=15)):
        ax.plot([a, z], [ymax, ymax], color=b["nsc"]["color"], lw=4, solid_capstyle="butt",
                clip_on=False, zorder=4)

    if b.get("yscale") == "sqrt":
        ax.set_yscale("function", functions=(lambda y: np.sqrt(np.clip(y, 0, None)), np.square))
    ax.set_ylim(0, ymax)
    ax.set_yticks([t for t in b["yticks"] if t <= ymax])
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:g}"))
    ax.yaxis.set_minor_locator(plt.NullLocator())
    ax.set_ylabel(b["ylabel"])
    layers = tuple(Line2D([], [], ls="", marker="_", ms=5, mew=2, color=c) for c in b["layer_colors"])
    return [(layers, b["layer_label"]),
            (Line2D([], [], color=b["nsc"]["color"], lw=4), b["nsc"]["label"])]


def plot_clouds(data_dir, cfg, ymax=None):
    m, s = load(data_dir, "metar"), load(data_dir, "synop")
    off = utc_offset_h(Path(data_dir).parent, s["czas_utc"].min())
    m["t"], s["t"] = (x["czas_utc"] + pd.Timedelta(hours=off) for x in (m, s))
    ymax = ymax or cfg["base"]["ymax"]

    fig, (axc, axb) = plt.subplots(2, 1, sharex=True, figsize=figsize(cfg["size_cm"]),
                                   gridspec_kw={"height_ratios": cfg["height_ratios"],
                                                "hspace": cfg.get("hspace", 0.08)})
    handles = panel_cover(axc, s, cfg["cover"]) + panel_base(axb, s, m, cfg["base"], ymax)

    # tło w obu pasach: niebo niewidoczne / mgła
    fog = list(m.loc[m["widzialnosc_pionowa"].notna(), "t"])
    fog += list(s.loc[(s["zachmurzenie_okty"] == 9) & s["podstawa_chmur_kod"].isna(), "t"])
    o = cfg["obscured"]
    for a, z in spans(fog, pd.Timedelta(minutes=20)):
        for ax in (axc, axb):
            ax.axvspan(a, z, color=o["color"], lw=0, zorder=0)
    handles.insert(2, Patch(color=o["color"], label=o["label"]))

    t0 = min(m["t"].min(), s["t"].min()).floor("D")
    for ax in (axc, axb):
        ax.set_xlim(t0, max(m["t"].max(), s["t"].max()).ceil("D"))
        ax.xaxis.set_major_locator(mdates.DayLocator())
        ax.xaxis.set_minor_locator(mdates.HourLocator(byhour=range(0, 24, 6)))
        ax.grid(True, which="major", color=plt.rcParams["grid.color"], lw=0.5)
        ax.grid(True, which="minor", axis="x", color=plt.rcParams["grid.color"], lw=0.3, alpha=0.6)
        ax.tick_params(axis="x", which="both", top=False)
    axb.xaxis.set_major_formatter(plt.FuncFormatter(
        lambda x, _: (lambda d: f"{d.day} {RZYMSKIE[d.month - 1]}")(mdates.num2date(x))))
    axb.set_xlabel(cfg["xlabel"].format(year=t0.year, offset=off))

    top = axc.secondary_xaxis("top", functions=(lambda x: x - off / 24, lambda x: x + off / 24))
    top.xaxis.set_major_locator(mdates.HourLocator(byhour=[0, 12]))
    top.xaxis.set_major_formatter(mdates.DateFormatter("%H"))
    top.set_xlabel("UTC", labelpad=2)

    hs = [h if isinstance(h, tuple) else (h, h.get_label()) for h in handles]
    fig.legend([h for h, _ in hs], [l for _, l in hs], loc="lower center", frameon=False,
               ncol=cfg.get("legend_ncol", 3), handler_map={tuple: HandlerTuple(ndivide=None)},
               columnspacing=1.2, handlelength=1.8)
    fig.subplots_adjust(**cfg.get("margins", {}))
    fig.align_ylabels([axc, axb])
    return fig


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("data_dir", help="katalog data/ z podkatalogami metar/ i synop/")
    ap.add_argument("--plot-config", help="plik parametrów wykresów (domyślnie plot_config.yaml)")
    ap.add_argument("--out", help="katalog na rysunki (domyślnie <miejsce>/figures)")
    ap.add_argument("--ymax", type=float, help="górna granica osi podstawy [m], nadpisuje config")
    ap.add_argument("--name", default="chmury", help="nazwa pliku bez rozszerzenia")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args(argv)

    pcfg = load_plot_config(a.plot_config)
    data = Path(a.data_dir)
    out = Path(a.out) if a.out else data.parent / "figures"
    out.mkdir(parents=True, exist_ok=True)
    fig = plot_clouds(data, pcfg["clouds"], ymax=a.ymax)
    path = out / f"{a.name}.{pcfg['style']['format']}"
    fig.savefig(path, bbox_inches=fig.bbox_inches)   # dokładnie size_cm – marginesy z configu
    print(path)
    if a.show:
        plt.show()


if __name__ == "__main__":
    main()
