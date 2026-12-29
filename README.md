# lottopicker.github.io

Lotto Picker is a web app with statistics for Lotto Max draws: the latest results, how often each number from 1 to 52 is drawn, and the average, median and mode of each of the seven winning numbers. It can be installed on a phone or computer from the browser.

## How it updates

A GitHub Actions workflow (`.github/workflows/update-data.yml`) runs after every Tuesday and Friday draw. It runs `update_data.py`, which downloads new draws from BCLC PlayNow into `lottomax_draws.csv` and rebuilds `data.json`, then commits the changes. The page loads `data.json` fresh on every visit, and checks again while it stays open.

To run an update yourself:

```bash
python3 update_data.py
```

After editing `main.js` or `style.css`, run `python3 update_data.py --stamp` so browsers load the new files.
