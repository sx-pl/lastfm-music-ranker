# Last.fm Music Ranker

**Your listening history. Your rankings. Your music analytics.**

A desktop application for exporting, exploring and ranking Last.fm listening history. Download your scrobbles once, keep a local SQLite database, and create filterable Excel workbooks or interactive listening reports without needing to reconnect to Last.fm.

**Version:** 1.5.0 · **Language:** English · **Primary platform:** Windows 10/11 · **Python:** 3.10+

![Dashboard with synthetic listening history](docs/dashboard.png)

## Features

- Download full listening history through the official Last.fm API, with date-range checkpoints, retries, pause/resume and refresh.
- Import a CSV or open a complete SQLite history database produced by versions 1.2–1.5.
- Generate three filterable Excel rankings: artists, albums and tracks (up to 5,000 entries per category), with ratings from 0.1 to 9.9.
- Browse all-time and yearly rankings, interactive listening charts, music discoveries, taste evolution, album coverage and yearly Wrapped summaries.
- Export a separate 11-sheet analytics workbook.
- Optionally fetch album tracklists and cache them for later offline analysis.
- Keep histories and generated files locally in a separate folder for each profile.

## Requirements

| Requirement | Download / refresh | Offline CSV / SQLite analytics |
| --- | --- | --- |
| Python 3.10+ with Tkinter (Tcl/Tk) and pip | Yes | Yes |
| Packages in `requirements.txt` | Yes, for Excel export | Yes, for CSV/Excel export |
| Internet access | Yes | Only to install missing packages |
| Last.fm username | Yes | A local profile label (must match the owner when opening an existing SQLite history) |
| Last.fm API key | Yes | No |
| Active Last.fm Pro subscription for API key owner | Yes | No |

Last.fm announced that from **December 1, 2026**, API key owners need active Pro for non-scrobbling API methods. This project uses its users' own keys, not a shared developer key. Therefore API download, refresh, connection testing and album tracklist retrieval require a valid key with read access. Existing local CSV and SQLite files can be analyzed without Pro or an API key. See the [announcement](https://support.last.fm/t/api-keys-will-require-pro-from-1st-december/121030), [API documentation](https://www.last.fm/api) and [API terms](https://www.last.fm/api/tos). Policies may change; verify them before subscribing. The application is intended for personal, non-commercial use; commercial or research API usage may require a separate Last.fm license.

## Installation (Windows)

