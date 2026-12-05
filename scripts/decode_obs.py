"""Dekodowanie depesz METAR i SYNOP (FM-12 AAXX) do tabel z polskimi opisami.

Wejście: wiersze CSV z ogimet (cgi-bin/getmetar, cgi-bin/getsynop):
    STACJA,RRRR,MM,DD,GG,mm,depesza
Wyjście: pandas.DataFrame, jedna depesza = jeden wiersz, kolumna `raw` z oryginałem.
Opisy kolumn: METAR_COLUMNS, SYNOP_COLUMNS – {kolumna: (opis, jednostka)}.
"""

import re
from datetime import datetime

import numpy as np
import pandas as pd

KT = 0.514444  # m/s
HFT = 30.48    # m na 100 ft – wysokości chmur i VV w METAR są w setkach stóp


def rh_from(T, Td):
    """Wilgotność względna [%] z T i Td [°C] (Magnus, nad wodą)."""
    if T is None or Td is None:
        return None
    es = lambda t: 6.112 * np.exp(17.67 * t / (t + 243.5))
    return round(100 * es(Td) / es(T), 1)


def read_ogimet(text):
    rows = []
    for line in text.splitlines():
        parts = line.strip().split(",", 6)
        if len(parts) < 7 or not parts[1].isdigit():
            continue
        st, y, m, d, h, mi, msg = parts
        rows.append((st, datetime(int(y), int(m), int(d), int(h), int(mi)), msg.strip()))
    return rows


# =================================================================== METAR ===

# przymiotniki w rodzaju: m(ęski), f (żeński), n (nijaki), p (mnoga)
ADJ = {
    "-": {"m": "słaby", "f": "słaba", "n": "słabe", "p": "słabe"},
    "+": {"m": "silny", "f": "silna", "n": "silne", "p": "silne"},
    "MI": {"m": "płytki", "f": "płytka", "n": "płytkie", "p": "płytkie"},
    "PR": {"m": "częściowy", "f": "częściowa", "n": "częściowe", "p": "częściowe"},
    "SH": {"m": "przelotny", "f": "przelotna", "n": "przelotne", "p": "przelotne"},
    "FZ": {"m": "marznący", "f": "marznąca", "n": "marznące", "p": "marznące"},
}
WX_SUFFIX = {"VC": "w pobliżu", "BC": "w płatach", "DR": "– zamieć niska",
             "BL": "– zamieć wysoka"}
WX_PHEN = {"DZ": ("mżawka", "f"), "RA": ("deszcz", "m"), "SN": ("śnieg", "m"),
           "SG": ("śnieg ziarnisty", "m"), "IC": ("słupki lodowe", "p"),
           "PL": ("ziarna lodowe", "p"), "GR": ("grad", "m"), "GS": ("krupy", "p"),
           "UP": ("nieokreślony opad", "m"), "BR": ("zamglenie", "n"), "FG": ("mgła", "f"),
           "FU": ("dym", "m"), "VA": ("pył wulkaniczny", "m"), "DU": ("pył", "m"),
           "SA": ("piasek", "m"), "HZ": ("zmętnienie", "n"), "PO": ("wiry pyłowe", "p"),
           "SQ": ("szkwał", "m"), "FC": ("trąba", "f"), "SS": ("burza piaskowa", "f"),
           "DS": ("burza pyłowa", "f")}
CLOUD_COVER = {"FEW": ("nieliczne", 1.5), "SCT": ("rozproszone", 3.5),
               "BKN": ("poprzerywane", 6), "OVC": ("całkowite", 8)}

RE_WIND = re.compile(r"^(\d{3}|VRB)(\d{2,3})(?:G(\d{2,3}))?(KT|MPS)$")
RE_WVAR = re.compile(r"^(\d{3})V(\d{3})$")
RE_VIS = re.compile(r"^(\d{4})(NDV)?$")
RE_VMIN = re.compile(r"^(\d{4})(N|NE|E|SE|S|SW|W|NW)$")
RE_RVR = re.compile(r"^R\d{2}[LCR]?/")
RE_WX = re.compile(r"^(-|\+|VC)?(MI|BC|PR|DR|BL|SH|TS|FZ)?((?:DZ|RA|SN|SG|IC|PL|GR|GS|UP|BR|FG|FU|VA|DU|SA|HZ|PO|SQ|FC|SS|DS)*)$")
RE_CLD = re.compile(r"^(FEW|SCT|BKN|OVC)(\d{3}|///)(CB|TCU|///)?$")
RE_VV = re.compile(r"^VV(\d{3}|///)$")
RE_TT = re.compile(r"^(M?\d{2})/(M?\d{2})?$")
RE_Q = re.compile(r"^Q(\d{4})$")
TREND = ("NOSIG", "TEMPO", "BECMG")


