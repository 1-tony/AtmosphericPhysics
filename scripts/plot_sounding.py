"""Wykresy sondażu: profil T i Td w funkcji wysokości oraz diagram skew-T.

Użycie:
    python scripts/plot_sounding.py wroclaw/data/sounding/12425_20261106_00Z.csv
    python scripts/plot_sounding.py <plik.csv> --zmax 12 --out wroclaw/figures

Czysty matplotlib (bez MetPy). Skew-T: oś y = log p, izotermy pochylone
o SKEW stopni·C na jednostkę ln(p0/p).
"""

import argparse
import re
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# ----------------------------------------------------------- stałe fizyczne ---
RD, CP, LV, EPS = 287.04, 1005.7, 2.501e6, 0.622
KAPPA = RD / CP
T0 = 273.15

# ------------------------------------------------------------------- styl ---
plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["STIX Two Text", "STIXGeneral", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "font.size": 10,
    "axes.titlesize": 11,
    "axes.labelsize": 10,
    "axes.linewidth": 0.8,
    "axes.grid": True,
    "grid.color": "0.85",
    "grid.linewidth": 0.5,
    "grid.linestyle": "-",
    "xtick.direction": "in",
    "ytick.direction": "in",
    "xtick.top": True,
    "ytick.right": True,
    "xtick.minor.visible": True,
    "ytick.minor.visible": True,
    "legend.frameon": True,
    "legend.framealpha": 0.92,
    "legend.edgecolor": "0.7",
    "legend.fancybox": False,
    "savefig.dpi": 200,
    "savefig.bbox": "tight",
})
C_T, C_TD = "#b2182b", "#2166ac"
MIESIACE = ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca",
            "sierpnia", "września", "października", "listopada", "grudnia"]


# ---------------------------------------------------------------- wczytanie ---
def load_sounding(path):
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
    m = re.search(r"(\d+)_(\d{8})_(\d{2})Z", Path(path).stem)
    meta = {"station": m.group(1), "time": datetime.strptime(m.group(2) + m.group(3), "%Y%m%d%H")} if m else {}
    return df, meta


def opis_czasu(t):
    cet = t + timedelta(hours=1)
    return f"{t.day} {MIESIACE[t.month - 1]} {t.year}, {t:%H} UTC ({cet:%H:%M} CET)"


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
def plot_profile(df, meta, zmax=None, ax=None):
    if ax is None:
        fig, ax = plt.subplots(figsize=(5.2, 6.4))
    else:
        fig = ax.figure
    z = df["z"] / 1000
    sel = z <= zmax if zmax else slice(None)
    ax.plot(df["T"][sel], z[sel], color=C_T, lw=1.3, label="temperatura $T$")
    ax.plot(df["Td"][sel], z[sel], color=C_TD, lw=1.3, label="temperatura punktu rosy $T_d$")
    ax.fill_betweenx(z[sel], df["Td"][sel], df["T"][sel], color="0.5", alpha=0.08, lw=0,
                     label="deficyt punktu rosy")
    ax.axvline(0, color="0.35", lw=0.7, ls="--", zorder=1)
    ax.set_xlabel("temperatura [°C]")
    ax.set_ylabel("wysokość geopotencjalna [km n.p.m.]")
    ax.set_ylim(z[sel].min() if zmax else z.min(), zmax or z.max())
    ax.grid(True, which="major")
    ax.grid(True, which="minor", color="0.93", lw=0.4)
    ax.legend(loc="upper right", fontsize=8.5)
    if meta:
        ax.set_title(f"Sondaż aerologiczny – stacja {meta['station']}\n{opis_czasu(meta['time'])}")
    return fig, ax


# ------------------------------------------------------------------ skew-T ---
P_BOT, P_TOP, SKEW = 1050.0, 100.0, 35.0
TMIN, TMAX = -40.0, 40.0


def skew_x(T, p):
    return np.asarray(T) + SKEW * np.log(P_BOT / np.asarray(p))


