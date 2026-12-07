# sondaz – sondaż aerologiczny, jakość powietrza i chmury

Zestawienie pionowych profili atmosfery z sondaży aerologicznych ze stężeniami
zanieczyszczeń przy powierzchni i obserwacjami meteorologicznymi – pobieranie danych
i rysunki gotowe do raportu A4. Dane pochodzą z trzech źródeł:

- **University of Wyoming** – sondaże (profile *T*, *T*<sub>d</sub>, wiatru),
  [weather.uwyo.edu/upperair](https://weather.uwyo.edu/upperair/sounding.shtml)
- **GIOŚ** – pomiary jakości powietrza ze stacji monitoringu w Polsce,
  [powietrze.gios.gov.pl](https://powietrze.gios.gov.pl/pjp/archive)
- **ogimet** – depesze METAR (lotnisko) i SYNOP (stacja synoptyczna),
  [ogimet.com](https://www.ogimet.com)

## Szybki start

Potrzebny jest tylko [uv](https://docs.astral.sh/uv/) – sam zainstaluje Pythona
i pakiety przy pierwszym uruchomieniu.

```bash
uv run sondaz demo
```

Rysuje wszystkie wykresy z dołączonej próbki (Wrocław, 6–7 XI 2026) do
`sondaz-demo/figures/`, bez internetu. Własne miejsce i okres:

```bash
uv run sondaz init krakow --name Kraków --start 2026-11-01 --end 2026-11-09 --sounding 12566 --synop 12566 --metar EPKK --gios 400
```

```bash
uv run sondaz fetch krakow/config.yaml
```

```bash
uv run sondaz figures krakow
```

Numery stacji w przykładzie są poglądowe – sprawdź je na stronach źródeł
(sekcja [Konfiguracja](#konfiguracja)). Bez `--synop`, `--metar` czy `--gios`
dane z tego źródła są pomijane. `uv run sondaz` wypisuje wszystkie polecenia,
`uv run sondaz <polecenie> -h` – ich opcje.

Bez uv: `pip install .` w katalogu repozytorium, potem `sondaz …` bez `uv run`.

Gdy jest zainstalowany LaTeX (`pdflatex`), tekst rysunków składa się czcionką
raportu (Latin Modern); bez niego wykresy powstają zwykłymi czcionkami matplotlib.

## Struktura

```
src/sondaz/
  cli.py                polecenie `sondaz` i jego podpolecenia
  fetch_data.py         sondaz fetch – sondaże, pomiary i depesze wg configu
  decode_obs.py         dekodowanie depesz METAR i SYNOP (FM-12) z polskimi opisami
  list_obs.py           sondaz list – wszystkie informacje z depesz
  plot_sounding.py      sondaz sounding – profil T(z) i skew-T pojedynczych sondaży
  plot_sounding_grid.py sondaz grid – siatki dzień po dniu (skew-T i T(z) nad gruntem)
  plot_pollution.py     sondaz pollution – szeregi czasowe zanieczyszczeń
  plot_clouds.py        sondaz clouds – meteogram chmur z METAR i SYNOP
  plot_style.py         wspólny styl i wczytywanie plot_config.yaml
  plot_config.yaml      domyślne parametry wszystkich wykresów
  config_template.yaml  szablon config.yaml dla sondaz init
  demo/                 próbka danych dla sondaz demo
make_figures.sh         rysunki sprawozdania L1 → report/img
wroclaw/
  config.yaml           konfiguracja miejsca, okresu i stacji
  data/                 pobrane dane (poza repozytorium)
  figures/              rysunki PDF (poza repozytorium)
report/                 sprawozdanie L1 (PDF) i jego rysunki w report/img
```

## Konfiguracja

`<miejsce>/config.yaml` (tworzy go `sondaz init`, przykład: `wroclaw/config.yaml`):

| klucz | znaczenie |
|---|---|
| `date.start`, `date.end` | okres pobierania |
| `date.timezone` | `local` (Europe/Warsaw) albo np. `UTC` |
| `download.cooldown` | przerwa między zapytaniami i przy ponawianiu [s], osobno dla `wyoming`, `gios`, `ogimet` (albo jedna liczba dla wszystkich) |
| `sounding.station_number` | numer WMO stacji aerologicznej (Wrocław: 12425) |
| `sounding.source` | `BUFR`, `TEMP` lub `UNKNOWN` (serwer wybiera sam) |
| `sounding.soundings` | godziny UTC, np. `[0, 12]`, albo `all` (00/06/12/18) |
| `pollution.station_number` | identyfikator stacji GIOŚ (Wrocław, wyb. Conrada-Korzeniowskiego: 117) |
| `pollution.data` | `all` albo lista kodów, np. `[PM10, PM2.5, NO2]` |
| `pollution.measurement` | `automatic`, `manual` lub `all` |
| `metar.icao` | kod ICAO lotniska (Wrocław-Strachowice: EPWR) |
| `synop.station_number` | numer WMO stacji synoptycznej (Wrocław-Strachowice: 12424) |

## Użycie

### 1. Pobieranie danych

```bash
uv run sondaz fetch wroclaw/config.yaml
```

- `--only metar synop` – tylko wybrane źródła (`sounding`, `pollution`, `metar`, `synop`)
- `--force` – pobiera ponownie pliki, które już istnieją

Istniejące pliki są pomijane, więc przerwane pobieranie wystarczy uruchomić
ponownie. Serwer Wyoming bywa przeciążony („server is too busy”) – skrypt wtedy
ponawia zapytanie co `cooldown` sekund, najwyżej 8 razy. Ogimet ma limit zapytań,
dlatego pobiera się z niego jednym zapytaniem na 30 dni, z 20-sekundową przerwą.

Wynik w `wroclaw/data/`:

- `sounding/12425_YYYYMMDD_HHZ.csv` – profil w wysokiej rozdzielczości (co ok. 2 s lotu)
- `sounding/12425_YYYYMMDD_HHZ.txt` – strona TEXT:LIST z informacjami o stacji
  i wskaźnikami stabilności (HTML)
- `pollution/117_<stanowisko>_<wskaźnik>.csv` – pomiary godzinowe; kolumny
  `time_utc` i `time_cet`
- `metar/EPWR_raw.csv`, `synop/12424_raw.csv` – depesze w postaci z ogimet
  (`stacja,RRRR,MM,DD,GG,mm,depesza`)
- `metar/EPWR.csv`, `synop/12424.csv` – depesze rozkodowane: jedna depesza na wiersz,
  czas w UTC, ostatnia kolumna `raw` z oryginałem
- `manifest.json` – podsumowanie pobrania

### Depesze METAR i SYNOP

```bash
uv run sondaz list wroclaw/data
```

Dla każdej zmiennej wypisuje opis, jednostkę, liczbę depesz z tą informacją
i zakres wartości, a na końcu jedną depeszę rozkodowaną pole po polu
(`--example "2026-11-05 06:00"` wybiera konkretną, `--only metar|synop`).

- **METAR** (co 30 min): wiatr i porywy, widzialność i RVR, zjawiska (mgła,
  opady…), warstwy chmur i pułap, widzialność pionowa, T, Td, wilgotność, QNH,
  prognoza TREND.
- **SYNOP** (co godzinę): zachmurzenie, wiatr, widzialność, T, Td, wilgotność,
  ciśnienie na stacji i nad morzem, tendencja 3 h, opad, stan pogody bieżącej
  (kod ww) i ubiegłej, rodzaje chmur CL/CM/CH; w sekcji 333 (głównie terminy
  główne): Tmax, Tmin, stan gruntu, Tmin przy gruncie, usłonecznienie, dobowy
  opad, warstwy chmur, porywy.

### 2. Sondaż: profil i skew-T

```bash
uv run sondaz sounding wroclaw/data/sounding/12425_20261106_00Z.csv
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

Siatki do sprawozdania – dzień po dniu (do 4 kolumn, 8 dni → 2×4), w każdym panelu oba sondaże dnia, bez legendy
i wiatru (opis linii w podpisie rysunku). Noc (00 UTC): T bordowa, Td granatowa;
dzień (12 UTC): T czerwona, Td cyjan.

- `figures/sondaze_skewT.pdf` – diagram skew-T do `p_top`,
- `figures/sondaze_profil.pdf` – T i Td w funkcji wysokości nad gruntem do 3000 m
  (grunt = pierwszy poziom sondażu).

```bash
uv run sondaz grid wroclaw/data --out report/img
```

`--kind skewT` albo `--kind height` – tylko jedna siatka. Parametry w `plot_config.yaml`,
sekcja `sounding.grid` (układ, rozmiar, zakres temperatury, kolory terminów, grubość
linii, marginesy) i `sounding.grid.height` (`zmax`, zakres temperatury).

### Wszystkie rysunki naraz

```bash
uv run sondaz figures wroclaw --out report/img
```

Siatki sondaży, kanapka zanieczyszczeń i meteogram chmur; bez `--out` – do
`wroclaw/figures/`. `./make_figures.sh` to skrót tego polecenia dla sprawozdania.

### 3. Zanieczyszczenia

```bash
uv run sondaz pollution wroclaw/data
```

Osobne, poziome wykresy `figures/zanieczyszczenia_<grupa>.pdf` dla grup
`PM` (PM10, PM2.5), `CO`, `SO2` i `NOx` (NO, NO2, NOx) za cały okres.
Linie terminów sondaży (00 i 12 UTC) są domyślnie wyłączone; włącza je `soundings.show: true` w `plot_config.yaml`.

Do sprawozdania – jedna kanapka `zanieczyszczenia.pdf` na szerokość tekstu: pasy PM,
NOx, a na dole CO (lewa oś) i SO2 (prawa oś), opisy osi w kolorze serii. Układ pasów
w `pollution.stack.panels`:

```bash
uv run sondaz pollution wroclaw/data --stack --out report/img
```

- `--groups PM NOx` – tylko wybrane grupy
- `--no-soundings` – wymusza brak linii terminów sondaży, nawet gdy są włączone w configu
- `--plot-config <plik>`, `--out <katalog>`, `--show`

### 4. Chmury – METAR i SYNOP

```bash
uv run sondaz clouds wroclaw/data
```

Tworzy `figures/chmury.pdf` – meteogram na szerokość tekstu raportu z dwoma pasami
na wspólnej osi czasu (dolna oś – czas lokalny wg `date.timezone`, górna UTC jak w depeszach):

1. **zachmurzenie** w oktach: ogólne (SYNOP N) i chmur niskich (SYNOP Nh);
2. **podstawa warstw** do 1500 m na osi pierwiastkowej (czytelne i mgły, i chmury
   ~1000 m) – warstwy METAR i SYNOP 333 jedną kreską w kolorze klasy pokrycia
   (FEW 1–2, SCT 3–4, BKN 5–7, OVC 8 okt), szara kreska na górnej krawędzi –
   brak chmur poniżej 1500 m (NSC/CAVOK).

W obu pasach szare tło to mgła lub niebo niewidoczne (METAR VV, SYNOP N=9).
Legenda jest pod wykresem.

Opcje: `--ymax <m>` (górna granica podstawy), `--name` (nazwa pliku), `--plot-config`,
`--out`, `--show`.

Podstawa chmur nie jest w obu depeszach zdefiniowana tak samo:

- **METAR** podaje każdą warstwę (FEW/SCT/BKN/OVC) w setkach stóp nad lotniskiem
  (przeliczane × 30,48 m), ale tylko chmury istotne operacyjnie – poniżej 1500 m
  albo Cb/TCU. `NSC`/`CAVOK` nie znaczy więc „bezchmurnie”. Przy mgle zamiast
  chmur jest widzialność pionowa `VV`.
- **SYNOP** w grupie `iRixhVV` podaje tylko przedział (kod h: 0–50, 50–100, …,
  2000–2500 m) dla najniższej chmury o dowolnym pokryciu; `h=9` to „≥2500 m albo
  brak chmur”, `h=/` przy N=9 – niebo niewidoczne. Dokładniejsze warstwy
  (krok 30 m) są w sekcji 333 (`8NsChshs`), ale nie w każdym terminie.
- SYNOP obserwuje się ok. 10 min przed pełną godziną, METAR o pełnej i o wpół.

## Parametry wykresów – `plot_config.yaml`

Wygląd wszystkich rysunków ustawia się w `plot_config.yaml`, bez zmian w kodzie.
Domyślny jest w `src/sondaz/plot_config.yaml`; własną kopię połóż jako
`plot_config.yaml` w katalogu, z którego uruchamiasz `sondaz` (ma pierwszeństwo),
albo podaj `--plot-config <plik>`.

- **`style`** – czcionka, rozmiary pisma [pt], grubość linii, format zapisu (`pdf`).
  Rozmiary rysunków (`size_cm`) i czcionek odpowiadają rzeczywistej wielkości
  w raporcie A4, więc rysunki wstawia się w skali 1:1, bez skalowania.
  Szerokość ≤ 1 w `size_cm` to ułamek `text_width_cm` (szerokość tekstu raportu, 17 cm).
  `latex: auto` – gdy jest `pdflatex`, tekst rysunków składa LaTeX z `latex_preamble`
  (backend pgf, ta sama czcionka co w raporcie – Latin Modern); bez niego czcionki
  matplotlib (`font_serif`). `true` / `false` wymusza wybór.
- **`sounding`** – szablon tytułu (`{place}`, `{date}`, `{utc}`, `{local}`), kolory
  i podpisy T/Td; `profile` (rozmiar, `zmax` w m, opisy osi, deficyt punktu rosy)
  oraz `skewt` (zakres ciśnienia i temperatury, nachylenie izoterm, linie
  pomocnicze, chorągiewki wiatru).
- **`clouds`** – rozmiar, proporcje pasów (`height_ratios`) i marginesy, opis dolnej
  osi czasu (`{offset}` – przesunięcie strefy miejsca), tło mgły (`obscured`); `cover` (kolory N i Nh)
  i `base` (`ymax`, skala `sqrt`/`linear`, `yticks`, kolory klas pokrycia, brak chmur).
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
