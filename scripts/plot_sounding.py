"""Wykresy sondażu: profil T i Td w funkcji wysokości oraz diagram skew-T.

Użycie:
    python scripts/plot_sounding.py wroclaw/data/sounding/12425_20261106_00Z.csv
    python scripts/plot_sounding.py wroclaw/data/sounding/*_00Z.csv --zmax 5000
    python scripts/plot_sounding.py <plik.csv> --plot-config plot_config.yaml --out wroclaw/figures

Wszystkie parametry wyglądu są w plot_config.yaml (sekcje style i sounding).
Czysty matplotlib (bez MetPy). Skew-T: oś y = log p, izotermy pochylone
o `skew` °C na jednostkę ln(p0/p).
"""

import argparse
import re
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

from plot_style import MIESIACE, figsize, load_plot_config, place_name

# ----------------------------------------------------------- stałe fizyczne ---
RD, CP, LV, EPS = 287.04, 1005.7, 2.501e6, 0.622
KAPPA = RD / CP
T0 = 273.15


# ---------------------------------------------------------------- wczytanie ---
def load_sounding(path):
    path = Path(path)
    df = pd.read_csv(path, skipinitialspace=True)
    df.columns = [c.strip() for c in df.columns]
    df = df.rename(columns={
        "pressure_hPa": "p", "geopotential height_m": "z",
        "temperature_C": "T", "dew point temperature_C": "Td",
        "relative humidity_%": "RH", "mixing ratio_g/kg": "w",
        "wind direction_degree": "wdir", "wind speed_m/s": "wspd",
    })
    df = df.dropna(subset=["p", "T"])
    df = df[df["p"].diff().fillna(-1) < 0].reset_index(drop=True)  # ściśle malejące p
    meta = {}
    m = re.search(r"(\d+)_(\d{8})_(\d{2})Z", path.stem)
    if m:
        meta = {"station": m.group(1),
                "time": datetime.strptime(m.group(2) + m.group(3), "%Y%m%d%H")}
    # <miejsce>/data/sounding/plik.csv → <miejsce>
    meta["place"] = place_name(path.parents[2]) if len(path.parents) > 2 else meta.get("station", "")
    return df, meta


def tytul(cfg, meta):
    if "time" not in meta:
        return meta.get("place", "")
    t = meta["time"]
    return cfg["title"].format(
        place=meta["place"], station=meta.get("station", ""),
        date=f"{t.day} {MIESIACE[t.month - 1]} {t.year}",
        utc=f"{t:%H}", local=f"{t + timedelta(hours=1):%H:%M}")


# ---------------------------------------------------------- termodynamika ---
def es(T):            # ciśnienie pary nasyconej nad wodą [hPa], T w °C (Bolton 1980)
    return 6.112 * np.exp(17.67 * T / (T + 243.5))


def ws(T, p):         # stosunek zmieszania nasycenia [kg/kg]
    e = es(T)
    return EPS * e / (p - e)


def moist_adiabat(T_start, p):
    """Pseudoadiabata od T_start [°C] przy p[0], całkowana RK4 po p."""
    def dTdp(T, pp):
        Tk = T + T0
        r = ws(T, pp)
        num = RD * Tk + LV * r
        den = CP + LV ** 2 * r * EPS / (RD * Tk ** 2)
        return num / den / pp
    out = np.empty_like(p, dtype=float)
    out[0] = T_start
    for i in range(1, len(p)):
        h = p[i] - p[i - 1]
        T, pp = out[i - 1], p[i - 1]
        k1 = dTdp(T, pp)
        k2 = dTdp(T + h * k1 / 2, pp + h / 2)
        k3 = dTdp(T + h * k2 / 2, pp + h / 2)
        k4 = dTdp(T + h * k3, pp + h)
        out[i] = T + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
    return out


