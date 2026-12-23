import html
import json
import os
import re
import time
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
    "Accept-Language": "en-US,en;q=0.9",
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

# Verified ESPN numeric team IDs (also refreshed dynamically via /teams endpoint)
DEFAULT_ESPN_TIDS = {
    "ATL": "1", "BOS": "2", "NOP": "3", "CHI": "4", "CLE": "5",
    "DAL": "6", "DEN": "7", "DET": "8", "GSW": "9", "HOU": "10",
    "IND": "11", "LAC": "12", "LAL": "13", "MIA": "14", "MIL": "15",
    "MIN": "16", "BKN": "17", "NYK": "18", "ORL": "19", "PHI": "20",
    "PHX": "21", "POR": "22", "SAC": "23", "SAS": "24", "OKC": "25",
    "UTA": "26", "WAS": "27", "TOR": "28", "MEM": "29", "CHA": "30",
}

ALL_TEAMS = sorted(DEFAULT_ESPN_TIDS.keys())


def norm_abbr(abbr: str) -> str:
    code = (abbr or "").upper().strip()
    return ESPN_TO_TN.get(code, code)


def fmt_tr_full(dt: datetime) -> str:
    return f"{dt.day} {AY[dt.month - 1]} {dt.year} {GUN[dt.weekday()]}"


def fmt_tr_day(dt: datetime) -> str:
    return f"{dt.day} {AY[dt.month - 1]} {GUN[dt.weekday()]}"


def fmt_short_date_tr(iso_str: str) -> str:
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00")).astimezone(TR_TZ)
        return f"{dt.day} {AY_SHORT[dt.month - 1]}"
    except Exception:
        return ""


def fetch_json(url: str, params=None, retries: int = 3):
    last_err = None
    for attempt in range(retries):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=25)
            r.raise_for_status()
            return r.json()
        except Exception as exc:
            last_err = exc
            if attempt < retries - 1:
                time.sleep(2 * (attempt + 1))
    raise last_err


def parse_pair(val: str):
    """'10-26' or '10/26' -> (10, 26)"""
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
    if h > 40:  # inches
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


def fetch_espn_team_map():
    tmap = dict(DEFAULT_ESPN_TIDS)
    try:
        data = fetch_json("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams", params={"limit": 50}, retries=2)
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


POS5 = ("PG", "SG", "SF", "PF", "C")
ROSTER_NAMES = {}


def fetch_depth_positions(team_map):
    """ESPN derinlik şeması -> {oyuncu_id: PG/SG/SF/PF/C}. En üst sıradaki yeri esas alınır."""
    now = datetime.now(TR_TZ)
    season = now.year + 1 if now.month >= 9 else now.year
    best, ok = {}, 0
    for code, tid in team_map.items():
        urls = (
            f"https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/seasons/{season}/teams/{tid}/depthcharts",
            f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{tid}/depthcharts",
        )
        for url in urls:
            found = False
            try:
                data = fetch_json(url, retries=2)
                for chart in data.get("items") or data.get("depthchart") or []:
                    for key, slot in (chart.get("positions") or {}).items():
                        pos = key.upper()
                        if pos not in POS5:
                            continue
                        for i, entry in enumerate(slot.get("athletes") or []):
                            ath = entry.get("athlete") or entry
                            m = re.search(r"athletes/(\d+)", str(ath.get("$ref", "")))
                            pid = str(ath.get("id") or (m.group(1) if m else ""))
                            if not pid:
                                continue
                            cand = (to_int(entry.get("rank"), i + 1), POS5.index(pos), pos)
                            best[pid] = min(best.get(pid, cand), cand)
                            found = True
            except Exception as exc:
                print(f"Depth chart skipped ({code}): {exc}")
            if found:
                ok += 1
                break
    print(f"Depth charts: {ok}/30 teams, {len(best)} players")
    return {pid: v[2] for pid, v in best.items()}