def decode_wx(tok):
    m = RE_WX.match(tok)
    if not m or not (m.group(2) or m.group(3)):
        return None
    inten, desc, phen = m.group(1), m.group(2), m.group(3) or ""
    names = [WX_PHEN[phen[i:i + 2]] for i in range(0, len(phen), 2)]
    vc = " w pobliżu" if inten == "VC" else ""
    if not names:                      # samo TS albo VCSH
        return {"TS": "burza", "SH": "opady przelotne"}.get(desc, tok) + vc
    if phen in ("RASN", "SNRA"):
        names = [("deszcz ze śniegiem", "m")]
    gender = names[0][1]
    words = []
    if inten in ADJ:
        words.append(ADJ[inten][gender])
    if desc in ADJ:
        words.append(ADJ[desc][gender])
    words.append(" i ".join(n for n, _ in names))
    text = " ".join(words)
    if desc == "TS":
        text = "burza, " + text
    if desc in WX_SUFFIX:
        text += " " + WX_SUFFIX[desc]
    if inten == "VC":
        text += " " + WX_SUFFIX["VC"]
    return text


def cloud_layer(m):
    """(pokrycie, podstawa [m nad lotniskiem], CB/TCU) z dopasowania RE_CLD."""
    h = None if m.group(2) == "///" else round(int(m.group(2)) * HFT)
    return m.group(1), h, m.group(3) if m.group(3) not in (None, "///") else None


def metar_layers(msg):
    """Warstwy chmur z części głównej METAR (bez TREND i RMK)."""
    out = []
    for t in msg.rstrip("=").split():
        if t in TREND or t == "RMK":
            break
        if m := RE_CLD.match(t):
            out.append(cloud_layer(m))
    return out


def t_metar(s):
    return -int(s[1:]) if s.startswith("M") else int(s)


def decode_metar(msg):
    toks = msg.rstrip("=").split()
    out = {"raw": msg}
    i = 0
    if toks and toks[0] in ("METAR", "SPECI"):
        out["typ"] = toks[0]
        i += 1
    if i < len(toks) and toks[i] == "COR":
        out["korekta"] = True
        i += 1
    i += 2  # ICAO, DDHHMMZ
    if i < len(toks) and toks[i] in ("AUTO", "NIL"):
        out["auto" if toks[i] == "AUTO" else "nil"] = True
        i += 1

    main, trend, rmk = [], [], []
    target = main
    for t in toks[i:]:
        if t == "RMK":
            target = rmk
            continue
        if t in TREND and target is main:
            target = trend
        target.append(t)

    wx, wx_txt, clouds, recent, ws = [], [], [], [], []
    for t in main:
        if m := RE_WIND.match(t):
            f = KT if m.group(4) == "KT" else 1
            out["wiatr_kierunek"] = None if m.group(1) == "VRB" else int(m.group(1))
            out["wiatr_zmienny"] = m.group(1) == "VRB"
            out["wiatr_predkosc"] = round(int(m.group(2)) * f, 1)
            out["wiatr_porywy"] = round(int(m.group(3)) * f, 1) if m.group(3) else None
        elif m := RE_WVAR.match(t):
            out["wiatr_sektor"] = f"{m.group(1)}–{m.group(2)}"
        elif t == "CAVOK":
            out["cavok"] = True
            out["widzialnosc"] = 10000
        elif m := RE_VIS.match(t):
            v = int(m.group(1))
            out["widzialnosc"] = 10000 if v == 9999 else v
        elif m := RE_VMIN.match(t):
            out["widzialnosc_min"] = f"{int(m.group(1))} m {m.group(2)}"
        elif RE_RVR.match(t):
            out["rvr"] = " ".join(filter(None, [out.get("rvr"), t]))
        elif t.startswith("RE") and (d := decode_wx(t[2:])):
            recent.append(d)
        elif t == "WS" or t.startswith("R") and ws:
            ws.append(t)
        elif m := RE_CLD.match(t):
            clouds.append(cloud_layer(m))
        elif m := RE_VV.match(t):
            out["widzialnosc_pionowa"] = None if m.group(1) == "///" else round(int(m.group(1)) * HFT)
        elif t in ("NSC", "NCD", "SKC", "CLR"):
            out["chmury"] = {"NSC": "brak istotnych chmur", "NCD": "brak wykrytych chmur"}.get(t, "bezchmurnie")
        elif m := RE_TT.match(t):
            out["temperatura"] = t_metar(m.group(1))
            out["punkt_rosy"] = t_metar(m.group(2)) if m.group(2) else None
        elif m := RE_Q.match(t):
            out["qnh"] = int(m.group(1))
        elif d := decode_wx(t):
            wx.append(t)
            wx_txt.append(d)

    if wx:
        out["zjawiska"] = " ".join(wx)
        out["zjawiska_opis"] = "; ".join(wx_txt)
    if recent:
        out["zjawiska_niedawne"] = "; ".join(recent)
    if ws:
        out["uskok_wiatru"] = " ".join(ws)
    if clouds:
        out["chmury"] = "; ".join(
            f"{CLOUD_COVER[c][0]} {h if h is not None else '?'} m" + (f" {t}" if t else "")
            for c, h, t in clouds)
        out["zachmurzenie_okty"] = max(CLOUD_COVER[c][1] for c, _, _ in clouds)
        ceil = [h for c, h, _ in clouds if c in ("BKN", "OVC") and h is not None]
        out["podstawa_pulapu"] = min(ceil) if ceil else None
        out["podstawa_najnizsza"] = min((h for _, h, _ in clouds if h is not None), default=None)
        conv = [t for _, _, t in clouds if t]
        if conv:
            out["chmury_konwekcyjne"] = " ".join(conv)
    if "temperatura" in out and out.get("punkt_rosy") is not None:
        out["wilgotnosc"] = rh_from(out["temperatura"], out["punkt_rosy"])
    if trend:
        out["prognoza_trend"] = " ".join(trend)
    if rmk:
        out["uwagi"] = " ".join(rmk)
    return out


