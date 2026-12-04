"""Pobiera sondaże (Wyoming), zanieczyszczenia (GIOŚ) oraz depesze METAR i SYNOP
(ogimet) wg config.yaml.

Użycie:
    python scripts/fetch_data.py wroclaw/config.yaml [--force]
    python scripts/fetch_data.py wroclaw/config.yaml --only metar synop

Dane trafiają do <katalog configu>/data/. Istniejące pliki są pomijane
(chyba że --force), więc przerwane pobieranie można po prostu wznowić.
"""

import argparse
import json
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests
import yaml

LOCAL_TZ = ZoneInfo("Europe/Warsaw")
UTC = ZoneInfo("UTC")
GIOS_TZ = ZoneInfo("Etc/GMT-1")  # GIOŚ podaje czas CET (UTC+1) przez cały rok

WYOMING_URL = "https://weather.uwyo.edu/wsgi/sounding"
GIOS_URL = "https://api.gios.gov.pl/pjp-api/v1/rest"
OGIMET_URL = "https://www.ogimet.com/cgi-bin"
SOURCES = ["sounding", "pollution", "metar", "synop"]

session = requests.Session()
session.headers["User-Agent"] = "L1-sondaz/1.0 (student project)"
# s – przerwa między zapytaniami i przy ponawianiu, osobno dla każdego serwera;
# nadpisywane przez download.cooldown z configu
COOLDOWN = {"wyoming": 5, "gios": 5, "ogimet": 20}


def get(url, params=None, tries=8, busy_marker=None, wait=5):
    """GET z ponawianiem przy przeciążeniu serwera / limicie zapytań."""
    for i in range(tries):
        try:
            r = session.get(url, params=params, timeout=90)
        except requests.RequestException as e:
            print(f"    błąd sieci ({e}), ponawiam…")
        else:
            busy = busy_marker and busy_marker in r.text[:200]
            if r.status_code == 200 and not busy:
                return r
            if r.status_code == 404:
                return r
            print(f"    HTTP {r.status_code}{' (busy)' if busy else ''}, ponawiam…")
        time.sleep(wait)
    raise RuntimeError(f"nie udało się pobrać {url} {params}")


def parse_dates(cfg):
    tz = LOCAL_TZ if cfg["date"].get("timezone", "local") == "local" else ZoneInfo(cfg["date"]["timezone"])
    start = datetime.fromisoformat(cfg["date"]["start"]).replace(tzinfo=tz)
    end = datetime.fromisoformat(cfg["date"]["end"]).replace(tzinfo=tz)
    return start, end


# ---------------------------------------------------------------- Wyoming ---

def fetch_soundings(cfg, start, end, out, force):
    sc = cfg["sounding"]
    station = sc["station_number"]
    hours = range(0, 24, 6) if sc.get("soundings", "all") == "all" else [int(h) for h in sc["soundings"]]
    source = sc.get("source", "UNKNOWN")
    out = out / "sounding"
    out.mkdir(parents=True, exist_ok=True)

    t = start.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    t -= timedelta(hours=t.hour % 6)
    found = []
    while t <= end.astimezone(UTC):
        if t >= start and t.hour in hours:
            stamp = t.strftime("%Y%m%d_%HZ")
            csv_path = out / f"{station}_{stamp}.csv"
            txt_path = out / f"{station}_{stamp}.txt"
            if csv_path.exists() and not force:
                found.append(stamp)
            else:
                print(f"  sondaż {station} {stamp}")
                params = {"datetime": t.strftime("%Y-%m-%d %H:%M:%S"), "id": station, "src": source}
                wait = COOLDOWN["wyoming"]
                r = get(WYOMING_URL, {**params, "type": "TEXT:CSV"}, busy_marker="too busy", wait=wait)
                if r.status_code == 200 and r.text[:5].lower() == "time,":
                    csv_path.write_text(r.text)
                    r = get(WYOMING_URL, {**params, "type": "TEXT:LIST"}, busy_marker="too busy",
                            wait=wait)
                    txt_path.write_text(r.text)  # wskaźniki stabilności, info o stacji
                    found.append(stamp)
                else:
                    print("    brak sondażu")
                time.sleep(wait)
        t += timedelta(hours=6)
    print(f"  sondaży: {len(found)}")
    return found