1. Install [Python for Windows](https://www.python.org/downloads/windows/) version 3.10 or later. Include Tcl/Tk, pip and the Python launcher; enable **Add Python to PATH** if offered.
2. Download the project as a ZIP from GitHub (Code → Download ZIP), then extract the entire archive into a writable folder. Do not run files directly inside the ZIP.
3. Double-click `START.vbs`. If Windows Script Host is unavailable, try double-clicking `START_GUI.pyw` or launch it with Python as shown below.
4. If packages are missing, the app asks for permission to install them with pip before an Excel-producing operation. Alternatively, install them yourself in a virtual environment using the commands below.

No compiled executable or installer is included. The source and dependencies are available for inspection.

### Manual setup / development

Open a terminal in the extracted project directory:

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe START_GUI.pyw
```

On Linux, install your distribution's Tkinter package if necessary, then use:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python START_GUI.pyw
```

Windows is the intended platform. Linux can run the Python GUI; macOS has not been validated, and the Open folder button currently expects Windows or `xdg-open`. The VBS launcher is Windows-only and uses the installed Python rather than the virtual environment above.

## Quick start without Last.fm Pro

Try the application before entering any API credentials:

1. Open **Library & export**.
2. Enter `demo_user` as the username (a local label for the fictional sample).
3. Keep the default output folder or choose a writable location.
4. Select **Import CSV** and click **Start**.
5. Choose `examples/demo_history.csv`. It contains 381 entirely synthetic scrobbles across six years.
6. Browse Overview, Rankings, Evolution, Discoveries, Albums and Wrapped. Select a year at the top or choose All time.

The import produces an Excel ranking and loads data into memory for the session. Import the original CSV again in later sessions; CSV import does not create a resumable API SQLite database. No real Last.fm account is needed for this demo.

## Obtain your own Last.fm API key

1. Sign in to Last.fm and check [Last.fm Pro](https://www.last.fm/pro) and the API access policy above.
2. Open the [API account creation form](https://www.last.fm/api/account/create).
3. Register an application with a name such as `Last.fm Music Ranker` and a short description such as `Personal listening history export and analytics`. Supply other fields if the current form requires them.
4. Copy the API key (32 hexadecimal characters) into the app's masked API key field. **Do not enter or share your password or shared secret.** These read operations do not require a Last.fm user session.
5. Click **Test API** to verify read access.

The application sends the key to Last.fm via HTTPS for requested API operations. It never saves the key to its settings or exports. Do not add a real key to the source code, commit it, or put it in screenshots or GitHub issues. See [SECURITY.md](SECURITY.md).

## Download, resume or refresh listening history

1. In **Library & export**, enter the actual Last.fm username. Set the output folder and category limit (1–5,000).
2. Enter your API key and click **Test API**.
3. Select **Download / resume**, then click **Start**. The app creates a local SQLite database, a raw CSV backup and an Excel ranking.
4. To interrupt, click **Stop**. In the next session choose the same output folder and username, enter the key again, then select Download / resume and Start.
5. Use **Refresh** to extend a completed history with more recent scrobbles and recheck earlier ranges. Download / resume on an already complete database uses its saved snapshot instead.

The exporter uses `user.getRecentTracks` with up to 200 records per page. It divides the history into date ranges, saves completed batches and rechecks counts and first-page signatures. Unstable batches are retried or split into smaller ranges. Requests are paced and temporary failures are retried. Large histories can take substantial time and should not be downloaded repeatedly. Stop is cooperative; it may wait for a request or workbook write to finish. Now-playing records are excluded. Listening while exporting is supported: the snapshot has a cutoff time, but late-arriving or edited records can still cause inconsistencies. Edits to older pages that leave both the total and first-page signature unchanged may not be detected. The API does not provide a transactional historical snapshot.

## Open existing data and generate Excel offline

- **Load SQLite:** Enter the username belonging to your existing database and use Browse to select the history file. Select Load SQLite and Start. The app opens the v1.2-compatible schema read-only and validates completion and counts. No API key is needed.
- **Import CSV:** Choose a UTF-8 CSV with one scrobble per row. Recommended header: `artist,album,track,date`. Date may be a Unix timestamp in seconds, ISO 8601, or a date such as `05 Dec 2026, 10:44`. Dates without a timezone are interpreted as UTC. Album may be blank. A headerless four-column CSV in artist, album, track, date order is also supported. Aggregate ranking files are not scrobble histories.
- **Export rankings:** Select the desired year or All time, choose Export rankings and Start, or use Export Excel in Rankings. If a valid database is selected but has not yet been loaded, the app loads it automatically for an all-time report. Load it first to choose a year.
- **Analytics report:** Creates the extended workbook, including all yearly rankings, all-year discoveries, evolution and summaries of the selected period.

For API downloads and refresh, the app always uses the standard database path within the current profile output directory. If you browse to a different database, the app asks before proceeding with an API operation. To update an old database in place, select its original output root. Close the app and back up your files before moving them. Incomplete history databases must be resumed before analytics can load them.

## Analytics views

| View | What it shows |
| --- | --- |
| 01 Overview | Counts of plays, artists, albums and tracks, yearly/monthly bars and top artists. Hover bars for exact counts; click a year to select it. |
| 02 Rankings | Artists, albums, tracks, counts and ratings. Filter by text, sort using column headers and export Excel. |
| 03 Evolution | All-year comparison: new artists, discovery share, top-10 concentration and Jaccard similarity between consecutive years. |
| 04 Discoveries | Artists, albums and tracks first seen in the selected year of the recorded history. All time opens the latest recorded year. |
| 05 Albums | Album coverage, catalog status and matched track counts. Select a row for details. |
| 06 Wrapped | Annual recap with total plays, active days, new artists and top artist/album/track. All time opens the latest recorded year. |

![Yearly Wrapped view using synthetic data](docs/wrapped.png)

### Album coverage

Fetch tracklists for the selected period's most-played albums (default 100, configurable 1–5,000). This action requires API access. Downloaded catalog data is saved in `album_catalog_v13.sqlite3` and reused offline. Coverage is the number of unique heard track titles matched to a catalog divided by the number of unique catalog titles. A missing catalog is unknown, not zero percent. Alternate editions, tags, repeated track titles, incomplete catalog information and title differences can affect accuracy. This is coverage of catalog titles, not a count of complete album listening sessions.

### Ratings (0.1–9.9)

Each category and period is scored independently using rank, not absolute play counts.

| Score | Artists | Albums | Tracks |
| --- | --- | --- | --- |
| 9.9 | 1–25 | 1–100 | 1–250 |
| 9.8 | 26–50 | 101–200 | 251–500 |
| 9.7–0.1 | Remaining entries | Remaining entries | Remaining entries |

These are target tiers for sufficiently large, untied rankings. For smaller rankings the elite tier is capped at roughly 25% of exported rows (at least one). The remaining scores follow a gentler power curve (exponent 1.5). Tied play counts receive the score of the first rank in their tie group, with the lowest group assigned 0.1; if all counts are equal, all receive 9.9. Ties can shift tier boundaries substantially. Scores are numeric, remain fixed when sorting/filtering Excel, and are recalculated when exporting with different periods or limits. They reflect listening frequency, not subjective music quality.

Artist and album names are normalized case-insensitively. A track is grouped by artist and title; the album shown is the most frequently associated nonempty album in the selected period. Unknown albums are excluded from album rankings. First discoveries refer to first recorded scrobbles, not necessarily first-ever listens. Dates and calendar grouping use UTC. No genre metadata is inferred.

## Files and privacy

Default location (relative to the project folder):

```text
Results/
└── <username>/
    ├── <username>_history_v12.sqlite3
    ├── <username>_scrobbles.csv
    ├── Lastfm_ranking_v15.xlsx
    ├── Lastfm_ranking_2025_v15.xlsx
    ├── Lastfm_analytics_v15.xlsx
    ├── Lastfm_analytics_2025_v15.xlsx
    └── album_catalog_v13.sqlite3
```

Files appear depending on operations performed. Older database/cache suffixes are intentional for compatibility; v1.5 reports use new filenames. Existing v1.2–1.4 workbooks are not overwritten. Re-exporting the same v1.5 report requires confirmation. The rankings workbook has `Artists`, `Albums` and `Tracks` sheets with filterable tables and numeric ratings. The analytics workbook has `Evolution`, three yearly ranking sheets, three discovery sheets, `Months`, `Album coverage`, `Wrapped`, and `Methodology`.

The GUI stores username, output folder, selected database path and limit in the user's local settings (`%LOCALAPPDATA%/LastfmMusicRanker/settings_v15.json` on standard Windows configurations, otherwise the home `.config` directory). The API key is not stored. History files are not encrypted; protect them as personal data. CSV backups preserve raw strings, so use the generated XLSX (which disables automatic formula and URL conversion) rather than opening untrusted CSV files directly in spreadsheet software. Never publish your Results directory, private exports, settings, credentials or logs. `.gitignore` is provided as a safeguard, not a guarantee.

## Troubleshooting

| Problem | Suggested action |
| --- | --- |
| START.vbs does not open | Verify Python 3.10+, Tcl/Tk and launcher; try the manual command. Corporate policies may disable VBS. |
| API error 33 / read access denied | Verify that the API key owner has active Last.fm Pro and that the key is valid. |
| HTTP 429 or temporary API failures | Stop and resume later using the same profile directory. Respect rate limits. |
| Inconsistent history | Resume in the same folder; the exporter retries the affected ranges. If repeated failures occur, keep the old database and retry later. |
| Database belongs to another profile | Enter the original username or select the correct database. |
| Cannot open incomplete database | Resume the original API download before analyzing it. |
| Excel file cannot be written | Close it in Excel, check folder permissions and available disk space. |
| Missing album coverage | Fetch tracklists or select the folder containing the existing catalog. |
| Reports are slow | Use a smaller limit or a single year for the ranking report; analytics reports still include all yearly rankings. |

## Project structure and testing

```text
START.vbs                 Windows launcher
START_GUI.pyw             Tkinter interface and background operations
exporter.py               API client and checkpointed SQLite history
analytics.py              Aggregation, ratings and album coverage
reports.py                XLSX report generator
ranker.py                 CSV reader and legacy command-line exporter
requirements.txt          Runtime Python dependencies
test_*.py                 Offline automated tests
examples/demo_history.csv Synthetic sample data
docs/                     Synthetic-data screenshots
.github/workflows/        GitHub Actions tests
```

Run `python -m unittest discover -v` and `python -m py_compile START_GUI.pyw`. Tests use simulated API responses and temporary databases, not live API keys. The included GitHub Actions workflow runs tests on Windows and Linux with Python 3.10 and 3.12 when pushed to GitHub. It does not exercise the GUI or VBS launcher. For development, see [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md).

The original CLI is available as `python ranker.py --csv examples/demo_history.csv --output demo.xlsx` or `python ranker.py --api --user YOUR_USERNAME --output history.xlsx`; the latter asks for a key or reads `LASTFM_API_KEY` from the environment. It is a legacy, non-checkpointed exporter; prefer the GUI for reliable resume, yearly analytics and SQLite. Do not pass keys as command-line arguments.

## Credits and license

Independent project inspired by the export concept of [Ben Foxall's lastfm-to-csv](https://github.com/benfoxall/lastfm-to-csv), not a fork. The application is not affiliated with, endorsed by or an official product of Last.fm or Spotify. Last.fm is a third-party service; its trademarks and data remain subject to the applicable rights and API terms. The proposed [MIT license](LICENSE) applies to the project's own code and documentation, not third-party API data or marks. The repository owner should confirm the copyright holder and licensing before publication.