METAR_COLUMNS = {
    "czas_utc": ("czas obserwacji", "UTC"),
    "typ": ("METAR (rutynowa, co 30 min) albo SPECI (specjalna)", ""),
    "korekta": ("depesza poprawiona (COR)", ""),
    "auto": ("obserwacja automatyczna", ""),
    "wiatr_kierunek": ("kierunek wiatru (skąd wieje)", "°"),
    "wiatr_zmienny": ("kierunek zmienny (VRB)", ""),
    "wiatr_predkosc": ("średnia prędkość wiatru (10 min)", "m/s"),
    "wiatr_porywy": ("porywy wiatru", "m/s"),
    "wiatr_sektor": ("sektor zmienności kierunku", "°"),
    "cavok": ("CAVOK – widzialność ≥10 km, brak chmur poniżej 1500 m i zjawisk", ""),
    "widzialnosc": ("widzialność pozioma (10000 = ≥10 km)", "m"),
    "widzialnosc_min": ("widzialność minimalna z kierunkiem", ""),
    "rvr": ("widzialność wzdłuż drogi startowej (RVR)", ""),
    "zjawiska": ("bieżące zjawiska – kod", ""),
    "zjawiska_opis": ("bieżące zjawiska – opis", ""),
    "zjawiska_niedawne": ("zjawiska z ostatniej godziny (RE..)", ""),
    "uskok_wiatru": ("uskok wiatru (WS)", ""),
    "chmury": ("warstwy chmur: pokrycie, podstawa nad lotniskiem", "m"),
    "zachmurzenie_okty": ("największe pokrycie nieba", "okty"),
    "podstawa_pulapu": ("pułap – najniższa warstwa BKN/OVC", "m"),
    "podstawa_najnizsza": ("podstawa najniższych chmur", "m"),
    "chmury_konwekcyjne": ("Cb / TCU", ""),
    "widzialnosc_pionowa": ("widzialność pionowa (niebo niewidoczne)", "m"),
    "temperatura": ("temperatura powietrza", "°C"),
    "punkt_rosy": ("temperatura punktu rosy", "°C"),
    "wilgotnosc": ("wilgotność względna (obliczona z T i Td)", "%"),
    "qnh": ("ciśnienie QNH (zredukowane wg atmosfery standardowej)", "hPa"),
    "prognoza_trend": ("prognoza TREND na 2 h (NOSIG, TEMPO, BECMG)", ""),
    "uwagi": ("uwagi (RMK)", ""),
    "raw": ("pełna depesza", ""),
}


# =================================================================== SYNOP ===

