"""Pobiera sondaże (Wyoming) i dane o zanieczyszczeniach (GIOŚ) wg config.yaml.

Użycie:
    python scripts/fetch_data.py wroclaw/config.yaml [--force]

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

session = requests.Session()
session.headers["User-Agent"] = "L1-sondaz/1.0 (student project)"
COOLDOWN = 5  # s, nadpisywane przez download.cooldown z configu


def get(url, params=None, tries=8, busy_marker=None):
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
        time.sleep(COOLDOWN)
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
                r = get(WYOMING_URL, {**params, "type": "TEXT:CSV"}, busy_marker="too busy")
                if r.status_code == 200 and r.text[:5].lower() == "time,":
                    csv_path.write_text(r.text)
                    r = get(WYOMING_URL, {**params, "type": "TEXT:LIST"}, busy_marker="too busy")
                    txt_path.write_text(r.text)  # wskaźniki stabilności, info o stacji
                    found.append(stamp)
                else:
                    print("    brak sondażu")
                time.sleep(COOLDOWN)
        t += timedelta(hours=6)
    print(f"  sondaży: {len(found)}")
    return found


# ------------------------------------------------------------------- GIOŚ ---

def gios_pages(url, key, params=None):
    params = dict(params or {}, size=500)
    page, rows = 0, []
    while True:
        r = get(url, {**params, "page": page})
        d = r.json()
        rows += d.get(key, [])
        page += 1
        if page >= d.get("totalPages", 1):
            return rows
        time.sleep(COOLDOWN)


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
            time.sleep(COOLDOWN)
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--force", action="store_true", help="pobierz ponownie istniejące pliki")
    ap.add_argument("--only", choices=["sounding", "pollution"])
    a = ap.parse_args()

    cfg_path = Path(a.config)
    cfg = yaml.safe_load(cfg_path.read_text())
    global COOLDOWN
    COOLDOWN = min(float(cfg.get("download", {}).get("cooldown", COOLDOWN)), 5)
    out = cfg_path.parent / "data"
    start, end = parse_dates(cfg)
    print(f"{cfg['place']['name']}: {start} – {end}")

    info = {"place": cfg["place"], "start_utc": start.astimezone(UTC).isoformat(),
            "end_utc": end.astimezone(UTC).isoformat(),
            "downloaded": datetime.now(UTC).isoformat(timespec="seconds")}
    if a.only != "pollution":
        print("Wyoming:")
        info["soundings"] = fetch_soundings(cfg, start, end, out, a.force)
    if a.only != "sounding":
        print("GIOŚ:")
        info["pollution"] = fetch_pollution(cfg, start, end, out, a.force)

    out.mkdir(parents=True, exist_ok=True)
    (out / "manifest.json").write_text(json.dumps(info, indent=2, ensure_ascii=False))
    print(f"zapisano w {out}")


if __name__ == "__main__":
    sys.exit(main())
