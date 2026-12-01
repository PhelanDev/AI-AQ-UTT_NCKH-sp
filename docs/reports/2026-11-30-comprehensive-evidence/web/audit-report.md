# Read-only frontend audit — November 30, 2026

Verdict: **NOT READY for sign-off on frontend freshness, AQI consistency, and accessible forecast access.** The supplied Chromium integration smoke passes, but additional browser probes reproduce eight medium and two low findings. No repository files were edited.

The complete reviewed surface is `D:\AQ\pi\web\index.html` plus `D:\AQ\tests\dashboard_browser_smoke.py` as integration reference. This is a full current-file audit, including pre-existing behavior, rather than a review confined to the dirty diff. Backend source was not audited; its public responses were exercised only through isolated integration servers, following the smoke script.

## Provenance and hashes

- HEAD at start/end: `31c72fee908cc21a1d01162e148d05a5651f4cc6`.
- HTML: **2,131 lines; 86,888 bytes**. SHA-256: `F6D49048F2C27D7FE7F628C923F3442665C90D87D98EE0B9852776A8E94C34E7`.
- Smoke reference: **82 lines; 4,622 bytes**. SHA-256: `DEB879C125ACAAC4CEE1C8251B68E9997DD4E7DFEF9B0AAD2C8F75E927DACF05`.
- Both hashes are identical at the beginning and end. The existing HTML dirty diff is 112 additions / 39 deletions; this audit does not attribute that diff to itself.
- All evidence, scripts, snapshots, downloaded libraries, npm cache, and configured browser temporary files are under this unique evidence directory. Python filesystem audit hooks protected integration runs against writes elsewhere; both blocked-write lists are empty.
- The GitNexus index identified by the requester belongs to `E:\AQ`. It was not trusted or refreshed: this read-only audit uses `D:\AQ` source, recorded API responses, Node parsing, and Chrome runtime evidence. No graph-backed impact or taint completeness is claimed.

## Findings

All anchors below are in `pi/web/index.html`. Machine-readable detail is in `findings.json`.

1. **[MEDIUM] WEB-01 — line 1951; also 2077: a transport failure leaves a good AQI card indefinitely.** Start with PM2.5=10 / AQI=20, abort telemetry, then advance the clock two hours. The footer reports connection loss, but the card still says `Tốt` with outdoor-activity advice and the header still says online. `updateLiveClock()` ages only `LIVE` data, while the failure handler changes the retained status to `NETWORK_ERROR`. **Fix:** separate connectivity from sample freshness and update the prominent card/indicator while continuing to age retained data. Evidence: `network_loss_state`, `network_loss_after_two_hours` in `browser-probes.json`.

2. **[MEDIUM] WEB-02 — line 1632; tooltip duplication at 1769: forecast AQI classification conflicts with the API/card.** A real isolated-server packet with PM2.5=151 returns `vn_aqi=201`. `getAqiCategory(201)` says `Rất Xấu`; `getPm25Classification(151)` says `Nguy Hại`. The tooltip repeats the premature hazardous threshold, while `aqi_pred` is available from the API. **Fix:** use the same canonical AQI classifier and API AQI values for card, HUD, and tooltip. Cover the PM=150 and PM=250 boundaries. Evidence: `api-warmup-contract.json`, `real_pm151_classification_disagreement` in `additional-probes.json`.

3. **[MEDIUM] WEB-03 — line 1991; map equivalent at 1962: forecast/map failures silently retain old results.** After successful loads, return HTTP 503 for forecast/map while telemetry stays healthy. The chart retains all 25 plotted values and its next-hour HUD; the map keeps its old overlay. No failed-refresh or last-success indication appears. HTTP failures return early; transport/JSON failures only log. **Fix:** maintain error/freshness state per panel, label retained results with origin and age, or clear them on failure. Evidence: `forecast_503_retained`, `map_503_retained` in `browser-probes.json`.

4. **[MEDIUM] WEB-04 — line 1903: late older responses overwrite newer LIVE telemetry.** Hold request A, resolve B for PM2.5=90, then resolve A for PM2.5=20 sampled only 15 seconds earlier. The value rolls back from `90.0` to `20.0` and remains `LIVE`. The timer and manual refresh can overlap; there is no ordering/cancellation guard. Map/forecast use the same pattern, though the numeric rollback was directly demonstrated for telemetry. **Fix:** guard response generations or cancel superseded requests, reject backwards current-sample timestamps, and bound requests. Evidence: `fresh_response_race` in `additional-probes.json`.