WW = {
    0: "brak obserwacji rozwoju chmur", 1: "chmury zanikają", 2: "stan nieba bez zmian",
    3: "chmury się tworzą", 4: "dym", 5: "zmętnienie", 6: "pył w powietrzu",
    7: "pył/piasek wznoszony wiatrem", 8: "wiry pyłowe", 9: "burza pyłowa w polu widzenia",
    10: "zamglenie", 11: "płaty mgły przyziemnej", 12: "ciągła mgła przyziemna",
    13: "błyskawice bez grzmotu", 14: "opad niedochodzący do gruntu",
    15: "opad w odległości >5 km", 16: "opad w pobliżu, nie na stacji", 17: "burza bez opadu",
    18: "szkwały", 19: "trąba",
    20: "mżawka w ostatniej godzinie", 21: "deszcz w ostatniej godzinie",
    22: "śnieg w ostatniej godzinie", 23: "deszcz ze śniegiem w ostatniej godzinie",
    24: "marznący opad w ostatniej godzinie", 25: "przelotny deszcz w ostatniej godzinie",
    26: "przelotny śnieg w ostatniej godzinie", 27: "przelotny grad w ostatniej godzinie",
    28: "mgła w ostatniej godzinie", 29: "burza w ostatniej godzinie",
    30: "słaba/umiark. burza pyłowa, słabnie", 31: "słaba/umiark. burza pyłowa",
    32: "słaba/umiark. burza pyłowa, narasta", 33: "silna burza pyłowa, słabnie",
    34: "silna burza pyłowa", 35: "silna burza pyłowa, narasta",
    36: "słaba/umiark. zamieć niska", 37: "silna zamieć niska",
    38: "słaba/umiark. zamieć wysoka", 39: "silna zamieć wysoka",
    40: "mgła w oddali", 41: "mgła w płatach", 42: "mgła rzednie, niebo widoczne",
    43: "mgła rzednie, niebo niewidoczne", 44: "mgła, niebo widoczne",
    45: "mgła, niebo niewidoczne", 46: "mgła gęstnieje, niebo widoczne",
    47: "mgła gęstnieje, niebo niewidoczne", 48: "mgła osadzająca szadź, niebo widoczne",
    49: "mgła osadzająca szadź, niebo niewidoczne",
    50: "słaba mżawka z przerwami", 51: "słaba mżawka", 52: "umiark. mżawka z przerwami",
    53: "umiark. mżawka", 54: "silna mżawka z przerwami", 55: "silna mżawka",
    56: "słaba marznąca mżawka", 57: "umiark./silna marznąca mżawka",
    58: "słaba mżawka z deszczem", 59: "umiark./silna mżawka z deszczem",
    60: "słaby deszcz z przerwami", 61: "słaby deszcz", 62: "umiark. deszcz z przerwami",
    63: "umiark. deszcz", 64: "silny deszcz z przerwami", 65: "silny deszcz",
    66: "słaby marznący deszcz", 67: "umiark./silny marznący deszcz",
    68: "słaby deszcz ze śniegiem", 69: "umiark./silny deszcz ze śniegiem",
    70: "słaby śnieg z przerwami", 71: "słaby śnieg", 72: "umiark. śnieg z przerwami",
    73: "umiark. śnieg", 74: "silny śnieg z przerwami", 75: "silny śnieg",
    76: "słupki lodowe", 77: "śnieg ziarnisty", 78: "pojedyncze kryształki śniegu",
    79: "ziarna lodowe",
    80: "słaby przelotny deszcz", 81: "umiark./silny przelotny deszcz",
    82: "gwałtowny przelotny deszcz", 83: "słaby przelotny deszcz ze śniegiem",
    84: "umiark./silny przelotny deszcz ze śniegiem", 85: "słaby przelotny śnieg",
    86: "umiark./silny przelotny śnieg", 87: "słabe przelotne krupy",
    88: "umiark./silne przelotne krupy", 89: "słaby przelotny grad",
    90: "umiark./silny przelotny grad", 91: "słaby deszcz, burza w ostatniej godzinie",
    92: "umiark./silny deszcz, burza w ostatniej godzinie",
    93: "słaby śnieg/grad, burza w ostatniej godzinie",
    94: "umiark./silny śnieg/grad, burza w ostatniej godzinie",
    95: "burza z deszczem lub śniegiem", 96: "burza z gradem",
    97: "silna burza z deszczem lub śniegiem", 98: "burza z burzą pyłową",
    99: "silna burza z gradem",
}
W_PAST = {0: "zachmurzenie ≤ 1/2 nieba", 1: "zachmurzenie zmienne", 2: "zachmurzenie > 1/2 nieba",
          3: "zamieć / burza pyłowa", 4: "mgła lub zmętnienie", 5: "mżawka", 6: "deszcz",
          7: "śnieg lub deszcz ze śniegiem", 8: "opady przelotne", 9: "burza"}
