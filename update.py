#!/usr/bin/env python3
"""
Around Duluth updater.

Reads curated.json (hand-kept entries) and pulls fresh events from the
calendar feeds listed in SOURCES, filters them, and writes events.json,
which index.html loads.

    python update.py            # write events.json
    python update.py --dry-run  # print what would be written, change nothing

Standard library only. Python 3.9+.
"""
import datetime as dt
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DAYS_AHEAD = 60
USER_AGENT = "around-duluth-updater/1.0 (personal family events page)"

# Each source is a WordPress site running The Events Calendar, which serves
# JSON at /wp-json/tribe/events/v1/events. Sites behind a bot check
# (Perfect Duluth Day, the library calendar) cannot be read this way and
# stay in curated.json instead.
SOURCES = [
    {"name": "Duluth Folk School", "base": "https://duluthfolkschool.org",
     "empty_cost_is_free": True, "default_cat": "make", "cost_note": "Sign up ahead. Classes can fill up."},
    {"name": "Sacred Heart Music Center", "base": "https://sacredheartmusic.org",
     "empty_cost_is_free": False, "default_cat": "music", "cost_note": "Ticket needed."},
    {"name": "Duluth Art Institute", "base": "https://duluthart.org",
     "empty_cost_is_free": False, "default_cat": "make", "cost_note": "Sign up ahead."},
    {"name": "Whole Foods Co-op", "base": "https://wholefoods.coop",
     "empty_cost_is_free": False, "default_cat": "food", "cost_note": "Sign up ahead."},
]

# Anything matching these is left off the page.
BLOCK = re.compile(
    r"\b(beer|brew\w*|wine\w*|cocktail\w*|bitters|cider|mead|whiske?y|bourbon|"
    r"happy hour|trivia|bar crawl|pub crawl|kids?|youth|teens?|storytime|camp|"
    r"board meeting|closed|closing|hours|cancel\w*|postponed|sold out)\b", re.I)
BLOCK_TITLES = {"game night"}  # exact titles, lower case

CATS = [  # matched against the title only, first match wins
    ("make", r"\b(fiber|knit\w*|weav\w*|woven|felt\w*|sew\w*|carv\w*|craft\w*|ornament\w*|paper|garland|watercolor|rug|totes?|journal|stars?|art|paint\w*|draw\w*|mak(e|ing) a)\b"),
    ("out", r"\b(hik\w*|ski\w*|snowshoe\w*|walk\w*|bird\w*|run|outdoor\w*|market|festival|parade)\b"),
    ("food", r"\b(cook\w*|bak\w*|lefse|pizza|pasta|bread|kitchen|ferment\w*|soup|recipe|chocolate|tea|dinner|supper)\b"),
    ("books", r"\b(book\w*|author|poet\w*|writers?|reading|story\w*)\b"),
    ("music", r"\b(concert|sing\w*|shant\w*|music|band|choir|jam|danc\w*|theat\w*|orchestra|blues|jazz|open mic|album|show|revel|eurythmics)\b"),
    ("meet", r"\b(friend\w*|meet-?up|101|scientifique|nerd|social|gathering|community|volunteer)\b"),
]


def fetch_json(url, tries=3):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            if attempt == tries - 1:
                raise
            time.sleep(5 * (attempt + 1))


