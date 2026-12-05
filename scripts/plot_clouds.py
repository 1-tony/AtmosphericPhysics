"""Meteogram chmur – METAR i SYNOP na trzech pasach ze wspólną osią czasu.

Użycie:
    python scripts/plot_clouds.py wroclaw/data
    python scripts/plot_clouds.py wroclaw/data --ymax 1000 --name chmury_nisko

Pasy (od góry; parametry w plot_config.yaml, sekcja clouds):
1. Rodzaje chmur z SYNOP (grupa 8NhCLCMCH): skróty CH / CM / CL co `every_h` godzin.
2. Zachmurzenie [okty]: pola SYNOP N (ogólne) i Nh (niskie), linia METAR –
   największe pokrycie (FEW≈1,5, SCT≈3,5, BKN≈6, OVC=8); N=9 = niebo niewidoczne.
3. Podstawa chmur [m], skala pierwiastkowa:
   - SYNOP h – tylko przedział (pasek), h=9 przy N>0 – „≥2500 m”;
   - METAR – każda warstwa jako kreska w kolorze pokrycia; METAR podaje chmury
     tylko poniżej 1500 m (i Cb/TCU), więc NSC/CAVOK to odcinek na tej granicy,
     a nie „bezchmurnie”;
   - SYNOP sekcja 333 (8NsChshs) – romby w kolorze rodzaju, wielkość ~ okty;
   - tło: niebo niewidoczne / mgła (METAR VV albo SYNOP N=9).
Górna oś czasu – UTC (jak w depeszach), dolna – UTC + utc_offset_h.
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

from decode_obs import CH_ABBR, CL_ABBR, CM_ABBR, H_RANGE, metar_layers, synop_layers
from plot_pollution import sounding_times
from plot_style import RZYMSKIE, figsize, load_plot_config, place_name

H30 = pd.Timedelta(minutes=30)


def load(data_dir, kind):
    files = [f for f in sorted((Path(data_dir) / kind).glob("*.csv")) if not f.stem.endswith("_raw")]
    if not files:
        raise SystemExit(f"brak danych {kind} w {data_dir} – uruchom fetch_data.py --only {kind}")
    return pd.read_csv(files[0], parse_dates=["czas_utc"])


def spans(times, half):
    """Scala chwile w przedziały [t-half, t+half] (sąsiednie się łączą)."""
    out = []
    for t in sorted(times):
        a, b = t - half, t + half
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def legend_right(ax, handles, size):
    """Legenda na prawo od osi; element (krotka uchwytów, opis) = kilka znaczków w jednym wierszu."""
    hs, ls = [], []
    for h in handles:
        if isinstance(h, tuple):
            hs.append(h[0]); ls.append(h[1])
        else:
            hs.append(h); ls.append(h.get_label())
    ax.legend(hs, ls, loc="upper left", bbox_to_anchor=(1.005, 1.0),
              handler_map={tuple: HandlerTuple(ndivide=None, pad=0.1)},
              fontsize=size, frameon=False, handlelength=1.6, handletextpad=0.5,
              borderaxespad=0.0, labelspacing=0.35)


# ------------------------------------------------------------------ pasy ---

def panel_genus(ax, s, cfg, size):
    g = cfg["genus"]
    rows = [("CH", "ch_kod", CH_ABBR), ("CM", "cm_kod", CM_ABBR), ("CL", "cl_kod", CL_ABBR)]
    sel = s[s["czas_utc"].dt.hour % g["every_h"] == 0]
    for y, (name, col, abbr) in zip((2, 1, 0), rows):
        if col not in sel:
            continue
        for t, code in zip(sel["t"], sel[col]):
            if pd.notna(code) and int(code) in abbr:
                ax.text(t, y, abbr[int(code)], ha="center", va="center",
                        fontsize=g["font_size"], color=g["colors"][name])
    ax.set_ylim(-0.6, 2.6)
    ax.set_yticks([2, 1, 0], ["CH", "CM", "CL"])
    ax.tick_params(axis="y", which="both", length=0, right=False)
    ax.yaxis.set_minor_locator(plt.NullLocator())
    ax.grid(False, axis="y")
    legend_right(ax, [Line2D([], [], ls="", label=f"rodzaje chmur (SYNOP), co {g['every_h']} h")],
                 size)


def hourly(s, col):
    """Seria godzinowa na pełnej siatce (brak depeszy = NaN, żeby nie łączyć dziur)."""
    x = s.set_index("t")[col]
    x = x[~x.index.duplicated()]
    return x.reindex(pd.date_range(x.index.min(), x.index.max(), freq="h"))


def panel_cover(ax, s, m, cfg, size):
    c = cfg["cover"]
    n = hourly(s, "zachmurzenie_okty")
    nh = hourly(s, "chmury_niskie_okty")
    ax.fill_between(n.index, n.where(n <= 8), step="mid", color=c["n_color"], lw=0, zorder=1)
    ax.fill_between(nh.index, nh.where(nh <= 8), step="mid", color=c["nh_color"], lw=0,
                    zorder=2)
    for a, z in spans(n.index[n == 9], H30):
        ax.axvspan(a, z, facecolor="none", edgecolor="0.6", hatch="////", lw=0, zorder=1)
    ax.plot(m["t"], m["zachmurzenie_okty"], color=c["metar_color"], lw=0.9,
            drawstyle="steps-mid", zorder=3)
    ax.set_ylim(0, 8.6)
    ax.set_yticks([0, 2, 4, 6, 8])
    ax.yaxis.set_minor_locator(plt.NullLocator())
    ax.set_ylabel(c["ylabel"])
    L = c["labels"]
    legend_right(ax, [Patch(color=c["n_color"], label=L["n"]),
                      Patch(color=c["nh_color"], label=L["nh"]),
                      Line2D([], [], color=c["metar_color"], lw=1, label=L["metar"]),
                      Patch(facecolor="none", edgecolor="0.6", hatch="////",
                            label=L["obscured"])], size)


def panel_base(ax, s, m, cfg, size, ymax):
    b = cfg["base"]
    ymax = ymax or b["ymax"]
    cm, cs = b["metar"], b["synop"]
    handles = []

    # tło: niebo niewidoczne / mgła
    fog_t = list(m.loc[m["widzialnosc_pionowa"].notna(), "t"])
    obsc = s[(s["zachmurzenie_okty"] == 9) & s["podstawa_chmur_kod"].isna()]
    for a, z in spans(fog_t + list(obsc["t"]), pd.Timedelta(minutes=20)):
        ax.axvspan(a, z, color=b["fog"]["color"], lw=0, zorder=0)
    handles.append(Patch(color=b["fog"]["color"], label=b["fog"]["label"]))

    # SYNOP h – przedziały (pełna godzina, sąsiednie się stykają)
    w = pd.Timedelta(hours=1)
    hs = s.dropna(subset=["podstawa_chmur_kod"])
    hs = hs[hs["zachmurzenie_okty"] != 0]
    code = hs["podstawa_chmur_kod"].astype(int)
    lo = code.map(lambda h: H_RANGE[h][0])
    hi = code.map(lambda h: H_RANGE[h][1] or ymax).clip(upper=ymax)
    is9 = code == 9
    ax.bar(hs["t"][~is9], (hi - lo)[~is9], bottom=lo[~is9], width=w, color=cs["h_color"],
           alpha=0.55, lw=0, zorder=1)
    handles.append(Patch(color=cs["h_color"], alpha=0.55, label=cs["h_label"]))
    if is9.any():
        ax.bar(hs["t"][is9], (hi - lo)[is9], bottom=lo[is9], width=w, facecolor="none",
               edgecolor=cs["h_color"], hatch="////", lw=0, zorder=1)
        handles.append(Patch(facecolor="none", edgecolor=cs["h_color"], hatch="////",
                             label=cs["h9_label"]))

    # METAR – granica raportowania i NSC/CAVOK
    lim = b["metar_limit"]
    ax.axhline(lim, color="0.45", lw=0.6, ls="--", zorder=1)
    nsc = m[m["cavok"].eq(True) | m["chmury"].fillna("").str.startswith("brak")]
    for a, z in spans(nsc["t"], pd.Timedelta(minutes=15)):
        ax.plot([a, z], [lim, lim], color=cm["nsc_color"], lw=3.5, solid_capstyle="butt",
                zorder=2)
    handles.append(Line2D([], [], color=cm["nsc_color"], lw=3.5,
                          label=f"{cm['nsc_label']} (< {lim} m brak)"))

    # METAR – warstwy
    lay = pd.DataFrame([(t, c, h) for t, raw in zip(m["t"], m["raw"])
                        for c, h, _ in metar_layers(raw) if h is not None],
                       columns=["t", "cover", "h"])
    for c, color in cm["cover_colors"].items():
        d = lay[(lay["cover"] == c) & (lay["h"] <= ymax)]
        ax.plot(d["t"], d["h"], "_", color=color, ms=cm["marker_size"], mew=1.8, zorder=3)
    cover_h = tuple(Line2D([], [], ls="", marker="_", ms=5, mew=2.2, color=col)
                    for col in cm["cover_colors"].values())
    handles.append((cover_h, cm["cover_label"]))

    # SYNOP 333 – warstwy (rodzaj = kolor, wielkość ~ okty)
    pts = [(t, ns, g, h) for t, raw in zip(s["t"], s["raw"])
           for ns, g, h in synop_layers(raw) if h is not None and h <= ymax]
    colors = cs["layer_colors"]
    genera = []
    for genus in sorted({p[2] for p in pts if p[2]}):
        sel = [p for p in pts if p[2] == genus]
        col = colors.get(genus, colors["default"])
        ax.scatter([p[0] for p in sel], [p[3] for p in sel],
                   s=[(2.5 + 0.45 * (p[1] or 4)) ** 2 for p in sel], marker="D", color=col,
                   edgecolors="white", linewidths=0.4, zorder=4)
        genera.append((genus, col))
    if genera:
        handles.append((tuple(Line2D([], [], ls="", marker="D", ms=4, color=col)
                              for _, col in genera),
                        cs["layer_label"].format(genus="/".join(g for g, _ in genera))))

    if b.get("yscale") == "sqrt":
        ax.set_yscale("function", functions=(lambda y: np.sqrt(np.clip(y, 0, None)),
                                             lambda y: np.square(y)))
    ax.set_ylim(0, ymax)
    ax.set_yticks([t for t in b["yticks"] if t <= ymax])
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:g}"))
    ax.yaxis.set_minor_locator(plt.NullLocator())
    ax.set_ylabel(b["ylabel"])
    legend_right(ax, handles, size)


# -------------------------------------------------------------- całość ---

def plot_clouds(data_dir, cfg, ymax=None):
    off = cfg.get("utc_offset_h", 0)
    shift = pd.Timedelta(hours=off)
    m, s = load(data_dir, "metar"), load(data_dir, "synop")
    m["t"], s["t"] = m["czas_utc"] + shift, s["czas_utc"] + shift
    size = cfg.get("legend_size", 8.5)

    fig, (axg, axc, axb) = plt.subplots(
        3, 1, sharex=True, figsize=figsize(cfg["size_cm"]),
        gridspec_kw={"height_ratios": cfg["height_ratios"], "hspace": 0.08})
    panel_genus(axg, s, cfg, size)
    panel_cover(axc, s, m, cfg, size)
    panel_base(axb, s, m, cfg, size, ymax)

    t0 = min(m["t"].min(), s["t"].min()).floor("D")
    t1 = max(m["t"].max(), s["t"].max()).ceil("D")
    sc = cfg.get("soundings") or {}
    for ax in (axg, axc, axb):
        ax.set_xlim(t0, t1)
        ax.xaxis.set_major_locator(mdates.DayLocator())
        ax.xaxis.set_minor_locator(mdates.HourLocator(byhour=range(0, 24, 6)))
        ax.grid(True, which="major", axis="x", color="0.75", lw=0.6)
        ax.grid(True, which="minor", axis="x", color=plt.rcParams["grid.color"], lw=0.3,
                alpha=0.6)
        ax.tick_params(axis="x", which="both", top=False)
        if sc.get("show"):
            for ts in sounding_times(data_dir):
                ax.axvline(ts + shift - pd.Timedelta(hours=1), color=sc.get("color", "0.55"),
                           lw=0.6, ls=":", zorder=0)
    axc.grid(True, axis="y", color=plt.rcParams["grid.color"], lw=0.4)
    axb.grid(True, axis="y", color=plt.rcParams["grid.color"], lw=0.4)

    axb.xaxis.set_major_formatter(plt.FuncFormatter(
        lambda x, _: (lambda d: f"{d.day} {RZYMSKIE[d.month - 1]}")(mdates.num2date(x))))
    axb.set_xlabel(cfg["xlabel"].format(year=t0.year))

    # górna oś: UTC
    top = axg.secondary_xaxis("top", functions=(lambda x: x - off / 24, lambda x: x + off / 24))
    top.xaxis.set_major_locator(mdates.HourLocator(byhour=[0, 12]))
    top.xaxis.set_major_formatter(mdates.DateFormatter("%H"))
    top.tick_params(labelsize=plt.rcParams["xtick.labelsize"] - 2, length=3)
    top.set_xlabel("UTC", fontsize=plt.rcParams["xtick.labelsize"] - 1, labelpad=2)

    fig.suptitle(cfg["title"].format(place=place_name(Path(data_dir).parent)),
                 fontsize=plt.rcParams["axes.titlesize"], y=1.0)
    fig.align_ylabels([axc, axb])
    return fig


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data_dir", help="katalog data/ z podkatalogami metar/ i synop/")
    ap.add_argument("--plot-config", help="plik parametrów wykresów (domyślnie plot_config.yaml)")
    ap.add_argument("--out", help="katalog na rysunki (domyślnie <miejsce>/figures)")
    ap.add_argument("--ymax", type=float, help="górna granica osi podstawy [m], nadpisuje config")
    ap.add_argument("--name", default="chmury", help="nazwa pliku bez rozszerzenia")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()

    pcfg = load_plot_config(a.plot_config)
    data = Path(a.data_dir)
    out = Path(a.out) if a.out else data.parent / "figures"
    out.mkdir(parents=True, exist_ok=True)
    fig = plot_clouds(data, pcfg["clouds"], ymax=a.ymax)
    path = out / f"{a.name}.{pcfg['style']['format']}"
    fig.savefig(path)
    print(path)
    if a.show:
        plt.show()


if __name__ == "__main__":
    main()