5. **[MEDIUM] WEB-05 — line 24; also 27 and 2086: a pending optional CDN blocks the entire dashboard.** Hold only Leaflet's script request pending; serve everything else normally. After two seconds the document is still loading, has no body or measurement element, and has issued zero API requests. Fail that request and the dashboard immediately starts its three API requests. **Fix:** bootstrap telemetry independently; load optional visualization libraries asynchronously and initialize them when their DOM/library are ready, or serve dependable local assets. Merely adding `defer` while retaining a `DOMContentLoaded` dependency still postpones polling. Evidence: `cdn-startup-probe.json`.

6. **[MEDIUM] WEB-06 — line 1264; related handlers 1741/1841 and guards 2004/2016: hourly forecast data lacks a keyboard-accessible or independent representation.** Chrome's accessibility tree exposes an unnamed Canvas with only a model-method description. The canvas has no fallback content, table, selector, or keyboard handler. Keyboard users cannot reveal hours 2–24 and their intervals; mouse/touch users can. With Chart.js blocked, a successful forecast leaves `--` and `Đang tải` indefinitely. **Fix:** render an accessible data table or hour control and state independently of Chart.js, give the chart a useful name/description, and explicitly report unavailable visualizations. Evidence: `canvas_accessibility`, `canvas_ax_nodes`, `keyboard_tab_stops`, `blocked_cdn_forecast`, and `accessibility-tree.json`.

7. **[MEDIUM] WEB-07 — line 416: light mode hides measurement units.** Apply light mode and wait for transitions. A non-AQI card is white, but `.card-unit` remains 50%-alpha white; its composited text is white on white. PM2.5, Celsius, and CO2 units disappear. **Fix:** use a theme-aware text color token. Evidence: `light_units_after_transition` in `additional-probes.json`, `light-units.png`.

8. **[MEDIUM] WEB-08 — line 1980; also resize at 2095: polling discards the user's map view.** Pan to `[21.01, 105.82]`, then invoke the normal successful map refresh. It immediately returns to `[20.983688, 105.797477]`; this refresh runs every 15 seconds. **Fix:** preserve map center/zoom during refresh/resize and center only initially or through the existing center-station button. Evidence: `recenter_on_map_poll` in `additional-probes.json`.

9. **[LOW] WEB-09 — line 1690; also 1647/1796: indexed hour labels conceal the forecast's actual timeline.** The real captured response has `measured_at=2026-11-30T16:06:46Z`, reference `16:00:00Z`, and first horizon `17:00:00Z`. That horizon is 53m14s after the displayed measurement but says `+1h Tới`. The client neither uses returned horizon timestamps nor exposes their reference. **Fix:** use the API timeline and show the forecast origin/age; anchor any relative labels explicitly to the model reference. Evidence: `actual_horizon_timestamps_ignored` in `additional-probes.json` and the original API capture. This is a timeline-label issue; the telemetry UTC-to-Vietnam conversion itself passed.

10. **[LOW] WEB-10 — line 2060: a manual refresh transport failure has no user-visible outcome.** Produce a 401 on one attempt and abort the next POST. The old token-required message remains, the new error appears only in the console, and the button returns to normal. **Fix:** set an attempt-specific failure message in `catch` and replace previous messages. Evidence: `manual_401`, `manual_network_error` in `browser-probes.json`.

## Complete read coverage

Reachability/severity clarification for the main report: WEB-02 is medium because a valid PM value is assigned a conflicting health category. The real API's PM=151/AQI=201 result and both classifiers were executed. A new GRU forecast exceeding 150 was not forced; the same erroneous classifier also handles the measured current point of any populated chart and its tooltip. WEB-04 is medium and requires overlapping requests (a delayed 15-second poll or a manual refresh during a poll); a 15-second-old response overwriting a fresh LIVE sample was executed. WEB-08 is medium because every successful ordinary map poll, without a network failure, interrupts a chosen map view. WEB-07 is medium because ordinary light-mode activation makes the measurement units unreadable, without malformed data or an exceptional environment.

Every line was read, in contiguous ranges 1–200, 201–600, 601–1000, 1001–1400, 1401–1780, and 1781–2131. The 82-line integration reference was also read in full. This is complete read coverage, not a claim of instrumented 100% branch coverage.

