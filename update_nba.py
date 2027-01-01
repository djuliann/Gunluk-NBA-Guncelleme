import html
import hashlib
from pathlib import Path
from copy import deepcopy
import math
import json
import os
import re
import time
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import requests

try:
    from zoneinfo import ZoneInfo
    TR_TZ = ZoneInfo("Europe/Istanbul")
except Exception:
    TR_TZ = timezone(timedelta(hours=3))

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.espn.com/",
    "Origin": "https://www.espn.com/",
}

HTML_HEADERS = {
    "User-Agent": HEADERS["User-Agent"],
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
}

RSS_HEADERS = {
    "User-Agent": HEADERS["User-Agent"],
    "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

AY = [
    "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
]
AY_SHORT = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]
GUN = [
    "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar",
]

ESPN_TO_TN = {
    "GS": "GSW",
    "NY": "NYK",
    "NO": "NOP",
    "SA": "SAS",
    "UTAH": "UTA",
    "UTH": "UTA",
    "WSH": "WAS",
    "PHO": "PHX",
    "BRK": "BKN",
    "CHO": "CHA",
}

DEFAULT_ESPN_TIDS = {
    "ATL": "1", "BOS": "2", "NOP": "3", "CHI": "4", "CLE": "5",
    "DAL": "6", "DEN": "7", "DET": "8", "GSW": "9", "HOU": "10",
    "IND": "11", "LAC": "12", "LAL": "13", "MIA": "14", "MIL": "15",
    "MIN": "16", "BKN": "17", "NYK": "18", "ORL": "19", "PHI": "20",
    "PHX": "21", "POR": "22", "SAC": "23", "SAS": "24", "OKC": "25",
    "UTA": "26", "WAS": "27", "TOR": "28", "MEM": "29", "CHA": "30",
}

TEAM_NAME_TO_CODE = {
    "atlanta hawks": "ATL", "hawks": "ATL", "atlanta": "ATL",
    "boston celtics": "BOS", "celtics": "BOS", "boston": "BOS",
    "brooklyn nets": "BKN", "nets": "BKN", "brooklyn": "BKN",
    "charlotte hornets": "CHA", "hornets": "CHA", "charlotte": "CHA",
    "chicago bulls": "CHI", "bulls": "CHI", "chicago": "CHI",
    "cleveland cavaliers": "CLE", "cavaliers": "CLE", "cleveland": "CLE",
    "dallas mavericks": "DAL", "mavericks": "DAL", "dallas": "DAL",
    "denver nuggets": "DEN", "nuggets": "DEN", "denver": "DEN",
    "detroit pistons": "DET", "pistons": "DET", "detroit": "DET",
    "golden state warriors": "GSW", "gs warriors": "GSW", "warriors": "GSW", "golden state": "GSW",
    "houston rockets": "HOU", "rockets": "HOU", "houston": "HOU",
    "indiana pacers": "IND", "pacers": "IND", "indiana": "IND",
    "la clippers": "LAC", "los angeles clippers": "LAC", "clippers": "LAC",
    "los angeles lakers": "LAL", "la lakers": "LAL", "lakers": "LAL",
    "memphis grizzlies": "MEM", "grizzlies": "MEM", "memphis": "MEM",
    "miami heat": "MIA", "heat": "MIA", "miami": "MIA",
    "milwaukee bucks": "MIL", "bucks": "MIL", "milwaukee": "MIL",
    "minnesota timberwolves": "MIN", "minnesota tw": "MIN", "timberwolves": "MIN", "minnesota": "MIN",
    "new orleans pelicans": "NOP", "no pelicans": "NOP", "pelicans": "NOP", "new orleans": "NOP",
    "new york knicks": "NYK", "ny knicks": "NYK", "knicks": "NYK", "new york": "NYK",
    "oklahoma city thunder": "OKC", "okc thunder": "OKC", "thunder": "OKC", "oklahoma city": "OKC",
    "orlando magic": "ORL", "magic": "ORL", "orlando": "ORL",
    "philadelphia 76ers": "PHI", "76ers": "PHI", "philadelphia": "PHI",
    "phoenix suns": "PHX", "suns": "PHX", "phoenix": "PHX",
    "portland trail blazers": "POR", "trail blazers": "POR", "portland": "POR",
    "sacramento kings": "SAC", "kings": "SAC", "sacramento": "SAC",
    "san antonio spurs": "SAS", "sa spurs": "SAS", "spurs": "SAS", "san antonio": "SAS",
    "toronto raptors": "TOR", "raptors": "TOR", "toronto": "TOR",
    "utah jazz": "UTA", "jazz": "UTA", "utah": "UTA",
    "washington wizards": "WAS", "wizards": "WAS", "washington": "WAS",
}

# Star players fallback set (ensures season-long injured superstars with 0 GP still appear in Genel Sakatlık)
KNOWN_STARS = {
    "nikola jokic", "luka doncic", "shai gilgeous alexander", "giannis antetokounmpo",
    "victor wembanyama", "jayson tatum", "anthony edwards", "stephen curry",
    "lebron james", "kevin durant", "joel embiid", "anthony davis", "jaylen brown",
    "donovan mitchell", "devin booker", "jalen brunson", "tyrese haliburton",
    "paolo banchero", "ja morant", "kawhi leonard", "kyrie irving", "damian lillard",
    "jimmy butler", "trae young", "cade cunningham", "alperen sengun",
    "karl anthony towns", "domantas sabonis", "bam adebayo", "de aaron fox",
    "lamelo ball", "zion williamson", "chetholmgren", "chet holmgren",
    "jalen williams", "franz wagner", "evan mobley", "scottie barnes",
    "tyrese maxey", "paul george", "james harden", "cooper flagg",
    "lauri markkanen", "jaren jackson jr", "darius garland", "desmond bane",
    "jamal murray", "kristaps porzingis", "brandon ingram", "pascal siakam",
}

VALID_5POS = {"PG", "SG", "SF", "PF", "C"}
ALL_TEAMS = sorted(DEFAULT_ESPN_TIDS.keys())


def norm_abbr(abbr: str) -> str:
    code = (abbr or "").upper().strip()
    return ESPN_TO_TN.get(code, code)


def norm_name_key(name: str) -> str:
    s = unicodedata.normalize("NFKD", str(name or ""))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower().replace("ı", "i")
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def fmt_tr_full(dt: datetime) -> str:
    return f"{dt.day} {AY[dt.month - 1]} {dt.year} {GUN[dt.weekday()]}"


def fmt_tr_day(dt: datetime) -> str:
    return f"{dt.day} {AY[dt.month - 1]} {GUN[dt.weekday()]}"


def fmt_short_date_tr(iso_str: str) -> str:
    if not iso_str:
        return ""
    s = str(iso_str).strip()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", s)
    if m:
        try:
            dt = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            return f"{dt.day} {AY_SHORT[dt.month - 1]}"
        except Exception:
            return ""
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(TR_TZ)
        return f"{dt.day} {AY_SHORT[dt.month - 1]}"
    except Exception:
        return ""


# A run uses the same scoreboard for results, broadcasts, fixtures and final checks.
_BOARDS = {}
SEASON = None

def fetch_json(url: str, params=None, retries: int = 3):
    key = (params or {}).get("dates") if url.endswith("/scoreboard") else None
    if key in _BOARDS:
        return _BOARDS[key]
    last_err = None
    for attempt in range(retries):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=25)
            r.raise_for_status()
            data = r.json()
            if key:
                if not isinstance(data.get("events"), list):
                    raise ValueError("Eksik maç takvimi")
                _BOARDS[key] = data
            return data
        except Exception as exc:
            last_err = exc
            if attempt < retries - 1:
                time.sleep(min(16, 2 ** (attempt + 1)))
    raise last_err


def parse_pair(val: str):
    if not val:
        return 0, 0
    s = str(val).replace("/", "-").strip()
    parts = s.split("-")
    if len(parts) != 2:
        return 0, 0
    try:
        return int(parts[0]), int(parts[1])
    except ValueError:
        return 0, 0


def slash_pair(val: str) -> str:
    if not val:
        return "0/0"
    return str(val).replace("-", "/").strip()


def to_int(val, default=0) -> int:
    if val is None:
        return default
    s = str(val).strip()
    if s in ("", "--", "-"):
        return default
    if ":" in s:
        parts = s.split(":")
        try:
            return int(round(int(parts[0]) + int(parts[1]) / 60))
        except ValueError:
            return default
    try:
        return int(round(float(s)))
    except ValueError:
        return default


def to_float(val, default=0.0) -> float:
    if val is None:
        return default
    s = str(val).strip().replace(",", "")
    if s in ("", "--", "-"):
        return default
    try:
        return float(s)
    except ValueError:
        return default


def clean_name(name: str) -> str:
    return re.sub(r"[,;]+", " ", str(name or "")).strip()


def strip_html(text: str) -> str:
    if not text:
        return ""
    s = re.sub(r"<script[^>]*>.*?</script>", " ", str(text), flags=re.I | re.S)
    s = re.sub(r"<style[^>]*>.*?</style>", " ", s, flags=re.I | re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def inches_to_cm(height_val, display_height: str = "") -> int:
    h = to_float(height_val, 0.0)
    if h > 40:
        return int(round(h * 2.54))
    m = re.search(r"(\d+)\s*'\s*(\d+)", str(display_height or ""))
    if m:
        inches = int(m.group(1)) * 12 + int(m.group(2))
        return int(round(inches * 2.54))
    return 0


def lbs_to_kg(weight_val, display_weight: str = "") -> int:
    w = to_float(weight_val, 0.0)
    if w > 90:
        return int(round(w * 0.45359237))
    m = re.search(r"(\d+)", str(display_weight or ""))
    if m:
        lbs = int(m.group(1))
        if lbs > 90:
            return int(round(lbs * 0.45359237))
    return 0


def normalize_5pos(raw_pos: str, h_cm: int = 0) -> str:
    p = str(raw_pos or "").strip().upper()
    if p in VALID_5POS:
        return p
    if p in ("POINT GUARD",):
        return "PG"
    if p in ("SHOOTING GUARD",):
        return "SG"
    if p in ("SMALL FORWARD",):
        return "SF"
    if p in ("POWER FORWARD",):
        return "PF"
    if p in ("CENTER",):
        return "C"
    if p in ("G", "GUARD"):
        return "PG" if (h_cm and h_cm <= 193) else "SG"
    if p in ("G-F", "F-G", "GF", "FG"):
        return "SF" if h_cm >= 198 else "SG"
    if p in ("F", "FORWARD"):
        return "PF" if h_cm >= 204 else "SF"
    if p in ("F-C", "C-F", "FC", "CF"):
        return "C" if h_cm >= 210 else "PF"
    return ""


def fetch_espn_team_map():
    tmap = dict(DEFAULT_ESPN_TIDS)
    try:
        data = fetch_json(
            "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams",
            params={"limit": 50},
            retries=2,
        )
        for sp in data.get("sports") or []:
            for lg in sp.get("leagues") or []:
                for tw in lg.get("teams") or []:
                    t = tw.get("team") or {}
                    code = norm_abbr(t.get("abbreviation", ""))
                    tid = str(t.get("id") or "").strip()
                    if code and tid.isdigit():
                        tmap[code] = tid
    except Exception as exc:
        print(f"Team map fetch fallback to defaults: {exc}")
    return tmap


def fetch_depth_positions(team_map):
    by_id = {}
    by_name = {}
    depth_by_team = {}
    ok = 0

    def worker(item):
        code, tid = item
        url = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{tid}/depthcharts"
        try:
            data = fetch_json(url, retries=2)
            found = []
            pos_order_map = {}
            for chart in data.get("depthchart") or []:
                positions = chart.get("positions") or {}
                pos_items = positions.items() if isinstance(positions, dict) else []
                for pkey, pval in pos_items:
                    pos_abbr = str((pval.get("position") or {}).get("abbreviation") or pkey or "").strip().upper()
                    if pos_abbr not in VALID_5POS:
                        continue
                    aths = pval.get("athletes") or []
                    lst = pos_order_map.setdefault(pos_abbr, [])
                    for ath in aths:
                        pid = str(ath.get("id") or "").strip()
                        nm = clean_name(ath.get("displayName") or ath.get("shortName") or "")
                        if pid.isdigit():
                            found.append((pid, nm, pos_abbr))
                            if pid not in lst:
                                lst.append(pid)
            return True, code, found, pos_order_map
        except Exception as exc:
            print(f"Depth chart skipped ({code}/{tid}): {exc}")
            return False, code, [], {}

    with ThreadPoolExecutor(max_workers=6) as pool:
        for success, code, found, pos_order_map in pool.map(worker, list(team_map.items())):
            if success:
                ok += 1
            if pos_order_map:
                depth_by_team[code] = pos_order_map
            for pid, nm, pos_abbr in found:
                if pid not in by_id:
                    by_id[pid] = pos_abbr
                nk = norm_name_key(nm)
                if nk and nk not in by_name:
                    by_name[nk] = pos_abbr

    print(f"Depth charts: {ok}/30 teams, {len(by_id)} players mapped, {len(depth_by_team)} depth maps")
    return by_id, by_name, depth_by_team


AGES = {}
BORN = {}
JERSEYS = {}
COACHES = {}


import threading

NBCA_LOCK = threading.Lock()
NBCA_HTML = {}
NBCA_DIR_CARDS = None
NBCA_BAD_WORDS = ("logo", "button", "wins", "award", "banner", "icon", "favicon", "sponsor", "footer", "header", "nbca-wordmark", "nbca_logo")

NBA_TEAM_IDS = {
    "ATL": "1610612737", "BOS": "1610612738", "BKN": "1610612751", "CHA": "1610612766",
    "CHI": "1610612741", "CLE": "1610612739", "DAL": "1610612742", "DEN": "1610612743",
    "DET": "1610612765", "GSW": "1610612744", "HOU": "1610612745", "IND": "1610612754",
    "LAC": "1610612746", "LAL": "1610612747", "MEM": "1610612763", "MIA": "1610612748",
    "MIL": "1610612749", "MIN": "1610612750", "NOP": "1610612740", "NYK": "1610612752",
    "OKC": "1610612760", "ORL": "1610612753", "PHI": "1610612755", "PHX": "1610612756",
    "POR": "1610612757", "SAC": "1610612758", "SAS": "1610612759", "TOR": "1610612761",
    "UTA": "1610612762", "WAS": "1610612764",
}

NBA_STATS_HEADERS = {
    "User-Agent": HEADERS["User-Agent"],
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.nba.com/",
    "Origin": "https://www.nba.com",
    "x-nba-stats-origin": "stats",
    "x-nba-stats-token": "true",
}

WIKI_HEADERS = {
    "User-Agent": "NBATakipBot/1.0 (https://github.com/djuliann/Gunluk-NBA-Guncelleme)",
    "Accept": "application/json",
}


def _coach_key(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z]", "", text.lower())


def _is_valid_nbca_portrait(url: str) -> bool:
    if not url or "nbacoaches.com/wp-content/uploads/" not in url.lower():
        return False
    base = _coach_key(url.rsplit("/", 1)[-1].rsplit(".", 1)[0])
    return not any(w in base for w in NBCA_BAD_WORDS)


def _fetch_html_cached(url: str) -> str:
    with NBCA_LOCK:
        if url in NBCA_HTML:
            return NBCA_HTML[url]
    page = ""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": HEADERS.get("User-Agent", "Mozilla/5.0")})
        with urllib.request.urlopen(req, timeout=20) as res:
            page = res.read().decode("utf-8", "ignore")
    except Exception as exc:
        print(f"NBCA page skipped ({url}): {exc}")
    with NBCA_LOCK:
        NBCA_HTML[url] = page
    return page


def nbca_images(url: str):
    """NBCA sayfasındaki yüklenmiş görsel adresleri (bir kez indirilir)."""
    page = _fetch_html_cached(url)
    if not page:
        return []
    return re.findall(r"https://nbacoaches\.com/wp-content/uploads/[^\"'\s)]+?\.(?:jpe?g|png|webp)", page, re.I)


def _extract_profile_portrait(page: str, full_k: str, last_k: str) -> str:
    """Extract coach portrait from an individual NBCA profile page (og:image, wp-post-image, or body img)."""
    if not page:
        return ""
    for pat in (
        r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
        r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)["\']',
    ):
        m = re.search(pat, page, re.I)
        if m and _is_valid_nbca_portrait(m.group(1)):
            return m.group(1)

    for m in re.finditer(r'<img[^>]+class=["\'][^"\']*wp-post-image[^"\']*["\'][^>]*>', page, re.I):
        tag = m.group(0)
        for attr in ("data-src", "data-lazy-src", "src"):
            sm = re.search(rf'{attr}=["\']([^"\']+)["\']', tag, re.I)
            if sm and _is_valid_nbca_portrait(sm.group(1)):
                return sm.group(1)

    imgs = [u for u in re.findall(r"https://nbacoaches\.com/wp-content/uploads/[^\"'\s)]+?\.(?:jpe?g|png|webp)", page, re.I) if _is_valid_nbca_portrait(u)]
    for u in imgs:
        base = _coach_key(u.rsplit("/", 1)[-1].rsplit(".", 1)[0])
        if full_k in base or last_k in base:
            return u
    return imgs[0] if imgs else ""


def _nbca_directory_entries():
    """Parse https://nbacoaches.com/nba-head-coaches/ into (href, text_key, slug_key, img_url) cards."""
    global NBCA_DIR_CARDS
    with NBCA_LOCK:
        if NBCA_DIR_CARDS is not None:
            return NBCA_DIR_CARDS
    page = _fetch_html_cached("https://nbacoaches.com/nba-head-coaches/")
    cards = []
    if page:
        for m in re.finditer(r'<a[^>]+href=["\'](https://nbacoaches\.com/[^"\']+/)["\'][^>]*>(.*?)</a>', page, re.I | re.S):
            href, inner = m.group(1), m.group(2)
            href_low = href.lower()
            if any(skip in href_low for skip in ("/wp-", "/category/", "/tag/", "/page/", "nba-head-coaches", "about", "contact", "news", "awards", "foundation", "shop", "events")):
                continue
            txt_k = _coach_key(strip_html(inner))
            slug_k = _coach_key(href.rstrip("/").rsplit("/", 1)[-1])
            img_url = ""
            ctx = inner + " " + page[max(0, m.start() - 500):min(len(page), m.end() + 500)]
            for u in re.findall(r"https://nbacoaches\.com/wp-content/uploads/[^\"'\s)]+?\.(?:jpe?g|png|webp)", ctx, re.I):
                if _is_valid_nbca_portrait(u):
                    img_url = u
                    break
            cards.append((href, txt_k, slug_k, img_url))
    with NBCA_LOCK:
        NBCA_DIR_CARDS = cards
    return cards


def _check_image_url(url: str, extra_headers=None) -> bool:
    if not url or not str(url).startswith("https://"):
        return False
    hdrs = dict(HEADERS)
    if extra_headers:
        hdrs.update(extra_headers)
    try:
        r = requests.head(url, headers=hdrs, timeout=8, allow_redirects=True)
        if r.status_code == 200 and "image" in (r.headers.get("Content-Type") or "").lower():
            return True
        if r.status_code in (403, 405):
            r2 = requests.get(url, headers=hdrs, timeout=8, stream=True, allow_redirects=True)
            ok = r2.status_code == 200 and "image" in (r2.headers.get("Content-Type") or "").lower()
            r2.close()
            return ok
    except Exception:
        pass
    return False


def _nba_official_coach_photo(team_code: str, name: str) -> str:
    """Fallback #1: Official NBA.com stats commonteamroster -> cdn.nba.com/headshots/nba/latest/1040x760/{COACH_ID}.png."""
    nba_tid = NBA_TEAM_IDS.get(team_code)
    if not nba_tid:
        return ""
    now_tr = datetime.now(TR_TZ)
    sy = now_tr.year if now_tr.month >= 10 else (now_tr.year - 1)
    seasons = [f"{sy}-{str(sy + 1)[-2:]}", f"{sy - 1}-{str(sy)[-2:]}"]
    last_k = _coach_key(str(name or "").split()[-1]) if str(name or "").strip() else ""
    for season in seasons:
        try:
            r = requests.get(
                "https://stats.nba.com/stats/commonteamroster",
                params={"LeagueID": "00", "Season": season, "TeamID": nba_tid},
                headers=NBA_STATS_HEADERS,
                timeout=12,
            )
            if r.status_code != 200:
                continue
            d = r.json()
            for rs in d.get("resultSets") or []:
                if str(rs.get("name") or "").lower() != "coaches":
                    continue
                hdrs = [str(h).upper() for h in (rs.get("headers") or [])]
                i_id = hdrs.index("COACH_ID") if "COACH_ID" in hdrs else -1
                i_nm = hdrs.index("COACH_NAME") if "COACH_NAME" in hdrs else -1
                i_asst = hdrs.index("IS_ASSISTANT") if "IS_ASSISTANT" in hdrs else -1
                if i_id < 0:
                    continue
                picked_ids = []
                for row in rs.get("rowSet") or []:
                    cid = str(row[i_id] or "").strip()
                    cnm = _coach_key(row[i_nm]) if i_nm >= 0 else ""
                    is_hc = (i_asst >= 0 and str(row[i_asst]) in ("1", "1.0"))
                    if last_k and last_k in cnm:
                        picked_ids.insert(0, cid)
                    elif is_hc:
                        picked_ids.append(cid)
                for cid in picked_ids:
                    if not cid.isdigit():
                        continue
                    for size in ("1040x760", "260x190"):
                        u = f"https://cdn.nba.com/headshots/nba/latest/{size}/{cid}.png"
                        if _check_image_url(u, {"Referer": "https://www.nba.com/"}):
                            return u
        except Exception:
            continue
    return ""


def _espn_coach_photo(coach_id: str, direct_href: str = "") -> str:
    """Fallback #2: Official ESPN coach headshot (roster href -> core API -> CDN)."""
    cands = []
    if direct_href and str(direct_href).startswith("https://"):
        cands.append(str(direct_href).strip())
    if coach_id and str(coach_id).isdigit():
        try:
            r = requests.get(
                f"https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/coaches/{coach_id}",
                headers=HEADERS,
                timeout=8,
            )
            if r.status_code == 200:
                href = str(((r.json().get("headshot") or {}).get("href")) or "").strip()
                if href.startswith("https://"):
                    cands.append(href)
        except Exception:
            pass
        cands.append(f"https://a.espncdn.com/i/headshots/nba/coaches/full/{coach_id}.png")
    for u in cands:
        if _check_image_url(u):
            return u
    return ""


def _bref_coach_photo(name: str) -> str:
    """Fallback #3: Basketball-Reference official coach headshot."""
    parts = [x for x in str(name or "").split() if x.rstrip(".").lower() not in ("jr", "sr", "ii", "iii")]
    if len(parts) < 2:
        return ""
    first_k = _coach_key(parts[0])
    last_k = _coach_key(parts[-1])
    if not first_k or not last_k:
        return ""
    base = last_k[:5] + first_k[:2]
    for num in ("01", "02"):
        u = f"https://www.basketball-reference.com/req/202106291/images/headshots/{base}{num}c.jpg"
        if _check_image_url(u, {"Referer": "https://www.basketball-reference.com/"}):
            return u
    return ""


def _wiki_coach_photo(name: str) -> str:
    """Fallback #4: Wikipedia/Wikimedia portrait using compliant Bot User-Agent + search API."""
    from urllib.parse import quote
    for wiki_title in (f"{name} (basketball)", name):
        try:
            w_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(wiki_title.replace(' ', '_'))}"
            r = requests.get(w_url, headers=WIKI_HEADERS, timeout=10)
            if r.status_code == 200:
                wd = r.json()
                desc = (str(wd.get("description") or "") + " " + str(wd.get("extract") or "")).lower()
                if any(k in desc for k in ("basketball", "nba", "coach")):
                    thumb = ((wd.get("thumbnail") or {}).get("source") or "").strip()
                    if thumb.startswith("https://"):
                        return thumb
        except Exception:
            pass
    try:
        r = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "generator": "search",
                "gsrsearch": f"{name} NBA basketball coach",
                "gsrlimit": 3,
                "prop": "pageimages|description",
                "piprop": "thumbnail",
                "pithumbsize": 400,
                "format": "json",
            },
            headers=WIKI_HEADERS,
            timeout=10,
        )
        if r.status_code == 200:
            pages = ((r.json().get("query") or {}).get("pages") or {}).values()
            last_k = _coach_key(str(name or "").split()[-1])
            for pg in pages:
                title_k = _coach_key(pg.get("title") or "")
                desc = str(pg.get("description") or "").lower()
                thumb = ((pg.get("thumbnail") or {}).get("source") or "").strip()
                if thumb.startswith("https://") and last_k in title_k and any(k in desc for k in ("basketball", "coach", "nba")):
                    return thumb
    except Exception:
        pass
    return ""