# --------------------------------------------------------- profil T(z) ---
def plot_profile(df, meta, cfg, zmax=None, ax=None):
    c = cfg["profile"]
    zmax = zmax if zmax is not None else c.get("zmax")
    if ax is None:
        fig, ax = plt.subplots(figsize=figsize(c["size_cm"]))
    else:
        fig = ax.figure
    d = df[df["z"] <= zmax] if zmax else df
    ax.plot(d["T"], d["z"], color=cfg["colors"]["T"], label=cfg["labels"]["T"])
    ax.plot(d["Td"], d["z"], color=cfg["colors"]["Td"], label=cfg["labels"]["Td"])
    if c.get("dewpoint_deficit"):
        ax.fill_betweenx(d["z"], d["Td"], d["T"], color="0.5", alpha=0.08, lw=0,
                         label="deficyt punktu rosy")
    if c.get("zero_line", True):
        ax.axvline(0, color="0.35", lw=0.7, ls="--", zorder=1)
    ax.set_xlabel(c["xlabel"])
    ax.set_ylabel(c["ylabel"])
    ax.set_ylim(d["z"].min(), zmax or d["z"].max())
    ax.grid(True, which="major")
    ax.grid(True, which="minor", color=plt.rcParams["grid.color"], lw=0.3, alpha=0.5)
    ax.legend(loc=c["legend_loc"])
    ax.set_title(tytul(cfg, meta))
    return fig, ax


# ------------------------------------------------------------------ skew-T ---
def skewt_background(ax, c, mr_labels=True):
    """Siatka diagramu skew-T na osi ax: izobary, izotermy, adiabaty, stosunek zmieszania.

    Zwraca funkcję sx(T, p) → współrzędna x oraz listę (uchwyt, opis) do legendy.
    """
    pb, pt, skew = float(c["p_bottom"]), float(c["p_top"]), float(c["skew"])
    tmin, tmax = c["t_min"], c["t_max"]

    def sx(T, p):
        return np.asarray(T) + skew * np.log(pb / np.asarray(p))

    ax.set_yscale("log")
    ax.set_ylim(pb, pt)
    ax.set_xlim(tmin, tmax)
    ax.grid(False)
    ax.minorticks_off()

    p = np.geomspace(pb, pt, 200)
    kw = dict(lw=0.6, zorder=1)
    legend_extra = []

    # izobary i izotermy (siatka diagramu)
    st = c["isobars"]["step"]
    for pp in np.arange(np.ceil(pt / st) * st, pb + 1, st):
        ax.axhline(pp, color=c["isobars"]["color"], lw=0.7 if pp % 100 == 0 else 0.5, zorder=0)
    st = c["isotherms"]["step"]
    for T in np.arange(tmin - skew * np.log(pb / pt) - st, tmax + st, st):
        T = round(T / st) * st
        ax.plot(sx([T, T], [pb, pt]), [pb, pt], color=c["isotherms"]["color"], **kw)
    if c.get("zero_isotherm", True):
        ax.plot(sx([0, 0], [pb, pt]), [pb, pt], color="0.45", lw=0.8, ls="--", zorder=1)

    # suche adiabaty (θ = const)
    a = c["dry_adiabats"]
    if a:
        for th in np.arange(-30, 201, a["step"]) + T0:
            ax.plot(sx(th * (p / 1000) ** KAPPA - T0, p), p, color=a["color"], alpha=0.75, **kw)
        legend_extra.append((Line2D([], [], color=a["color"], lw=0.8), a["label"]))

    # wilgotne adiabaty
    a = c["moist_adiabats"]
    if a:
        pm = np.geomspace(pb, max(a["p_top"], pt), 120)
        for Ts in np.arange(a["start"], a["stop"] + 1, a["step"]):
            ax.plot(sx(moist_adiabat(Ts, pm), pm), pm, color=a["color"], alpha=0.75, ls="--", **kw)
        legend_extra.append((Line2D([], [], color=a["color"], lw=0.8, ls="--"), a["label"]))

    # linie stałego stosunku zmieszania
    a = c["mixing_ratio"]
    if a:
        pw = np.geomspace(pb, a["p_top"], 60)
        for w in a["values"]:
            e = w / 1000 * pw / (EPS + w / 1000)
            ln = np.log(e / 6.112)
            Tw = 243.5 * ln / (17.67 - ln)
            ax.plot(sx(Tw, pw), pw, color=a["color"], alpha=0.8, ls=(0, (1.5, 1.5)), **kw)
            if mr_labels:
                ax.text(sx(Tw[-1], a["p_top"]), a["p_top"] * 0.98, f"{w:g}", color="#4d9a4a",
                        fontsize=a.get("label_size", 8), ha="center", va="bottom", clip_on=True)
        legend_extra.append((Line2D([], [], color=a["color"], lw=0.8, ls=(0, (1.5, 1.5))),
                             a["label"]))

    ticks = [t for t in c["pressure_ticks"] if pt <= t <= pb]
    ax.set_yticks(ticks)
    ax.set_yticklabels([str(t) for t in ticks])
    ax.set_xticks(np.arange(tmin, tmax + 1, 10))
    ax.tick_params(which="both", top=False, right=False)
    return sx, legend_extra


