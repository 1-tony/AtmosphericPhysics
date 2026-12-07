"""Polecenie `sondaz` – jedno wejście do pobierania danych i rysowania.

    sondaz demo                          wykresy z dołączonej próbki danych (offline)
    sondaz init krakow --name Kraków …   nowy katalog miejsca z config.yaml
    sondaz fetch krakow/config.yaml      pobranie danych
    sondaz figures krakow                wszystkie rysunki do krakow/figures
    sondaz <polecenie> -h                opcje polecenia
"""

import argparse
import shutil
import sys
from importlib import import_module
from pathlib import Path

PKG = Path(__file__).parent
COMMANDS = {   # polecenie → (moduł, opis)
    "fetch":     ("fetch_data", "pobiera sondaże, zanieczyszczenia, METAR i SYNOP wg config.yaml"),
    "list":      ("list_obs", "wypisuje wszystkie informacje z depesz METAR i SYNOP"),
    "sounding":  ("plot_sounding", "profil T(z) i skew-T pojedynczych sondaży"),
    "grid":      ("plot_sounding_grid", "siatki sondaży dzień po dniu (skew-T i T(z))"),
    "pollution": ("plot_pollution", "szeregi czasowe zanieczyszczeń (osobno albo --stack)"),
    "clouds":    ("plot_clouds", "meteogram chmur z METAR i SYNOP"),
}


def figures(argv):
    ap = argparse.ArgumentParser(prog="sondaz figures",
                                 description="wszystkie rysunki dla katalogu miejsca")
    ap.add_argument("place", help="katalog miejsca (z config.yaml i data/)")
    ap.add_argument("--out", help="katalog na rysunki (domyślnie <miejsce>/figures)")
    ap.add_argument("--plot-config", help="plik parametrów wykresów")
    a = ap.parse_args(argv)
    data = str(Path(a.place) / "data")
    opts = (["--out", a.out] if a.out else []) + (["--plot-config", a.plot_config] if a.plot_config else [])
    for module, args in (("plot_sounding_grid", []), ("plot_pollution", ["--stack"]),
                         ("plot_clouds", [])):
        import_module(f".{module}", __package__).main([data, *args, *opts])


def init(argv):
    ap = argparse.ArgumentParser(prog="sondaz init", description="nowy katalog miejsca z config.yaml")
    ap.add_argument("place", help="katalog do utworzenia, np. krakow")
    ap.add_argument("--name", required=True, help="nazwa miejsca na wykresach")
    ap.add_argument("--start", required=True, help="początek okresu, np. 2026-11-01")
    ap.add_argument("--end", required=True, help="koniec okresu (wyłącznie), np. 2026-11-09")
    ap.add_argument("--sounding", type=int, required=True, help="numer WMO stacji aerologicznej")
    ap.add_argument("--synop", type=int, help="numer WMO stacji synoptycznej")
    ap.add_argument("--metar", help="kod ICAO lotniska")
    ap.add_argument("--gios", type=int, help="identyfikator stacji GIOŚ")
    ap.add_argument("--timezone", default="local", help="local (Europe/Warsaw) albo np. UTC")
    a = ap.parse_args(argv)
    path = Path(a.place) / "config.yaml"
    if path.exists():
        sys.exit(f"{path} już istnieje – nie nadpisuję")
    text = (PKG / "config_template.yaml").read_text().format(**vars(a))
    # sekcje źródeł bez podanego numeru stacji są pomijane
    blocks = text.split("\n\n")
    skip = {"pollution": a.gios, "metar": a.metar, "synop": a.synop}
    text = "\n\n".join(b for b in blocks
                       if not any(b.startswith(f"{k}:") and v is None for k, v in skip.items()))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    print(f"{path}\nDalej: sondaz fetch {path} && sondaz figures {a.place}")


def demo(argv):
    ap = argparse.ArgumentParser(prog="sondaz demo",
                                 description="rysunki z dołączonej próbki danych (6–7 XI 2026, Wrocław)")
    ap.add_argument("--dir", default="sondaz-demo", help="katalog roboczy (domyślnie sondaz-demo)")
    a = ap.parse_args(argv)
    place = Path(a.dir)
    shutil.copytree(PKG / "demo", place, dirs_exist_ok=True)
    figures([str(place)])
    print(f"Gotowe – rysunki w {place / 'figures'}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    extra = {"figures": figures, "init": init, "demo": demo}
    if not argv or argv[0] in ("-h", "--help") or argv[0] not in {**COMMANDS, **extra}:
        print(__doc__)
        print("Polecenia:")
        for cmd, (_, desc) in COMMANDS.items():
            print(f"  {cmd:10} {desc}")
        print(f"  {'figures':10} wszystkie rysunki dla katalogu miejsca")
        print(f"  {'init':10} nowy katalog miejsca z config.yaml")
        print(f"  {'demo':10} wykresy z próbki danych, bez internetu")
        sys.exit(0 if argv and argv[0] in ("-h", "--help") else 1)
    cmd, rest = argv[0], argv[1:]
    sys.argv[0] = f"sondaz {cmd}"   # nazwa w pomocy argparse podpoleceń
    if cmd in extra:
        return extra[cmd](rest)
    import_module(f".{COMMANDS[cmd][0]}", __package__).main(rest)


if __name__ == "__main__":
    main()
