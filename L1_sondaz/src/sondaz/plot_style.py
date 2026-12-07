"""Wspólne rzeczy dla skryptów rysujących: wczytanie plot_config.yaml, styl, pomocnicze."""

import shutil
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib.backend_bases
import matplotlib.pyplot as plt
import yaml

DEFAULT_CONFIG = Path(__file__).with_name("plot_config.yaml")   # domyślny, w pakiecie
CM = 1 / 2.54
MIESIACE = ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca",
            "sierpnia", "września", "października", "listopada", "grudnia"]
RZYMSKIE = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]


def load_plot_config(path=None):
    """--plot-config, potem plot_config.yaml w bieżącym katalogu, potem domyślny z pakietu."""
    local = Path("plot_config.yaml")
    cfg = yaml.safe_load(Path(path or (local if local.exists() else DEFAULT_CONFIG)).read_text())
    apply_style(cfg["style"])
    return cfg


def apply_style(s):
    global TEXT_WIDTH_CM
    TEXT_WIDTH_CM = s["text_width_cm"]
    latex = s.get("latex", "auto")   # auto – tylko gdy jest pdflatex
    if latex is True or (latex == "auto" and shutil.which("pdflatex")):
        # tekst składa pdflatex – czcionka i rozmiary jak w raporcie
        matplotlib.backend_bases.register_backend("pdf", "matplotlib.backends.backend_pgf")
        plt.rcParams.update({"pgf.texsystem": "pdflatex", "pgf.rcfonts": False,
                             "pgf.preamble": s["latex_preamble"]})
    plt.rcParams.update({
        "font.family": s["font_family"],
        "font.serif": s["font_serif"],
        "mathtext.fontset": s["mathtext"],
        "font.size": s["font_size"],
        "axes.titlesize": s["title_size"],
        "axes.labelsize": s["label_size"],
        "figure.labelsize": s["label_size"],    # supxlabel/supylabel (domyślnie „large”)
        "xtick.labelsize": s["tick_size"],
        "ytick.labelsize": s["tick_size"],
        "legend.fontsize": s["legend_size"],
        "lines.linewidth": s["line_width"],
        "axes.linewidth": s["axes_width"],
        "axes.grid": True,
        "grid.color": s["grid_color"],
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
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "pdf.fonttype": 42,          # czcionki osadzone jako TrueType (edytowalny tekst)
    })


def figsize(size_cm):
    """[szerokość, wysokość] w cm; szerokość ≤ 1 to ułamek szerokości tekstu raportu."""
    w, h = size_cm
    return ((w * TEXT_WIDTH_CM if w <= 1 else w) * CM, h * CM)


def place_name(place_dir):
    """Nazwa miejsca z <miejsce>/config.yaml, w razie braku – nazwa katalogu."""
    p = Path(place_dir) / "config.yaml"
    if p.exists():
        return yaml.safe_load(p.read_text())["place"]["name"]
    return Path(place_dir).name


def utc_offset_h(place_dir, when=None):
    """Przesunięcie czasu lokalnego względem UTC [h] wg date.timezone z config.yaml miejsca."""
    p = Path(place_dir) / "config.yaml"
    tz = yaml.safe_load(p.read_text()).get("date", {}).get("timezone", "UTC") if p.exists() else "UTC"
    tz = ZoneInfo("Europe/Warsaw" if tz == "local" else tz)
    return (when or datetime.now()).replace(tzinfo=tz).utcoffset().total_seconds() / 3600