# ------------------------------------------------------------------- GIOŚ ---

def gios_pages(url, key, params=None):
    params = dict(params or {}, size=500)
    page, rows = 0, []
    while True:
        r = get(url, {**params, "page": page}, wait=COOLDOWN["gios"])
        d = r.json()
        rows += d.get(key, [])
        page += 1
        if page >= d.get("totalPages", 1):
            return rows
        time.sleep(COOLDOWN["gios"])


def fetch_pollution(cfg, start, end, out, force):
    pc = cfg.get("polution") or cfg.get("pollution")
    station = pc["station_number"]
    wanted = pc.get("data", "all")
    kind = pc.get("measurement", "all")
    out = out / "pollution"
    out.mkdir(parents=True, exist_ok=True)

    sensors = gios_pages(f"{GIOS_URL}/station/sensors/{station}",
                         "Lista stanowisk pomiarowych dla podanej stacji")
    if wanted != "all":
        wanted = [wanted] if isinstance(wanted, str) else wanted
        sensors = [s for s in sensors if s["Wskaźnik - kod"] in wanted]

    t0 = start.astimezone(GIOS_TZ).strftime("%Y-%m-%d %H:%M")
    t1 = end.astimezone(GIOS_TZ).strftime("%Y-%m-%d %H:%M")
    meta = []
    for s in sensors:
        sid, code = s["Identyfikator stanowiska"], s["Wskaźnik - kod"]
        path = out / f"{station}_{sid}_{code.replace('/', '-')}.csv"
        print(f"  {code} (stanowisko {sid})")
        if path.exists() and not force:
            df = pd.read_csv(path)
        else:
            rows = gios_pages(f"{GIOS_URL}/archivalData/getDataBySensor/{sid}",
                              "Lista archiwalnych wyników pomiarów",
                              {"dateFrom": t0, "dateTo": t1})
            df = pd.DataFrame(rows)
            if not df.empty:
                df = df.rename(columns={"Nazwa stacji": "station", "Kod stanowiska": "sensor_code",
                                        "Data": "time_cet", "Wartość": "value"})
                cet = pd.to_datetime(df["time_cet"]).dt.tz_localize(GIOS_TZ)
                df.insert(1, "time_utc", cet.dt.tz_convert(UTC).dt.strftime("%Y-%m-%d %H:%M"))
                df = df.sort_values("time_utc")
            time.sleep(COOLDOWN["gios"])
        if df.empty:
            print("    brak danych")
            continue
        # *-1g = automatyczne pomiary 1h, *-24g = dobowe (zwykle manualne)
        auto = str(df["sensor_code"].iloc[0]).endswith("-1g")
        if kind != "all" and (kind == "automatic") != auto:
            continue
        df.to_csv(path, index=False)
        meta.append({"sensor_id": sid, "code": code, "name": s["Wskaźnik"],
                     "sensor_code": df["sensor_code"].iloc[0],
                     "type": "automatic" if auto else "manual",
                     "n": int(df["value"].notna().sum()), "file": path.name})
    return meta


# ----------------------------------------------------------------- ogimet ---

def ogimet_fetch(endpoint, params, start, end, chunk_days=30):
    """Surowe wiersze CSV z ogimet (getmetar / getsynop) dla przedziału [start, end].

    Ogimet ma limit zapytań („quota limit”), więc pobieramy dużymi kawałkami
    (jedno zapytanie na 30 dni) i robimy długą przerwę między zapytaniami.
    """
    lines = []
    t0, t_end = start.astimezone(UTC), end.astimezone(UTC)
    while t0 < t_end:
        t1 = min(t0 + timedelta(days=chunk_days), t_end)
        if lines:
            time.sleep(COOLDOWN["ogimet"])
        r = get(f"{OGIMET_URL}/{endpoint}",
                {**params, "begin": t0.strftime("%Y%m%d%H%M"), "end": t1.strftime("%Y%m%d%H%M")},
                busy_marker="quota", wait=COOLDOWN["ogimet"])
        got = [ln for ln in r.text.splitlines() if ln[:1].isalnum() and ln.count(",") >= 6]
        print(f"    {t0:%Y-%m-%d %H:%M} – {t1:%Y-%m-%d %H:%M} UTC: {len(got)} depesz")
        lines += got
        t0 = t1
    return list(dict.fromkeys(lines))  # bez duplikatów na granicach kawałków