def strip(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def first_sentence(s, limit=170):
    s = strip(s)
    m = re.match(r"(.{40,%d}?[.!?])(\s|$)" % limit, s)
    if m:
        return m.group(1)
    if len(s) <= limit:
        return s
    return s[:limit].rsplit(" ", 1)[0] + "…"


def clock(t):
    h, m = t.hour, t.minute
    ap = "am" if h < 12 else "pm"
    h = h % 12 or 12
    return ("%d:%02d" % (h, m) if m else "%d" % h), ap


def time_text(start, end, all_day):
    if all_day:
        return "All day"
    s, sap = clock(start)
    if not end or end <= start or end.date() != start.date():
        return "%s %s" % (s, sap)
    e, eap = clock(end)
    return "%s to %s %s" % (s, e, eap) if sap == eap else "%s %s to %s %s" % (s, sap, e, eap)


def category(text, default):
    for cat, pat in CATS:
        if re.search(pat, text, re.I):
            return cat
    return default


def pull(source, today, last):
    out, page = [], 1
    while page <= 10:
        q = urllib.parse.urlencode({"per_page": 50, "page": page,
                                    "start_date": today.isoformat(),
                                    "end_date": last.isoformat() + " 23:59:59"})
        data = fetch_json(source["base"] + "/wp-json/tribe/events/v1/events?" + q)
        out.extend(data.get("events", []))
        if page >= int(data.get("total_pages", 1) or 1):
            break
        page += 1
        time.sleep(1)
    return out


def normalise(raw, source):
    title = strip(raw.get("title"))
    desc = strip(raw.get("excerpt") or raw.get("description"))
    if not title or title.lower() in BLOCK_TITLES or BLOCK.search(title):
        return None
    try:
        start = dt.datetime.strptime(raw["start_date"], "%Y-%m-%d %H:%M:%S")
        end = dt.datetime.strptime(raw["end_date"], "%Y-%m-%d %H:%M:%S") if raw.get("end_date") else None
    except (KeyError, ValueError):
        return None
    venue = raw.get("venue") or {}
    if isinstance(venue, list):
        venue = venue[0] if venue else {}
    place = strip(venue.get("venue")) or source["name"]
    addr = ", ".join(x for x in [strip(venue.get("address")), strip(venue.get("city")) or "Duluth",
                                 strip(venue.get("stateprovince") or venue.get("state")) or "MN"] if x)
    cost = strip(raw.get("cost"))
    free = cost.lower() in ("free", "$0", "$0.00") or (not cost and source["empty_cost_is_free"])
    if free:
        cost_text = "Free."
    elif cost:
        cost_text = cost.replace(".00", "") + ". " + source["cost_note"]
    else:
        cost_text = "Check the website for the price."
    return {
        "key": (title.lower(), place.lower()),
        "t": title,
        "cat": category(title, source["default_cat"]),
        "free": free,
        "place": place,
        "q": place + ", " + addr,
        "cost": cost_text,
        "blurb": first_sentence(desc) or "See the website for details.",
        "url": raw.get("url") or source["base"],
        "src": source["name"],
        "on": [[start.date().isoformat(), time_text(start, end, raw.get("all_day")), start.strftime("%H:%M")]],
    }


def main():
    dry = "--dry-run" in sys.argv
    today = dt.date.today()
    last = today + dt.timedelta(days=DAYS_AHEAD)
    curated = json.loads((HERE / "curated.json").read_text(encoding="utf-8"))
    hide = [re.compile(p, re.I) for p in curated.get("hide", [])]
    curated_titles = {e["t"].lower() for e in curated["events"]}

    old_path = HERE / "events.json"
    old_feed = []
    if old_path.exists():
        try:
            old_feed = [e for e in json.loads(old_path.read_text(encoding="utf-8")).get("events", []) if e.get("src")]
        except ValueError:
            old_feed = []

    merged, carried, report = {}, [], []
    for source in SOURCES:
        try:
            raws = pull(source, today, last)
        except (urllib.error.URLError, ConnectionError, ValueError, TimeoutError) as err:
            # A feed that fails keeps its events from the last good run.
            kept_old = [e for e in old_feed if e.get("src") == source["name"]]
            carried.extend(kept_old)
            report.append("%s: FAILED (%s). Kept %d events from the last run." % (source["name"], err, len(kept_old)))
            continue
        kept = 0
        for raw in raws:
            ev = normalise(raw, source)
            if not ev or ev["t"].lower() in curated_titles or any(p.search(ev["t"]) for p in hide):
                continue
            key = ev.pop("key")
            if key in merged:
                if ev["on"][0] not in merged[key]["on"]:
                    merged[key]["on"].append(ev["on"][0])
            else:
                merged[key] = ev
            kept += 1
        report.append("%s: %d listed, %d kept" % (source["name"], len(raws), kept))
        time.sleep(1)

    feed_events = sorted(list(merged.values()) + carried, key=lambda e: e["on"][0][0])
    for e in feed_events:
        e["on"].sort()

    out = {
        "updated": today.isoformat(),
        "events": curated["events"] + feed_events,
        "places": curated.get("places", []),
        "help": curated.get("help", []),
    }
    print("\n".join(report))
    print("Total events: %d (%d by hand, %d from feeds)" % (len(out["events"]), len(curated["events"]), len(feed_events)))
    if dry:
        for e in feed_events:
            print("  %s | %s | %s | %s" % (e["on"][0][0], e["cat"], e["t"], e["cost"]))
        return
    old_path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
