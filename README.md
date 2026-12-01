# L1 – sondaż aerologiczny i jakość powietrza

Zestawienie pionowych profili atmosfery z sondaży aerologicznych ze stężeniami
zanieczyszczeń przy powierzchni. Dane pochodzą z dwóch źródeł:

- **University of Wyoming** – sondaże (profile *T*, *T*<sub>d</sub>, wiatru),
  [weather.uwyo.edu/upperair](https://weather.uwyo.edu/upperair/sounding.shtml)
- **GIOŚ** – pomiary jakości powietrza ze stacji monitoringu,
  [powietrze.gios.gov.pl](https://powietrze.gios.gov.pl/pjp/archive)

Każde miejsce ma własny katalog z plikiem `config.yaml`; obecnie jest to `wroclaw/`.

## Struktura

```
scripts/
  fetch_data.py       pobieranie sondaży i pomiarów wg configu
  plot_sounding.py    profil T i Td w funkcji wysokości oraz diagram skew-T
  plot_pollution.py   szeregi czasowe zanieczyszczeń (PM, CO, SO2, NOx)
  plot_style.py       wspólny styl i wczytywanie plot_config.yaml
plot_config.yaml      parametry wszystkich wykresów
wroclaw/
  config.yaml         konfiguracja miejsca, okresu i stacji
  data/               pobrane dane (poza repozytorium)
  figures/            rysunki PDF (poza repozytorium)
```

## Wymagania

Python ≥ 3.9 z pakietami `numpy`, `pandas`, `matplotlib`, `requests`, `pyyaml`.
Wszystkie są w Anacondzie; systemowy `python3` ich nie ma, dlatego w przykładach
pojawia się pełna ścieżka:

```bash
PY=/Users/leecher/anaconda3/bin/python
```

## Konfiguracja

`wroclaw/config.yaml`:

| klucz | znaczenie |
|---|---|
| `date.start`, `date.end` | okres pobierania |
| `date.timezone` | `local` (Europe/Warsaw) albo np. `UTC` |
| `download.cooldown` | przerwa między zapytaniami i przy ponawianiu [s], maks. 5 |
| `sounding.station_number` | numer WMO stacji aerologicznej (Wrocław: 12425) |
| `sounding.source` | `BUFR`, `TEMP` lub `UNKNOWN` (serwer wybiera sam) |
| `sounding.soundings` | godziny UTC, np. `[0, 12]`, albo `all` (00/06/12/18) |
| `pollution.station_number` | identyfikator stacji GIOŚ (Wrocław, wyb. Conrada-Korzeniowskiego: 117) |
| `pollution.data` | `all` albo lista kodów, np. `[PM10, PM2.5, NO2]` |
| `pollution.measurement` | `automatic`, `manual` lub `all` |

## Użycie

### 1. Pobieranie danych

```bash
$PY scripts/fetch_data.py wroclaw/config.yaml
```

- `--only sounding` / `--only pollution` – tylko jedno źródło
- `--force` – pobiera ponownie pliki, które już istnieją

Istniejące pliki są pomijane, więc przerwane pobieranie wystarczy uruchomić
ponownie. Serwer Wyoming bywa przeciążony („server is too busy”) – skrypt wtedy
ponawia zapytanie co `cooldown` sekund, najwyżej 8 razy.

Wynik w `wroclaw/data/`:

- `sounding/12425_YYYYMMDD_HHZ.csv` – profil w wysokiej rozdzielczości (co ok. 2 s lotu)
- `sounding/12425_YYYYMMDD_HHZ.txt` – strona TEXT:LIST z informacjami o stacji
  i wskaźnikami stabilności (HTML)
- `pollution/117_<stanowisko>_<wskaźnik>.csv` – pomiary godzinowe; kolumny
  `time_utc` i `time_cet`
- `manifest.json` – podsumowanie pobrania

### 2. Sondaż: profil i skew-T

```bash
$PY scripts/plot_sounding.py wroclaw/data/sounding/12425_20261106_00Z.csv
```

Można podać kilka plików naraz, np. `wroclaw/data/sounding/*_00Z.csv`.

Tworzy `figures/<plik>_profil.pdf` (T i Td w funkcji wysokości geopotencjalnej)
oraz `figures/<plik>_skewT.pdf` (izotermy, suche i wilgotne adiabaty, linie
stosunku zmieszania, wiatr w węzłach).

- `--zmax 5000` – górna granica profilu T(z) w m (nadpisuje `zmax` z configu)
- `--only profil` / `--only skewT` – tylko jeden rodzaj wykresu
- `--plot-config <plik>`, `--out <katalog>`, `--show`

Tytuł obu wykresów to miejsce i czas, np. „Wrocław, 6 listopada 2026, 00 UTC (01:00 CET)”;
nazwa miejsca pochodzi z `config.yaml` danego katalogu.

### 3. Zanieczyszczenia

```bash
$PY scripts/plot_pollution.py wroclaw/data
```

Osobne, poziome wykresy `figures/zanieczyszczenia_<grupa>.pdf` dla grup
`PM` (PM10, PM2.5), `CO`, `SO2` i `NOx` (NO, NO2, NOx) za cały okres.
Pionowe kropkowane linie oznaczają terminy sondaży (00 i 12 UTC).

- `--groups PM NOx` – tylko wybrane grupy
- `--no-soundings` – bez linii terminów sondaży
- `--plot-config <plik>`, `--out <katalog>`, `--show`

## Parametry wykresów – `plot_config.yaml`

Wygląd wszystkich rysunków ustawia się w `plot_config.yaml`, bez zmian w kodzie:

- **`style`** – czcionka, rozmiary pisma [pt], grubość linii, format zapisu (`pdf`).
  Rozmiary rysunków (`size_cm`) i czcionek odpowiadają rzeczywistej wielkości
  w raporcie A4 (kolumna tekstu ok. 16 cm), więc rysunki wstawia się w skali 1:1.
- **`sounding`** – szablon tytułu (`{place}`, `{date}`, `{utc}`, `{local}`), kolory
  i podpisy T/Td; `profile` (rozmiar, `zmax` w m, opisy osi, deficyt punktu rosy)
  oraz `skewt` (zakres ciśnienia i temperatury, nachylenie izoterm, linie
  pomocnicze, chorągiewki wiatru).
- **`pollution`** – rozmiar, opisy osi, zapas nad danymi na legendę (`headroom`),
  linie terminów sondaży i definicje grup. Każda grupa ma `title`, `unit`,
  `ymin` (liczba albo `auto`) i listę serii `{code, label, color}`; nową grupę
  dodaje się po prostu kolejnym wpisem.

Kody wskaźników, które YAML mógłby odczytać jako wartość logiczną (np. `NO`),
trzeba brać w cudzysłów.

## Uwagi o czasie i jednostkach

- Sondaże są w UTC; balon startuje ok. 45 min przed terminem (np. 23:15 UTC dla 00Z).
- GIOŚ podaje czas w CET (UTC+1) przez cały rok, bez czasu letniego.
- Stężenia w µg/m³, z wyjątkiem CO w mg/m³.
