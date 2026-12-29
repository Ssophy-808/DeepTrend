# DeepTrend 2.0 baseline — 2026-12-29 (Taipei)

Pinned main commit: `b6122eb4750309c275cdc2ef337ae4fff2eb8acd`. No production app/workflow changed during measurement. Repo is public. There is no committed SQL database: the current app uses Excel/CSV + Streamlit caches.

| Stage | Real local data / result |
|---|---:|
| Watchlist Excel read (235 rows) | 0.190 s |
| Universe Excel read (399 rows; 400 requested) | 0.199 s |
| Score history raw read (21,250 rows; 14.85 MB) | 0.294 s |
| Chip raw read (323,321 rows; 31.85 MB) | 0.776 s |
| Factor raw read (9,000 rows; 1.64 MB) | 0.030 s |
| Score history load/normalize (cold) | 0.384 s |
| Independent second score loader (cold) | 0.373 s |
| Chip load/normalize (cold) | 2.068 s |
| Chip ticker/date filter (data already loaded) | 0.034 s |
| Single-stock score history + labels | 0.126 s |
| Prepare watchlist / universe | 0.030 / 0.042 s |
| Candidate+radar rank | 0.105 s |
| Fast market temperature | 0.028 s |
| Score event validation | 3.223 s |
| Full factor-event replay | 5.620 s |
| 634 rows of score functions, timed with saved input and approximate missing prior MA/close (not a score-parity test) | 0.085 s |
| Streamlit radar script execution (AppTest, all HTTP quotes mocked empty, no browser, 2 runs) | 2.143 s |

Median of three runs unless specified. Local Python/Pandas versions and machine differ from Streamlit Cloud. No SQL query benchmark because no SQL database exists. Deploy HTTP request timed out after 20.14 s with redirect 303 at 19.69 s; no live page-render time can be asserted from that. Local Chromium launch failed due missing binary at /usr/lib/chromium/chromium. Mobile browser measurement later completed (see v2/README.md).

## Actual Actions log

[Run 52367228528](https://github.com/Ssophy-808/DeepTrend/actions/runs/52367228528): 49m35s wall clock (19:19:33 to 20:09:08 UTC 2026-12-28), chip update 67.9s, main analysis 47m37.5s (universe ~42m04s, watchlist ~5m33s after universe), history append ~0.92s, factor update ~2.59s. Two other recent runs ~50m15s and ~34m45s. The official API is queried for four months per stock; every watchlist code currently overlaps universe (235 of 235), and the two loops refetch these histories. Three schedules/day, and a concurrent remote change can trigger the whole update again. Network fetch rather than scoring is the primary batch bottleneck.

## Frontend bottlenecks and correctness

- `app.py` eagerly loads watchlist, prepares columns, requests real-time quotes (50 per request, TTL 10s), and for successful quotes concurrently downloads 3-month official histories. Runs before the navigation dispatch. Also always computes candidate set, then radar repeats candidate computation.
- Radar renders ~235 cards at once. Diagnosis executes all seven Streamlit tab bodies (including K-line downloads, score and chip history loads, Entry events). Multiple independent caches read the same score history file; cache serialization/copies still cost time. No database index can fix network and eager rendering.
- Main outputs: 235 watchlist rows (230 dated 12/28, 5 dated 11/30); 399 market rows (393 dated 12/28, 3 dated 11/30, 1 dated 12/18, 2 dated August). Chip latest date 12/28; 2 universe rows have older chip dates. Preserve these rows, label stale data; never promote a partial quote to a fresh day.
- Existing fast temperature hardcodes `high60=False` and obtains limit counts from `今日漲跌幅` (not persisted in Excel). Preserve its exact semantics where inputs are available; do not interpret unknown fields as real zero. For end-of-day preview, use persisted close and prior available trading-day close; disclose missing data and compare against close-only legacy preparation, not live quotes.
- Existing factor warning overview looks up stock_id using bare code; factor CSV may contain suffixed IDs. Do not silently change formulas during migration.
- Legacy `.github/workflows/update-stock-data.yml` unconditionally fetches/resets origin/main when remote differs: **do not dispatch it on v2**. No schedule in preview workflow; Actions schedules run only on default branch.
- Data source map: `update_chip.py` -> chip.csv + chip_daily; `main.py` -> watchlist/universe results (DT, Entry); `update_history.py` -> date-keyed snapshots; `update_factor_lead_history.py` -> factor events; `app.py` -> ETF Value, radar/candidate, signals, validation, diagnostics, chart, market temperature.