| Lines | Surface reviewed | Verification |
| --- | --- | --- |
| 1–28 | Metadata, language, early theme, external styles/scripts and integrity | Node parse; storage-denial startup; hard-blocked and deliberately stalled CDN probes |
| 29–457 | Tokens, color themes, header, metric cards, typography and sparklines | Both themes; delayed computed unit colors; real numeric/null readings |
| 458–876 | Map/forecast layouts, controls, legend, canvas, footer | Chrome render, map and chart initialization, actual 25×25 grid and 24-step responses |
| 877–1049 | All mobile/responsive CSS breakpoints | Widths 320, 390, 768, 1050, 1280; no page horizontal overflow |
| 1050–1295 | Complete semantic HTML, buttons, data labels, chart and offscreen canvas | Duplicate-ID scan; actual keyboard tab order; Chrome accessibility tree; mobile/light screenshots |
| 1296–1431 | State and theme engine | Initial system theme, explicit light, cycling, OS changes both ways, denied storage, chart theme update |
| 1432–1628 | Center control, AQI/color functions, map setup, grid transform, horizon switching | Actual marker/grid contract; all six horizon buttons; north/south orientation; alpha/color tolerance; popup/center; refresh view preservation failure |
| 1629–1846 | HUD, classifications, chart, hover/touch scrubbing | 25-point alignment and y extents; current and 24 predicted steps; p10/p90 indexes 1/12/24; hover and touch; API AQI mismatch |
| 1847–1956 | SVG sparkline, numeric formatting, telemetry/status/history | Zero/one/multiple points; null/nonfinite filtering; exact path coordinates; real NO_DATA and LIVE payloads; simulated STALE/fault/error statuses; hostile status string; overlap race |
| 1957–2066 | Map/forecast fetches and manual cycle | Real completed/empty responses; method variants; absent libraries; HTTP 401/503, aborted requests, old-data retention and action feedback |
| 2067–2131 | Sample clock, freshness, startup, resize, periodic polling | Original clock-stability assertion; UTC ISO plus epoch seconds; >1800s boundary; offline clock aging; resize and independent CDN-startup probe |

All **22 named JavaScript functions** were inspected; the inventory and exact declaration lines are in `node-static-checks.json`. Both inline scripts parsed under Node v24.19.0. No duplicate IDs were found. Browser execution exercised the named functions through startup, UI handlers, or direct calls; no numerical branch-coverage percentage was measured.

## API and numerical contract results

- `/api/telemetry`: JSON numbers and nullable sensor values match `setReading`. Missing CO2/VOC are shown as `--`; zero is not fabricated. Real `history` order/backfill behavior passed the supplied smoke, and finite history values generate the expected SVG paths.
- The API supplies `timestamp` as UTC ISO text and `timestamp_epoch` in seconds. The client uses milliseconds only for `Date.now()` and divides by 1000 for the age calculation. Actual `2026-11-30T16:06:46Z` displayed as `23:06:46 30/11/2026` in Vietnam. The original sample clock does not advance without a new measurement.
- Client age testing remains LIVE at exactly 1800 seconds and becomes STALE at 1801 seconds; the failure-state bypass is WEB-01. API-supplied `NO_DATA`, `STALE`, `SENSOR_FAULT`, `LIVE`, and `INFERENCE_ERROR` labels were exercised. `DEGRADED` and `demo_mode=true` add their suffixes. `demo_mode=false` removes the DEMO suffix.
- `/api/forecast`: real `COMPLETED` contains 24 predictions, 24 lower/upper values, `current_pm25`, method, `measured_at`, `inferred_at`, model reference and horizon timestamps. The display correctly prepends one measured point, indexes interval arrays at `index-1`, and produces 25 chart points. The returned timeline is omitted as documented in WEB-09.
- All-available chart fixture: measured=80, predictions=81…104, threshold=50 gives y limits 45…110 as expected. Real 24th-step PM/interval and hover/touch 12th-step values agree with the response.
- Empty forecast arrays clear data with Chart.js present. `INSUFFICIENT_HISTORY`, `MISSING_CHANNELS`, `STALE`, `NO_DATA`, and `INFERENCE_ERROR` produce the corresponding HUD status. Without Chart.js those state updates are also skipped: WEB-06.
- Known GRU and Holt method descriptions and unknown-method fallback were exercised. No claim about which method ought to be the deployment default is made here.
- `/api/map`: actual bounds and all six complete horizons contain 25×25 PM/opacity arrays; row 24 maps north and row 0 maps south. Marker coordinates match the station. The alpha formula yields byte 178 for opacity 1 and transparent values at the threshold. Canvas premultiplication round-trip changes one red channel from 127 to 128; a one-channel-unit tolerance passed and is not reported as a defect.
- All horizon buttons select the intended unique button. The real warmup API returns an empty horizon map, and a real empty response removes the old overlay. A synthetic partial-horizon fixture retained an old overlay until the next poll, but the real endpoint did not produce that shape; **that candidate was excluded from findings**.
- `/api/trigger_cycle`: 401 feedback works; transport failure feedback does not (WEB-10). All four client API paths and request use were reviewed; no backend implementation audit was performed.