def fetch_reports(kind, cfg, start, end, out, force):
    """kind = metar | synop. Zapisuje <id>_raw.csv (wiersze z ogimet) i <id>.csv (zdekodowane)."""
    import decode_obs as dec

    c = cfg[kind]
    sid = str(c["icao"] if kind == "metar" else c["station_number"])
    out = out / kind
    out.mkdir(parents=True, exist_ok=True)
    raw_path, csv_path = out / f"{sid}_raw.csv", out / f"{sid}.csv"

    if raw_path.exists() and not force:
        lines = raw_path.read_text().splitlines()
    else:
        endpoint, params = (("getmetar", {"icao": sid}) if kind == "metar"
                            else ("getsynop", {"block": sid}))
        lines = ogimet_fetch(endpoint, params, start, end)
        raw_path.write_text("\n".join(lines) + "\n")
        time.sleep(COOLDOWN["ogimet"])

    decoder, cols = ((dec.decode_metar, dec.METAR_COLUMNS) if kind == "metar"
                     else (dec.decode_synop, dec.SYNOP_COLUMNS))
    df = dec.to_frame(dec.read_ogimet("\n".join(lines)), decoder, cols)
    df.to_csv(csv_path, index=False)
    print(f"  {kind.upper()} {sid}: {len(df)} depesz → {csv_path.name}")
    return {"id": sid, "n": len(df), "raw": raw_path.name, "file": csv_path.name}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--force", action="store_true", help="pobierz ponownie istniejące pliki")
    ap.add_argument("--only", nargs="+", choices=SOURCES, help="tylko wybrane źródła")
    a = ap.parse_args()

    cfg_path = Path(a.config)
    cfg = yaml.safe_load(cfg_path.read_text())
    cd = cfg.get("download", {}).get("cooldown")
    if isinstance(cd, dict):
        COOLDOWN.update({k: float(v) for k, v in cd.items()})
    elif cd is not None:  # jedna liczba dla wszystkich serwerów
        COOLDOWN.update({k: float(cd) for k in COOLDOWN})
    out = cfg_path.parent / "data"
    out.mkdir(parents=True, exist_ok=True)
    start, end = parse_dates(cfg)
    print(f"{cfg['place']['name']}: {start} – {end}")

    man = out / "manifest.json"
    info = json.loads(man.read_text()) if man.exists() else {}
    info.update({"place": cfg["place"], "start_utc": start.astimezone(UTC).isoformat(),
                 "end_utc": end.astimezone(UTC).isoformat(),
                 "downloaded": datetime.now(UTC).isoformat(timespec="seconds")})
    wanted = a.only or SOURCES
    if "sounding" in wanted and "sounding" in cfg:
        print("Wyoming:")
        info["soundings"] = fetch_soundings(cfg, start, end, out, a.force)
    if "pollution" in wanted and ("pollution" in cfg or "polution" in cfg):
        print("GIOŚ:")
        info["pollution"] = fetch_pollution(cfg, start, end, out, a.force)
    for kind in ("metar", "synop"):
        if kind in wanted and kind in cfg:
            print(f"ogimet {kind.upper()}:")
            info[kind] = fetch_reports(kind, cfg, start, end, out, a.force)

    man.write_text(json.dumps(info, indent=2, ensure_ascii=False))
    print(f"zapisano w {out}")


if __name__ == "__main__":
    sys.exit(main())