def apply_positions(payload, depth, old_bio):
    """Tüm pozisyonları 5'li sisteme çevirir; çözülemeyenleri raporlar."""
    bio = payload.get("bio") or {}
    missing = []
    for pid, info in bio.items():
        raw = info[0]
        prev = ((old_bio or {}).get(pid) or [""])[0]
        final = depth.get(pid) or (prev if prev in POS5 else "") or (raw if raw in POS5 else "")
        if not final:
            missing.append([pid, ROSTER_NAMES.get(pid, ""), info[3], raw])
        info[0] = final

    def pos_of(pid):
        return (bio.get(pid) or [""])[0] or depth.get(pid, "")

    for det in payload.get("det") or []:
        teams = []
        for block in det.get("p") or []:
            rows = []
            for row in str(block).split(";"):
                c = row.split(",")
                if len(c) >= 13:
                    c[13:14] = [pos_of(c[12])]
                rows.append(",".join(c))
            teams.append(";".join(rows))
        det["p"] = teams
    for key in ("mvp", "rookie"):
        for r in payload.get(key) or []:
            r[4] = pos_of(r[1])
    for group in (payload.get("leaders") or {}).values():
        for rows in group.values():
            for r in rows:
                r[5] = pos_of(r[1])

    payload["posMissing"] = missing
    print(f"Pozisyonu çözülemeyen oyuncu: {len(missing)}")
    for pid, name, team, raw in missing:
        print(f"  - {name or pid} ({team}), ESPN: {raw or 'boş'}")


def fetch_rosters_bio(team_map, fallback_bio=None):
    """Fetch all 30 team rosters -> compact player bio map + rookie ID set."""
    bio = dict(fallback_bio or {})
    rookie_ids = set()
    ok = 0

    def worker(item):
        code, tid = item
        url = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{tid}/roster"
        try:
            data = fetch_json(url, retries=2)
            athletes = data.get("athletes") or []
            # Some roster responses nest athletes inside position groups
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
                pos = str((a.get("position") or {}).get("abbreviation") or "").strip().upper()
                h_cm = inches_to_cm(a.get("height"), a.get("displayHeight", ""))
                w_kg = lbs_to_kg(a.get("weight"), a.get("displayWeight", ""))
                exp = (a.get("experience") or {}).get("years")
                is_rookie = (exp == 0)
                if exp is None:
                    # Secondary rookie check via draft year for current season
                    dy = (a.get("draft") or {}).get("year")
                    cur_yr = datetime.now(TR_TZ).year
                    if dy and dy == (cur_yr if datetime.now(TR_TZ).month >= 9 else cur_yr - 1):
                        is_rookie = True
                ROSTER_NAMES[pid] = a.get("displayName") or a.get("fullName") or ""
                entries.append((pid, [pos, h_cm, w_kg, code], is_rookie))
            return True, entries
        except Exception as exc:
            print(f"Roster skipped ({code}/{tid}): {exc}")
            return False, []

    with ThreadPoolExecutor(max_workers=6) as pool:
        for success, entries in pool.map(worker, list(team_map.items())):
            if success:
                ok += 1
            for pid, info, is_rk in entries:
                bio[pid] = info
                if is_rk:
                    rookie_ids.add(pid)

    print(f"Rosters fetched: {ok}/30 teams, {len(bio)} players in bio, {len(rookie_ids)} rookies")
    return bio, rookie_ids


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