## DOM insertion and accessibility scope

No exploitable first-party DOM insertion was found in the complete source. API labels use `textContent`; numeric channels require finite numbers; SVG paths are created with DOM methods after finite filtering; the Leaflet popup template is static. No `innerHTML`, `outerHTML`, `document.write`, `eval`, or `insertAdjacentHTML` token appears in the file. A hostile status value containing an `<img onerror>` remained literal text, inserted zero images, and did not execute. This does not audit the internals of third-party libraries or establish a server-header/security-policy review.

Accessibility verification used the Chrome accessibility tree, computed colors, DOM attributes, actual Tab navigation, and hour access through hover/touch. It reproduced WEB-06/07. Native theme/manual/map buttons were operable; the center button opens the popup. The map horizon selection is exposed visually through a class only, without a selected/pressed state; this is an additional accessibility limitation to address alongside an accessible map/data representation. No screen reader application or formal conformance suite was run.

## Tests, evidence and limits

- Original `tests/dashboard_browser_smoke.py`: **PASS** in Chrome `158.0.8127.88`, external dependencies blocked, zero page errors, width 390. The evidence wrapper invokes the unchanged original file and captures API payloads before/after.
- `audit_browser.py`: **44 recorded observations**, including reproduced failure scenarios. Six explicit expected-value checks passed. Expected transport/CDN errors are retained in the console log; uncaught page errors were zero.
- `audit_additional.py`: **18 recorded observations** replaying real contracts and testing additional integration, timing, UI, hover/touch, and color cases. Both explicit OS-theme assertions passed. No explicit expectation failed in the final run.
- `probe_cdn_startup.py`: independently proves initial rendering/polling is blocked by a pending optional script and resumes after that script fails; zero page errors.
- `frontend-metadata-probe.json`: validates DEMO flag presentation and Holt/unknown method text with dependencies blocked.
- `static_checks.cjs`: parses both inline scripts, records IDs/API paths and inventories 22 functions. `node-static-checks.json` records the result and source hash.
- `source-manifest-start.json` and `source-manifest-end.json` prove target/reference stability. `api-contract-captures.json` and `api-warmup-contract.json` preserve actual integration responses. `findings.json` is the machine-readable finding list.
- Evidence screenshots: `mobile.png`, `light-units.png`, and a synthetic partial-horizon screenshot retained only as an excluded probe.
- Chrome was the only tested browser. Tile providers were deliberately blocked; no live tile reliability/terms, Firefox/Safari behavior, screen-reader speech, full performance benchmark, or complete backend/firmware/model audit is claimed.
- Primary public-document lookups were attempted with `web.run`; the tool returned no usable content. Findings rely on local source and executed browser/API evidence, not unverified public specifications, legal requirements, or compatibility claims.
- The main agent's reported **802 pytest passes / 4 failures** and its GRU-vs-README and persisted-DEMO findings are handoff context, not tests or backend findings produced by this audit. The frontend shows `(DEMO)` only when the API flag is true; it cannot reconstruct lost persistence provenance from an API flag set false.

## Modern Web Guidance

I read the requested `modern-web-guidance/SKILL.md` first, ran `npx.cmd ... list --skill-version 2026_11_09-5bcc021b` for this broad audit, retrieved and read `accessibility`, `js`, `security`, `dark-mode`, and `responsive-design`, and checked the implementation against them. This was a read-only audit, so I applied no code changes. The CLI reported a newer skill-file version; the requested local instructions were retained.