CL = {0: "brak", 1: "Cu humilis/fractus", 2: "Cu mediocris/congestus", 3: "Cb calvus",
      4: "Sc cumulogenitus", 5: "Sc", 6: "St nebulosus/fractus", 7: "St/Cu fractus złej pogody",
      8: "Cu i Sc na różnych poziomach", 9: "Cb capillatus"}
CM = {0: "brak", 1: "As translucidus", 2: "As opacus lub Ns", 3: "Ac translucidus",
      4: "Ac w płatach, zmienny", 5: "Ac pasmami, narastający", 6: "Ac cumulogenitus",
      7: "Ac w kilku warstwach lub z As/Ns", 8: "Ac castellanus/floccus", 9: "Ac nieba chaotycznego"}
CH = {0: "brak", 1: "Ci fibratus/uncinus", 2: "Ci spissatus/castellanus/floccus",
      3: "Ci spissatus cumulonimbogenitus", 4: "Ci uncinus, narastający",
      5: "Ci/Cs pasmami, < 45° nad horyzontem", 6: "Ci/Cs, > 45°, nie całe niebo",
      7: "Cs na całym niebie", 8: "Cs, nie całe niebo", 9: "Cc"}
# skróty rodzajów dla kodów CL/CM/CH – do meteogramów (0 = brak chmur danego piętra)
CL_ABBR = {1: "Cu", 2: "Cu", 3: "Cb", 4: "Sc", 5: "Sc", 6: "St", 7: "St", 8: "Cu Sc", 9: "Cb"}
CM_ABBR = {1: "As", 2: "As", 3: "Ac", 4: "Ac", 5: "Ac", 6: "Ac", 7: "Ac", 8: "Ac", 9: "Ac"}
CH_ABBR = {1: "Ci", 2: "Ci", 3: "Ci", 4: "Ci", 5: "Cs", 6: "Cs", 7: "Cs", 8: "Cs", 9: "Cc"}
GENUS = {0: "Ci", 1: "Cc", 2: "Cs", 3: "Ac", 4: "As", 5: "Ns", 6: "Sc", 7: "St", 8: "Cu", 9: "Cb"}
TENDENCY = {0: "wzrost, potem spadek", 1: "wzrost, potem bez zmian", 2: "wzrost",
            3: "spadek lub bez zmian, potem wzrost", 4: "bez zmian", 5: "spadek, potem wzrost",
            6: "spadek, potem bez zmian", 7: "spadek", 8: "bez zmian lub wzrost, potem spadek"}
H_BASE = {0: "0–50", 1: "50–100", 2: "100–200", 3: "200–300", 4: "300–600", 5: "600–1000",
          6: "1000–1500", 7: "1500–2000", 8: "2000–2500", 9: "≥2500 lub brak chmur"}
# te same przedziały liczbowo [m]; dla 9 górna granica nieokreślona
H_RANGE = {0: (0, 50), 1: (50, 100), 2: (100, 200), 3: (200, 300), 4: (300, 600),
           5: (600, 1000), 6: (1000, 1500), 7: (1500, 2000), 8: (2000, 2500), 9: (2500, None)}
TR_HOURS = {0: None, 1: 6, 2: 12, 3: 18, 4: 24, 5: 1, 6: 2, 7: 3, 8: 9, 9: 15}
GROUND = {0: "sucha", 1: "wilgotna", 2: "mokra", 3: "zalana", 4: "zamarznięta",
          5: "gołoledź", 6: "luźny suchy pył/piasek, nie całkowicie", 7: "cienka warstwa pyłu",
          8: "gruba warstwa pyłu", 9: "bardzo sucha, popękana"}


def num(s):
    return None if "/" in s else int(s)


def signed_tenths(sn, ttt):
    if "/" in ttt or sn not in "01":
        return None
    v = int(ttt) / 10
    return -v if sn == "1" else v