def extract_players(player_block, bio_map=None):
    rows = []
    best_name = ""
    best_gmsc = -1e9
    stat_groups = (player_block or {}).get("statistics") or []
    if not stat_groups:
        return "", best_name, best_gmsc

    sg = stat_groups[0]
    labels = [str(x).upper() for x in (sg.get("labels") or sg.get("names") or [])]
    athletes = sg.get("athletes") or []

    for a in athletes:
        if a.get("didNotPlay"):
            continue
        raw_stats = a.get("stats") or []
        if not raw_stats or len(raw_stats) < 5:
            continue
        sm = {labels[i]: raw_stats[i] for i in range(min(len(labels), len(raw_stats)))}

        minutes_raw = sm.get("MIN", "0")
        minutes = to_int(minutes_raw, 0)
        if str(minutes_raw).strip() in ("", "--", "0", "0:00"):
            continue

        ath = a.get("athlete") or {}
        name = clean_name(ath.get("displayName", ""))
        if not name:
            continue

        pts = to_int(sm.get("PTS", 0))
        reb = to_int(sm.get("REB", sm.get("TREB", 0)))
        oreb = to_int(sm.get("OREB", 0)) if "OREB" in sm else int(round(reb * 0.25))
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
        if gmsc > best_gmsc:
            best_gmsc = gmsc
            best_name = name

        ath_id = str(ath.get("id") or "").strip()
        hs_href = str((ath.get("headshot") or {}).get("href") or "").strip()
        head_ref = ath_id if ath_id.isdigit() else (hs_href if hs_href.startswith("https://") else "")
        head_ref = re.sub(r"[,;]+", "", head_ref)

        pos = str((ath.get("position") or {}).get("abbreviation") or "").strip().upper()
        if not pos and bio_map and ath_id in bio_map:
            pos = str(bio_map[ath_id][0] or "").strip().upper()
        pos = re.sub(r"[,;]+", "", pos)

        row = ",".join([
            name, str(minutes), str(pts), str(reb), str(ast),
            str(stl), str(blk), str(tov), fg, tp, ft, pm, head_ref, pos,
        ])
        rows.append((minutes, pts, row))

    rows.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return ";".join(r[2] for r in rows), best_name, best_gmsc


