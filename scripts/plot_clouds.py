"""Podstawa chmur w czasie – porównanie METAR i SYNOP na jednym wykresie.

Użycie:
    python scripts/plot_clouds.py wroclaw/data
    python scripts/plot_clouds.py wroclaw/data --ymax 600 --name chmury_nisko

Co jest na wykresie (parametry w plot_config.yaml, sekcja clouds):
- METAR: każda zgłoszona warstwa jako pozioma kreska (kolor = FEW/SCT/BKN/OVC),
  linia pułapu (najniższa BKN/OVC), widzialność pionowa VV przy mgle oraz
  znacznik NSC/CAVOK na granicy 1500 m – powyżej niej METAR nie podaje chmur
  (poza Cb/TCU), więc NSC/CAVOK nie znaczy „bezchmurnie”.
- SYNOP: kod h daje tylko przedział – pionowy pasek od dolnej do górnej granicy;
  h=9 przy N>0 to „≥2500 m”, N=0 – bezchmurnie, N=9 z h=/ – niebo niewidoczne;
  dokładne warstwy z sekcji 333 (8NsChshs, krok 30 m) jako romby.
Wysokości: METAR – setki stóp × 30,48 m, nad poziomem lotniska; SYNOP – nad gruntem
stacji (EPWR i 12424 to ten sam punkt). SYNOP obserwuje się ok. 10 min przed
pełną godziną, METAR o pełnej i o wpół.
"""

import argparse
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from decode_obs import H_RANGE, metar_layers, synop_layers
from plot_pollution import sounding_times
from plot_style import RZYMSKIE, figsize, load_plot_config, place_name


def load(data_dir, kind):
    files = [f for f in sorted((Path(data_dir) / kind).glob("*.csv")) if not f.stem.endswith("_raw")]
    if not files:
        raise SystemExit(f"brak danych {kind} w {data_dir} – uruchom fetch_data.py --only {kind}")
    return pd.read_csv(files[0], parse_dates=["czas_utc"])