def coach_photo(name, coach_id="", team_code="", existing_url="", direct_href=""):
    """Önce mevcut NBCA portresini korur; yoksa NBCA -> NBA.com -> ESPN -> BRef -> Wikipedia sırasıyla tamamlar."""
    if existing_url and "nbacoaches.com" in str(existing_url).lower():
        return str(existing_url).strip()

    parts = [x for x in str(name or "").split() if x.rstrip(".").lower() not in ("jr", "sr", "ii", "iii")]
    if not parts:
        return ""
    last, full = _coach_key(parts[-1]), _coach_key("".join(parts))

    # 1. NBCA Head Coaches directory cards
    matched_hrefs = []
    for href, txt_k, slug_k, img_url in _nbca_directory_entries():
        if full in txt_k or full in slug_k or (last and (txt_k.endswith(last) or slug_k.endswith(last))):
            if img_url:
                return img_url
            if href not in matched_hrefs:
                matched_hrefs.append(href)

    # 2. Direct filename scan on main NBCA head coaches page
    for img in nbca_images("https://nbacoaches.com/nba-head-coaches/"):
        if not _is_valid_nbca_portrait(img):
            continue
        base = _coach_key(img.rsplit("/", 1)[-1].rsplit(".", 1)[0])
        if full in base or (last in base and ("head" in base or base.startswith(last) or base.endswith(last))):
            return img

    # 3. Individual NBCA coach profile pages (discovered hrefs + slug variants)
    slug_variants = []
    raw_slug = "-".join(_coach_key(x) for x in parts if _coach_key(x))
    if raw_slug:
        slug_variants.append(raw_slug)
    dot_parts = [re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", p).encode("ascii", "ignore").decode().lower()) for p in re.split(r"[\s.]+", str(name or ""))]
    dot_parts = [p for p in dot_parts if p and p not in ("jr", "sr", "ii", "iii")]
    if len(dot_parts) >= 2:
        s_dot = "-".join(dot_parts)
        if s_dot not in slug_variants:
            slug_variants.append(s_dot)
        s_join = "".join(dot_parts[:-1]) + "-" + dot_parts[-1]
        if s_join not in slug_variants:
            slug_variants.append(s_join)

    candidate_pages = list(matched_hrefs) + [f"https://nbacoaches.com/{sv}/" for sv in slug_variants]
    seen_pages = set()
    for url in candidate_pages:
        if url in seen_pages:
            continue
        seen_pages.add(url)
        page = _fetch_html_cached(url)
        found = _extract_profile_portrait(page, full, last)
        if found:
            return found

    # 4. NBCA WordPress search
    try:
        from urllib.parse import quote_plus
        search_url = f"https://nbacoaches.com/?s={quote_plus(' '.join(parts))}"
        spage = _fetch_html_cached(search_url)
        for m in re.finditer(r'href=["\'](https://nbacoaches\.com/[^"\']+/)["\']', spage, re.I):
            u = m.group(1)
            sk = _coach_key(u.rstrip("/").rsplit("/", 1)[-1])
            if last in sk and u not in seen_pages and "/wp-" not in u.lower():
                seen_pages.add(u)
                found = _extract_profile_portrait(_fetch_html_cached(u), full, last)
                if found:
                    return found
                break
    except Exception:
        pass

    # 5. NBCA'da olmayan koçlar için resmi yedek kaynaklar (NBA.com -> ESPN -> Basketball-Reference -> Wikipedia)
    for fn in (
        lambda: _nba_official_coach_photo(team_code, name),
        lambda: _espn_coach_photo(coach_id, direct_href),
        lambda: _bref_coach_photo(name),
        lambda: _wiki_coach_photo(name),
    ):
        found = fn()
        if found:
            return found

    return str(existing_url or "").strip()


def fetch_rosters_bio(team_map, depth_by_id, depth_by_name, fallback_bio=None, existing_coaches=None):
    bio = dict(fallback_bio or {})
    roster_by_team = {}
    ok = 0

    def worker(item):
        code, tid = item
        url = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{tid}/roster"
        try:
            data = fetch_json(url, retries=2)
            athletes = data.get("athletes") or []
            coaches = data.get("coach") or []
            if coaches:
                c = coaches[0]
                cname = f"{c.get('firstName', '')} {c.get('lastName', '')}".strip()
                if cname:
                    cid = str(c.get('id') or '').strip()
                    direct_href = str(((c.get('headshot') or {}).get('href')) or '').strip() if isinstance(c.get('headshot'), dict) else ''
                    prev_c = (existing_coaches or {}).get(code)
                    prev_url = prev_c[1] if (isinstance(prev_c, list) and len(prev_c) >= 2 and prev_c[0] == cname) else ''
                    COACHES[code] = [cname, coach_photo(cname, cid, code, prev_url, direct_href)]
            flat = []
            for a in athletes:
                if isinstance(a, dict) and "items" in a:
                    flat.extend(a.get("items") or [])
                elif isinstance(a, dict):
                    flat.append(a)
            entries = []
            for a in flat:
                pid = str(a.get("id") or "").strip()
                if not pid.isdigit():
                    continue
                nm = clean_name(a.get("displayName") or a.get("fullName") or "")
                h_cm = inches_to_cm(a.get("height"), a.get("displayHeight", ""))
                w_kg = lbs_to_kg(a.get("weight"), a.get("displayWeight", ""))
                raw_pos = str((a.get("position") or {}).get("abbreviation") or "").strip().upper()
                pos = (
                    depth_by_id.get(pid)
                    or depth_by_name.get(norm_name_key(nm))
                    or normalize_5pos(raw_pos, h_cm)
                )
                if a.get("age"):
                    AGES[pid] = a.get("age")
                if a.get("dateOfBirth"):
                    BORN[pid] = str(a["dateOfBirth"])[:10]
                jnum = str(a.get("jersey") or "").strip()
                if jnum:
                    JERSEYS[pid] = jnum
                entries.append((pid, nm, [pos, h_cm, w_kg, code]))
            return True, code, entries
        except Exception as exc:
            print(f"Roster skipped ({code}/{tid}): {exc}")
            return False, code, []

    with ThreadPoolExecutor(max_workers=6) as pool:
        for success, code, entries in pool.map(worker, list(team_map.items())):
            if success:
                ok += 1
            t_list = []
            for pid, nm, info in entries:
                bio[pid] = info
                if nm:
                    t_list.append((pid, nm, info[0]))
            if t_list:
                roster_by_team[code] = t_list

    print(f"Rosters fetched: {ok}/30 teams, {len(bio)} players in bio")
    return bio, roster_by_team


def extract_team_stats_line(stats_list) -> str:
    m = {}
    for item in stats_list or []:
        k = item.get("name")
        if k:
            m[k] = item.get("displayValue", "")
    fg = slash_pair(m.get("fieldGoalsMade-fieldGoalsAttempted", "0-0"))
    tp = slash_pair(m.get("threePointFieldGoalsMade-threePointFieldGoalsAttempted", "0-0"))
    ft = slash_pair(m.get("freeThrowsMade-freeThrowsAttempted", "0-0"))
    reb = str(to_int(m.get("totalRebounds", m.get("rebounds", "0"))))
    ast = str(to_int(m.get("assists", "0")))
    tov = str(to_int(m.get("totalTurnovers", m.get("turnovers", "0"))))
    stl = str(to_int(m.get("steals", "0")))
    blk = str(to_int(m.get("blocks", "0")))
    pip = str(to_int(m.get("pointsInPaint", "0")))
    return ",".join([fg, tp, ft, reb, ast, tov, stl, blk, pip])


def game_score(pts, fgm, fga, ftm, fta, oreb, dreb, stl, ast, blk, pf, tov) -> float:
    return (
        pts
        + 0.4 * fgm
        - 0.7 * fga
        - 0.4 * (fta - ftm)
        + 0.7 * oreb
        + 0.3 * dreb
        + stl
        + 0.7 * ast
        + 0.7 * blk
        - 0.4 * pf
        - tov
    )


def pick_star(away, home, away_pts, home_pts):
    """Compare each team's leader using tenths. A winner breaks a gap of 2.0 or less."""
    candidates = (away, home)
    if not all(c[0] for c in candidates):
        return {"s": away[0] or home[0]}
    scores = [round(c[1] * 10) for c in candidates]
    winner = int(home_pts > away_pts)
    close = away_pts != home_pts and abs(scores[0] - scores[1]) <= 20
    index = winner if close else int(scores[1] > scores[0])
    return {"s": candidates[index][0], "starInfo": {
        "names": [c[0] for c in candidates], "scores": [s / 10 for s in scores],
        "index": index, "close": close,
    }}


def is_coach_decision_reason(reason: str) -> bool:
    r = str(reason or "").strip().lower()
    if not r:
        return True
    if "coach" in r or "not with team" in r or "trade" in r or "g league" in r:
        return True
    return False


def extract_players(player_block, bio_map=None, depth_by_id=None, depth_by_name=None, team_inj_by_pid=None, team_inj_by_name=None):
    rows = []
    dnp_rows = []
    seen_pids = set()
    seen_names = set()
    best_name = ""
    best_gmsc = -1e9
    stat_groups = (player_block or {}).get("statistics") or []
    if not stat_groups:
        return "", best_name, best_gmsc, dnp_rows

    sg = stat_groups[0]
    labels = [str(x).upper() for x in (sg.get("labels") or sg.get("names") or [])]
    athletes = sg.get("athletes") or []

    for a in athletes:
        ath = a.get("athlete") or {}
        name = clean_name(ath.get("displayName", ""))
        if not name:
            continue
        ath_id = str(ath.get("id") or "").strip()
        hs_href = str((ath.get("headshot") or {}).get("href") or "").strip()
        head_ref = ath_id if ath_id.isdigit() else (hs_href if hs_href.startswith("https://") else "")
        head_ref = re.sub(r"[,;]+", "", head_ref)

        bio_entry = (bio_map or {}).get(ath_id)
        h_cm = bio_entry[1] if bio_entry and len(bio_entry) > 1 else 0
        raw_box_pos = str((ath.get("position") or {}).get("abbreviation") or "").strip().upper()
        pos = (
            (depth_by_id or {}).get(ath_id)
            or (depth_by_name or {}).get(norm_name_key(name))
            or (bio_entry[0] if bio_entry and bio_entry[0] in VALID_5POS else "")
            or normalize_5pos(raw_box_pos, h_cm)
        )
        pos = re.sub(r"[,;]+", "", pos)

        raw_stats = a.get("stats") or []
        sm = {labels[i]: raw_stats[i] for i in range(min(len(labels), len(raw_stats)))} if raw_stats else {}
        minutes_raw = sm.get("MIN", "0")
        minutes = to_int(minutes_raw, 0)
        is_dnp = bool(a.get("didNotPlay")) or len(raw_stats) < 5 or str(minutes_raw).strip() in ("", "--", "0", "0:00")

        nk = norm_name_key(name)
        if ath_id:
            seen_pids.add(ath_id)
        if nk:
            seen_names.add(nk)

        if is_dnp:
            reason_raw = strip_html(a.get("reason") or "")
            inj_info = (team_inj_by_pid or {}).get(ath_id) or (team_inj_by_name or {}).get(nk)
            if inj_info:
                dnp_rows.append([head_ref, name, pos, "inj", inj_info])
            elif reason_raw and not is_coach_decision_reason(reason_raw):
                lbl, _ = classify_injury_tr(reason_raw, "", "", reason_raw)
                dnp_rows.append([head_ref, name, pos, "inj", lbl])
            else:
                dnp_rows.append([head_ref, name, pos, "cd", "Coach's Decision"])
            continue

        pts = to_int(sm.get("PTS", 0))
        reb = to_int(sm.get("REB", sm.get("TREB", 0)))
        oreb = to_int(sm.get("OREB", 0)) if "OREB" in sm else int(reb * 0.25 + .5)
        dreb = to_int(sm.get("DREB", 0)) if "DREB" in sm else max(0, reb - oreb)
        ast = to_int(sm.get("AST", 0))
        stl = to_int(sm.get("STL", 0))
        blk = to_int(sm.get("BLK", 0))
        tov = to_int(sm.get("TO", sm.get("TOV", 0)))
        pf = to_int(sm.get("PF", 0))

        fg_raw = sm.get("FG", "0-0")
        tp_raw = sm.get("3PT", sm.get("3P", "0-0"))
        ft_raw = sm.get("FT", "0-0")
        fg = slash_pair(fg_raw)
        tp = slash_pair(tp_raw)
        ft = slash_pair(ft_raw)
        fgm, fga = parse_pair(fg_raw)
        ftm, fta = parse_pair(ft_raw)

        pm = str(sm.get("+/-", "0")).strip()
        if pm in ("", "--"):
            pm = "0"

        gmsc = game_score(pts, fgm, fga, ftm, fta, oreb, dreb, stl, ast, blk, pf, tov)
        if round(gmsc * 10) > round(best_gmsc * 10):
            best_gmsc = gmsc
            best_name = name

        row = ",".join([
            name, str(minutes), str(pts), str(reb), str(ast),
            str(stl), str(blk), str(tov), fg, tp, ft, pm, head_ref, pos,
        ])
        rows.append((minutes, pts, row))

    rows.sort(key=lambda x: (x[0], x[1]), reverse=True)
    # Sort DNP: Coach's Decision first, then Injured
    dnp_rows.sort(key=lambda x: (0 if x[3] == "cd" else 1, x[1]))
    return ";".join(r[2] for r in rows), best_name, best_gmsc, dnp_rows


def game_flow(summary):
    """Compact scoring log plus late attempts, in feed order. Optional for old boxes."""
    rows = []
    try:
        for play in summary.get("plays") or []:
            q = int(play["period"]["number"])
            points = int(play.get("scoreValue") or 0) if play.get("scoringPlay") else 0
            if not points and not (q >= 4 and play.get("shootingPlay")):
                continue
            clock = play["clock"]["displayValue"].split(":")
            ticks = round(10 * float(clock[-1])) + (600 * int(clock[0]) if len(clock) == 2 else 0)
            if not points and ticks > 100:
                continue
            ids = [str((x.get("athlete") or {}).get("id") or "") for x in play.get("participants") or []]
            blocker = ids[1] if len(ids) > 1 and " blocks " in play.get("text", "") else ""
            rows.append([q, ticks, int(play["awayScore"]), int(play["homeScore"]), points,
                         ids[0] if ids else "", int(play.get("pointsAttempted") or 0), blocker])
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return []
    return rows


def parse_summary_injuries(summary, away_code, home_code, bio_map=None):
    """Extract game-specific injured players from ESPN summary['injuries'] by team."""
    by_team = {away_code: [], home_code: []}
    for grp in (summary or {}).get("injuries") or []:
        tcode = norm_abbr((grp.get("team") or {}).get("abbreviation", ""))
        if tcode not in by_team:
            continue
        for inj in grp.get("injuries") or []:
            ath = inj.get("athlete") or {}
            pid = str(ath.get("id") or "").strip()
            name = clean_name(ath.get("displayName") or ath.get("shortName") or "")
            if not name:
                continue
            status_low = str(inj.get("status") or "").strip().lower()
            details = inj.get("details") or {}
            raw_type = str(details.get("type") or "").strip()
            raw_detail = str(details.get("detail") or "").strip()
            raw_side = str(details.get("side") or "").strip()
            comment = strip_html(inj.get("shortComment") or inj.get("longComment") or "")
            lbl, _ = classify_injury_tr(raw_type, raw_detail, raw_side, comment)
            bio_e = (bio_map or {}).get(pid) if pid else None
            raw_pos = str((ath.get("position") or {}).get("abbreviation") or "").strip().upper()
            pos = (bio_e[0] if bio_e and bio_e[0] in VALID_5POS else "") or normalize_5pos(raw_pos, bio_e[1] if bio_e else 0)
            by_team[tcode].append((pid, name, pos, lbl, status_low))
    return by_team


def fetch_prev_games(now_tr: datetime, bio_map=None, depth_by_id=None, depth_by_name=None, league_inj_by_team=None, roster_by_team=None, cached=None):
    base = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
    eastern = now_tr.astimezone(ZoneInfo("America/New_York"))
    for days_ago in range(5):
        target = (eastern - timedelta(days=days_ago)).strftime("%Y%m%d")
        sb = fetch_json(f"{base}/scoreboard", params={"dates": target})
        events = sb.get("events") or []
        finished = []
        for ev in events:
            st = ((ev.get("status") or {}).get("type") or {})
            if st.get("completed") or st.get("state") == "post":
                finished.append(ev)
        if not finished:
            continue

        prev_list = []
        det_list = []
        for ev in finished:
            comp = (ev.get("competitions") or [{}])[0]
            comps = comp.get("competitors") or []
            away = next((c for c in comps if c.get("homeAway") == "away"), None)
            home = next((c for c in comps if c.get("homeAway") == "home"), None)
            if not away or not home:
                continue

            away_code = norm_abbr((away.get("team") or {}).get("abbreviation", ""))
            home_code = norm_abbr((home.get("team") or {}).get("abbreviation", ""))
            away_q = [to_int(ls.get("value", 0)) for ls in (away.get("linescores") or [])]
            home_q = [to_int(ls.get("value", 0)) for ls in (home.get("linescores") or [])]

            if not away_q:
                away_q = [to_int(away.get("score", 0))]
            if not home_q:
                home_q = [to_int(home.get("score", 0))]

            try:
                check_lines(away, away_q)
                check_lines(home, home_q)
            except ValueError:
                prev_list.append([away_code, home_code, [], []])
                det_list.append(None)
                continue
            prev_list.append([away_code, home_code, away_q, home_q])
            prior = (cached or {}).get(str(ev["id"]))
            if (prior and "dnp" in prior and "stage" in prior and prior.get("starInfo") and prior.get("tip") == ev["date"]
                    and prior.get("aq") == away_q and prior.get("hq") == home_q
                    and matches_final(prior, (away_code, home_code, sum(away_q), sum(home_q)))):
                # Upgrade previously saved finals once, without replacing a verified box or star.
                if "flow" not in prior:
                    try:
                        feed = fetch_json(f"{base}/summary", params={"event": ev["id"]}, retries=1)
                        if str(feed["header"]["id"]) == str(ev["id"]):
                            prior = dict(prior, flow=game_flow(feed))
                    except Exception as exc:
                        print(f"Optional play log unavailable for {ev['id']}: {exc}")
                det_list.append({k: prior[k] for k in ("id","tip","stage","s","starInfo","t","p","dnp","flow") if k in prior})
                continue

            try:
                summary = fetch_json(f"{base}/summary", params={"event": ev["id"]})
                bx = summary.get("boxscore") or {}
                bx_teams = bx.get("teams") or []
                bx_players = bx.get("players") or []

                def match_by_code(items, code, home_away):
                    for it in items:
                        if it.get("homeAway") == home_away:
                            return it
                    for it in items:
                        if norm_abbr((it.get("team") or {}).get("abbreviation", "")) == code:
                            return it
                    return None

                sum_inj = parse_summary_injuries(summary, away_code, home_code, bio_map)

                def build_team_inj_lookup(tcode):
                    by_pid = {}
                    by_name = {}
                    extra_list = []
                    for pid, nm, pos, lbl, st_low in sum_inj.get(tcode) or []:
                        if pid:
                            by_pid[pid] = lbl
                        nk = norm_name_key(nm)
                        if nk:
                            by_name[nk] = lbl
                        if st_low in ("out", "doubtful", "day-to-day", "questionable", "suspension", "suspended"):
                            extra_list.append((pid, nm, pos, lbl))
                    for item in (league_inj_by_team or {}).get(tcode) or []:
                        pid, nm, pos, lbl, st_key = item[:5]
                        if pid and pid not in by_pid:
                            by_pid[pid] = lbl
                        nk = norm_name_key(nm)
                        if nk and nk not in by_name:
                            by_name[nk] = lbl
                        # Include BOTH out and dtd: if the game is finished and they didn't play, they sat out injured
                        extra_list.append((pid, nm, pos, lbl))
                    return by_pid, by_name, extra_list

                def merge_missing_dnp(tcode, played_str, dnp_list, extra_list):
                    played_names = {norm_name_key(r.split(",")[0]) for r in str(played_str).split(";") if r}
                    played_pids = {r.split(",")[12] for r in str(played_str).split(";") if r and len(r.split(",")) > 12 and r.split(",")[12]}
                    dnp_pids = {x[0] for x in dnp_list if x[0]}
                    dnp_names = {norm_name_key(x[1]) for x in dnp_list}
                    out = list(dnp_list)

                    # 1. Add ALL injured players on this team who did not play
                    for pid, nm, pos, lbl in extra_list:
                        nk = norm_name_key(nm)
                        if nk in played_names or (pid and pid in played_pids) or nk in dnp_names or (pid and pid in dnp_pids):
                            continue
                        if pid:
                            dnp_pids.add(pid)
                        dnp_names.add(nk)
                        out.append([pid, nm, pos, "inj", lbl])

                    # 2. If ESPN boxscore had no Coach's Decision rows, fill remaining healthy roster players
                    has_cd = any(x[3] == "cd" for x in out)
                    if not has_cd and roster_by_team and tcode in roster_by_team:
                        for pid, nm, pos in roster_by_team[tcode]:
                            nk = norm_name_key(nm)
                            if nk in played_names or (pid and pid in played_pids) or nk in dnp_names or (pid and pid in dnp_pids):
                                continue
                            if pid:
                                dnp_pids.add(pid)
                            dnp_names.add(nk)
                            out.append([pid, nm, pos, "cd", "Coach's Decision"])

                    out.sort(key=lambda x: (0 if x[3] == "cd" else 1, x[1]))
                    return out

                t_away = match_by_code(bx_teams, away_code, "away")
                t_home = match_by_code(bx_teams, home_code, "home")
                p_away = match_by_code(bx_players, away_code, "away")
                p_home = match_by_code(bx_players, home_code, "home")

                inj_a_pid, inj_a_name, inj_a_extra = build_team_inj_lookup(away_code)
                inj_h_pid, inj_h_name, inj_h_extra = build_team_inj_lookup(home_code)

                ts_away = extract_team_stats_line((t_away or {}).get("statistics"))
                ts_home = extract_team_stats_line((t_home or {}).get("statistics"))
                pl_away, best_a, gm_a, dnp_a = extract_players(p_away, bio_map, depth_by_id, depth_by_name, inj_a_pid, inj_a_name)
                pl_home, best_h, gm_h, dnp_h = extract_players(p_home, bio_map, depth_by_id, depth_by_name, inj_h_pid, inj_h_name)

                dnp_a = merge_missing_dnp(away_code, pl_away, dnp_a, inj_a_extra)
                dnp_h = merge_missing_dnp(home_code, pl_home, dnp_h, inj_h_extra)
                print(f"Boxscore {away_code}@{home_code}: DNP/inj {len(dnp_a)} + {len(dnp_h)}")

                star = pick_star((best_a, gm_a), (best_h, gm_h), sum(away_q), sum(home_q))
                if pl_away or pl_home:
                    det_list.append({
                        "id": str(ev["id"]), "tip": ev["date"],
                        "stage": event_stage(ev), **star,
                        "t": [ts_away, ts_home],
                        "p": [pl_away, pl_home],
                        "flow": game_flow(summary),
                        "dnp": [dnp_a, dnp_h],
                    })
                else:
                    det_list.append(None)
            except Exception as exc:
                print(f"Boxscore error for {ev.get('id')}: {exc}")
                det_list.append(None)

        if prev_list:
            return prev_list, det_list

    return [], []


def fetch_next_games(now_tr: datetime):
    base = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
    for ahead in range(-1, 5):
        target = (now_tr + timedelta(days=ahead)).strftime("%Y%m%d")
        sb = fetch_json(f"{base}/scoreboard", params={"dates": target})
        events = sb.get("events") or []
        upcoming = []
        for ev in events:
            st = ((ev.get("status") or {}).get("type") or {})
            if st.get("completed") or st.get("state") == "post":
                continue
            comp = (ev.get("competitions") or [{}])[0]
            comps = comp.get("competitors") or []
            away = next((c for c in comps if c.get("homeAway") == "away"), None)
            home = next((c for c in comps if c.get("homeAway") == "home"), None)
            if not away or not home:
                continue
            raw_date = ev.get("date", "")
            if not raw_date:
                continue
            dt_utc = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            dt_tr = dt_utc.astimezone(TR_TZ)
            if dt_tr < now_tr - timedelta(hours=4):
                continue
            away_code = norm_abbr((away.get("team") or {}).get("abbreviation", ""))
            home_code = norm_abbr((home.get("team") or {}).get("abbreviation", ""))
            upcoming.append((dt_tr, away_code, home_code))

        if upcoming:
            upcoming.sort(key=lambda x: x[0])
            next_day = fmt_tr_day(upcoming[0][0])
            next_str = ",".join(
                f"{dt.strftime('%H:%M')} {a} {h}" for dt, a, h in upcoming
            )
            return next_day, next_str, upcoming

    return fmt_tr_day(now_tr + timedelta(days=1)), "", []


def extract_matchup_pairs_from_html(page_html: str):
    """Extract unordered NBA team-code pairs mentioned in a broadcast schedule page."""
    if not page_html:
        return set()
    vis = re.sub(r"<script[^>]*>.*?</script>", "\n", page_html, flags=re.I | re.S)
    vis = re.sub(r"<style[^>]*>.*?</style>", "\n", vis, flags=re.I | re.S)
    vis = re.sub(r"</?(?:p|li|h[1-6]|div|br|tr|td|section|article)[^>]*>", "\n", vis, flags=re.I)
    vis = html.unescape(re.sub(r"<[^>]+>", " ", vis))

    team_names_sorted = sorted(TEAM_NAME_TO_CODE.keys(), key=len, reverse=True)
    team_alt = "|".join(re.escape(tn) for tn in team_names_sorted)
    pair_re = re.compile(rf"\b({team_alt})\s*(?:[-–—@]|vs\.?)\s*({team_alt})\b", re.I)

    pairs = set()
    for m in pair_re.finditer(vis):
        c1 = TEAM_NAME_TO_CODE.get(re.sub(r"\s+", " ", m.group(1)).strip().lower())
        c2 = TEAM_NAME_TO_CODE.get(re.sub(r"\s+", " ", m.group(2)).strip().lower())
        if c1 and c2 and c1 != c2:
            pairs.add(frozenset((c1, c2)))
    return pairs


def fetch_tr_broadcasts(upcoming_tuples):
    """Match upcoming NBA fixtures with Turkish TV/streaming schedules (S Sport)."""
    if not upcoming_tuples:
        return {}

    target_pairs = {}
    for _, a, h in upcoming_tuples:
        target_pairs[frozenset((a, h))] = f"{a}@{h}"

    channel_sources = [
        ("S Sport", [
            "https://www.ssportplus.com/nba/",
            "https://www.sporekrani.com/home/channel/s-sport",
            "https://www.sporekrani.com/home/channel/s-sport-plus",
            "https://www.sporekrani.com/home/channel/s-sport-2",
        ]),
    ]

    found_map = {}
    reachable = False

    def fetch_page(url):
        nonlocal reachable
        try:
            r = requests.get(url, headers=HTML_HEADERS, timeout=15, allow_redirects=True)
            if r.status_code == 200 and r.text:
                reachable = True
                return extract_matchup_pairs_from_html(r.text)
        except Exception as exc:
            print(f"Broadcast source skipped ({url}): {exc}")
        return set()

    for label, urls in channel_sources:
        matched_pairs = set()
        for u in urls:
            matched_pairs |= fetch_page(u)
        for pair in matched_pairs:
            if pair in target_pairs:
                key = target_pairs[pair]
                lst = found_map.setdefault(key, [])
                if label not in lst:
                    lst.append(label)

    # Secondary check on nereden-izlenir.com/lig/nba/ if either channel missed
    if len(found_map) < len(upcoming_tuples):
        try:
            r = requests.get("https://nereden-izlenir.com/lig/nba/", headers=HTML_HEADERS, timeout=15)
            if r.status_code == 200 and r.text:
                reachable = True
                vis = re.sub(r"<script[^>]*>.*?</script>", "\n", r.text, flags=re.I | re.S)
                vis = re.sub(r"<style[^>]*>.*?</style>", "\n", vis, flags=re.I | re.S)
                vis = re.sub(r"</?(?:tr|li|div|p|article)[^>]*>", "\n", vis, flags=re.I)
                vis = html.unescape(re.sub(r"<[^>]+>", " ", vis))
                for line in vis.splitlines():
                    low = line.lower()
                    if "s sport" not in low:
                        continue
                    pairs = extract_matchup_pairs_from_html(line)
                    for pair in pairs:
                        if pair in target_pairs:
                            key = target_pairs[pair]
                            lst = found_map.setdefault(key, [])
                            if "S Sport" not in lst:
                                lst.append("S Sport")
        except Exception as exc:
            print(f"nereden-izlenir check skipped: {exc}")

    print(f"TR broadcasts matched: {len(found_map)}/{len(upcoming_tuples)} fixtures")
    return found_map if reachable else None


def fmt_streak_tr(val: str) -> str:
    s = str(val or "").strip().upper()
    if s.startswith("W"):
        return "G" + s[1:]
    if s.startswith("L"):
        return "M" + s[1:]
    return s or "-"


def fetch_standings(fallback_standings=None, year=None):
    url = "https://site.api.espn.com/apis/v2/sports/basketball/nba/standings"
    try:
        target = year or SEASON
        data = fetch_json(url, params={"season": target, "seasontype": 2})
        if to_int((data.get("season") or {}).get("year")) != target:
            raise ValueError("Sıralama sezonu uyuşmuyor")
        result = {"east": [], "west": []}
        children = data.get("children") or []
        for conf in children:
            cname = (conf.get("name") or conf.get("shortName") or conf.get("abbreviation") or "").lower()
            if "east" in cname:
                key = "east"
            elif "west" in cname:
                key = "west"
            else:
                continue

            entries = (conf.get("standings") or {}).get("entries") or []
            parsed = []
            for entry in entries:
                team = entry.get("team") or {}
                code = norm_abbr(team.get("abbreviation", ""))
                if not code:
                    continue

                stats_by_name = {}
                stats_by_type = {}
                for st in entry.get("stats") or []:
                    n = str(st.get("name") or "").lower()
                    t = str(st.get("type") or "").lower()
                    if n:
                        stats_by_name[n] = st
                    if t:
                        stats_by_type[t] = st

                def get_stat(*keys):
                    for k in keys:
                        kl = k.lower()
                        if kl in stats_by_name:
                            return stats_by_name[kl]
                        if kl in stats_by_type:
                            return stats_by_type[kl]
                    return {}

                w = to_int(get_stat("wins").get("value", get_stat("wins").get("displayValue", 0)))
                l = to_int(get_stat("losses").get("value", get_stat("losses").get("displayValue", 0)))

                wp_st = get_stat("winpercent", "winpct")
                wp_val = wp_st.get("value")
                if wp_val is None:
                    wp_val = (w / (w + l)) if (w + l) > 0 else 0.0
                else:
                    wp_val = float(wp_val)
                pct_str = wp_st.get("displayValue") or (f"{wp_val:.3f}".lstrip("0") if wp_val < 1 else "1.000")

                gb_st = get_stat("gamesbehind", "gb")
                gb_str = str(gb_st.get("displayValue") or "-").strip()
                if gb_str in ("", "0", "0.0", "--"):
                    gb_str = "-"

                strk_st = get_stat("streak")
                strk_str = fmt_streak_tr(strk_st.get("displayValue", ""))

                l10_st = get_stat("last ten games", "lasttengames", "l10")
                l10_str = str(l10_st.get("displayValue") or "-").strip()

                seed_st = get_stat("playoffseed", "rank")
                seed_val = to_int(seed_st.get("value", seed_st.get("displayValue", 0)), 0)

                pf = to_float(get_stat("avgPointsFor").get("value"))
                pa = to_float(get_stat("avgPointsAgainst").get("value"))
                parsed.append((seed_val if seed_val > 0 else 99, -wp_val, -w, l, [code, w, l, pct_str, gb_str, strk_str, l10_str, round(pf, 1), round(pa, 1)]))

            parsed.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
            result[key] = [x[4] for x in parsed]

        if result["east"] or result["west"]:
            print(f"Standings fetched: {len(result['east'])} East, {len(result['west'])} West")
            return result
    except Exception as exc:
        print(f"Standings fetch failed, preserving previous standings: {exc}")
    return fallback_standings or {"east": [], "west": []}


def fetch_single_team_history(code: str, tid: str):
    url = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{tid}/schedule"
    data = fetch_json(url, params={"season": SEASON, "seasontype": 2}, retries=2)
    verify_year(data)
    if not isinstance(data.get("events"), list):
        raise ValueError("Takım maçları eksik")

    games = []
    for ev in data.get("events") or []:
        if event_stage(ev) != 2 or not in_season(ev.get("date")):
            continue

        comp = (ev.get("competitions") or [{}])[0]
        cst = ((comp.get("status") or {}).get("type") or {})
        est = ((ev.get("status") or {}).get("type") or {})
        completed = bool(
            cst.get("completed")
            or cst.get("state") == "post"
            or est.get("completed")
            or est.get("state") == "post"
        )
        comps = comp.get("competitors") or []
        if len(comps) < 2:
            continue

        me = next(
            (
                c for c in comps
                if str((c.get("team") or {}).get("id") or "") == str(tid)
                or norm_abbr((c.get("team") or {}).get("abbreviation", "")) == code
            ),
            None,
        )
        opp = next((c for c in comps if c is not me), None)
        if not me or not opp:
            continue

        def read_score(c):
            sc = c.get("score")
            if isinstance(sc, dict):
                return to_int(sc.get("value", sc.get("displayValue", 0)))
            return to_int(sc, 0)

        ms = read_score(me)
        os_ = read_score(opp)
        if not completed:
            continue
        if min(ms, os_) <= 0 or ms == os_:
            raise ValueError("Hatalı skor")

        opp_code = norm_abbr((opp.get("team") or {}).get("abbreviation", ""))
        is_home = 1 if me.get("homeAway") == "home" else 0
        raw_dt = ev.get("date", "")
        ts = 0
        try:
            ts = int(datetime.fromisoformat(raw_dt.replace("Z", "+00:00")).timestamp())
        except Exception:
            pass
        eid = str(ev.get("id") or "").strip()
        games.append((ts, [fmt_short_date_tr(raw_dt), opp_code, is_home, ms, os_, 1 if ms > os_ else 0, eid]))

    games.sort(key=lambda x: x[0], reverse=True)
    return code, [g[1] for g in games]


def fetch_team_histories(team_map, fallback_hist=None):
    hist = dict(fallback_hist or {})
    ok = 0

    def worker(item):
        code, tid = item
        try:
            return fetch_single_team_history(code, tid)
        except Exception as exc:
            print(f"Team history skipped ({code}/{tid}): {exc}")
            return code, None

    with ThreadPoolExecutor(max_workers=6) as pool:
        for code, full_season in pool.map(worker, list(team_map.items())):
            if full_season is not None:
                hist[code] = full_season
                ok += 1

    print(f"Team histories fetched (full season): {ok}/30 teams")
    return hist




def fetch_single_box(eid, bio_map=None, depth_by_id=None, depth_by_name=None):
    base = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
    try:
        summary = fetch_json(f"{base}/summary", params={"event": eid}, retries=2)
    except Exception:
        return eid, None

    header = summary.get("header") or {}
    comp = (header.get("competitions") or [{}])[0]
    comps = comp.get("competitors") or []
    away = next((c for c in comps if c.get("homeAway") == "away"), None)
    home = next((c for c in comps if c.get("homeAway") == "home"), None)
    if not away or not home:
        return eid, None

    away_code = norm_abbr((away.get("team") or {}).get("abbreviation", ""))
    home_code = norm_abbr((home.get("team") or {}).get("abbreviation", ""))
    away_q = [to_int(ls.get("displayValue", ls.get("value", 0))) for ls in (away.get("linescores") or [])]
    home_q = [to_int(ls.get("displayValue", ls.get("value", 0))) for ls in (home.get("linescores") or [])]
    if not away_q:
        away_q = [to_int(away.get("score", 0))]
    if not home_q:
        home_q = [to_int(home.get("score", 0))]

    check_lines(away, away_q)
    check_lines(home, home_q)
    date_lbl = fmt_short_date_tr(comp.get("date") or header.get("date") or "")

    bx = summary.get("boxscore") or {}
    bx_teams = bx.get("teams") or []
    bx_players = bx.get("players") or []

    def match_by_code(items, code, home_away):
        for it in items:
            if it.get("homeAway") == home_away:
                return it
        for it in items:
            if norm_abbr((it.get("team") or {}).get("abbreviation", "")) == code:
                return it
        return None

    sum_inj = parse_summary_injuries(summary, away_code, home_code, bio_map)

    def build_inj_maps(tcode):
        by_pid, by_name = {}, {}
        for pid, nm, _, lbl, _ in sum_inj.get(tcode) or []:
            if pid:
                by_pid[pid] = lbl
            nk = norm_name_key(nm)
            if nk:
                by_name[nk] = lbl
        return by_pid, by_name

    t_away = match_by_code(bx_teams, away_code, "away")
    t_home = match_by_code(bx_teams, home_code, "home")
    p_away = match_by_code(bx_players, away_code, "away")
    p_home = match_by_code(bx_players, home_code, "home")

    inj_a_pid, inj_a_name = build_inj_maps(away_code)
    inj_h_pid, inj_h_name = build_inj_maps(home_code)

    ts_away = extract_team_stats_line((t_away or {}).get("statistics"))
    ts_home = extract_team_stats_line((t_home or {}).get("statistics"))
    pl_away, best_a, gm_a, dnp_a = extract_players(p_away, bio_map, depth_by_id, depth_by_name, inj_a_pid, inj_a_name)
    pl_home, best_h, gm_h, dnp_h = extract_players(p_home, bio_map, depth_by_id, depth_by_name, inj_h_pid, inj_h_name)

    if not pl_away and not pl_home:
        return eid, None

    star = pick_star((best_a, gm_a), (best_h, gm_h), sum(away_q), sum(home_q))
    return eid, {
        "tip": comp.get("date") or header.get("date"),
        "a": away_code,
        "h": home_code,
        "aq": away_q,
        "hq": home_q,
        "d": date_lbl,
        **star,
        "t": [ts_away, ts_home],
        "p": [pl_away, pl_home],
        "flow": game_flow(summary),
        "dnp": [dnp_a, dnp_h],
    }


def fetch_season_boxes(team_hist, existing_boxes=None, bio_map=None, depth_by_id=None, depth_by_name=None):
    """Incrementally cache box scores for all completed season games in nba-data.json."""
    boxes = dict(existing_boxes or {})
    all_eids = []
    seen = set()
    for games in (team_hist or {}).values():
        for g in games or []:
            if len(g) > 6 and g[6]:
                eid = str(g[6]).strip()
                if eid and eid not in seen:
                    seen.add(eid)
                    all_eids.append(eid)

    missing = [eid for eid in all_eids if eid not in boxes]
    added = 0
    if missing:
        print(f"Boxscore cache: fetching {len(missing)} missing games (already have {len(boxes)})...")
        def safe_box(eid):
            try:
                return fetch_single_box(eid, bio_map, depth_by_id, depth_by_name)
            except Exception as exc:
                print(f"Geçersiz maç {eid}: {exc}")
                return eid, None
        with ThreadPoolExecutor(max_workers=10) as pool:
            for eid, box in pool.map(
                safe_box,
                missing,
            ):
                if box:
                    boxes[eid] = box
                    added += 1

    print(f"Boxscore cache: {len(boxes)}/{len(all_eids)} season games ready (+{added} new)")
    return boxes


def parse_byathlete_page(data):
    cat_meta = []
    for cat in data.get("categories") or []:
        cname = str(cat.get("name") or "").lower()
        names = [str(x).lower() for x in (cat.get("names") or [])]
        labels = [str(x).upper() for x in (cat.get("labels") or [])]
        cat_meta.append((cname, names, labels))

    out = []
    for item in data.get("athletes") or []:
        ath = item.get("athlete") or {}
        pid = str(ath.get("id") or "").strip()
        name = clean_name(ath.get("displayName") or ath.get("shortName") or "")
        if not pid or not name:
            continue

        team_code = norm_abbr(
            ath.get("teamShortName")
            or (ath.get("team") or {}).get("abbreviation")
            or ""
        )
        pos = str((ath.get("position") or {}).get("abbreviation") or "").strip().upper()

        stat_by_name = {}
        stat_by_label = {}
        item_cats = item.get("categories") or []
        for idx, ic in enumerate(item_cats):
            totals = ic.get("totals") or []
            if idx < len(cat_meta):
                _, names, labels = cat_meta[idx]
                for i, val in enumerate(totals):
                    if i < len(names) and names[i]:
                        stat_by_name[names[i]] = val
                    if i < len(labels) and labels[i]:
                        stat_by_label[labels[i]] = val

        def get_num(name_keys, label_keys):
            for k in name_keys:
                if k in stat_by_name:
                    return to_float(stat_by_name[k], 0.0)
            for k in label_keys:
                if k in stat_by_label:
                    return to_float(stat_by_label[k], 0.0)
            return 0.0

        gp = int(round(get_num(["gamesplayed"], ["GP"])))
        if gp <= 0:
            continue
        mpg = get_num(["avgminutes", "minutes"], ["MIN"])
        pts = get_num(["avgpoints"], ["PTS"])
        ast = get_num(["avgassists"], ["AST"])
        reb = get_num(["avgrebounds", "avgtotalrebounds"], ["REB"])
        blk = get_num(["avgblocks"], ["BLK"])
        stl = get_num(["avgsteals"], ["STL"])
        tov = get_num(["avgturnovers"], ["TO", "TOV"])
        tpm = get_num(["avgthreepointfieldgoalsmade", "avgthreepointmade"], ["3PM"])

        fgm = get_num(["avgfieldgoalsmade"], ["FGM"])
        fga = get_num(["avgfieldgoalsattempted"], ["FGA"])
        tpa = get_num(["avgthreepointfieldgoalsattempted", "avgthreepointattempted"], ["3PA"])

        shot_keys = ("fieldgoalsmade", "fieldgoalsattempted", "threepointfieldgoalsmade", "threepointfieldgoalsattempted")
        totals = [to_int(stat_by_name[k]) for k in shot_keys] if all(
            str(stat_by_name.get(k, "")).isdigit() for k in shot_keys
        ) else None
        out.append({
            "shot_totals": totals,
            "fgpct": get_num(["fieldgoalpct"], ["FG%"]),
            "tppct": get_num(["threepointfieldgoalpct"], ["3P%"]),
            "fgm": fgm,
            "fga": fga,
            "tpa": tpa,
            "pid": pid,
            "name": name,
            "team": team_code,
            "pos": pos,
            "gp": gp,
            "min": mpg,
            "pts": pts,
            "ast": ast,
            "reb": reb,
            "blk": blk,
            "stl": stl,
            "tov": tov,
            "tpm": tpm,
        })
    return out


def top5_with_ties(players, key):
    ranked = sorted(players, key=lambda p: (-p[key], -p["pts"], -p["gp"]))
    top = []
    prev_val = None
    cur_rank = 0
    for idx, p in enumerate(ranked[:5], 1):
        val = round(p[key], 1)
        if prev_val is None or val != prev_val:
            cur_rank = idx
            prev_val = val
        top.append([cur_rank, p["pid"], p["name"], p["team"], f"{val:.1f}", p["pos"]])
    return top


SHOOTING = []


def fetch_leaders_and_player_stats(bio_map, existing):
    url = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/statistics/byathlete"
    qualified_map = {}
    all_map = {}

    for page in range(1, 7):
        try:
            d = fetch_json(
                url,
                params={
                    "region": "us",
                    "lang": "en",
                    "contentorigin": "espn",
                    "season": SEASON, "seasontype": 2,
                    "isqualified": "true",
                    "page": page,
                    "limit": 50,
                    "sort": "offensive.avgPoints:desc",
                },
                retries=2,
            )
            verify_year(d)
            batch = parse_byathlete_page(d)
            if not batch:
                break
            for p in batch:
                bio_e = bio_map.get(p["pid"])
                if bio_e and bio_e[0] in VALID_5POS:
                    p["pos"] = bio_e[0]
                else:
                    p["pos"] = normalize_5pos(p["pos"], bio_e[1] if bio_e else 0)
                if not p["team"] and bio_e:
                    p["team"] = bio_e[3]
                qualified_map[p["pid"]] = p
                all_map[p["pid"]] = p
            total_pages = ((d.get("pagination") or {}).get("pages")) or 1
            if page >= total_pages:
                break
        except Exception as exc:
            print(f"Qualified leaders page {page} error: {exc}")
            raise

    for page in range(1, 13):
        try:
            d = fetch_json(
                url,
                params={
                    "region": "us",
                    "lang": "en",
                    "contentorigin": "espn",
                    "season": SEASON, "seasontype": 2,
                    "isqualified": "false",
                    "page": page,
                    "limit": 100,
                    "sort": "offensive.avgPoints:desc",
                },
                retries=2,
            )
            verify_year(d)
            batch = parse_byathlete_page(d)
            if not batch:
                break
            for p in batch:
                bio_e = bio_map.get(p["pid"])
                if bio_e and bio_e[0] in VALID_5POS:
                    p["pos"] = bio_e[0]
                else:
                    p["pos"] = normalize_5pos(p["pos"], bio_e[1] if bio_e else 0)
                if not p["team"] and bio_e:
                    p["team"] = bio_e[3]
                if p["pid"] not in all_map:
                    all_map[p["pid"]] = p
            total_pages = ((d.get("pagination") or {}).get("pages")) or 1
            if page >= total_pages:
                break
        except Exception as exc:
            print(f"All-players page {page} error: {exc}")
            raise

    qualified = list(qualified_map.values())
    all_players = list(all_map.values())
    print(f"Season stats fetched: {len(qualified)} qualified, {len(all_players)} total players")

    leaders = existing.get("leaders")
    if qualified or all_players:
        pool = qualified if len(qualified) >= 20 else all_players
        leaders = {
            "off": {
                "pts": top5_with_ties(pool, "pts"),
                "ast": top5_with_ties(pool, "ast"),
                "tpm": top5_with_ties(pool, "tpm"),
            },
            "def": {
                "reb": top5_with_ties(pool, "reb"),
                "blk": top5_with_ties(pool, "blk"),
                "stl": top5_with_ties(pool, "stl"),
            },
        }
    # Use actual shot counts. Rounded per-game averages are a fallback for older feeds.
    global SHOOTING
    SHOOTING = [[p["pid"], p["name"], p["team"], p["pos"]] +
                (p["shot_totals"] or [round(p[k] * p["gp"]) for k in ("fgm", "fga", "tpm", "tpa")])
                for p in all_players if p["shot_totals"] and p["shot_totals"][1] or p.get("fga", 0) > 0]
    print(f"Shooting totals: {len(SHOOTING)} players")
    return leaders, all_map


INJURY_PARTS = [
    (("achilles",), "Aşil Tendonu", "achilles"),
    (("knee", "acl", "mcl", "meniscus", "patella"), "Diz", "knee"),
    (("ankle",), "Ayak Bileği", "ankle"),
    (("foot", "toe", "heel", "plantar", "metatarsal"), "Ayak", "foot"),
    (("hamstring",), "Arka Adale", "muscle"),
    (("calf",), "Baldır", "muscle"),
    (("quad", "thigh"), "Üst Bacak", "muscle"),
    (("groin", "adductor"), "Kasık", "muscle"),
    (("hip", "pelvis", "glute"), "Kalça", "hip"),
    (("back", "spine", "lumbar", "neck"), "Bel / Sırt", "back"),
    (("shoulder", "rotator", "clavicle", "collarbone"), "Omuz", "shoulder"),
    (("wrist",), "El Bileği", "hand"),
    (("hand", "thumb", "finger", "knuckle"), "El / Parmak", "hand"),
    (("elbow", "arm", "bicep", "tricep", "forearm"), "Dirsek / Kol", "arm"),
    (("concussion", "head", "nose", "face", "eye", "jaw", "orbital", "mouth"), "Baş / Yüz", "head"),
    (("rib", "chest", "abdominal", "oblique", "core", "sternum"), "Gövde / Kaburga", "torso"),
    (("illness", "flu", "sick", "virus", "respiratory", "stomach", "migraine", "covid"), "Hastalık", "illness"),
    (("rest", "load", "personal", "conditioning", "not injury"), "Dinlenme / Kişisel", "rest"),
]

INJURY_DETAILS = [
    ("acl", "Ön Çapraz Bağ"),
    ("mcl", "İç Yan Bağ"),
    ("meniscus", "Menisküs"),
    ("concussion", "Beyin Sarsıntısı"),
    ("surgery", "Ameliyat"),
    ("tear", "Yırtık"),
    ("torn", "Yırtık"),
    ("fracture", "Kırık"),
    ("broken", "Kırık"),
    ("sprain", "Burkulma"),
    ("strain", "Zorlanma"),
    ("soreness", "Ağrı"),
    ("contusion", "Ezilme"),
    ("bruise", "Morarma"),
    ("inflammation", "İltihaplanma"),
    ("tendinitis", "Tendinit"),
    ("tendonitis", "Tendinit"),
    ("spasm", "Spazm"),
    ("tightness", "Gerginlik"),
    ("swelling", "Şişlik"),
    ("dislocation", "Çıkık"),
    ("impingement", "Sıkışma"),
    ("management", "Yük Yönetimi"),
]

STATUS_TR = {
    "out": "OUT",
    "day-to-day": "Day to Day",
    "questionable": "Day to Day",
    "doubtful": "Day to Day",
    "probable": "Day to Day",
    "suspension": "OUT",
    "suspended": "OUT",
}


def classify_injury_tr(raw_type: str, raw_detail: str, raw_side: str, comment: str):
    """Map ESPN injury fields into (Turkish label, icon_key, estimated_return_tr)."""
    combined = f"{raw_type} {raw_detail} {comment}".lower()
    part_tr = "Sakatlık"
    icon = "general"
    for kws, lbl, ic in INJURY_PARTS:
        if any(k in combined for k in kws):
            part_tr = lbl
            icon = ic
            break

    det_tr = ""
    det_src = f"{raw_detail} {raw_type}".lower()
    for k, lbl in INJURY_DETAILS:
        if k in det_src:
            det_tr = lbl
            break
    if not det_tr:
        for k, lbl in INJURY_DETAILS:
            if k in combined:
                det_tr = lbl
                break

    side_tr = ""
    s_low = str(raw_side or "").strip().lower()
    if s_low == "left":
        side_tr = "Sol "
    elif s_low == "right":
        side_tr = "Sağ "

    if icon in ("illness", "rest"):
        label = part_tr
    elif det_tr and det_tr.lower() not in part_tr.lower():
        label = f"{side_tr}{part_tr} ({det_tr})"
    else:
        label = f"{side_tr}{part_tr}"

    return label.strip(), icon


def format_return_tr(return_date: str, comment: str, status_low: str) -> str:
    c_low = str(comment or "").lower()
    if any(k in c_low for k in ("out for the season", "out for season", "season-ending", "miss the rest of the season")):
        return "Sezonu kapattı"
    if return_date:
        dt_str = fmt_short_date_tr(return_date)
        if dt_str:
            return f"~{dt_str}"
    if "indefinitely" in c_low:
        return "Belirsiz"
    if "day-to-day" in status_low or "questionable" in status_low or "probable" in status_low:
        return "Maç saatinde netleşir"
    m_wk = re.search(r"(\d+)(?:\s*(?:-|to)\s*(\d+))?\s*weeks?", c_low)
    if m_wk:
        return f"{m_wk.group(1)}-{m_wk.group(2)} hafta" if m_wk.group(2) else f"~{m_wk.group(1)} hafta"
    m_mo = re.search(r"(\d+)(?:\s*(?:-|to)\s*(\d+))?\s*months?", c_low)
    if m_mo:
        return f"{m_mo.group(1)}-{m_mo.group(2)} ay" if m_mo.group(2) else f"~{m_mo.group(1)} ay"
    return "Belirsiz"


def fetch_injuries(now_tr: datetime, prev_games, upcoming_tuples, bio_map, all_stats_map, existing):
    """Fetch ESPN NBA injuries -> daily report (today's teams/fresh injuries) + general star injuries."""
    url = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"
    try:
        data = fetch_json(url, retries=2)
    except Exception as exc:
        print(f"Injuries fetch failed, preserving previous: {exc}")
        raise

    if not isinstance(data.get("injuries"), list):
        raise ValueError("Sakatlık raporu alınamadı")
    active_teams = set()
    for g in prev_games or []:
        active_teams.add(g[0])
        active_teams.add(g[1])
    for _, a, h in upcoming_tuples or []:
        active_teams.add(a)
        active_teams.add(h)

    all_entries = []
    for team_grp in data.get("injuries") or []:
        grp_name = str(team_grp.get("displayName") or "").strip().lower()
        grp_code = TEAM_NAME_TO_CODE.get(grp_name, "")
        for inj in team_grp.get("injuries") or []:
            ath = inj.get("athlete") or {}
            pid = str(ath.get("id") or "").strip()
            if not pid:
                for lk in ath.get("links") or []:
                    m_id = re.search(r"/id/(\d+)", str(lk.get("href") or ""))
                    if m_id:
                        pid = m_id.group(1)
                        break
            name = clean_name(ath.get("displayName") or ath.get("shortName") or "")
            if not name:
                continue

            bio_e = bio_map.get(pid) if pid else None
            tcode = norm_abbr(
                (ath.get("team") or {}).get("abbreviation")
                or (bio_e[3] if bio_e and len(bio_e) > 3 else "")
                or grp_code
            )
            raw_pos = str((ath.get("position") or {}).get("abbreviation") or "").strip().upper()
            pos = (bio_e[0] if bio_e and bio_e[0] in VALID_5POS else "") or normalize_5pos(raw_pos, bio_e[1] if bio_e else 0)

            details = inj.get("details") or {}
            raw_type = str(details.get("type") or "").strip()
            raw_detail = str(details.get("detail") or "").strip()
            raw_side = str(details.get("side") or "").strip()
            ret_raw = str(details.get("returnDate") or "").strip()
            comment = strip_html(inj.get("shortComment") or inj.get("longComment") or "")

            status_raw = str(inj.get("status") or "").strip()
            status_low = status_raw.lower()
            status_tr = STATUS_TR.get(status_low, status_raw or "Sakat")

            inj_label, icon = classify_injury_tr(raw_type, raw_detail, raw_side, comment)
            ret_tr = format_return_tr(ret_raw, comment, status_low)

            upd_raw = str(inj.get("date") or "").strip()
            age_hours = 9999.0
            if upd_raw:
                try:
                    dt_u = datetime.fromisoformat(upd_raw.replace("Z", "+00:00")).astimezone(TR_TZ)
                    age_hours = max(0.0, (now_tr - dt_u).total_seconds() / 3600.0)
                except Exception:
                    pass

            st = all_stats_map.get(pid) if pid else None
            ppg = st["pts"] if st else 0.0
            impact = (st["pts"] + st["reb"] * 0.6 + st["ast"] * 0.8) if st else 0.0
            is_known_star = norm_name_key(name) in KNOWN_STARS
            star_rank = impact + (24.0 if is_known_star else 0.0)

            all_entries.append({
                "pid": pid,
                "name": name,
                "team": tcode,
                "pos": pos,
                "status": status_tr,
                "statusKey": "out" if status_low in ("out", "suspension", "suspended") else "dtd",
                "type": inj_label,
                "icon": icon,
                "ret": ret_tr,
                "ageHours": age_hours,
                "inActiveGame": tcode in active_teams,
                "starRank": star_rank,
                "ppg": ppg,
                "isKnownStar": is_known_star,
            })

    # 1. Daily injuries: strictly updated within the last 24 hours
    daily_cands = [
        e for e in all_entries
        if e["ageHours"] <= 24.0
    ]
    daily_cands.sort(key=lambda e: (0 if e["inActiveGame"] else 1, -e["starRank"], e["ageHours"]))
    daily_list = [
        [e["pid"], e["name"], e["team"], e["pos"], e["status"], e["statusKey"], e["type"], e["icon"], e["ret"]]
        for e in daily_cands[:14]
    ]

    # 2. General star injuries: top players across the entire league who are currently injured
    star_cands = [
        e for e in all_entries
        if e["isKnownStar"] or e["ppg"] >= 14.5 or e["starRank"] >= 22.0
    ]
    star_cands.sort(key=lambda e: (-e["starRank"], 0 if e["statusKey"] == "out" else 1))
    stars_list = [
        [e["pid"], e["name"], e["team"], e["pos"], e["status"], e["statusKey"], e["type"], e["icon"], e["ret"]]
        for e in star_cands[:14]
    ]

    print(f"Injuries parsed: {len(all_entries)} total -> {len(daily_list)} daily, {len(stars_list)} stars")
    by_team = {}
    for e in all_entries:
        if e["team"]:
            by_team.setdefault(e["team"], []).append((e["pid"], e["name"], e["pos"], e["type"], e["statusKey"], e["ret"]))
    return {"daily": daily_list, "stars": stars_list}, by_team



POS_ORDER = {"PG": 0, "SG": 1, "SF": 2, "PF": 3, "C": 4}


def build_team_rosters(roster_by_team, all_stats_map, league_inj_by_team, depth_by_team=None):
    """Build per-team roster lists with CURRENT healthy Starting 5 (PG->C) + bench, skipping OUT/suspended players."""
    rosters = {}
    for code, players in (roster_by_team or {}).items():
        inj_by_pid = {}
        inj_by_name = {}
        for item in (league_inj_by_team or {}).get(code) or []:
            ipid, inm, _, itype, ist_key = item[:5]
            iret = item[5] if len(item) > 5 else ""
            if ipid:
                inj_by_pid[ipid] = (ist_key, itype, iret)
            nk = norm_name_key(inm)
            if nk:
                inj_by_name[nk] = (ist_key, itype, iret)

        entries = []
        by_pid_entry = {}
        seen = set()
        for pid, nm, pos in players:
            key = pid or norm_name_key(nm)
            if not key or key in seen:
                continue
            seen.add(key)
            st = (all_stats_map or {}).get(pid) if pid else None
            gp = int(st["gp"]) if st else 0
            mpg = float(st["min"]) if st else 0.0
            pts = float(st["pts"]) if st else 0.0
            reb = float(st["reb"]) if st else 0.0
            ast = float(st["ast"]) if st else 0.0
            stl = float(st["stl"]) if st else 0.0
            blk = float(st["blk"]) if st else 0.0
            inj = inj_by_pid.get(pid) or inj_by_name.get(norm_name_key(nm))
            inj_key = inj[0] if inj else ""
            inj_type = inj[1] if inj else ""
            inj_ret = inj[2] if inj else ""
            row = [
                pid,
                nm,
                pos,
                gp,
                f"{mpg:.1f}" if gp else "-",
                f"{pts:.1f}" if gp else "-",
                f"{reb:.1f}" if gp else "-",
                f"{ast:.1f}" if gp else "-",
                f"{stl:.1f}" if gp else "-",
                f"{blk:.1f}" if gp else "-",
                inj_key,
                inj_type,
                inj_ret,
                0,  # is_starter (computed below based on current availability)
            ]
            ent = [0, mpg, pts, gp, nm, row, inj_key]
            entries.append(ent)
            if pid:
                by_pid_entry[pid] = ent

        # Pick current healthy Starting 5 from depth chart (PG -> SG -> SF -> PF -> C)
        dc_team = (depth_by_team or {}).get(code) or {}
        chosen_pids = set()
        for pos_abbr in ("PG", "SG", "SF", "PF", "C"):
            cands = dc_team.get(pos_abbr) or []
            picked = None
            # Pass 1: first player at this position who is NOT 'out' (healthy or day-to-day)
            for pid in cands:
                ent = by_pid_entry.get(pid)
                if ent and pid not in chosen_pids and ent[6] != "out":
                    picked = ent
                    break
            if picked:
                picked[0] = 1
                picked[5][2] = pos_abbr
                picked[5][13] = 1
                chosen_pids.add(picked[5][0])

        # Fill any remaining starter slots (< 5) with highest-minute healthy players first, then any remaining
        st_count = sum(1 for e in entries if e[0] == 1)
        if st_count < 5:
            healthy_rem = sorted(
                [e for e in entries if e[0] == 0 and e[6] != "out"],
                key=lambda x: (-x[1], -x[2], -x[3], x[4]),
            )
            for e in healthy_rem[: (5 - st_count)]:
                e[0] = 1
                e[5][13] = 1
                st_count += 1
        if st_count < 5:
            any_rem = sorted(
                [e for e in entries if e[0] == 0],
                key=lambda x: (-x[1], -x[2], -x[3], x[4]),
            )
            for e in any_rem[: (5 - st_count)]:
                e[0] = 1
                e[5][13] = 1

        starters_sorted = sorted(
            [e for e in entries if e[0] == 1],
            key=lambda x: (POS_ORDER.get(x[5][2], 9), -x[2], -x[1]),
        )
        bench_sorted = sorted(
            [e for e in entries if e[0] == 0],
            key=lambda x: (0 if x[6] != "out" else 1, -x[2], -x[1], -x[3], x[4]),
        )
        rosters[code] = [e[5] for e in starters_sorted] + [e[5] for e in bench_sorted]

    print(f"Team rosters built: {len(rosters)} teams")
    return rosters


def update_player_history(existing_phist, prev_games, det_list, now_tr: datetime):
    phist = {k: list(v) for k, v in (existing_phist or {}).items() if isinstance(v, list)}
    date_lbl = f"{now_tr.day} {AY_SHORT[now_tr.month - 1]}"
    for idx, g in enumerate(prev_games or []):
        d = det_list[idx] if idx < len(det_list or []) else None
        if not d or not isinstance(d, dict):
            continue
        away_c, home_c, away_q, home_q = g
        a_tot = sum(int(x) for x in away_q)
        h_tot = sum(int(x) for x in home_q)
        for ti, p_str in enumerate(d.get("p") or []):
            is_home = ti == 1
            opp = away_c if is_home else home_c
            at_vs = "vs" if is_home else "@"
            my_s, op_s = (h_tot, a_tot) if is_home else (a_tot, h_tot)
            ot_n = max(len(away_q), len(home_q)) - 4
            ot_sfx = "" if ot_n <= 0 else (" OT" if ot_n == 1 else f" {ot_n}OT")
            res = f"{'G' if my_s > op_s else 'M'} {my_s}-{op_s}{ot_sfx}"
            for row_s in str(p_str).split(";"):
                if not row_s:
                    continue
                c = row_s.split(",")
                if len(c) < 12:
                    continue
                name = c[0]
                hid = c[12] if len(c) > 12 and c[12] else ""
                key = hid or name
                entry = [date_lbl, at_vs, opp, res, c[1], c[2], c[3], c[4], c[5], c[6], c[8], c[9], c[7]]
                lst = phist.get(key, [])
                if not any(x[0] == date_lbl and x[2] == opp for x in lst):
                    lst.insert(0, entry)
                    phist[key] = lst[:82]
    return phist


def source_label(url: str, byline: str, default: str = "ESPN") -> str:
    host = (urlparse(url).netloc or "").lower()
    if "yahoo." in host:
        return "Yahoo Sports"
    if "espn." in host:
        return "ESPN"
    if "nba.com" in host:
        return "NBA.com"
    if "apnews.com" in host:
        return "AP"
    if byline:
        return byline.split(",")[0][:24].strip() or default
    return default


def extract_snippet_from_html(page_html: str, headline: str = "") -> str:
    if not page_html:
        return ""
    head_norm = re.sub(r"[^a-z0-9]+", "", headline.lower())[:40]
    meta_patterns = [
        r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:description["\']',
        r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']description["\']',
        r'<meta[^>]+name=["\']twitter:description["\'][^>]+content=["\']([^"\']+)["\']',
    ]
    for pat in meta_patterns:
        m = re.search(pat, page_html, flags=re.I)
        if m:
            cand = strip_html(m.group(1))
            cand_norm = re.sub(r"[^a-z0-9]+", "", cand.lower())[:40]
            if len(cand) >= 45 and cand_norm != head_norm and "cookie" not in cand.lower():
                return cand
    for pm in re.finditer(r"<p[^>]*>(.*?)</p>", page_html, flags=re.I | re.S):
        cand = strip_html(pm.group(1))
        if len(cand) >= 65 and not any(
            bad in cand.lower() for bad in ("cookie", "subscribe", "sign up", "terms of", "privacy policy")
        ):
            return cand[:260]
    return ""


def fetch_article_snippet(url: str, headline: str = "") -> str:
    try:
        r = requests.get(url, headers=HTML_HEADERS, timeout=12, allow_redirects=True)
        if r.status_code == 200 and r.text:
            return extract_snippet_from_html(r.text, headline)
    except Exception as exc:
        print(f"Snippet fetch skipped ({url[:45]}): {exc}")
    return ""


# Gereksiz haberler: maç özeti videosu, yayın bilgisi, bahis, fantasy
NEWS_SKIP_RE = re.compile(
    r"highlights?\b|(where|how)( and when)? to (watch|stream)|live ?stream|tv channel|"
    r"(start|tip[- ]?off) time|what channel|^\s*watch\b|\bodds\b|betting|best bets?|"
    r"prop bets?|parlay|promo code|bonus code|draftkings|fanduel|betmgm|"
    r"predictions?\b|\b(expert|best|against the spread) picks?\b|fantasy|box score|"
    r"\bpreview\b|/video/", re.I)

# Önemli gelişmeler: sayı büyüdükçe haber öne çıkar
NEWS_WEIGHTS = (
    (3, re.compile(r"\btrad(e|es|ed|ing)\b|injur|surgery|\btorn\b|fractur|out for|miss(es)? (the )?(season|weeks|months)|suspend|suspension|\bfired\b", re.I)),
    (2, re.compile(r"\bsign(s|ed|ing)?\b|extension|contract|waive[ds]?|\bhired?\b|retire|sources|\bfined\b", re.I)),
    (1, re.compile(r"record|career[- ]high|all-star|\bmvp\b|triple-double|rookie|return", re.I)),
)


def news_wanted(headline: str, link: str) -> bool:
    return not NEWS_SKIP_RE.search(f"{headline} {link}")


def news_score(item) -> int:
    return sum(w for w, rx in NEWS_WEIGHTS if rx.search(item["title"]))


def fetch_espn_news(limit: int = 4):
    url = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/news"
    items = []
    try:
        data = fetch_json(url, params={"limit": 40})
        for art in data.get("articles") or []:
            headline = strip_html(art.get("headline") or "")
            desc = strip_html(art.get("description") or "")
            link = (((art.get("links") or {}).get("web") or {}).get("href") or "").strip()
            if not headline or not link.startswith("https://"):
                continue
            if not news_wanted(headline, link):
                continue
            if len(desc) < 45:
                extra = fetch_article_snippet(link, headline)
                if extra:
                    desc = extra
            items.append({
                "title": headline,
                "summary": desc,
                "src": source_label(link, art.get("byline", ""), "ESPN"),
                "url": link,
            })
            if len(items) >= limit:
                break
    except Exception as exc:
        print(f"ESPN news error: {exc}")
    return items


def fetch_yahoo_news(limit: int = 4):
    urls = [
        "https://sports.yahoo.com/nba/rss.xml",
        "https://sports.yahoo.com/nba/rss/",
    ]
    xml_text = ""
    for u in urls:
        try:
            r = requests.get(u, headers=RSS_HEADERS, timeout=20)
            r.raise_for_status()
            if "<item>" in r.text:
                xml_text = r.text
                break
        except Exception as exc:
            print(f"Yahoo RSS error ({u}): {exc}")

    if not xml_text:
        return []

    items = []
    try:
        root = ET.fromstring(xml_text)
        for item in root.findall(".//item"):
            headline = strip_html(item.findtext("title") or "")
            desc = strip_html(item.findtext("description") or "")
            link = (item.findtext("link") or "").strip()
            if not headline or not link.startswith("https://"):
                continue
            if not news_wanted(headline, link):
                continue
            if desc.lower().startswith(headline.lower()):
                desc = desc[len(headline):].lstrip(" .:-–—")
            if len(desc) < 45:
                extra = fetch_article_snippet(link, headline)
                if extra:
                    desc = extra
            items.append({
                "title": headline,
                "summary": desc,
                "src": "Yahoo Sports",
                "url": link,
            })
            if len(items) >= limit:
                break
    except Exception as exc:
        print(f"Yahoo RSS parse error: {exc}")
    return items


def interleave_news(espn_items, yahoo_items, total_limit: int = 8):
    merged = []
    seen_urls = set()
    seen_titles = set()
    max_len = max(len(espn_items), len(yahoo_items))
    for i in range(max_len):
        for bucket in (espn_items, yahoo_items):
            if i < len(bucket):
                it = bucket[i]
                norm_t = re.sub(r"[^a-z0-9]+", "", it["title"].lower())[:36]
                if it["url"] in seen_urls or (norm_t and norm_t in seen_titles):
                    continue
                seen_urls.add(it["url"])
                seen_titles.add(norm_t)
                merged.append(it)
                if len(merged) >= total_limit:
                    return merged
    return merged


def make_teaser_tr(summary_tr: str, title_tr: str) -> str:
    s = re.sub(r"\s+", " ", (summary_tr or "").strip())
    if not s:
        return "Gelişmenin tüm ayrıntıları ve perde arkası haberin devamında."
    if len(s) > 220:
        cut = s[:215].rsplit(" ", 1)[0].rstrip(" ,;:-")
        if not cut.endswith((".", "!", "?")):
            cut += "…"
        return cut
    if not s.endswith((".", "!", "?", "…")):
        s += "."
    return s


def translate_text_tr(text: str):
    text = (text or "").strip()
    if not text:
        return "", "empty"
    try:
        r = requests.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": "en", "tl": "tr", "dt": "t", "q": text},
            headers={"User-Agent": HEADERS["User-Agent"]},
            timeout=15,
        )
        r.raise_for_status()
        arr = r.json()
        if isinstance(arr, list) and arr and isinstance(arr[0], list):
            joined = "".join(seg[0] for seg in arr[0] if isinstance(seg, list) and seg and seg[0])
            if joined.strip():
                return joined.strip(), "gtx"
    except Exception as exc:
        print(f"GTX translate failed: {exc}")

    try:
        from deep_translator import GoogleTranslator
        out = GoogleTranslator(source="en", target="tr").translate(text)
        if out and out.strip():
            return out.strip(), "deep_google"
    except Exception as exc:
        print(f"deep_translator Google failed: {exc}")

    try:
        from deep_translator import MyMemoryTranslator
        out = MyMemoryTranslator(source="en-US", target="tr-TR").translate(text[:480])
        if out and out.strip():
            return out.strip(), "mymemory"
    except Exception as exc:
        print(f"MyMemory translate failed: {exc}")

    return text, "none"


def translate_with_gemini(items, api_key: str):
    prompt = (
        "Aşağıdaki NBA haberlerini Türk basketbol takipçileri için akıcı ve vurucu Türkçeye çevir.\n"
        "- Başlık: kısa, dikkat çekici ve doğal Türkçe olsun.\n"
        "- Özet: 1-2 cümlelik akıcı bir özet yaz; tüm detayı vermek yerine merak uyandırıp alttaki haber linkine tıklamaya teşvik etsin.\n"
        "- Oyuncu, takım ve NBA terimlerini doğal kullan.\n"
        "Sadece JSON dizisi döndür: [{\"title\": \"...\", \"summary\": \"...\"}].\n\n"
        + json.dumps(
            [{"title": it["title"], "summary": it["summary"], "source": it["src"]} for it in items],
            ensure_ascii=False,
        )
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    resp = requests.post(
        url,
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.45},
        },
        timeout=35,
    )
    resp.raise_for_status()
    data = resp.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    parsed = json.loads(text)
    if len(parsed) != len(items):
        raise ValueError("Gemini output length mismatch")
    print(f"News translated via Gemini ({len(parsed)} items)")
    return [
        [parsed[i]["title"].strip(), parsed[i]["summary"].strip(), items[i]["src"], items[i]["url"]]
        for i in range(len(items))
    ]