def fetch_prev_games(now_tr: datetime, bio_map=None):
    base = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
    for days_ago in range(1, 5):
        target = (now_tr - timedelta(days=days_ago)).strftime("%Y%m%d")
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

            prev_list.append([away_code, home_code, away_q, home_q])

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

                t_away = match_by_code(bx_teams, away_code, "away")
                t_home = match_by_code(bx_teams, home_code, "home")
                p_away = match_by_code(bx_players, away_code, "away")
                p_home = match_by_code(bx_players, home_code, "home")

                ts_away = extract_team_stats_line((t_away or {}).get("statistics"))
                ts_home = extract_team_stats_line((t_home or {}).get("statistics"))
                pl_away, best_a, gm_a = extract_players(p_away, bio_map)
                pl_home, best_h, gm_h = extract_players(p_home, bio_map)

                star = best_a if gm_a >= gm_h else best_h
                if pl_away or pl_home:
                    det_list.append({
                        "s": star,
                        "t": [ts_away, ts_home],
                        "p": [pl_away, pl_home],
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
    for ahead in range(0, 5):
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
            return next_day, next_str

    return fmt_tr_day(now_tr + timedelta(days=1)), ""


def fmt_streak_tr(val: str) -> str:
    s = str(val or "").strip().upper()
    if s.startswith("W"):
        return "G" + s[1:]
    if s.startswith("L"):
        return "M" + s[1:]
    return s or "-"


def fetch_standings(fallback_standings=None):
    url = "https://site.api.espn.com/apis/v2/sports/basketball/nba/standings"
    try:
        data = fetch_json(url)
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

                parsed.append((seed_val if seed_val > 0 else 99, -wp_val, -w, l, [code, w, l, pct_str, gb_str, strk_str, l10_str]))

            parsed.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
            result[key] = [x[4] for x in parsed]

        if result["east"] or result["west"]:
            print(f"Standings fetched: {len(result['east'])} East, {len(result['west'])} West")
            return result
    except Exception as exc:
        print(f"Standings fetch failed, preserving previous standings: {exc}")
    return fallback_standings or {"east": [], "west": []}


def fetch_single_team_history(code: str, tid: str):
    """Fetch ALL completed regular-season games since season start for one team."""
    url = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{tid}/schedule"
    data = None
    for params in ({"seasontype": 2}, None):
        try:
            d = fetch_json(url, params=params, retries=2)
            if d and (d.get("events") or []):
                data = d
                break
        except Exception:
            continue

    if not data:
        return code, []

    games = []
    for ev in data.get("events") or []:
        # Skip preseason if mixed schedule returned
        st_obj = ev.get("seasonType") or {}
        if str(st_obj.get("type") or "") == "1" or "preseason" in str(st_obj.get("name") or "").lower():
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
        if not completed and not (ms > 0 and os_ > 0):
            continue
        if ms == 0 and os_ == 0:
            continue

        opp_code = norm_abbr((opp.get("team") or {}).get("abbreviation", ""))
        is_home = 1 if me.get("homeAway") == "home" else 0
        raw_dt = ev.get("date", "")
        ts = 0
        try:
            ts = int(datetime.fromisoformat(raw_dt.replace("Z", "+00:00")).timestamp())
        except Exception:
            pass
        games.append((ts, [fmt_short_date_tr(raw_dt), opp_code, is_home, ms, os_, 1 if ms > os_ else 0]))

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
            if full_season:
                hist[code] = full_season
                ok += 1

    print(f"Team histories fetched (full season): {ok}/30 teams")
    return hist


def parse_byathlete_page(data):
    """Parse ESPN statistics/byathlete JSON into a list of standardized player stat dicts."""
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
        ftm = get_num(["avgfreethrowsmade"], ["FTM"])
        fta = get_num(["avgfreethrowsattempted"], ["FTA"])
        fg_pct = get_num(["fieldgoalpct"], ["FG%"])

        out.append({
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
            "fgm": fgm,
            "fga": fga,
            "ftm": ftm,
            "fta": fta,
            "fgPct": fg_pct,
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


def fetch_leaders_and_awards(standings, bio_map, rookie_ids, existing):
    """Fetch ESPN season stats -> Offensive/Defensive Leaders + MVP Top 5 + Rookie Top 5."""
    url = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/statistics/byathlete"
    qualified_map = {}
    all_map = {}

    # 1. Fetch ALL qualified players (pages 1..6, 50/page -> ~250-300 qualified NBA players)
    for page in range(1, 7):
        try:
            d = fetch_json(
                url,
                params={
                    "region": "us",
                    "lang": "en",
                    "contentorigin": "espn",
                    "isqualified": "true",
                    "page": page,
                    "limit": 50,
                    "sort": "offensive.avgPoints:desc",
                },
                retries=2,
            )
            batch = parse_byathlete_page(d)
            if not batch:
                break
            for p in batch:
                if not p["pos"] and p["pid"] in bio_map:
                    p["pos"] = bio_map[p["pid"]][0]
                if not p["team"] and p["pid"] in bio_map:
                    p["team"] = bio_map[p["pid"]][3]
                qualified_map[p["pid"]] = p
                all_map[p["pid"]] = p
            total_pages = ((d.get("pagination") or {}).get("pages")) or 1
            if page >= total_pages:
                break
        except Exception as exc:
            print(f"Qualified leaders page {page} error: {exc}")
            break

    # 2. Fetch top non-qualified players too (captures high-impact rookies with fewer games/mins)
    for page in range(1, 5):
        try:
            d = fetch_json(
                url,
                params={
                    "region": "us",
                    "lang": "en",
                    "contentorigin": "espn",
                    "isqualified": "false",
                    "page": page,
                    "limit": 100,
                    "sort": "offensive.avgPoints:desc",
                },
                retries=2,
            )
            batch = parse_byathlete_page(d)
            if not batch:
                break
            for p in batch:
                if not p["pos"] and p["pid"] in bio_map:
                    p["pos"] = bio_map[p["pid"]][0]
                if not p["team"] and p["pid"] in bio_map:
                    p["team"] = bio_map[p["pid"]][3]
                if p["pid"] not in all_map:
                    all_map[p["pid"]] = p
            total_pages = ((d.get("pagination") or {}).get("pages")) or 1
            if page >= total_pages:
                break
        except Exception as exc:
            print(f"All-players page {page} error: {exc}")
            break

    qualified = list(qualified_map.values())
    all_players = list(all_map.values())
    print(f"Season stats fetched: {len(qualified)} qualified, {len(all_players)} total players")

    if not qualified and not all_players:
        return (
            existing.get("leaders"),
            existing.get("mvp", []),
            existing.get("rookie", []),
        )

    pool_for_leaders = qualified if len(qualified) >= 20 else all_players
    leaders = {
        "off": {
            "pts": top5_with_ties(pool_for_leaders, "pts"),
            "ast": top5_with_ties(pool_for_leaders, "ast"),
            "tpm": top5_with_ties(pool_for_leaders, "tpm"),
        },
        "def": {
            "reb": top5_with_ties(pool_for_leaders, "reb"),
            "blk": top5_with_ties(pool_for_leaders, "blk"),
            "stl": top5_with_ties(pool_for_leaders, "stl"),
        },
    }

    # Build team win% & record lookup from standings
    team_wp = {}
    team_rec = {}
    for conf_key in ("east", "west"):
        for r in (standings or {}).get(conf_key) or []:
            code, w, l = r[0], int(r[1]), int(r[2])
            team_wp[code] = (w / (w + l)) if (w + l) > 0 else 0.5
            team_rec[code] = f"{w}G-{l}M"

    max_gp = max((p["gp"] for p in all_players), default=25) or 25

    def mvp_score(p):
        impact = (
            p["pts"] * 1.0
            + p["reb"] * 0.52
            + p["ast"] * 0.78
            + p["stl"] * 1.15
            + p["blk"] * 1.05
            - p["tov"] * 0.85
            - max(0.0, p["fga"] - p["fgm"]) * 0.48
            - max(0.0, p["fta"] - p["ftm"]) * 0.35
        )
        wp = team_wp.get(p["team"], 0.45)
        avail = min(1.0, p["gp"] / max(1, max_gp * 0.88)) ** 0.45
        return impact * (0.68 + 0.56 * wp) * avail

    mvp_cands = [p for p in pool_for_leaders if p["gp"] >= max(6, int(max_gp * 0.55))]
    if len(mvp_cands) < 5:
        mvp_cands = pool_for_leaders
    mvp_sorted = sorted(mvp_cands, key=mvp_score, reverse=True)[:5]
    mvp_top5 = [
        [
            idx,
            p["pid"],
            p["name"],
            p["team"],
            p["pos"],
            f"{p['pts']:.1f}",
            f"{p['reb']:.1f}",
            f"{p['ast']:.1f}",
            team_rec.get(p["team"], ""),
        ]
        for idx, p in enumerate(mvp_sorted, 1)
    ]

    def rookie_score(p):
        impact = (
            p["pts"] * 1.05
            + p["reb"] * 0.58
            + p["ast"] * 0.82
            + p["stl"] * 1.1
            + p["blk"] * 1.0
            - p["tov"] * 0.75
            - max(0.0, p["fga"] - p["fgm"]) * 0.38
        )
        wp = team_wp.get(p["team"], 0.45)
        avail = min(1.0, p["gp"] / max(1, max_gp * 0.75)) ** 0.5
        return impact * (0.86 + 0.24 * wp) * avail

    rk_cands = [
        p for p in all_players
        if p["pid"] in rookie_ids and p["gp"] >= max(4, int(max_gp * 0.35))
    ]
    if len(rk_cands) < 5:
        rk_cands = [p for p in all_players if p["pid"] in rookie_ids]
    rk_sorted = sorted(rk_cands, key=rookie_score, reverse=True)[:5]
    rookie_top5 = [
        [
            idx,
            p["pid"],
            p["name"],
            p["team"],
            p["pos"],
            f"{p['pts']:.1f}",
            f"{p['reb']:.1f}",
            f"{p['ast']:.1f}",
            f"{p['gp']} maç",
        ]
        for idx, p in enumerate(rk_sorted, 1)
    ]

    print(
        f"Leaders & awards ready: MVP #1={mvp_top5[0][2] if mvp_top5 else '-'}, "
        f"Rookie #1={rookie_top5[0][2] if rookie_top5 else '-'}"
    )
    return leaders, mvp_top5, rookie_top5


def update_player_history(existing_phist, prev_games, det_list, now_tr: datetime):
    """Rolling local archive of daily boxscores (fallback if browser blocks live ESPN gamelog)."""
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
            res = f"{'G' if my_s > op_s else 'M'} {my_s}-{op_s}"
            for row_s in str(p_str).split(";"):
                if not row_s:
                    continue
                c = row_s.split(",")
                if len(c) < 12:
                    continue
                name = c[0]
                hid = c[12] if len(c) > 12 and c[12] else ""
                key = hid or name
                entry = [date_lbl, at_vs, opp, res, c[1], c[2], c[3], c[4], c[5], c[6], c[8], c[9]]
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


def fetch_espn_news(limit: int = 4):
    url = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/news"
    items = []
    try:
        data = fetch_json(url, params={"limit": 12})
        for art in data.get("articles") or []:
            headline = strip_html(art.get("headline") or "")
            desc = strip_html(art.get("description") or "")
            link = (((art.get("links") or {}).get("web") or {}).get("href") or "").strip()
            if not headline or not link.startswith("https://"):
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
        espn_items = fetch_espn_news(limit=4)
        yahoo_items = fetch_yahoo_news(limit=4)
        print(f"News fetched: {len(espn_items)} ESPN, {len(yahoo_items)} Yahoo Sports")
        raw_items = interleave_news(espn_items, yahoo_items, total_limit=8)

        if not raw_items:
            return fallback_news

        gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if gemini_key:
            try:
                return translate_with_gemini(raw_items, gemini_key)
            except Exception as exc:
                print(f"Gemini translate failed, falling back to translator chain: {exc}")

        return translate_news_fallback(raw_items)
    except Exception as exc:
        print(f"News fetch failed, preserving previous news: {exc}")
        return fallback_news


def main():
    existing = {}
    if os.path.exists("nba-data.json"):
        try:
            with open("nba-data.json", "r", encoding="utf-8") as f:
                existing = json.load(f)
        except Exception:
            existing = {}

    now_tr = datetime.now(TR_TZ)
    team_map = fetch_espn_team_map()
    bio_map, rookie_ids = fetch_rosters_bio(team_map, existing.get("bio"))

    prev_games, det_list = fetch_prev_games(now_tr, bio_map)
    next_day, next_str = fetch_next_games(now_tr)

    if not prev_games and not next_str:
        raise RuntimeError("ESPN'den maç verisi alınamadı, mevcut nba-data.json korundu.")

    standings = fetch_standings(existing.get("standings"))
    team_hist = fetch_team_histories(team_map, existing.get("teamHist"))
    leaders, mvp_top5, rookie_top5 = fetch_leaders_and_awards(standings, bio_map, rookie_ids, existing)
    player_hist = update_player_history(
        existing.get("playerHist"),
        prev_games if prev_games else existing.get("prev", []),
        det_list if prev_games else existing.get("det", []),
        now_tr,
    )
    news = fetch_news(existing.get("news", []))

    payload = {
        "u": int(time.time() * 1000),
        "when": fmt_tr_full(now_tr),
        "prev": prev_games if prev_games else existing.get("prev", []),
        "det": det_list if prev_games else existing.get("det", []),
        "nextDay": next_day,
        "next": next_str,
        "standings": standings,
        "mvp": mvp_top5,
        "rookie": rookie_top5,
        "leaders": leaders,
        "teamHist": team_hist,
        "bio": bio_map,
        "playerHist": player_hist,
        "news": news,
    }

    old_bio = {k: list(v) for k, v in (existing.get("bio") or {}).items()}
    apply_positions(payload, fetch_depth_positions(team_map), old_bio)

    with open("nba-data.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(
        f"Updated nba-data.json: {len(payload['prev'])} prev games, "
        f"{len(payload['next'].split(',')) if payload['next'] else 0} upcoming, "
        f"{len(payload['teamHist'])} team histories, "
        f"{len(payload['news'])} news items."
    )


if __name__ == "__main__":
    main()