def vis_code(vv):
    if vv is None:
        return None
    if vv <= 50:
        return vv * 100
    if 56 <= vv <= 80:
        return (vv - 50) * 1000
    if 81 <= vv <= 88:
        return ((vv - 80) * 5 + 30) * 1000
    if vv == 89:
        return 70000
    return {90: 0, 91: 50, 92: 200, 93: 500, 94: 1000, 95: 2000, 96: 4000, 97: 10000,
            98: 20000, 99: 50000}.get(vv)


def cloud_height(hh):
    if hh is None:
        return None
    if hh <= 50:
        return hh * 30
    if 56 <= hh <= 80:
        return (hh - 50) * 300
    if 81 <= hh <= 88:
        return (hh - 80) * 1500 + 9000
    if hh == 89:
        return 21000
    return {90: 0, 91: 50, 92: 100, 93: 200, 94: 300, 95: 600, 96: 1000, 97: 1500,
            98: 2000, 99: 2500}.get(hh)


def synop_layers(msg):
    """Warstwy chmur z grup 8NsChshs sekcji 333: [(okty, rodzaj, podstawa [m])]."""
    toks = msg.replace("==", "").rstrip("=").split()
    if "333" not in toks:
        return []
    out = []
    for g in toks[toks.index("333") + 1:]:
        if g in ("555", "444", "222"):
            break
        if len(g) == 5 and g[0] == "8":
            out.append((num(g[1]), GENUS.get(num(g[2])), cloud_height(num(g[3:]))))
    return out


def precip(rrr, tr):
    if rrr is None:
        return None, None
    v = 0.05 if rrr == 990 else (rrr - 990) / 10 if rrr > 990 else float(rrr)
    return v, TR_HOURS.get(tr)


