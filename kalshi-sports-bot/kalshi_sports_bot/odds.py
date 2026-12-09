"""Sportsbook odds -> no-vig consensus probability (The Odds API).

De-vig: for a 2-way market, convert each book's decimal odds to implied probabilities
p_home, p_away (which sum to > 1 because of the vig), then normalise so they sum to 1.
Average the de-vigged probabilities across books = the no-vig consensus.

Needs ODDS_API_KEY (free tier). Without a key this returns None and the engine reports
"no consensus" rather than inventing an edge — fabricating an edge would violate the
honesty rule. Pass demo=True only for wiring tests; it is clearly labelled synthetic.
"""
import json
import os
import urllib.parse
import urllib.request

API = "https://api.the-odds-api.com/v4/sports/{sport}/odds"
SPORT_KEYS = {  # our internal key -> The Odds API sport key
    "nfl": "americanfootball_nfl", "nba": "basketball_nba", "nhl": "icehockey_nhl",
    "soccer_epl": "soccer_epl", "soccer_ucl": "soccer_uefa_champs_league",
}


def _devig_two_way(p_a, p_b):
    s = p_a + p_b
    if s <= 0:
        return None, None
    return p_a / s, p_b / s


def consensus(sport_key, cfg, timeout=8):
    """Return {matchup: {team: no_vig_prob}} or None if no key / no data."""
    key = os.environ.get(cfg.get("odds", {}).get("api_key_env", "ODDS_API_KEY"), "")
    if not key:
        return None
    oa_sport = SPORT_KEYS.get(sport_key, sport_key)
    url = API.format(sport=oa_sport) + "?" + urllib.parse.urlencode(
        {"apiKey": key, "regions": cfg.get("odds", {}).get("regions", "us"),
         "markets": "h2h", "oddsFormat": "decimal"})
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            events = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None
    out = {}
    min_books = cfg.get("odds", {}).get("consensus_min_books", 2)
    for ev in events:
        home, away = ev.get("home_team"), ev.get("away_team")
        acc = {}
        books = 0
        for bk in ev.get("bookmakers", []):
            h2h = next((m for m in bk.get("markets", []) if m.get("key") == "h2h"), None)
            if not h2h:
                continue
            prices = {o["name"]: o["price"] for o in h2h.get("outcomes", []) if o.get("price")}
            if home in prices and away in prices:
                ph, pa = _devig_two_way(1 / prices[home], 1 / prices[away])
                if ph is None:
                    continue
                acc.setdefault(home, []).append(ph)
                acc.setdefault(away, []).append(pa)
                books += 1
        if books >= min_books:
            out[f"{away} @ {home}"] = {t: round(sum(v) / len(v), 4) for t, v in acc.items()}
    return out
