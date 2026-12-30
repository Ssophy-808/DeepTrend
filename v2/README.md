# DT 2.0 — isolated static preview

**Do not deploy or merge this branch until Cipher approves the cutover.** Main remains the Streamlit production branch; generated files are ignored and never committed in this preview.

## Try locally
From the repo root on branch `v2`:

```bash
pip install -r requirements.txt
python -m unittest discover -s v2/tests -v
node --test v2/tests/test_web.cjs
python -m v2.export
python -m v2.verify
python -m http.server 8766 --bind 127.0.0.1 --directory .v2-preview
```

Open http://127.0.0.1:8766 on the same computer. The browser displays the last complete trading-day snapshot, not intraday quotes. No Streamlit/Python server is needed when the static files are eventually hosted. The preview folder is local and may contain the observation pool; do not publish it or upload it as an artifact without review. The public repo's current watchlist is an existing input, not a holdings or cost-basis table.

## Architecture
- Legacy batch: `update_chip.py`, `main.py`, `update_history.py`, `update_factor_lead_history.py`. No score formula changed.
- `app.py` legacy import guard enables reuse of its existing ETF Value, Entry fallback, diagnostic, candidate, radar, factor, score event and temperature functions without running Streamlit's UI. Its original entry point still runs under Streamlit.
- `v2/export.py`: reads existing Excel/CSV once per build, uses existing functions, partitions by stock, writes content-addressed JSON; manifest is committed atomically only after all objects exist. Unchanged stock fingerprints reuse existing object paths. The generated JSON is a static per-stock index; the source repo contains no SQL database, so adding a DB now would not fix the main bottleneck.
- `v2/web`: self-contained HTML, CSS, JS, no CDN or external requests. 20 cards per view; stock index and tab data load only on demand. The browser only filters/presents precomputed scores; date-range chip sums and chart rendering are local.
- `v2/refresh.py`: private staged post-close runner; fetches using legacy API logic, refreshes the current month every run, caches successful closed months with 7-day expiration and reuses same-ticker histories across pools. Retains last valid per-stock result on date regression, retains whole published manifest if fresh coverage <80%, chip sources not ready, holiday/weekend or failure. Persistent trusted state lives in ignored `.v2-cache`; legacy factor events are recomputed from the affected tail only (10 forward days + 1 lookbehind) when prior state matches the same rules. First run computes full history.
- `.github/workflows/v2-preview.yml`: isolated push-on-v2 offline tests, read-only permissions; no artifact or Pages deployment. Do not manually run the legacy update job on v2 because it can reset to main.

Private end-of-day test (requires access to TWSE/TPEX; no git commit/deploy):

```bash
python -m v2.refresh --dest .v2-preview --cache .v2-cache
```

## Test results (2026-12-29)
Actual saved snapshot: 2026-12-28. Local close-only parity passed: 238 radar rows, 399 market rows, 398 unique stock details. All current score/entry/ETF labels, history score and signal rows, chip rows, factor events and summaries, both market temperatures/groups, pool sync, DT interval event validation and recent threshold tracking match original functions; Entry and diagnostic event calculations tested on representative stocks (top radar, 2330, 0050, 2409, 3260 where present). Four unit tests passed: failure retains manifest, content addressing, month/same-run cache, and incremental factor results match full recomputation for append/repair/truncation.

Browser: local Chromium mobile emulation 390×844, pixel ratio 2, three new browser contexts, first usable card: v1 with **HTTP quote reads mocked empty** 9.219 / 5.004 / 3.571 sec (median 5.004); v2 0.556 / 0.398 / 0.498 sec (median 0.498). V2 first diagnosis 0.177 sec. All seven diagnosis tabs and five main navigation pages exercised, no JS page errors, root horizontal overflow absent. Initial uncompressed HTTP payload about 136 KB (HTML, CSS, JS, manifest, radar), compared with loading full data files only when a detail is selected. These are local emulator measurements, not deployed phone network or real Streamlit cold-start performance.

