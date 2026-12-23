import html
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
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


def norm_abbr(abbr: str) -> str:
    code = (abbr or "").upper().strip()
    return ESPN_TO_TN.get(code, code)


def fmt_tr_full(dt: datetime) -> str:
    return f"{dt.day} {AY[dt.month - 1]} {dt.year} {GUN[dt.weekday()]}"


def fmt_tr_day(dt: datetime) -> str:
    return f"{dt.day} {AY[dt.month - 1]} {GUN[dt.weekday()]}"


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


def extract_players(player_block):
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

        name = clean_name((a.get("athlete") or {}).get("displayName", ""))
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

        ath = a.get("athlete") or {}
        ath_id = str(ath.get("id") or "").strip()
        hs_href = str((ath.get("headshot") or {}).get("href") or "").strip()
        head_ref = ath_id if ath_id.isdigit() else (hs_href if hs_href.startswith("https://") else "")
        head_ref = re.sub(r"[,;]+", "", head_ref)

        row = ",".join([
            name, str(minutes), str(pts), str(reb), str(ast),
            str(stl), str(blk), str(tov), fg, tp, ft, pm, head_ref,
        ])
        rows.append((minutes, pts, row))

    rows.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return ";".join(r[2] for r in rows), best_name, best_gmsc


def fetch_prev_games(now_tr: datetime):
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
                pl_away, best_a, gm_a = extract_players(p_away)
                pl_home, best_h, gm_h = extract_players(p_home)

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



ALL_TEAMS = [
    "ATL", "BOS", "BKN", "CHA", "CHI", "CLE", "DAL", "DEN", "DET", "GSW",
    "HOU", "IND", "LAC", "LAL", "MEM", "MIA", "MIL", "MIN", "NOP", "NYK",
    "OKC", "ORL", "PHI", "PHX", "POR", "SAC", "SAS", "TOR", "UTA", "WAS",
]
TN_TO_ESPN = {
    "GSW": "gs",
    "NOP": "no",
    "NYK": "ny",
    "SAS": "sa",
    "UTA": "utah",
    "WAS": "wsh",
}
AY_SHORT = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]


def fmt_short_date_tr(iso_str: str) -> str:
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00")).astimezone(TR_TZ)
        return f"{dt.day} {AY_SHORT[dt.month - 1]}"
    except Exception:
        return ""


def fetch_single_team_history(code: str):
    slug = TN_TO_ESPN.get(code, code.lower())
    url = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{slug}/schedule"
    data = fetch_json(url, retries=2)
    games = []
    for ev in data.get("events") or []:
        comp = (ev.get("competitions") or [{}])[0]
        st = (comp.get("status") or {}).get("type") or {}
        if not st.get("completed") and st.get("state") != "post":
            continue
        comps = comp.get("competitors") or []
        me = next((c for c in comps if norm_abbr((c.get("team") or {}).get("abbreviation", "")) == code), None)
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
        opp_code = norm_abbr((opp.get("team") or {}).get("abbreviation", ""))
        is_home = 1 if me.get("homeAway") == "home" else 0
        games.append([fmt_short_date_tr(ev.get("date", "")), opp_code, is_home, ms, os_, 1 if ms > os_ else 0])

    return code, list(reversed(games[-10:]))


def fetch_team_histories(fallback_hist=None):
    hist = dict(fallback_hist or {})
    ok = 0

    def worker(code):
        try:
            return fetch_single_team_history(code)
        except Exception as exc:
            print(f"Team history skipped ({code}): {exc}")
            return code, None

    with ThreadPoolExecutor(max_workers=6) as pool:
        for code, recent in pool.map(worker, ALL_TEAMS):
            if recent:
                hist[code] = recent
                ok += 1

    print(f"Team histories fetched: {ok}/30 teams")
    return hist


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
                    phist[key] = lst[:10]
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
    """Extract meta description or first real article paragraph from an article page."""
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

    # Fallback: first substantial paragraph in HTML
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
    """Returns (translated_text, method_used)."""
    text = (text or "").strip()
    if not text:
        return "", "empty"

    # 1. Direct Google Translate gtx endpoint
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

    # 2. deep_translator GoogleTranslator
    try:
        from deep_translator import GoogleTranslator
        out = GoogleTranslator(source="en", target="tr").translate(text)
        if out and out.strip():
            return out.strip(), "deep_google"
    except Exception as exc:
        print(f"deep_translator Google failed: {exc}")

    # 3. deep_translator MyMemoryTranslator
    try:
        from deep_translator import MyMemoryTranslator
        out = MyMemoryTranslator(source="en-US", target="tr-TR").translate(text[:480])
        if out and out.strip():
            return out.strip(), "mymemory"
    except Exception as exc:
        print(f"MyMemory translate failed: {exc}")

    return text, "none"


def translate_with_gemini(items, api_key: str):
    """Engaging, journalistic Turkish headlines + click-worthy teasers via Gemini."""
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
    prev_games, det_list = fetch_prev_games(now_tr)
    next_day, next_str = fetch_next_games(now_tr)

    if not prev_games and not next_str:
        raise RuntimeError("ESPN'den maç verisi alınamadı, mevcut nba-data.json korundu.")

    standings = fetch_standings(existing.get("standings"))
    team_hist = fetch_team_histories(existing.get("teamHist"))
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
        "teamHist": team_hist,
        "playerHist": player_hist,
        "news": news,
    }

    with open("nba-data.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(
        f"Updated nba-data.json: {len(payload['prev'])} prev games, "
        f"{len(payload['next'].split(',')) if payload['next'] else 0} upcoming, "
        f"{len(payload['news'])} news items."
    )


if __name__ == "__main__":
    main()