def plot_skewt(df, meta, ax=None, barbs=True):
    if ax is None:
        fig, ax = plt.subplots(figsize=(7.0, 7.6))
    else:
        fig = ax.figure
    ax.set_yscale("log")
    ax.set_ylim(P_BOT, P_TOP)
    ax.set_xlim(TMIN, TMAX)
    ax.grid(False)
    ax.minorticks_off()

    p = np.geomspace(P_BOT, P_TOP, 200)
    kw = dict(lw=0.6, zorder=1)

    # izobary i izotermy (grid diagramu)
    for pp in np.arange(100, 1051, 50):
        ax.axhline(pp, color="0.82", lw=0.5 if pp % 100 else 0.7, zorder=0)
    for T in np.arange(-120, 51, 10):
        ax.plot(skew_x([T, T], [P_BOT, P_TOP]), [P_BOT, P_TOP], color="0.80", **kw)
    ax.plot(skew_x([0, 0], [P_BOT, P_TOP]), [P_BOT, P_TOP], color="0.45", lw=0.8, ls="--", zorder=1)

    # suche adiabaty (θ = const)
    for th in np.arange(-30, 201, 10) + T0:
        T = th * (p / 1000) ** KAPPA - T0
        ax.plot(skew_x(T, p), p, color="#d8b365", alpha=0.75, **kw)

    # wilgotne adiabaty
    pm = np.geomspace(P_BOT, 200, 120)
    for Ts in np.arange(-20, 41, 5):
        ax.plot(skew_x(moist_adiabat(Ts, pm), pm), pm, color="#5ab4ac", alpha=0.75, ls="--", **kw)

    # linie stałego stosunku zmieszania
    pw = np.geomspace(P_BOT, 500, 60)
    for w in [0.4, 1, 2, 4, 7, 10, 16, 24]:
        e = w / 1000 * pw / (EPS + w / 1000)
        a = np.log(e / 6.112)
        Tw = 243.5 * a / (17.67 - a)
        ax.plot(skew_x(Tw, pw), pw, color="#7fbf7b", alpha=0.8, ls=(0, (1.5, 1.5)), **kw)
        ax.text(skew_x(Tw[-1], 500), 490, f"{w:g}", color="#4d9a4a", fontsize=6.5,
                ha="center", va="bottom", clip_on=True)

    # profil
    d = df[(df["p"] >= P_TOP) & (df["p"] <= P_BOT)]
    ax.plot(skew_x(d["T"], d["p"]), d["p"], color=C_T, lw=1.5, zorder=5, label="temperatura $T$")
    ax.plot(skew_x(d["Td"], d["p"]), d["p"], color=C_TD, lw=1.5, zorder=5,
            label="temperatura punktu rosy $T_d$")

    # wiatr (chorągiewki, węzły) – co ok. 25 hPa
    if barbs and "wspd" in d:
        lv = np.arange(1000, P_TOP - 1, -25)
        idx = [int(np.argmin(np.abs(d["p"].values - L))) for L in lv if d["p"].min() <= L <= d["p"].max()]
        b = d.iloc[sorted(set(idx))]
        spd = b["wspd"].values / 0.514444
        u = -spd * np.sin(np.radians(b["wdir"].values))
        v = -spd * np.cos(np.radians(b["wdir"].values))
        axb = ax.inset_axes([1.0, 0, 0.09, 1], sharey=ax)
        axb.barbs(np.zeros(len(b)), b["p"].values, u, v, length=5.2, lw=0.6, color="0.2")
        axb.set_xlim(-1, 1)
        axb.set_xticks([])
        axb.tick_params(which="both", left=False, right=False, labelleft=False)
        axb.grid(False)
        for sp in ("left", "right", "top", "bottom"):
            axb.spines[sp].set_visible(False)
        axb.set_xlabel("wiatr\n[kt]", fontsize=8.5)

    # osie
    ticks = [1000, 925, 850, 700, 500, 400, 300, 250, 200, 150, 100]
    ax.set_yticks(ticks)
    ax.set_yticklabels([str(t) for t in ticks])
    ax.set_xticks(np.arange(TMIN, TMAX + 1, 10))
    ax.set_xlabel("temperatura [°C]")
    ax.set_ylabel("ciśnienie [hPa]")
    ax.tick_params(which="both", top=False, right=False)

    # legenda z liniami pomocniczymi
    from matplotlib.lines import Line2D
    h, l = ax.get_legend_handles_labels()
    h += [Line2D([], [], color="#d8b365", lw=0.8),
          Line2D([], [], color="#5ab4ac", lw=0.8, ls="--"),
          Line2D([], [], color="#7fbf7b", lw=0.8, ls=(0, (1.5, 1.5)))]
    l += ["sucha adiabata", "wilgotna adiabata", "stosunek zmieszania [g/kg]"]
    ax.legend(h, l, loc="upper left", fontsize=8)

    if meta:
        ax.set_title(f"Diagram skew-$T$ – stacja {meta['station']}\n{opis_czasu(meta['time'])}")
    return fig, ax


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--out", help="katalog na rysunki (domyślnie <miejsce>/figures)")
    ap.add_argument("--zmax", type=float, default=12, help="górna granica profilu T(z) [km]")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()

    path = Path(a.csv)
    df, meta = load_sounding(path)
    out = Path(a.out) if a.out else path.parents[2] / "figures"
    out.mkdir(parents=True, exist_ok=True)

    for name, (fig, _) in {"profil": plot_profile(df, meta, zmax=a.zmax),
                          "skewT": plot_skewt(df, meta)}.items():
        for ext in ("png", "pdf"):
            fig.savefig(out / f"{path.stem}_{name}.{ext}")
        print(out / f"{path.stem}_{name}.png")
    if a.show:
        plt.show()


if __name__ == "__main__":
    main()