def translate_news_fallback(items):
    out = []
    methods = set()
    for it in items:
        title_tr, m1 = translate_text_tr(it["title"])
        methods.add(m1)
        time.sleep(0.2)
        summary_tr, m2 = translate_text_tr(it["summary"]) if it["summary"] else ("", "empty")
        methods.add(m2)
        time.sleep(0.2)
        teaser_tr = make_teaser_tr(summary_tr, title_tr)
        out.append([title_tr, teaser_tr, it["src"], it["url"]])
    print(f"News translated via fallback methods: {sorted(methods)}")
    return out


def fetch_news(fallback_news):
    try:
        espn_items = sorted(fetch_espn_news(limit=12), key=news_score, reverse=True)
        yahoo_items = sorted(fetch_yahoo_news(limit=12), key=news_score, reverse=True)
        print(f"News fetched: {len(espn_items)} ESPN, {len(yahoo_items)} Yahoo Sports")
        raw_items = interleave_news(espn_items, yahoo_items, total_limit=8)
        if not raw_items:
            return fallback_news
        # Haberler çevrilmeden, orijinal İngilizce olarak gösterilir
        return [[it["title"], it["summary"], it["src"], it["url"]] for it in raw_items]
    except Exception as exc:
        print(f"News fetch failed, preserving previous news: {exc}")
        return fallback_news