def decode_synop(msg):
    out = {"raw": msg}
    toks = msg.replace("==", "").rstrip("=").split()
    if "NIL" in toks:
        out["nil"] = True
        return out
    try:
        i = toks.index("AAXX")
    except ValueError:
        return out
    yyggi = toks[i + 1]
    iw = int(yyggi[4]) if yyggi[4].isdigit() else 1
    wind_f = KT if iw in (3, 4) else 1.0
    out["jednostka_wiatru"] = "kt" if iw in (3, 4) else "m/s"
    body = toks[i + 3:]

    sections, cur = {"1": []}, "1"
    for t in body:
        if t in ("333", "555", "222", "444"):
            cur = t
            sections[cur] = []
        else:
            sections[cur].append(t)

    s1 = sections["1"]
    if len(s1) >= 2:
        g = s1[0]
        out["ir"] = num(g[0])
        ix = num(g[1])
        out["typ_stacji"] = {1: "obsadzona", 2: "obsadzona", 3: "obsadzona", 4: "automatyczna",
                             5: "automatyczna", 6: "automatyczna", 7: "automatyczna"}.get(ix)
        h = num(g[2])
        out["podstawa_chmur_kod"] = h
        out["podstawa_chmur"] = H_BASE.get(h)
        out["widzialnosc"] = vis_code(num(g[3:5]))
        g = s1[1]
        n = num(g[0])
        out["zachmurzenie_okty"] = n
        dd = num(g[1:3])
        out["wiatr_kierunek"] = None if dd in (None, 0, 99) else dd * 10
        out["wiatr_zmienny"] = dd == 99
        ff = num(g[3:5])
        rest = s1[2:]
        if ff == 99 and rest and rest[0].startswith("00"):
            ff = num(rest[0][2:])
            rest = rest[1:]
        out["wiatr_predkosc"] = round(ff * wind_f, 1) if ff is not None else None

        for g in rest:
            if len(g) != 5:
                continue
            k = g[0]
            if k == "1":
                out["temperatura"] = signed_tenths(g[1], g[2:])
            elif k == "2":
                if g[1] == "9":
                    out["wilgotnosc"] = num(g[2:])
                else:
                    out["punkt_rosy"] = signed_tenths(g[1], g[2:])
            elif k == "3":
                p = num(g[1:])
                out["cisnienie_stacja"] = None if p is None else (p + (10000 if p < 5000 else 0)) / 10
            elif k == "4":
                if g[1] in "09":
                    p = num(g[1:])
                    out["cisnienie_morze"] = None if p is None else (p + (10000 if p < 5000 else 0)) / 10
                else:
                    out["geopotencjal_poziom"] = {"1": 1000, "2": 925, "5": 500, "7": 700,
                                                  "8": 850}.get(g[1])
                    out["geopotencjal"] = num(g[2:])
            elif k == "5":
                a, ppp = num(g[1]), num(g[2:])
                out["tendencja_charakter"] = TENDENCY.get(a)
                if ppp is not None and a is not None:
                    out["tendencja_3h"] = ppp / 10 * (-1 if a >= 5 else 1 if a <= 3 else 0)
            elif k == "6":
                out["opad"], out["opad_okres_h"] = precip(num(g[1:4]), num(g[4]))
            elif k == "7":
                ww, w1, w2 = num(g[1:3]), num(g[3]), num(g[4])
                out["pogoda_biezaca_kod"] = ww
                if ix == 7:
                    out["pogoda_biezaca"] = f"kod automatyczny {ww} (tabela 4680)"
                else:
                    out["pogoda_biezaca"] = WW.get(ww)
                out["pogoda_ubiegla"] = ", ".join(
                    dict.fromkeys(W_PAST[w] for w in (w1, w2) if w is not None and ix != 7))
            elif k == "8":
                nh, cl, cm, ch = (num(c) for c in g[1:5])
                out["chmury_niskie_okty"] = nh
                out["chmury_niskie"] = CL.get(cl)
                out["chmury_srednie"] = CM.get(cm)
                out["chmury_wysokie"] = CH.get(ch)
                out["cl_kod"], out["cm_kod"], out["ch_kod"] = cl, cm, ch
            elif k == "9":
                out["godzina_obserwacji"] = g[1:]

    layers = []
    for g in sections.get("333", []):
        if len(g) != 5:
            continue
        k = g[0]
        if k == "1":
            out["temp_max"] = signed_tenths(g[1], g[2:])
        elif k == "2":
            out["temp_min"] = signed_tenths(g[1], g[2:])
        elif k == "3":
            out["stan_gruntu"] = GROUND.get(num(g[1]))
            tg = num(g[3:])  # 3EsnTgTg – pełne stopnie, sn jak w grupie 1
            out["temp_min_grunt"] = None if tg is None or g[2] not in "01" else (-tg if g[2] == "1" else tg)
        elif k == "4":
            sss = num(g[2:])
            out["pokrywa_snieg"] = sss if sss is not None and sss < 997 else None
        elif g.startswith("553") or g.startswith("554"):
            ss = num(g[3:])  # usłonecznienie w ostatniej godzinie, dziesiąte h
            out["usłonecznienie_1h"] = ss / 10 if ss is not None else None
        elif g.startswith("55"):
            sss = num(g[2:])  # usłonecznienie dnia poprzedniego, dziesiąte h
            out["usłonecznienie_h"] = sss / 10 if sss is not None else None
        elif g.startswith("58") or g.startswith("59"):
            v = num(g[2:])
            out["zmiana_cisnienia_24h"] = None if v is None else v / 10 * (1 if g[1] == "8" else -1)
        elif k == "6":
            out["opad_333"], out["opad_333_okres_h"] = precip(num(g[1:4]), num(g[4]))
        elif k == "7":
            v = num(g[1:])
            out["opad_24h"] = None if v is None else (0.05 if v == 9999 else v / 10)
        elif k == "8":
            ns, c, hh = num(g[1]), num(g[2]), num(g[3:])
            layers.append(f"{ns if ns is not None else '?'}/8 {GENUS.get(c, '?')} "
                          f"{cloud_height(hh) if hh is not None else '?'} m")
        elif g.startswith("910"):
            out["poryw_10min"] = round(num(g[3:]) * wind_f, 1) if num(g[3:]) is not None else None
        elif g.startswith("911"):
            out["poryw_max"] = round(num(g[3:]) * wind_f, 1) if num(g[3:]) is not None else None
        elif k == "9":  # np. 907tt – okres, do którego odnoszą się kolejne grupy 9
            out["grupy_9_specjalne"] = " ".join(filter(None, [out.get("grupy_9_specjalne"),
                                                              f"{g[:3]}:{g[3:]}"]))
    if layers:
        out["warstwy_chmur"] = "; ".join(layers)
    if "555" in sections:
        out["sekcja_555"] = " ".join(sections["555"])
    if out.get("wilgotnosc") is None and "temperatura" in out and out.get("punkt_rosy") is not None:
        out["wilgotnosc"] = rh_from(out["temperatura"], out["punkt_rosy"])
    return out


