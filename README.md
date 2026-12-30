# lottopicker.github.io

Lotto Picker is a web app with statistics for Lotto Max draws: the latest results, how often each number from 1 to 52 is drawn, and the average, median and mode of each of the seven winning numbers. It can be installed on a phone or computer from the browser.

## How it updates

A GitHub Actions workflow (`.github/workflows/update-data.yml`) runs the morning after every Tuesday and Friday draw (15:30 UTC, about 12 hours after the 10:30 p.m. ET draw). It runs `update_data.py`, which downloads new draws into `lottomax_draws.csv` and rebuilds `data.json`, then commits the changes. Draws come from BCLC PlayNow; BCLC refuses GitHub's servers, so there the script uses the official Atlantic Lottery results instead (the same national Lotto Max results). The page loads `data.json` fresh on every visit, and checks again while it stays open.

To run an update yourself:

```bash
python3 update_data.py
```

To check the data source, `python3 update_data.py --verify` re-fetches the last 6 saved draws and compares them.

After editing `main.js` or `style.css`, run `python3 update_data.py --stamp` so browsers load the new files.