def fetch_fixtures(now_tr: datetime):
    """8 gün öncesinden 8 gün sonrasına fikstür; sayfa 01.00 geçişini bununla yapar."""
    url = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
    out = []
    for k in range(-8, 9):
        day = (now_tr + timedelta(days=k)).strftime("%Y%m%d")
        for ev in fetch_json(url, params={"dates": day}).get("events") or []:
            teams = [{
                "homeAway": c.get("homeAway"),
                "team": {"abbreviation": (c.get("team") or {}).get("abbreviation", "")},
                "score": c.get("score", ""),
                "linescores": [{"value": q.get("value")} for q in c.get("linescores") or []],
            } for c in ev["competitions"][0]["competitors"]]
            st_ev = ev.get("status") or {}
            st_tp = st_ev.get("type") or {}
            out.append({
                "id": str(ev.get("id") or ""),
                "date": ev["date"], "stage": event_stage(ev),
                "status": {
                    "displayClock": st_ev.get("displayClock", ""),
                    "period": st_ev.get("period", 0),
                    "type": {"state": st_tp.get("state", "pre"), "shortDetail": st_tp.get("shortDetail", "")},
                },
                "competitions": [{"competitors": teams}],
            })
    return out


def fetch_past_meetings(team_map, old):
    """Son 5 tamamlanmış sezonun maçları; geçmiş değişmediği için bir kez çekilir."""
    last = SEASON - 1  # ESPN'de 2025-26 sezonu = 2026
    seasons = list(range(last - 4, last + 1))
    keep = []
    query_years = seasons
    if old.get("sezonlar") == seasons and old.get("maclar"):
        if not old.get("local"):
            return old
        # Older seasons were already archived. Reconcile only the most recent one.
        keep = [r for r in old["maclar"] if r[0] < f"{last-1}-09-01"]
        query_years = [last]
    kod = {"GS": "GSW", "SA": "SAS", "NY": "NYK", "NO": "NOP", "UTAH": "UTA", "WSH": "WAS"}
    games, errors = {}, 0
    jobs = [(tid, s, t) for tid in team_map.values() for s in query_years for t in (2, 3, 5)]

    def worker(job):
        tid, season, stype = job
        url = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{tid}/schedule"
        try:
            return stype, fetch_json(url, params={"season": season, "seasontype": stype}, retries=2).get("events") or []
        except Exception:
            return stype, None

    with ThreadPoolExecutor(max_workers=8) as pool:
        for stype, events in pool.map(worker, jobs):
            if events is None:
                errors += 1
                continue
            for ev in events:
                try:
                    comp = ev["competitions"][0]
                    if not comp["status"]["type"].get("completed"):
                        continue
                    side = {}
                    for c in comp["competitors"]:
                        ab = c["team"]["abbreviation"]
                        score = c.get("score")
                        if isinstance(score, dict):
                            score = score.get("value")
                        side[c["homeAway"]] = (kod.get(ab, ab), int(float(score)))
                    (a, ap), (h, hp) = side["away"], side["home"]
                    if a in team_map and h in team_map:
                        games[ev["id"]] = [ev["date"][:10], a, ap, h, hp, 0 if stype == 2 else 1]
                except (KeyError, ValueError, TypeError, IndexError):
                    continue
    print(f"Geçmiş sezon maçları: {len(games)} (hatalı istek: {errors})")
    if errors or not games:
        return {}
    if keep and len(games) < len(old["maclar"]) - len(keep):
        return {}
    return {"sezonlar": seasons, "maclar": sorted(keep + list(games.values()), reverse=True)}