## Known issues / release gate
- The existing 400-row universe input contains duplicate 3260 (.TW and .TWO); output has 399 rows, 398 distinct codes. Kept duplicate in temperature for parity, shown on health. Do not silently fix before choosing a desired policy.
- Some fallback rows are older than 12/28; individual row dates and stale warnings are shown. Pool totals are based on legacy logic, not an assertion that all rows are fresh.
- Baseline files contain no complete official OHLC archive. Static preview intentionally shows saved close and MA lines when no official OHLC is available; true candles, volume, RSI are emitted when the post-close runner retrieves real OHLC. Live API retrieval, exchange holiday detection via actual data availability, and end-to-end fresh-day score parity are not yet tested.
- Close-only parity compares identical saved inputs; not intraday values. The old fast temperature always sets 60-day high false and has missing close-to-close change % for many rows. Its rules are preserved; preview explicitly labels unavailable inputs. Official OHLC path supplies actual percent changes when close/date match.
- Existing diagnosis warning overview compares bare stock code with factor IDs that can include exchange suffix; left untouched for parity, full factor events are available via the factor tab. Recommend a separate correctness fix after review.
- No long-term return/prediction claims established by this migration.
- The planned post-close schedule is supplied as a disabled example, not installed on default branch. For future rollout, confirm whether observation-pool data is public; no holdings/quantity/source credentials/private notes allowed. Serve only the allowlisted output, not repo root. If the observation pool must be confidential, use authenticated hosting or a separate private data endpoint instead of public Pages.
- Before switch: run fresh-day v2 refresh and old workflow in isolation (do not dispatch old updater on v2), compare scores/signals, verify official K-line parity, check real mobile network speed and failure/holiday behavior, then approve scheduling and hosting. Keep old app as rollback.

## Preview usability fixes (2026-12-29)
Invalid lookups clear prior results and invalidate pending reads; submit by the View button or Enter. Wide tables put identifiers first and keep them sticky, with a period selector (mobile defaults to 5 days) and Chinese labels/percentage units. Unavailable sort fields are disabled; unavailable temperature inputs display as missing while legacy scoring stays unchanged. Empty chip ranges and missing chip fields no longer display fabricated totals.


## Browser regression matrix
After `python -m v2.export`, run `pip install playwright`, `python -m playwright install chromium`, then `python -m v2.tests.browser_preview`. Chromium opens an isolated context at 1280, 768, 390, 375 and 320 pixels, checks every main page and diagnosis tab, and expands temperature/health tables. It catches whole-page overflow, sticky identifier regressions, invalid lookup residue, period selection, empty chip ranges and browser errors. Reports and screenshots stay under ignored `.v2-preview/browser-qa`; CI does not upload them. Tests route the existing preview files directly into the browser, so they validate rendering and interactions independently of HTTP transport. Windows can require `NODE_OPTIONS=--use-system-ca` when downloading Chromium with a system-trusted certificate.

The 768px expanded temperature panels now constrain their grid columns, narrow date controls wrap with visible labels, and chart margins accommodate large institutional-volume axis labels.


## Firefox and WebKit compatibility
Install all engines with `python -m playwright install chromium firefox webkit`. The same complete matrix runs with `python -m v2.tests.browser_preview --browser firefox` or `--browser webkit`. Non-Chromium results default to `.v2-preview/browser-qa-firefox` and `.v2-preview/browser-qa-webkit`. All three engines run in the isolated v2 CI, without deploying or uploading preview data. Firefox uses viewport-only checks because Playwright does not support its mobile-device emulation; WebKit uses mobile/touch contexts at phone widths. Playwright WebKit tests the Safari engine family, not the actual macOS/iOS Safari application.

Stock lookup handles Enter explicitly while respecting IME composition. Chip dates validate on input as well as change, so WebKit does not retain old totals until blur.

Date identifier columns stay on one line across browser fonts, including narrow Firefox layouts.
