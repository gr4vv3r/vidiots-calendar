#!/usr/bin/env python3
"""Build vidiots.ics from the public Vidiots showtime listings.

Standard library only. Two or three small requests per run.
"""
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API = "https://vidiotsfoundation.org/wp-json/nj/v1/"
OUT = Path(os.environ.get("ICS_PATH", "vidiots.ics"))
ADDRESS = "4884 Eagle Rock Blvd, Los Angeles, CA 90041"
GRACE = 12 * 3600          # keep refreshing shows that started recently
HISTORY = 60 * 86400       # how long past screenings stay in the calendar
PER_PAGE = 100
UA = "vidiots-calendar/1.0 (personal iCal feed; checks once a day)"

SCREENS = {"intheeagle": "the Eagle", "inthemubimicrocinema": "MUBI Microcinema"}
HIDDEN_SERIES = {"additionalshows", "35mmfilm"}
SERIES = {
    "community_partners": "Community Partners",
    "doorsat6": "Doors Open at 6",
    "filmsforeveryone": "Films for Everyone",
    "hornyfest": "Vidiots Hornyfest",
    "liveshow": "Live Show",
    "nonfiction": "Groundbreaking Non-Fiction",
    "remembering-patrick-stewart": "Remembering Sir Patrick Stewart",
    "remembering-sir-michael-caine": "Remembering Sir Michael Caine",
    "robreiner": "Remembering Rob Reiner",
    "specialguests": "Special Guests in Attendance",
    "sweet-16mm": "Sweet 16mm",
    "teentix": "TeenTix LA",
    "whatthefriday": "What the Friday?!?",
}
SHOWTIME_FIELDS = ("id,_datetime,_length,_series,_sold_out,_extra,"
                   "_open_captions,showtime_to_show")
SHOW_FIELDS = "id,title,link,_release_date,_length,_rating,_language,director,format"


# ---------- fetching ----------

def get_json(path, params):
    url = API + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except (OSError, ValueError) as e:
            if attempt == 2:
                sys.exit(f"Could not read {path}: {e}. Calendar left unchanged.")
            time.sleep(10 * (attempt + 1))


def fetch(now):
    showtimes, page = [], 1
    while True:
        batch = get_json("showtime", {
            "per_page": PER_PAGE, "page": page, "orderby": "id", "order": "asc",
            "meta_key": "_datetime", "meta_value": now - GRACE,
            "meta_compare": ">=", "meta_type": "NUMERIC", "_fields": SHOWTIME_FIELDS})
        showtimes += batch
        if len(batch) < PER_PAGE:
            break
        page += 1
    ids = sorted({s["showtime_to_show"][0] for s in showtimes if s.get("showtime_to_show")})
    shows = []
    for i in range(0, len(ids), PER_PAGE):
        shows += get_json("show", {
            "per_page": PER_PAGE, "include": ",".join(map(str, ids[i:i + PER_PAGE])),
            "_fields": SHOW_FIELDS})
    return showtimes, shows


# ---------- iCalendar ----------

def clean(s):
    s = html.unescape(re.sub(r"<[^>]+>", "", str(s or "")))
    return re.sub(r"\s+", " ", s).strip()


def esc(s):
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line):
    """Fold to 75 octets without splitting a character."""
    out, cur, size = [], "", 0
    for ch in line:
        n = len(ch.encode())
        if size + n > 75:
            out.append(cur)
            cur, size = " ", 1
        cur += ch
        size += n
    return "\r\n".join(out + [cur])