# Season is identified by the year in which it ends. All timestamps are UTC ms.
def season_year(dt):
    return dt.year + int(dt.month >= 9)


def in_season(raw):
    return bool(raw) and season_year(datetime.fromisoformat(raw.replace("Z", "+00:00"))) == SEASON


def verify_year(data):
    season = data.get("requestedSeason") or data.get("season") or {}
    year = season.get("year") if isinstance(season, dict) else season
    if str(year).isdigit() and int(year) >= 2000 and int(year) != SEASON:
        raise ValueError("Farklı sezondan veri")


def event_stage(ev):
    raw = ev.get("seasonType") or ev.get("season") or {}
    if isinstance(raw, dict):
        stage = raw.get("type") or raw.get("id")
        name = str(raw.get("name", "")).lower()
        if "preseason" in name:
            return 1
        if "postseason" in name or "playoff" in name:
            return 3
    else:
        stage = raw
    return to_int(stage, 2)


def check_lines(side, quarters):
    if not quarters or any(q < 0 for q in quarters) or sum(quarters) != to_int(side.get("score"), -1):
        raise ValueError("Periyot toplamı skora uymuyor")


def valid_shot(pair):
    made, attempts = pair
    return 0 <= made <= attempts and math.isfinite(attempts)


def valid_box(box, scores):
    if not isinstance(box, dict) or len(box.get("p") or []) != 2 or len(box.get("t") or []) != 2:
        return False
    try:
        for idx, line in enumerate(box["p"]):
            rows = [r.split(",") for r in line.split(";") if r]
            if (
                not rows
                or any(len(r) < 11 or int(r[2]) < 0 for r in rows)
                or sum(int(r[2]) for r in rows) != scores[idx]
            ):
                return False
            for r in rows:
                for pair in r[8:11]:
                    if not valid_shot(list(map(int, pair.split("/")))):
                        return False
            if len(box["t"][idx].split(",")) < 3:
                return False
            for pair in box["t"][idx].split(",")[:3]:
                if not valid_shot(list(map(int, pair.split("/")))):
                    return False
        return True
    except (ValueError, IndexError, TypeError, AttributeError):
        return False