def plot_clouds(data_dir, cfg, ymax=None):
    ymax = ymax or cfg["ymax"]
    shift = pd.Timedelta(hours=cfg.get("utc_offset_h", 0))
    cm, cs = cfg["metar"], cfg["synop"]
    m, s = load(data_dir, "metar"), load(data_dir, "synop")
    m["t"], s["t"] = m["czas_utc"] + shift, s["czas_utc"] + shift

    fig, ax = plt.subplots(figsize=figsize(cfg["size_cm"]))
    handles = []
    top = ymax * 0.985

    # --- SYNOP: przedział h jako pasek
    w = pd.Timedelta(minutes=45)
    hs = s.dropna(subset=["podstawa_chmur_kod"])
    hs = hs[hs["zachmurzenie_okty"] != 0]
    lo = hs["podstawa_chmur_kod"].map(lambda h: H_RANGE[int(h)][0])
    hi = hs["podstawa_chmur_kod"].map(lambda h: H_RANGE[int(h)][1] or ymax)
    is9 = hs["podstawa_chmur_kod"] == 9
    ax.bar(hs["t"][~is9], (hi - lo)[~is9], bottom=lo[~is9], width=w, color=cs["h_color"],
           alpha=0.35, lw=0, zorder=1)
    ax.bar(hs["t"][is9], (hi - lo)[is9], bottom=lo[is9], width=w, facecolor="none",
           edgecolor=cs["h_color"], hatch="////", lw=0, zorder=1)
    handles += [Patch(color=cs["h_color"], alpha=0.35, label=cs["h_label"]),
                Patch(facecolor="none", edgecolor=cs["h_color"], hatch="////", label=cs["h9_label"])]

    clear = s[s["zachmurzenie_okty"] == 0]
    ax.plot(clear["t"], np.full(len(clear), top), "o", mfc="none", mec=cs["clear"]["color"],
            ms=4, mew=0.9, clip_on=False, zorder=4)
    handles.append(Line2D([], [], ls="", marker="o", mfc="none", mec=cs["clear"]["color"],
                          ms=4, label=cs["clear"]["label"]))

    obsc = s[(s["zachmurzenie_okty"] == 9) & s["podstawa_chmur_kod"].isna()]
    ax.plot(obsc["t"], np.zeros(len(obsc)), "x", color=cs["obscured"]["color"], ms=4.5, mew=1,
            clip_on=False, zorder=5)
    handles.append(Line2D([], [], ls="", marker="x", color=cs["obscured"]["color"], ms=4.5,
                          label=cs["obscured"]["label"]))

    # --- SYNOP 333: dokładne warstwy
    pts = [(t, h) for t, raw in zip(s["t"], s["raw"]) for _, _, h in synop_layers(raw)
           if h is not None]
    if pts:
        t_l, h_l = zip(*pts)
        ax.plot(t_l, np.minimum(h_l, top), "D", ms=3.2, color=cs["layers"]["color"],
                mec="white", mew=0.4, zorder=6)
        handles.append(Line2D([], [], ls="", marker="D", ms=3.5, color=cs["layers"]["color"],
                              label=cs["layers"]["label"]))

    # --- METAR: pułap, warstwy, VV, NSC/CAVOK
    if cm["ceiling"]["show"]:
        ax.plot(m["t"], m["podstawa_pulapu"], color=cm["ceiling"]["color"], lw=0.6,
                alpha=0.6, zorder=2)
        handles.append(Line2D([], [], color=cm["ceiling"]["color"], lw=0.8,
                              label=cm["ceiling"]["label"]))

    lay = pd.DataFrame([(t, c, h, typ) for t, raw in zip(m["t"], m["raw"])
                        for c, h, typ in metar_layers(raw) if h is not None],
                       columns=["t", "cover", "h", "typ"])
    for c, color in cm["cover_colors"].items():
        d = lay[(lay["cover"] == c) & (lay["h"] <= ymax)]
        ax.plot(d["t"], d["h"], "_", color=color, ms=cm["marker_size"], mew=2, zorder=3)
        handles.append(Line2D([], [], ls="", marker="_", ms=cm["marker_size"], mew=2.5,
                              color=color, label=cm["cover_labels"][c]))
    # warstwy powyżej zakresu osi: jedna strzałka nad krawędzią (najniższa z nich)
    above = lay[lay["h"] > ymax].sort_values("h").drop_duplicates("t")
    if len(above):
        ax.plot(above["t"], np.full(len(above), ymax * 1.015), "^", ms=2.6, clip_on=False,
                color="0.35", zorder=3)
        handles.append(Line2D([], [], ls="", marker="^", ms=3.5, color="0.35",
                              label=f"METAR warstwa > {ymax:g} m"))
    for _, r in lay[lay["typ"].notna()].iterrows():
        ax.annotate(r["typ"], (r["t"], min(r["h"], top)), xytext=(0, 3),
                    textcoords="offset points", ha="center", fontsize=7)

    vv = m.dropna(subset=["widzialnosc_pionowa"])
    ax.plot(vv["t"], vv["widzialnosc_pionowa"], "v", color=cm["vv"]["color"], ms=3.5,
            clip_on=False, zorder=5)
    handles.append(Line2D([], [], ls="", marker="v", color=cm["vv"]["color"], ms=4,
                          label=cm["vv"]["label"]))

    nsc = m[m["cavok"].eq(True) | m["chmury"].fillna("").str.startswith("brak")]
    lim = cfg["metar_limit"]
    ax.plot(nsc["t"], np.full(len(nsc), lim), "^", mfc="none", mec=cm["nsc"]["color"],
            ms=3.5, mew=0.8, zorder=4)
    handles.append(Line2D([], [], ls="", marker="^", mfc="none", mec=cm["nsc"]["color"],
                          ms=4, label=cm["nsc"]["label"]))
    if lim < ymax:
        ax.axhline(lim, color="0.4", lw=0.7, ls="--", zorder=1)
        ax.text(1.0, lim, f" {lim} m", transform=ax.get_yaxis_transform(), va="center",
                fontsize=8, color="0.3", clip_on=False)

    # --- terminy sondaży
    sc = cfg.get("soundings") or {}
    if sc.get("show"):
        for ts in sounding_times(data_dir):
            ax.axvline(ts + shift - pd.Timedelta(hours=1), color=sc.get("color", "0.55"),
                       lw=0.6, ls=":", zorder=0)
        handles.append(Line2D([], [], color=sc.get("color", "0.55"), lw=0.6, ls=":",
                              label="termin sondażu"))

    # --- osie
    t0 = min(m["t"].min(), s["t"].min()).floor("D")
    t1 = max(m["t"].max(), s["t"].max()).ceil("D")
    ax.set_xlim(t0, t1)
    ax.set_ylim(0, ymax)
    ax.xaxis.set_major_locator(mdates.DayLocator())
    ax.xaxis.set_minor_locator(mdates.HourLocator(byhour=range(0, 24, 3)))
    ax.xaxis.set_major_formatter(plt.FuncFormatter(
        lambda x, _: (lambda d: f"{d.day} {RZYMSKIE[d.month - 1]}")(mdates.num2date(x))))
    ax.grid(True, which="major")
    ax.grid(True, which="minor", axis="x", color=plt.rcParams["grid.color"], lw=0.3, alpha=0.5)
    ax.set_xlabel(cfg["xlabel"].format(year=t0.year))
    ax.set_ylabel(cfg["ylabel"])
    ax.set_title(cfg["title"].format(place=place_name(Path(data_dir).parent)), pad=10)
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.2),
              ncol=cfg.get("legend_ncol", 3), fontsize=plt.rcParams["legend.fontsize"] - 1.5,
              frameon=False, columnspacing=1.2, handletextpad=0.4)
    return fig


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data_dir", help="katalog data/ z podkatalogami metar/ i synop/")
    ap.add_argument("--plot-config", help="plik parametrów wykresów (domyślnie plot_config.yaml)")
    ap.add_argument("--out", help="katalog na rysunki (domyślnie <miejsce>/figures)")
    ap.add_argument("--ymax", type=float, help="górna granica osi wysokości [m], nadpisuje config")
    ap.add_argument("--name", default="podstawa_chmur", help="nazwa pliku bez rozszerzenia")
    ap.add_argument("--no-zoom", action="store_true", help="bez rysunku zbliżenia (zoom_ymax)")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()

    pcfg = load_plot_config(a.plot_config)
    data = Path(a.data_dir)
    out = Path(a.out) if a.out else data.parent / "figures"
    out.mkdir(parents=True, exist_ok=True)
    cfg, ext = pcfg["clouds"], pcfg["style"]["format"]
    figs = {a.name: a.ymax}
    if cfg.get("zoom_ymax") and not a.no_zoom and a.ymax is None:
        figs[f"{a.name}_nisko"] = cfg["zoom_ymax"]
    for name, ymax in figs.items():
        fig = plot_clouds(data, cfg, ymax=ymax)
        path = out / f"{name}.{ext}"
        fig.savefig(path)
        print(path)
        if not a.show:
            plt.close(fig)
    if a.show:
        plt.show()


if __name__ == "__main__":
    main()