def utc(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def names(terms):
    return ", ".join(clean(t["name"]) for t in terms or [] if isinstance(t, dict) and t.get("name"))


def to_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def event_lines(s, show):
    """Return the event's lines, without DTSTAMP and SEQUENCE."""
    start = int(s["_datetime"])
    minutes = to_int(s.get("_length")) or to_int(show.get("_length")) or 120
    title = clean(show["title"]["rendered"])
    year = str(show.get("_release_date") or "")[:4]
    if re.fullmatch(r"\d{4}", year) and f"({year})" not in title:
        title += f" ({year})"
    walkup = bool(s.get("_sold_out"))
    slugs = s.get("_series") or []
    screen = next((SCREENS[x] for x in slugs if x in SCREENS), "")
    series = [SERIES.get(x, x.replace("-", " ").replace("_", " ").title())
              for x in slugs if x not in SCREENS and x not in HIDDEN_SERIES]
    ticket = f"https://vidiotsfoundation.org/purchase/{s['id']}/"
    page = show.get("link") or "https://vidiotsfoundation.org/coming-soon/"

    desc = []
    if walkup:
        desc += ["LIMITED WALK-UP: online tickets are gone. A limited number are sold at the "
                 "box office 45 minutes before showtime, first come, first served.", ""]
    for label, value in (
            ("Screen", screen[:1].upper() + screen[1:]),
            ("Director", names(show.get("director"))),
            ("Run time", f"{show['_length']} min" if to_int(show.get("_length")) else ""),
            ("Format", names(show.get("format"))),
            ("Rating", clean(show.get("_rating"))),
            ("Language", clean(show.get("_language"))),
            ("Series", ", ".join(series)),
            ("Note", clean(s.get("_extra"))),
            ("Open captions", "Yes" if s.get("_open_captions") else "")):
        if value:
            desc.append(f"{label}: {value}")
    desc.append("")
    if not walkup:
        desc.append(f"Tickets: {ticket}")
    desc.append(f"Details: {page}")

    return [
        f"UID:showtime-{s['id']}@vidiots-calendar",
        f"DTSTART:{utc(start)}",
        f"DTEND:{utc(start + minutes * 60)}",
        "SUMMARY:" + esc(("[Walk-Up] " if walkup else "") + title),
        "LOCATION:" + esc("Vidiots" + (f" ({screen})" if screen else "") + ", " + ADDRESS),
        "DESCRIPTION:" + esc("\n".join(desc).strip()),
        f"URL:{page if walkup else ticket}",
        "TRANSP:TRANSPARENT",
    ]


def read_existing(text):
    """Map UID to its unfolded lines from a calendar this script wrote."""
    events = {}
    text = re.sub(r"\r?\n[ \t]", "", text)
    for block in re.findall(r"BEGIN:VEVENT\r?\n(.*?)\r?\nEND:VEVENT", text, re.S):
        lines = block.splitlines()
        events[lines[0]] = lines
    return events


def prop(lines, name):
    return next((l.split(":", 1)[1] for l in lines if l.startswith(name + ":")), "")


def build(showtimes, shows, old_text, now, force=False):
    by_id = {s["id"]: s for s in shows}
    old = read_existing(old_text)
    cutoff, oldest = utc(now - GRACE), utc(now - HISTORY)
    events, skipped = {}, []
    for s in showtimes:
        show = by_id.get((s.get("showtime_to_show") or [None])[0])
        if not show or not to_int(s.get("_datetime")):
            skipped.append(s.get("id"))
            continue
        lines = event_lines(s, show)
        prev = old.get(lines[0])
        if prev and [l for l in prev if not l.startswith(("DTSTAMP:", "SEQUENCE:"))] == lines:
            events[lines[0]] = prev          # unchanged, so keep its old timestamp
        else:
            seq = to_int(prop(prev, "SEQUENCE")) + 1 if prev else 0
            events[lines[0]] = lines + [f"DTSTAMP:{utc(now)}", f"SEQUENCE:{seq}"]

    upcoming = sum(prop(l, "DTSTART") >= utc(now) for l in events.values())
    before = sum(prop(l, "DTSTART") >= utc(now) for l in old.values())
    if not force and (upcoming == 0 or (before >= 10 and upcoming < before / 2)):
        raise RuntimeError(f"Found {upcoming} upcoming screenings, but the current calendar has "
                           f"{before}. That looks wrong, so the calendar was left unchanged.")
    for uid, lines in old.items():           # keep recent history
        if uid not in events and oldest <= prop(lines, "DTSTART") < cutoff:
            events[uid] = lines

    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//vidiots-calendar//EN",
           "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "NAME:Vidiots", "X-WR-CALNAME:Vidiots",
           "X-WR-TIMEZONE:America/Los_Angeles",
           "X-WR-CALDESC:Unofficial calendar of screenings at Vidiots in Los Angeles",
           "REFRESH-INTERVAL;VALUE=DURATION:PT12H", "X-PUBLISHED-TTL:PT12H"]
    for lines in sorted(events.values(), key=lambda l: (prop(l, "DTSTART"), l[0])):
        out += ["BEGIN:VEVENT", *lines, "END:VEVENT"]
    out.append("END:VCALENDAR")
    return "\r\n".join(map(fold, out)) + "\r\n", upcoming, skipped


def main():
    now = int(time.time())
    showtimes, shows = fetch(now)
    old = OUT.read_bytes().decode() if OUT.exists() else ""
    try:
        text, upcoming, skipped = build(showtimes, shows, old, now, os.environ.get("FORCE") == "true")
    except RuntimeError as e:
        sys.exit(str(e))
    OUT.write_bytes(text.encode())
    print(f"{upcoming} upcoming screenings written to {OUT}")
    if skipped:
        print(f"Skipped (no film details): {skipped}")


if __name__ == "__main__":
    main()