def mark(data, name, ok, stamp):
    row = data.setdefault("updates", {}).setdefault(name, {})
    row.update(checkedAt=stamp, failed=not ok)
    if ok:
        row["okAt"] = stamp
    else:
        print(f"::warning::{name} güncellenemedi. Varsa önceki kayıt korundu.")


def checked(data, name, stamp, read, validate=bool):
    try:
        value = read()
        if validate(value):
            mark(data, name, True, stamp)
            return value
    except Exception as exc:
        print(f"{name}: {type(exc).__name__} {str(exc)[:140]}")
    mark(data, name, False, stamp)
    return None


def write_json(path, payload):
    path = Path(path)
    temp = path.with_suffix(".json.tmp")
    with temp.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        f.write("\n")
    os.replace(temp, path)


def prepare_data(old, now):
    global SEASON, SHOOTING
    SEASON = season_year(now)
    SHOOTING = []
    _BOARDS.clear()
    data = deepcopy(old)
    # Legacy installations have no seasonYear. Use the snapshot's date, not today's date.
    prior = old.get("seasonYear")
    if not prior and old.get("u"):
        prior = season_year(datetime.fromtimestamp(old["u"] / 1000, TR_TZ))
    if prior and prior > SEASON:
        raise ValueError("Sistem tarihi kayıtlı sezondan önce")
    if prior and prior < SEASON:
        path = Path("seasons") / f"{prior-1}-{prior}.json"
        path.parent.mkdir(exist_ok=True)
        if not path.exists():
            write_json(path, old)
        elif json.loads(path.read_text(encoding="utf-8")) != old:
            raise RuntimeError("Sezon arşivi zaten mevcut ve farklı. Eski veriler korundu.")
        data = {
            k: data[k]
            for k in ("gecmis", "news", "bio", "ages", "born", "coaches", "jerseys")
            if k in data
        }
        # Keep local regular season and playoff results visible until the 5-year archive is refreshed.
        archive = data.setdefault("gecmis", {"sezonlar": [], "maclar": []})
        if prior not in archive["sezonlar"]:
            games = [r[:6] for r in old.get("postseason", [])]
            for code, rows in old.get("teamHist", {}).items():
                for date, opp, home, x, y, _, eid, *_ in rows:
                    if home:
                        continue
                    box = old.get("boxes", {}).get(str(eid), {})
                    tip = box.get("tip")
                    if tip:
                        iso = (
                            datetime.fromisoformat(tip.replace("Z", "+00:00"))
                            .astimezone(ZoneInfo("America/New_York"))
                            .date()
                            .isoformat()
                        )
                    else:
                        day, month = date.split()[:2]
                        mo = AY_SHORT.index(month) + 1
                        iso = f"{prior-int(mo>=9):04d}-{mo:02d}-{int(day):02d}"
                    games.append([iso, code, x, opp, y, 0])
            archive["sezonlar"] = (archive["sezonlar"] + [prior])[-5:]
            archive["maclar"] = sorted(
                [r for r in games + archive["maclar"] if r[0] >= f"{prior-5}-09-01"], reverse=True
            )
            archive["local"] = True
    defaults = dict(
        prev=[],
        det=[],
        next="",
        nextDay="",
        trTv={},
        standings={"east": [], "west": []},
        injuries={"daily": [], "stars": []},
        leaders={"off": {}, "def": {}},
        teamHist={},
        rosters={},
        boxes={},
        bio={},
        ages={},
        born={},
        jerseys={},
        coaches={},
        playerHist={},
        news=[],
        gecmis={"sezonlar": [], "maclar": []},
        shooting=[],
        fikstur=[],
        postseason=[],
        preseason=[],
        refreshState={},
        updates={},
    )
    for k, v in defaults.items():
        data.setdefault(k, v)
    data["seasonYear"] = SEASON
    return data