SYNOP_COLUMNS = {
    "czas_utc": ("termin obserwacji", "UTC"),
    "typ_stacji": ("stacja obsadzona / automatyczna", ""),
    "jednostka_wiatru": ("jednostka prędkości w depeszy (iw)", ""),
    "ir": ("wskaźnik grupy opadowej (iR)", ""),
    "podstawa_chmur_kod": ("podstawa najniższych chmur – kod h", ""),
    "podstawa_chmur": ("podstawa najniższych chmur – przedział", "m"),
    "widzialnosc": ("widzialność pozioma (z kodu VV)", "m"),
    "zachmurzenie_okty": ("zachmurzenie ogólne (9 = niebo niewidoczne)", "okty"),
    "wiatr_kierunek": ("kierunek wiatru", "°"),
    "wiatr_zmienny": ("kierunek zmienny", ""),
    "wiatr_predkosc": ("średnia prędkość wiatru", "m/s"),
    "temperatura": ("temperatura powietrza", "°C"),
    "punkt_rosy": ("temperatura punktu rosy", "°C"),
    "wilgotnosc": ("wilgotność względna", "%"),
    "cisnienie_stacja": ("ciśnienie na poziomie stacji", "hPa"),
    "cisnienie_morze": ("ciśnienie zredukowane do poziomu morza", "hPa"),
    "geopotencjal_poziom": ("poziom izobaryczny (zamiast ciśnienia morza)", "hPa"),
    "geopotencjal": ("wysokość geopotencjalna tego poziomu", "gpm"),
    "tendencja_3h": ("zmiana ciśnienia w ciągu 3 h", "hPa"),
    "tendencja_charakter": ("charakter tendencji ciśnienia", ""),
    "opad": ("suma opadu (sekcja 1)", "mm"),
    "opad_okres_h": ("okres sumy opadu (sekcja 1)", "h"),
    "pogoda_biezaca_kod": ("stan pogody bieżącej – kod ww", ""),
    "pogoda_biezaca": ("stan pogody bieżącej – opis", ""),
    "pogoda_ubiegla": ("pogoda ubiegła (W1, W2)", ""),
    "chmury_niskie_okty": ("pokrycie chmurami CL (lub CM)", "okty"),
    "chmury_niskie": ("chmury piętra niskiego CL", ""),
    "chmury_srednie": ("chmury piętra średniego CM", ""),
    "chmury_wysokie": ("chmury piętra wysokiego CH", ""),
    "cl_kod": ("kod CL (tabela 0513)", ""),
    "cm_kod": ("kod CM (tabela 0515)", ""),
    "ch_kod": ("kod CH (tabela 0509)", ""),
    "godzina_obserwacji": ("rzeczywisty czas obserwacji (9GGgg)", "GGgg"),
    "temp_max": ("temperatura maksymalna (sekcja 333)", "°C"),
    "temp_min": ("temperatura minimalna (sekcja 333)", "°C"),
    "stan_gruntu": ("stan gruntu bez śniegu", ""),
    "temp_min_grunt": ("minimalna temperatura przy gruncie", "°C"),
    "pokrywa_snieg": ("grubość pokrywy śnieżnej", "cm"),
    "usłonecznienie_h": ("usłonecznienie dnia poprzedniego (55SSS)", "h"),
    "usłonecznienie_1h": ("usłonecznienie w ostatniej godzinie (553SS)", "h"),
    "zmiana_cisnienia_24h": ("zmiana ciśnienia w ciągu 24 h", "hPa"),
    "opad_333": ("suma opadu (sekcja 333)", "mm"),
    "opad_333_okres_h": ("okres sumy opadu (sekcja 333)", "h"),
    "opad_24h": ("dobowa suma opadu", "mm"),
    "warstwy_chmur": ("warstwy chmur: pokrycie, rodzaj, podstawa", ""),
    "poryw_10min": ("największy poryw w ostatnich 10 min (910ff)", "m/s"),
    "poryw_max": ("największy poryw w okresie (911ff)", "m/s"),
    "grupy_9_specjalne": ("inne grupy specjalne 9xxxx (nierozkodowane)", ""),
    "sekcja_555": ("sekcja krajowa 555 (nierozkodowana)", ""),
    "nil": ("brak depeszy (NIL)", ""),
    "raw": ("pełna depesza", ""),
}


def to_frame(rows, decoder, columns):
    recs = []
    for st, t, msg in rows:
        d = decoder(msg)
        d["stacja"], d["czas_utc"] = st, t
        recs.append(d)
    df = pd.DataFrame(recs)
    order = ["stacja", "czas_utc"] + [c for c in columns if c in df and c != "czas_utc"]
    order += [c for c in df.columns if c not in order]
    return df[order].sort_values("czas_utc").reset_index(drop=True)
