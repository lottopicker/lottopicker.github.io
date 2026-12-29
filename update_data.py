"""Update the Lotto Max draw history and rebuild data.json.

Usage:
    python3 update_data.py            # fetch new draws, rebuild data.json, stamp index.html
    python3 update_data.py --stamp    # only stamp index.html (after editing main.js or style.css)
    python3 update_data.py --verify   # re-fetch the last 6 saved draws and check they match

Draws come from the official BCLC/PlayNow lottery service, the same one the
winning-numbers page on playnow.com uses. BCLC refuses some computers,
including GitHub's servers; then the official Atlantic Lottery results service
(alc.ca) is used instead, which has the same national Lotto Max results.
Every draw is saved in lottomax_draws.csv; later runs fetch only the draws
after the last one saved.

Each draw's seven winning numbers are sorted from lowest to highest, so
"Number 1" is the lowest number drawn and "Number 7" the highest. For each of
those seven positions the script counts how often every value came up and
works out the average, median and mode. Only the main Lotto Max draw is used:
the bonus number and MaxMillions draws are left out.

The page fetches data.json fresh on every visit. Each run also adds a
fingerprint of main.js and style.css to their links in the pages (for example
main.js?v=1a2b3c4d), so browsers load new code instead of a stale cached copy.

A GitHub Actions workflow (.github/workflows/update-data.yml) runs this script
after every Tuesday and Friday draw and commits any new draws.
"""

import csv
import hashlib
import json
import os
import re
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

BCLC_API = "https://www.playnow.com/bclc-lottery-be/services2/lotto/draw/lmax/{}"
ALC_API = "https://www.alc.ca/services/WinningNumbersServlet?game=LottoMax30&date={}"
USER_AGENT = "lottopicker-updater (+https://lottopicker.github.io)"
HERE = os.path.dirname(os.path.abspath(__file__))
DRAWS_CSV = os.path.join(HERE, "lottomax_draws.csv")
OUTPUT = os.path.join(HERE, "data.json")
MAX_NUMBER = 52  # Lotto Max has drawn from 1-52 since April 2026
PAGES = {"index.html": ("main.js", "style.css"), "privacy.html": ("style.css",)}
FIRST_DRAW = date(2009, 9, 25)
DRAW_DAYS = (1, 4)  # Tuesday and Friday (Tuesday draws began in May 2019)
FIELDS = ["draw", "date"] + [f"n{i}" for i in range(1, 8)] + ["bonus"]


class Blocked(Exception):
    """The source refused this computer (for example BCLC refusing GitHub's servers)."""


def get_json(url):
    """Return the decoded JSON at `url`, None when there is no draw, or raise."""
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": USER_AGENT})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
            return json.loads(raw) if raw.strip() else None
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                return None
            if e.code == 403:
                raise Blocked(f"{url} refused the request (HTTP 403)")
            err = e
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            err = e
        time.sleep(2 ** attempt)
    raise RuntimeError(f"Could not fetch {url}: {err}")


def make_draw(number, day, numbers, bonus):
    nums = sorted(int(n) for n in numbers)
    if len(nums) != 7:
        return None
    return {"draw": int(number), "date": day.isoformat(),
            **{f"n{i + 1}": n for i, n in enumerate(nums)},
            "bonus": int(bonus) if str(bonus or "").strip().isdigit() else ""}


def fetch_bclc(day):
    d = get_json(BCLC_API.format(day.isoformat()))
    if not d or datetime.strptime(d["drawDate"], "%b %d, %Y").date() != day:
        return None
    return make_draw(d["drawNbr"], day, d.get("drawNbrs") or [], d.get("bonusNbr"))


def fetch_alc(day):
    # Answers with the latest draw on or before `day`, dated like "/Date(1766719799000-0300)/".
    d = get_json(ALC_API.format(day.isoformat()))
    if not d or not d.get("draw"):
        return None
    ms, sign, hh, mm = re.match(r"/Date\((\d+)([+-])(\d\d)(\d\d)\)/", d["draw_date"]).groups()
    offset = timedelta(hours=int(hh), minutes=int(mm)) * (1 if sign == "+" else -1)
    drawn = datetime.fromtimestamp(int(ms) / 1000, timezone(offset)).date()
    if drawn != day:
        return None
    draw = d["draw"]
    # providerdrawId ends with the draw number: 42024001299 is draw 1299.
    return make_draw(int(draw["providerdrawId"][-6:]), day, draw.get("winning_numbers") or [],
                     draw.get("bonus_number"))


bclc_blocked = threading.Event()


def fetch(day):
    """Return the draw held on `day`, or None if there was no draw that day.

    BCLC is tried first. Its Cloudflare protection refuses some computers,
    including GitHub's servers, and then Atlantic Lottery's results are used.
    """
    if not bclc_blocked.is_set():
        try:
            return fetch_bclc(day)
        except Blocked as e:
            if not bclc_blocked.is_set():
                print(f"{e}; using Atlantic Lottery's results instead.")
            bclc_blocked.set()
    return fetch_alc(day)