def skewt_profile(ax, df, sx, cfg, c, colors=None, **kw):
    """T i Td w zakresie ciśnień diagramu; colors – {T, Td} zamiast cfg["colors"], kw – np. lw."""
    d = df[(df["p"] >= float(c["p_top"])) & (df["p"] <= float(c["p_bottom"]))]
    colors = colors or cfg["colors"]
    style = {"lw": 1.5, "zorder": 5, **kw}
    ax.plot(sx(d["T"], d["p"]), d["p"], color=colors["T"], label=cfg["labels"]["T"], **style)
    ax.plot(sx(d["Td"], d["p"]), d["p"], color=colors["Td"], label=cfg["labels"]["Td"], **style)
    return d


def plot_skewt(df, meta, cfg, ax=None):
    c = cfg["skewt"]
    pt = float(c["p_top"])
    if ax is None:
        fig, ax = plt.subplots(figsize=figsize(c["size_cm"]))
    else:
        fig = ax.figure
    sx, legend_extra = skewt_background(ax, c)
    d = skewt_profile(ax, df, sx, cfg, c)

    # wiatr (chorągiewki, węzły)
    b = c.get("barbs") or {}
    if b.get("show") and "wspd" in d:
        lv = np.arange(1000, pt - 1, -b["step_hPa"])
        idx = [int(np.argmin(np.abs(d["p"].values - L)))
               for L in lv if d["p"].min() <= L <= d["p"].max()]
        sel = d.iloc[sorted(set(idx))]
        spd = sel["wspd"].values / 0.514444
        u = -spd * np.sin(np.radians(sel["wdir"].values))
        v = -spd * np.cos(np.radians(sel["wdir"].values))
        axb = ax.inset_axes([1.0, 0, 0.09, 1], sharey=ax)
        axb.barbs(np.zeros(len(sel)), sel["p"].values, u, v, length=b["length"], lw=0.6,
                  color="0.2")
        axb.set_xlim(-1, 1)
        axb.set_xticks([])
        axb.tick_params(which="both", left=False, right=False, labelleft=False)
        axb.grid(False)
        for sp in axb.spines.values():
            sp.set_visible(False)
        axb.set_title(b["label"], fontsize=plt.rcParams["legend.fontsize"])

    ax.set_xlabel(c["xlabel"])
    ax.set_ylabel(c["ylabel"])
    h, l = ax.get_legend_handles_labels()
    ax.legend(h + [x[0] for x in legend_extra], l + [x[1] for x in legend_extra],
              loc=c["legend_loc"])
    ax.set_title(tytul(cfg, meta))
    return fig, ax


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="+", help="plik(i) CSV sondażu z fetch_data.py")
    ap.add_argument("--plot-config", help="plik parametrów wykresów (domyślnie plot_config.yaml)")
    ap.add_argument("--out", help="katalog na rysunki (domyślnie <miejsce>/figures)")
    ap.add_argument("--zmax", type=float, help="górna granica profilu T(z) [m], nadpisuje config")
    ap.add_argument("--only", choices=["profil", "skewT"], help="tylko jeden rodzaj wykresu")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()

    pcfg = load_plot_config(a.plot_config)
    cfg, ext = pcfg["sounding"], pcfg["style"]["format"]

    for f in a.csv:
        path = Path(f)
        df, meta = load_sounding(path)
        out = Path(a.out) if a.out else path.parents[2] / "figures"
        out.mkdir(parents=True, exist_ok=True)
        plots = {"profil": lambda: plot_profile(df, meta, cfg, zmax=a.zmax),
                 "skewT": lambda: plot_skewt(df, meta, cfg)}
        for name, make in plots.items():
            if a.only and name != a.only:
                continue
            fig, _ = make()
            fig.savefig(out / f"{path.stem}_{name}.{ext}")
            print(out / f"{path.stem}_{name}.{ext}")
            if not a.show:
                plt.close(fig)
    if a.show:
        plt.show()


if __name__ == "__main__":
    main()