def clean_news():
    out, names, urls = [], set(), set()
    for row in fetch_news([]):
        title, summary, source, url = row
        k = " ".join(title.casefold().split())
        link = url.split("?")[0]
        if k and link.startswith("https://") and k not in names and link not in urls:
            names.add(k)
            urls.add(link)
            out.append(row)
    return out


def standings_ok(st):
    return (
        all(len(st.get(c, [])) == 15 for c in ("east", "west"))
        and {r[0] for c in ("east", "west") for r in st[c]} == set(ALL_TEAMS)
        and all(min(r[1:3]) >= 0 for c in ("east", "west") for r in st[c])
    )


def comparison_rates(p):
    # Turnovers, shooting percentages and attempts per game. None means no shot.
    totals = p.get("shot_totals")
    fga, tpa = (totals[1], totals[3]) if totals else (p.get("fga"), p.get("tpa"))
    return [p.get("tov"), p.get("fgpct") if fga else None,
            p.get("tppct") if tpa else None, p.get("fga"), p.get("tpa")]


def previous_regular_players(year):
    url = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/statistics/byathlete"
    players = {}
    count = None
    for page in range(1, 13):
        raw = fetch_json(url, params={
            "region": "us", "lang": "en", "contentorigin": "espn", "season": year,
            "seasontype": 2, "isqualified": "false", "page": page, "limit": 100,
            "sort": "offensive.avgPoints:desc",
        }, retries=2)
        requested = raw.get("requestedSeason") or {}
        pagination = raw.get("pagination") or {}
        if (to_int(requested.get("year")) != year
                or to_int((requested.get("type") or {}).get("type")) != 2
                or to_int(pagination.get("page")) != page):
            raise ValueError("Önceki normal sezon doğrulanamadı")
        count = to_int(pagination.get("count"))
        for p in parse_byathlete_page(raw):
            values = [p[k] for k in ("gp", "min", "pts", "reb", "ast", "stl", "blk")] + comparison_rates(p)
            if any(x is not None and (x < 0 or not math.isfinite(x)) for x in values):
                raise ValueError("Geçersiz oyuncu değeri")
            players[p["pid"]] = values
        if page >= to_int(pagination.get("pages")):
            break
    if not count or len(players) < max(350, count * .98) or not any(v[2] > 15 for v in players.values()):
        raise ValueError("Önceki sezon oyuncu listesi eksik")
    return players


def refresh_comparison(data, stamp, manual):
    # The completed season is immutable. Retry failures independently of today's updates.
    year = SEASON - 1
    previous = data.get("previousSeason") or {}
    if previous.get("year") != year:
        previous = data["previousSeason"] = {"year": year}
    if previous.get("teams") and previous.get("players"):
        return
    state = data["refreshState"]
    if not manual and stamp < state.get("compareRetry", 0):
        return
    if not previous.get("teams"):
        teams = checked(data, "comparisonTeams", stamp, lambda: fetch_standings(year=year),
                        lambda t: standings_ok(t) and all(
                            r[1] + r[2] > 0 and r[7] and r[8] for side in t.values() for r in side))
        if teams:
            previous["teams"] = {r[0]: [r[1], r[2], r[7], r[8]]
                                 for side in teams.values() for r in side}
    if not previous.get("players"):
        players = checked(data, "comparisonPlayers", stamp, lambda: previous_regular_players(year))
        if players:
            previous["players"] = players
    if previous.get("teams") and previous.get("players"):
        state.pop("compareRetry", None)
    else:
        state["compareRetry"] = stamp + 4 * 3600000


def season_stats(data, stamp):
    global SHOOTING
    SHOOTING = []

    def total_games(table):
        return sum(r[1] + r[2] for region in ("east", "west") for r in table.get(region, []))

    st = checked(
        data,
        "standings",
        stamp,
        lambda: fetch_standings(),
        lambda table: standings_ok(table) and total_games(table) >= total_games(data["standings"]),
    )
    if st:
        data["standings"] = st

    def stats_ok(result):
        leaders, players = result
        old_count = data["refreshState"].get("playerCount", len(data["shooting"]))
        return (
            players
            and len(players) >= max(10, old_count * 0.75)
            and leaders
            and all(
                len(leaders[side][k]) == 5
                for side, keys in (("off", ("pts", "ast", "tpm")), ("def", ("reb", "blk", "stl")))
                for k in keys
            )
            and all(
                0 < p["gp"] <= 100
                and all(
                    math.isfinite(p[k]) and p[k] >= 0
                    for k in ("pts", "ast", "reb", "stl", "blk", "min", "tpm")
                )
                for p in players.values()
            )
        )

    result = checked(
        data, "leaders", stamp, lambda: fetch_leaders_and_player_stats(data["bio"], {}), stats_ok
    )
    if not result:
        mark(data, "shooting", False, stamp)
        return {}
    data["leaders"], players = result
    data["playerRates"] = {pid: comparison_rates(row) for pid, row in players.items()}
    data["refreshState"]["playerCount"] = len(players)
    rows = checked(
        data,
        "shooting",
        stamp,
        lambda: SHOOTING,
        lambda a: bool(a)
        and len(a) >= len(data["shooting"]) * 0.75
        and all(valid_shot(r[4:6]) and valid_shot(r[6:8]) for r in a),
    )
    if rows:
        data["shooting"] = rows
    for roster in data["rosters"].values():
        for row in roster:
            p = players.get(str(row[0]))
            if p:
                row[3:10] = [p["gp"]] + [
                    f"{p[k]:.1f}" for k in ("min", "pts", "reb", "ast", "stl", "blk")
                ]
    return players


def validate_calendar(games):
    for ev in games:
        if (
            not ev.get("id")
            or not ev.get("date")
            or not datetime.fromisoformat(ev["date"].replace("Z", "+00:00")).tzinfo
        ):
            return False
        teams = ev["competitions"][0]["competitors"]
        if (
            len(teams) != 2
            or {c.get("homeAway") for c in teams} != {"away", "home"}
            or not all(c["team"]["abbreviation"] for c in teams)
        ):
            return False
        if ev["status"]["type"]["state"] == "post":
            scores = [to_int(c["score"]) for c in teams]
            if min(scores) <= 0 or scores[0] == scores[1]:
                return False
            for side in teams:
                if side["linescores"]:
                    check_lines(side, [int(q["value"]) for q in side["linescores"]])
    return True


def recent_finals(now):
    day = now.astimezone(ZoneInfo("America/New_York")).date()
    result = set()
    for date in (day - timedelta(days=1), day):
        board = fetch_json(
            "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard",
            params={"dates": date.strftime("%Y%m%d")},
            retries=2,
        )
        for ev in board["events"]:
            st = ev["status"]["type"]
            if (
                ev.get("id")
                and st.get("state") == "post"
                and in_season(ev["date"])
            ):
                result.add(str(ev["id"]))
    return result


def refresh_injuries(data, now, stamp, upcoming, players):
    stats = {
        r[0]: dict(zip(("pts", "reb", "ast"), map(to_float, r[5:8])))
        for rows in data["rosters"].values()
        for r in rows
        if r[0]
    }
    stats.update(players)
    result = checked(
        data,
        "injuries",
        stamp,
        lambda: fetch_injuries(now, data["prev"], upcoming, data["bio"], stats, {}),
        lambda x: isinstance(x[0], dict)
        and isinstance(x[1], dict)
        and (bool(x[1]) or not (data["injuries"]["daily"] or data["injuries"]["stars"])),
    )
    if result is None:
        return None
    data["injuries"], teams = result
    for code, rows in data["rosters"].items():
        report = {r[0]: [r[4], r[3], r[5]] for r in teams.get(code, []) if r[0]}
        for r in rows:
            r[10:13] = report.get(r[0], ["", "", ""])
    return teams


def history_ok(hist, old):
    if set(hist) != set(ALL_TEAMS):
        return False
    for code, rows in hist.items():
        if any(
            r[1] not in ALL_TEAMS or r[1] == code or min(r[3], r[4]) <= 0 or r[3] == r[4] for r in rows
        ):
            return False
        ids = {str(r[6]) for r in rows if r[6]}
        if len(ids) != len(rows) or not ids.issuperset(str(r[6]) for r in old.get(code, []) if r[6]):
            return False
    return True


def refresh_results(data, now, stamp, depth, names, teams, roster, cached=None):
    # A delayed box score must not hold up other games from the same night.
    ready = []
    def validate(result):
        games, details = result
        for g, det in zip(games, details):
            if (len(g[2]) == len(g[3]) >= 4 and valid_box(det, [sum(g[2]), sum(g[3])])
                    and det.get("s") and in_season(det.get("tip"))):
                ready.append((g, det))
        return bool(ready) and len(ready) == len(games) == len(details)

    complete = checked(
        data, "scores", stamp,
        lambda: fetch_prev_games(now, data["bio"], depth, names, teams, roster, cached),
        validate,
    )
    result = None
    if ready:
        games, details = map(list, zip(*ready))
        result = (games, details)
        if not complete:
            # Keep good entries for the same NBA night during a failed recheck.
            def night(det):
                return datetime.fromisoformat(det["tip"].replace("Z", "+00:00")).astimezone(
                    ZoneInfo("America/New_York")).date()
            known = {d["id"] for d in details}
            for g, det in zip(data["prev"], data["det"]):
                if (det and det.get("tip") and det.get("id") not in known
                        and night(det) == night(details[0])):
                    games.append(g)
                    details.append(det)
        data["prev"], data["det"] = result
    # Playoff and preseason results never enter regular-season averages.
    for stage, key in ((1, "preseason"), (3, "postseason"), (5, "postseason")):
        ledger = {r[6]: r for r in data[key]}
        for ev in data["fikstur"]:
            if (
                ev.get("stage") != stage
                or ev["status"]["type"]["state"] != "post"
                or not in_season(ev["date"])
            ):
                continue
            sides = {c["homeAway"]: c for c in ev["competitions"][0]["competitors"]}
            a, h = sides["away"], sides["home"]
            code = lambda c: norm_abbr(c["team"]["abbreviation"])
            if code(a) not in ALL_TEAMS or code(h) not in ALL_TEAMS:
                continue
            day = (
                datetime.fromisoformat(ev["date"].replace("Z", "+00:00"))
                .astimezone(ZoneInfo("America/New_York"))
                .date()
                .isoformat()
            )
            ledger[ev["id"]] = [
                day,
                code(a),
                to_int(a["score"]),
                code(h),
                to_int(h["score"]),
                int(stage != 1),
                ev["id"],
            ]
        data[key] = sorted(ledger.values(), reverse=True)
    if result:
        for g, det in zip(*result):
            data["boxes"][det["id"]] = {
                **det,
                "a": g[0],
                "h": g[1],
                "aq": g[2],
                "hq": g[3],
                "d": fmt_short_date_tr(det["tip"]),
            }
            if det["stage"] == 2:
                dt = datetime.fromisoformat(det["tip"].replace("Z", "+00:00")).astimezone(TR_TZ)
                data["playerHist"] = update_player_history(data["playerHist"], [g], [det], dt)


