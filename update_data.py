"""Update the Lotto Max draw history and rebuild data.json.

Usage:
    python3 update_data.py            # fetch new draws, rebuild data.json, stamp index.html
    python3 update_data.py --stamp    # only stamp index.html (after editing main.js or style.css)

Draws come from the official BCLC/PlayNow lottery service, the same one the
winning-numbers page on playnow.com uses. Every draw is saved in
lottomax_draws.csv; later runs fetch only the draws after the last one saved.

Each draw's seven winning numbers are sorted from lowest to highest, so
"Number 1" is the lowest number drawn and "Number 7" the highest. For each of
those seven positions the script counts how often every value came up and
works out the average, median and mode. Only the main Lotto Max draw is used:
the bonus number and MaxMillions draws are left out.

The page fetches data.json fresh on every visit. Each run also adds a
fingerprint of main.js and style.css to their links in index.html (for example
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
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

API = "https://www.playnow.com/bclc-lottery-be/services2/lotto/draw/lmax/{}"
HERE = os.path.dirname(os.path.abspath(__file__))
DRAWS_CSV = os.path.join(HERE, "lottomax_draws.csv")
OUTPUT = os.path.join(HERE, "data.json")
MAX_NUMBER = 52  # Lotto Max has drawn from 1-52 since April 2026
INDEX = os.path.join(HERE, "index.html")
ASSETS = ("main.js", "style.css")
FIRST_DRAW = date(2009, 9, 25)
DRAW_DAYS = (1, 4)  # Tuesday and Friday (Tuesday draws began in May 2019)
FIELDS = ["draw", "date"] + [f"n{i}" for i in range(1, 8)] + ["bonus"]


def fetch(day):
    """Return the draw held on `day`, or None if there was no draw that day."""
    url = API.format(day.isoformat())
    req = urllib.request.Request(url, headers={"Accept": "application/json",
                                               "User-Agent": "lottopicker-updater"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                d = json.load(resp)
            break
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                return None
            err = e
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            err = e
        time.sleep(2 ** attempt)
    else:
        raise RuntimeError(f"Could not fetch {url}: {err}")

    drawn = datetime.strptime(d["drawDate"], "%b %d, %Y").date()
    if drawn != day or len(d.get("drawNbrs") or []) != 7:
        return None
    nums = sorted(int(n) for n in d["drawNbrs"])
    return {"draw": int(d["drawNbr"]), "date": drawn.isoformat(),
            **{f"n{i + 1}": n for i, n in enumerate(nums)}, "bonus": d.get("bonusNbr")}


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
    """Point index.html at the current version of each asset file."""
    with open(INDEX) as f:
        html = f.read()
    for name in ASSETS:
        with open(os.path.join(HERE, name), "rb") as f:
            version = hashlib.sha256(f.read()).hexdigest()[:8]
        pattern = r'(["\'])' + re.escape(name) + r'(\?v=[0-9a-f]*)?\1'
        html, found = re.subn(pattern, rf"\g<1>{name}?v={version}\g<1>", html)
        if not found:
            raise RuntimeError(f"index.html does not link to {name}")
    with open(INDEX, "w") as f:
        f.write(html)
    print("Stamped index.html: " + ", ".join(re.findall(r'[\w.]+\?v=[0-9a-f]+', html)))


if __name__ == "__main__":
    if "--stamp" not in sys.argv[1:]:
        build(update_draws())
    stamp_assets()