def load_saved():
    if not os.path.exists(DRAWS_CSV):
        return {}
    with open(DRAWS_CSV, newline="") as f:
        return {int(r["draw"]): r for r in csv.DictReader(f)}


def update_draws():
    saved = load_saved()
    last = max((date.fromisoformat(r["date"]) for r in saved.values()), default=None)
    start = last + timedelta(days=1) if last else FIRST_DRAW
    days = [start + timedelta(days=i) for i in range((date.today() - start).days + 1)]
    days = [d for d in days if d.weekday() in DRAW_DAYS]

    with ThreadPoolExecutor(max_workers=4) as pool:
        for draw in pool.map(fetch, days):
            if draw:
                saved[draw["draw"]] = draw

    numbers = sorted(saved)
    missing = sorted(set(range(1, numbers[-1] + 1)) - set(numbers))
    if missing:
        raise RuntimeError(f"Draw history has gaps, missing draw numbers: {missing[:20]}")

    with open(DRAWS_CSV, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for n in numbers:
            w.writerow({k: saved[n][k] for k in FIELDS})
    print(f"Fetched {len(days)} dates; {len(numbers)} draws saved.")
    return [saved[n] for n in numbers]


def summarize(values):
    counts = Counter(values)
    top = max(counts.values())
    return counts, {
        "average": round(statistics.mean(values), 2),
        "median": statistics.median(values),
        "mode": sorted(v for v, c in counts.items() if c == top),
        "modeCount": top,
    }


def build(draws):
    sets = [[int(d[f"n{i}"]) for i in range(1, 8)] for d in draws]
    max_number = max(MAX_NUMBER, max(max(s) for s in sets))
    x = list(range(1, max_number + 1))

    positions = []
    for i in range(7):
        counts, stats = summarize([s[i] for s in sets])
        positions.append({"position": i + 1, "y": [counts.get(n, 0) for n in x], **stats})

    overall, _ = summarize([n for s in sets for n in s])

    data = {
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "firstDraw": draws[0]["date"],
        "lastDraw": draws[-1]["date"],
        "draws": len(draws),
        "maxNumber": max_number,
        "x": x,
        "positions": positions,
        "overall": [overall.get(n, 0) for n in x],
        "recent": [{"draw": int(d["draw"]), "date": d["date"],
                    "numbers": [int(d[f"n{i}"]) for i in range(1, 8)],
                    "bonus": int(d["bonus"]) if str(d["bonus"]).isdigit() else None}
                   for d in reversed(draws[-10:])],
    }
    with open(OUTPUT, "w") as f:
        json.dump(data, f, separators=(",", ":"))
        f.write("\n")

    print(f"{len(draws)} draws from {data['firstDraw']} to {data['lastDraw']}")
    for p in positions:
        print(f"Number {p['position']}: average {p['average']}, median {p['median']}, "
              f"mode {', '.join(map(str, p['mode']))} ({p['modeCount']} times)")


def stamp_assets():
    """Point each page at the current version of the files it uses."""
    for page, assets in PAGES.items():
        path = os.path.join(HERE, page)
        with open(path) as f:
            html = f.read()
        for name in assets:
            with open(os.path.join(HERE, name), "rb") as f:
                version = hashlib.sha256(f.read()).hexdigest()[:8]
            pattern = r'(["\'])' + re.escape(name) + r'(\?v=[0-9a-f]*)?\1'
            html, found = re.subn(pattern, rf"\g<1>{name}?v={version}\g<1>", html)
            if not found:
                raise RuntimeError(f"{page} does not link to {name}")
        with open(path, "w") as f:
            f.write(html)
        print(f"Stamped {page}: " + ", ".join(re.findall(r'[\w.]+\?v=[0-9a-f]+', html)))


def verify(count=6):
    """Re-fetch the most recent saved draws and stop with an error if any differ."""
    saved = [r for _, r in sorted(load_saved().items())][-count:]
    bad = 0
    for row in saved:
        got = fetch(date.fromisoformat(row["date"]))
        want = {k: str(row[k]) for k in FIELDS}
        if not got or {k: str(got[k]) for k in FIELDS} != want:
            bad += 1
            print(f"MISMATCH draw {row['draw']} ({row['date']}): saved {want}, fetched {got}")
        else:
            print(f"ok draw {row['draw']} ({row['date']})")
    if bad:
        raise SystemExit(f"{bad} of {len(saved)} draws did not match.")
    print(f"All {len(saved)} draws match.")


if __name__ == "__main__":
    if "--verify" in sys.argv[1:]:
        verify()
        sys.exit()
    if "--stamp" not in sys.argv[1:]:
        build(update_draws())
    stamp_assets()