def expected_games(data):
    games = {
        str(r[6]): (code, r[1], r[3], r[4])
        for code, rows in data["teamHist"].items()
        for r in rows
        if r[6] and not r[2]
    }
    for key in ("postseason", "preseason"):
        for row in data[key]:
            games[str(row[6])] = (row[1], row[3], row[2], row[4])
    return games


def matches_final(box, expected):
    try:
        a, h, x, y = expected
        return (
            box["a"] == a
            and box["h"] == h
            and len(box["aq"]) == len(box["hq"]) >= 4
            and sum(box["aq"]) == x
            and sum(box["hq"]) == y
            and valid_box(box, [x, y])
        )
    except (TypeError, KeyError, ValueError):
        return False


def repair_cached_boxes(data):
    # Older versions sometimes kept the halftime box after the final whistle.
    # Match legacy details only when the teams, quarters and final scores all agree.
    games = expected_games(data)
    for eid, expected in games.items():
        box = data["boxes"].get(eid)
        if not box or matches_final(box, expected):
            continue
        data["boxes"].pop(eid, None)
        event = next((ev for ev in data["fikstur"] if str(ev.get("id")) == eid), None)
        for g, det in zip(data["prev"], data["det"]):
            if not det or (g[0], g[1]) != expected[:2]:
                continue
            if det.get("id"):
                if str(det["id"]) != eid:
                    continue
            elif event and event["status"]["type"]["state"] == "post":
                lines = {
                    s["homeAway"]: [to_int(q["value"]) for q in s.get("linescores", [])]
                    for s in event["competitions"][0]["competitors"]
                }
                if lines.get("away") != g[2] or lines.get("home") != g[3]:
                    continue
            else:
                continue
            tip = det.get("tip") or (event or {}).get("date")
            candidate = {
                **det,
                "id": eid,
                "tip": tip,
                "a": g[0],
                "h": g[1],
                "aq": g[2],
                "hq": g[3],
                "d": fmt_short_date_tr(tip) if tip else box.get("d", ""),
            }
            if matches_final(candidate, expected):
                data["boxes"][eid] = candidate
                print("Maç ayrıntıları mevcut sonuçtan onarıldı:", eid)
                break
        if eid not in data["boxes"]:
            print("Eksik maç ayrıntıları yeniden alınacak:", eid)


def refill_boxes(data, stamp, depth, names):
    hist = dict(data["teamHist"])
    hist["extra"] = [r for k in ("postseason", "preseason") for r in data[k]]
    expected = expected_games(data)
    try:
        repair_cached_boxes(data)
        fetched = fetch_season_boxes(hist, data["boxes"], data["bio"], depth, names)
        for eid, b in fetched.items():
            if eid not in data["boxes"] and eid in expected and matches_final(b, expected[eid]):
                data["boxes"][eid] = b
        mark(data, "boxes", set(expected).issubset(data["boxes"]), stamp)
    except Exception as exc:
        print(f"Box score: {exc}")
        mark(data, "boxes", False, stamp)


# A single Git commit publishes the index and its two referenced snapshots.
# Revisions depend only on their contents, never on the time of a bot run.
PARTS = {"boxes": "nba-boxes.json", "gecmis": "nba-history.json"}


def part_payload(key, value, season):
    if key == "boxes":
        if not isinstance(value, dict):
            raise ValueError("Geçersiz maç arşivi")
        count = len(value)
    else:
        if not isinstance(value.get("maclar"), list) or not isinstance(value.get("sezonlar"), list):
            raise ValueError("Geçersiz rekabet arşivi")
        count = len(value["maclar"])
    content = {"seasonYear": season, key: value}
    raw = json.dumps(content, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    rev = hashlib.sha256(raw).hexdigest()[:24]
    metadata = {"rev": rev, "count": count}
    return metadata, {**content, **metadata}


def load_snapshot(path):
    if not path.exists():
        if any(Path(f).exists() for f in PARTS.values()):
            raise RuntimeError("Ana veri dosyası eksik. Arşivlerin üzerine yazılmadı.")
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if "parts" not in data:
        # Installation over the original single-file layout.
        return data
    refs = data.pop("parts")
    for key, name in PARTS.items():
        stored = json.loads(Path(name).read_text(encoding="utf-8"))
        info, expected = part_payload(key, stored[key], data["seasonYear"])
        if info != refs.get(key) or expected != stored:
            raise RuntimeError(f"{name} eksik veya sürümü uyuşmuyor. Kayıt korunuyor.")
        data[key] = stored[key]
    return data


def save_snapshot(path, data):
    main = dict(data)
    refs = main["parts"] = {}
    changes = {}
    for key, name in PARTS.items():
        refs[key], payload = part_payload(key, main.pop(key), main["seasonYear"])
        target = Path(name)
        if not target.exists() or json.loads(target.read_text(encoding="utf-8")) != payload:
            changes[target] = payload
    # Finish and validate all serializations before replacing the first file.
    changes[path] = main
    staged = {}
    try:
        for target, payload in changes.items():
            temp = target.with_suffix(".staged.json")
            staged[target] = temp
            write_json(temp, payload)
        for target, temp in staged.items():
            os.replace(temp, target)
    finally:
        for temp in staged.values():
            temp.unlink(missing_ok=True)


# Match the official @thegametimehighlights uploads by NBA date AND both teams.
GAMETIME_ID = "UC0LrZO9wORIqn_aRJtKdgfA"
GAMETIME_FEED = "https://www.youtube.com/feeds/videos.xml?channel_id=" + GAMETIME_ID
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
HIGHLIGHT_TITLE = re.compile(
    r"(.+?)\s+vs\.?\s+(.+?)\s+full game highlights\s*[-–—|:]\s*"
    r"([a-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})(?:\s*\|.*)?", re.I
)
MONTHS_EN = "january february march april may june july august september october november december".split()


def gametime_uploads(xml):
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
    root = ET.fromstring(xml)
    if root.findtext("a:author/a:uri", "", ns).rstrip("/") != "https://www.youtube.com/channel/" + GAMETIME_ID:
        raise ValueError("Beklenmeyen YouTube kanalı")
    found = {}
    for entry in root.findall("a:entry", ns):
        if entry.findtext("yt:channelId", "", ns) != GAMETIME_ID:
            continue
        video = entry.findtext("yt:videoId", "", ns)
        title = " ".join(entry.findtext("a:title", "", ns).lower().split())
        match = HIGHLIGHT_TITLE.fullmatch(title)
        if not match or not VIDEO_ID.fullmatch(video):
            continue
        left, right, month, day, year = match.groups()
        a, b = TEAM_NAME_TO_CODE.get(left), TEAM_NAME_TO_CODE.get(right)
        if not a or not b or a == b:
            continue
        try:
            date = datetime(int(year), MONTHS_EN.index(month) + 1, int(day)).date()
        except ValueError:
            continue
        found.setdefault((date.isoformat(), *sorted((a, b))), video)
    return found


def highlight_rank(box):
    aq, hq = box["aq"], box["hq"]
    if len(aq) != len(hq) or len(aq) < 4 or sum(aq) == sum(hq):
        return 0
    edge = sum(aq) - sum(hq)
    margin, sign = abs(edge), 1 if edge > 0 else -1
    score = (100 if len(aq) > 4 else 0) + (90 - margin * 6 if margin <= 5 else 0)
    # Count a comeback only from a checked sequence or an actual quarter break.
    gap = max(sign * (sum(hq[:q]) - sum(aq[:q])) for q in range(1, len(aq)))
    rows = box.get("flow") or []
    if rows:
        away = home = 0
        peak = 0
        for row in rows:
            x, y, n = row[2:5]
            if x < away or y < home or (x > away and y > home) or x-away+y-home != n or n not in (0,1,2,3):
                break
            peak = max(peak, sign * (y - x))
            away, home = x, y
        else:
            if (away, home) == (sum(aq), sum(hq)):
                gap = max(gap, peak)
    if gap >= 15:
        score += 60 + gap
    performance = 0
    for side in box.get("p") or []:
        for line in side.split(";"):
            try:
                pts, reb, ast, stl, blk = map(int, line.split(",")[2:7])
            except ValueError:
                continue
            if sum(n >= 10 for n in (pts, reb, ast, stl, blk)) >= 3:
                performance = max(performance, 40)
            if pts >= 40 or reb >= 20 or ast >= 15 or stl >= 6 or blk >= 7:
                performance = max(performance, 45 + max(0, pts - 40))
    return score + performance


def refresh_highlights(data, now):
    # Keep recent uploads while waiting for final boxes. Never store arbitrary video URLs.
    response = requests.get(GAMETIME_FEED, headers=RSS_HEADERS, timeout=(4, 9))
    response.raise_for_status()
    uploads = gametime_uploads(response.content)
    if not uploads:
        raise ValueError("Eşleştirilebilir kanal kaydı yok")
    eastern = ZoneInfo("America/New_York")
    today = now.astimezone(eastern).date()
    start = (today - timedelta(days=5)).isoformat()
    state = data["refreshState"]
    recent = {k: v for k, v in state.get("gametime", {}).items() if k[:10] >= start}
    for key, video in uploads.items():
        if start <= key[0] <= today.isoformat():
            recent["/".join(key)] = video
    # All matching uploads are playable. Only recommendations are capped.
    selected = dict(data.get("highlights", {}))
    nights = {}
    for eid, box in data["boxes"].items():
        if not box or not box.get("tip"):
            continue
        day = datetime.fromisoformat(box["tip"].replace("Z", "+00:00")).astimezone(eastern).date().isoformat()
        if day < start:
            continue
        a, h = box["a"], box["h"]
        key = "/".join([day, *sorted((a, h))])
        video = recent.get(key)
        if video and VIDEO_ID.fullmatch(video):
            selected[str(eid)] = [video, a, h, False]
            rank = highlight_rank(box)
            if rank:
                nights.setdefault(day, []).append((rank, str(eid)))
    for games in nights.values():
        for _, eid in sorted(games, reverse=True)[:3]:
            selected[eid][3] = True
    data["highlights"] = selected
    state["gametime"] = recent
    return True


def main():
    path = Path("nba-data.json")
    old = load_snapshot(path)
    now = datetime.now(TR_TZ)
    stamp = int(now.timestamp() * 1000)
    data = prepare_data(old, now)
    if not old.get("seasonYear"):
        repair_cached_boxes(data)
    mode = os.getenv("NBA_UPDATE_MODE", "manual")
    state = data["refreshState"]
    # Cron is only a wake-up signal. Successful section timestamps are milliseconds.
    manual = mode == "manual"
    def stale(key, minutes):
        row = data["updates"].get(key, {})
        last = row.get("okAt") or 0
        return manual or row.get("failed") or last > stamp or stamp - last >= minutes * 60000

    refresh_comparison(data, stamp, manual)
    if stale("news", 240):
        news = checked(data, "news", stamp, clean_news)
        if news:
            data["news"] = news

    finals = checked(data, "finals", stamp, lambda: recent_finals(now), lambda x: isinstance(x, set))
    ids = finals or set()
    new = sorted(ids.difference(state.get("finals", [])))
    missing = ids.difference(data["boxes"])
    recheck = state.get("recheckAt") and now.timestamp() >= state["recheckAt"]
    calendar_done = {str(e["id"]) for e in data["fikstur"] if e["status"]["type"]["state"] == "post"}
    fixtures_due = stale("fixtures", 360) or bool(ids - calendar_done)
    roster_due = not data["rosters"] or stale("rosters", 360)
    scores_due = bool(new or missing or recheck or stale("scores", 360))
    history_due = bool(new or missing or recheck or stale("history", 360))
    stats_due = bool(new or recheck or roster_due or any(
        stale(k, 360) for k in ("leaders", "standings", "shooting")))
    print("Yeni finaller:", len(new), "Eksik kutu:", len(missing),
          "Sonuçlar:", scores_due, "Fikstür:", fixtures_due, "İstatistik:", stats_due)

    roster, depth, names, starters = {}, {}, {}, {}
    upcoming = [s.split() for s in data["next"].split(",") if len(s.split()) == 3]
    archive_due = stale("archive", 1440)
    if roster_due or history_due or archive_due:
        team_map = {k: v for k, v in fetch_espn_team_map().items() if k in ALL_TEAMS}
    if roster_due:
        depth, names, starters = fetch_depth_positions(team_map)
        result = checked(
            data,
            "rosters",
            stamp,
            lambda: fetch_rosters_bio(team_map, depth, names, data["bio"], data["coaches"]),
            lambda x: set(x[1]) == set(ALL_TEAMS)
            and all(
                len(rows) >= max(8, 0.7 * len(data["rosters"].get(c, []))) for c, rows in x[1].items()
            ),
        )
        if result:
            data["bio"], roster = result
            data["ages"].update(AGES)
            data["born"].update(BORN)
            data["jerseys"].update(JERSEYS)
            data["coaches"].update(COACHES)
    if fixtures_due:
        fixtures = checked(
            data,
            "fixtures",
            stamp,
            lambda: fetch_fixtures(now),
            lambda a: validate_calendar(a)
            and (
                a
                or not data["fikstur"]
                or all(
                    e["date"][:10] < (now - timedelta(days=8)).date().isoformat()
                    for e in data["fikstur"]
                )
            ),
        )
        if fixtures is not None:
            data["fikstur"] = fixtures
    if fixtures_due or stale("next", 360):
        nxt = checked(data, "next", stamp, lambda: fetch_next_games(now))
        if nxt:
            data["nextDay"], data["next"], upcoming = nxt

    if stale("tv", 360):
        def broadcasts():
            games = list(upcoming)
            for ev in data["fikstur"]:
                tip = datetime.fromisoformat(ev["date"].replace("Z", "+00:00"))
                if now <= tip <= now + timedelta(days=3):
                    sides = {
                        c["homeAway"]: norm_abbr(c["team"]["abbreviation"])
                        for c in ev["competitions"][0]["competitors"]
                    }
                    games.append((tip, sides["away"], sides["home"]))
            return fetch_tr_broadcasts(games)

        tv = checked(data, "tv", stamp, broadcasts, lambda x: isinstance(x, dict))
        if tv is not None:
            data["trTv"] = tv

    players = {}
    if stats_due:
        players = season_stats(data, stamp)
        if players and all(not data["updates"][key]["failed"] for key in ("shooting", "standings")):
            state["finals"] = (state.get("finals", []) + new)[-150:]
            if new or recheck:
                state["recheckAt"] = int(now.timestamp()) + 3600 if new else None
    teams = refresh_injuries(data, now, stamp, upcoming, players) if stale("injuries", 30) else None
    if teams is None:
        teams = {code: [(r[0], r[1], r[2], r[11], r[10], r[12]) for r in rows if r[10]]
                 for code, rows in data["rosters"].items()}
    if roster_due:
        if roster and (players or not data["rosters"]):
            data["rosters"] = build_team_rosters(roster, players, teams, starters)
        elif roster:
            mark(data, "rosters", False, stamp)
            if old.get("updates", {}).get("rosters", {}).get("okAt"):
                data["updates"]["rosters"]["okAt"] = old["updates"]["rosters"].get("okAt")
            else:
                data["updates"]["rosters"].pop("okAt", None)
    if scores_due:
        if not roster:
            roster = {code: [r[:3] for r in rows] for code, rows in data["rosters"].items()}
        cache = None if manual or recheck or (not missing and stale("scores", 360)) else data["boxes"]
        refresh_results(data, now, stamp, depth, names, teams, roster, cache)
    if history_due:
        hist = checked(
            data,
            "history",
            stamp,
            lambda: fetch_team_histories(team_map),
            lambda h: history_ok(h, data["teamHist"]),
        )
        if hist is not None:
            data["teamHist"] = hist
    if history_due or scores_due or stale("boxes", 360):
        refill_boxes(data, stamp, depth, names)
        if ids.difference(data["boxes"]):
            mark(data, "boxes", False, stamp)
    if archive_due:
        years = list(range(SEASON - 5, SEASON))
        if data["gecmis"].get("sezonlar") != years or data["gecmis"].get("local"):
            if mode == "manual" or stamp >= state.get("archiveRetry", 0):
                archive = checked(
                    data,
                    "archive",
                    stamp,
                    lambda: fetch_past_meetings(team_map, data["gecmis"]),
                    lambda a: a.get("sezonlar") == years
                    and len(a["maclar"]) >= 0.8 * len(data["gecmis"].get("maclar", []))
                    and bool(a["maclar"]),
                )
                if archive:
                    data["gecmis"] = archive
                    state.pop("archiveRetry", None)
                else:
                    state["archiveRetry"] = stamp + 86400000
        elif data["gecmis"].get("maclar"):
            mark(data, "archive", True, stamp)
    if (not old or old.get("seasonYear", SEASON) != SEASON) and not (data["rosters"] or data["fikstur"]):
        raise RuntimeError("İlk çalışmada yeterli veri alınamadı")
    checked(data, "highlights", stamp, lambda: refresh_highlights(data, now))
    data.update(u=stamp, when=fmt_tr_full(now))
    save_snapshot(path, data)
    print("Başarısız kontroller:", [k for k, v in data["updates"].items() if v.get("failed")])


if __name__ == "__main__":
    main()
