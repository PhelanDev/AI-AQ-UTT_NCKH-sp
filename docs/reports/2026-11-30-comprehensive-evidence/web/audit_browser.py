import base64
import hashlib
import json
import os
from pathlib import Path
import time
import urllib.request

ROOT = Path(__file__).resolve().parent
os.environ['TEMP'] = os.environ['TMP'] = str(ROOT)
from playwright.sync_api import sync_playwright

LIBS = {
    'leaflet.js': 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js',
    'leaflet.css': 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css',
    'chart.js': 'https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js',
}
for filename, url in LIBS.items():
    path = ROOT / filename
    if not path.exists():
        with urllib.request.urlopen(url, timeout=30) as res:
            path.write_bytes(res.read())
(ROOT / 'dependency-hashes.json').write_text(json.dumps({name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in LIBS}, indent=2))

now = int(time.time())
def telemetry(**overrides):
    result = dict(pm25=80, pm10=110, temp_c=26, rh_percent=70, co2_ppm=None,
                  gas_proxy=None, vn_aqi=160, timestamp=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now)),
                  timestamp_epoch=now, data_status='LIVE', measurement_quality='DEGRADED',
                  history=[dict(pm25=40, vn_aqi=90, temp_c=24, co2_ppm=None),
                           dict(pm25=80, vn_aqi=160, temp_c=26, co2_ppm=None)])
    result.update(overrides)
    return result

def forecast(**overrides):
    result = dict(status='COMPLETED', method='single_station_gru_4ch', current_pm25=80,
                  timestamp=now, pm25_pred=list(range(81,105)),
                  pm25_p10=list(range(71,95)), pm25_p90=list(range(91,115)))
    result.update(overrides)
    return result

def map_payload(current_only=False):
    grid = [[12 if row < 12 else 151 for col in range(25)] for row in range(25)]
    horizons = {key: dict(pm25_grid=grid, opacity_grid=[[1]*25 for _ in range(25)])
                for key in (['current'] if current_only else ['current','+1h','+3h','+6h','+12h','+24h'])}
    return dict(web_map=dict(bounds=dict(lat_min=20.98,lat_max=20.99,lon_min=105.79,lon_max=105.80),
                             horizons=horizons,markers=[dict(lat=20.983688,lon=105.797477)]))

results = []
def record(name, observed, expected=None):
    entry = dict(name=name, observed=observed)
    if expected is not None:
        entry['expected'] = expected
        entry['pass'] = observed == expected
    results.append(entry)
    (ROOT / 'browser-probes.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(entry, ensure_ascii=False), flush=True)

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe',
                                headless=True, args=['--disable-breakpad','--disable-crash-reporter'])
    context = browser.new_context(viewport=dict(width=1280,height=900), timezone_id='Asia/Ho_Chi_Minh', color_scheme='dark')
    page = context.new_page()
    page_errors = []
    console_errors = []
    page.on('pageerror', lambda error: page_errors.append(str(error)))
    page.on('console', lambda message: console_errors.append(message.text) if message.type == 'error' else None)
    payloads = {'telemetry': telemetry(), 'forecast': forecast(), 'map': map_payload()}
    failures = {}
    external = {'enabled': True}

    def route_handler(route):
        url = route.request.url
        if url == 'http://aq.audit/':
            route.fulfill(body=(ROOT/'index.snapshot.html').read_bytes(), content_type='text/html; charset=utf-8')
        elif '/api/' in url:
            name = url.rsplit('/',1)[-1]
            if name in failures:
                failure = failures[name]
                if failure == 'abort': route.abort()
                else: route.fulfill(status=failure, body='{}', content_type='application/json')
            else:
                route.fulfill(json=payloads.get(name, {'success':True}))
        elif external['enabled'] and 'leaflet@1.9.4/dist/leaflet.js' in url:
            route.fulfill(body=(ROOT/'leaflet.js').read_bytes(), content_type='application/javascript', headers={'Access-Control-Allow-Origin':'*'})
        elif external['enabled'] and 'leaflet@1.9.4/dist/leaflet.css' in url:
            route.fulfill(body=(ROOT/'leaflet.css').read_bytes(), content_type='text/css', headers={'Access-Control-Allow-Origin':'*'})
        elif external['enabled'] and 'chart.umd.min.js' in url:
            route.fulfill(body=(ROOT/'chart.js').read_bytes(), content_type='application/javascript')
        else:
            route.abort()

    page.route('**/*', route_handler)
    page.goto('http://aq.audit/', wait_until='networkidle')
    page.wait_for_timeout(100)
    # Prevent automatic refreshes from disturbing deterministic probes.
    page.evaluate('for(let n=1;n<1000;n++)clearInterval(n)')
    record('runtime', page.evaluate('({chart:Chart.version,leaflet:L.version})'))
    record('baseline_chart', page.evaluate('({points:forecastChart.data.datasets[0].data.length,labels:forecastChart.data.labels.length,first:forecastChart.data.datasets[0].data[0],last:forecastChart.data.datasets[0].data.at(-1),yMin:forecastChart.options.scales.y.min,yMax:forecastChart.options.scales.y.max})'),
           dict(points=25, labels=25, first=80, last=104, yMin=45, yMax=110))
    record('baseline_hud', page.locator('#forecastHudBar').inner_text())
    record('gas_absence', [page.locator('#'+id).inner_text() for id in ['valCo2','valGasProxy']], ['--','--'])
    record('map_orientation', page.evaluate('(()=>{const c=offscreenHeatmapCanvas.getContext("2d"); return {north:Array.from(c.getImageData(0,0,1,1).data),south:Array.from(c.getImageData(0,24,1,1).data)}})()'),
           dict(north=[128,29,29,178],south=[16,185,129,178]))  # Canvas alpha round-trip rounds the red channel by one.
    record('horizon_selection', page.evaluate('(()=>{return ["current","+1h","+3h","+6h","+12h","+24h"].map(h=>{switchHorizon(h);return [h,...Array.from(document.querySelectorAll(".btn-horizon.active"),b=>b.textContent)]})})()'))
    page.evaluate("switchHorizon('current')")
    payloads['map'] = map_payload(True)
    page.evaluate('fetchMapData()')
    record('unavailable_horizon_overlay', page.evaluate('(()=>{switchHorizon("+24h");return {requested:currentHorizon,available:Object.keys(webMapData.horizons),visible:!!heatmapOverlay&&leafletMap.hasLayer(heatmapOverlay)}})()'))
    page.screenshot(path=str(ROOT/'missing-horizon.png'), full_page=True)
    page.evaluate('fetchMapData()')
    record('unavailable_horizon_after_next_poll', page.evaluate('!!heatmapOverlay'), False)
    page.evaluate("switchHorizon('current')")

    failures['forecast'] = 503
    page.evaluate('fetchForecastData()')
    record('forecast_503_retained', page.evaluate('({points:forecastChart.data.datasets[0].data.length,firstForecast:forecastChart.data.datasets[0].data[1],method:forecastMethodStatus.textContent,hud:forecastHudBar.textContent})'))
    failures['map'] = 503
    page.evaluate('fetchMapData()')
    record('map_503_retained', page.evaluate('!!heatmapOverlay'), True)
    failures.clear()

    payloads['telemetry'] = telemetry(pm25=10, vn_aqi=20)
    page.evaluate('fetchTelemetry()')
    failures['telemetry'] = 'abort'
    page.evaluate('fetchTelemetry()')
    record('network_loss_state', page.evaluate('({status:stationDataStatus.textContent,badge:badgeAqiCategory.textContent,advice:aqiAdvice.textContent,header:document.querySelector(".telemetry-indicator").textContent.trim(),pm:valPm25.textContent})'))
    page.evaluate('Date.now=()=> (latestTelemetry.timestamp_epoch+7200)*1000; updateLiveClock()')
    record('network_loss_after_two_hours', page.evaluate('({status:latestTelemetry.data_status,badge:badgeAqiCategory.textContent})'))
    page.evaluate('Date.now=()=>new Date().getTime()')
    failures.clear()

    payloads['telemetry'] = telemetry()
    page.evaluate('fetchTelemetry()')
    record('stale_clock_boundary', page.evaluate('(()=>{Date.now=()=>(latestTelemetry.timestamp_epoch+1800)*1000;updateLiveClock();const exact=latestTelemetry.data_status;Date.now=()=>(latestTelemetry.timestamp_epoch+1801)*1000;updateLiveClock();return {exact,above:latestTelemetry.data_status,badge:badgeAqiCategory.textContent}})()'))
    page.evaluate('Date.now=()=>new Date().getTime()')

    record('overlapping_telemetry', page.evaluate('''async()=>{
      const original=window.fetch; const old={...latestTelemetry,pm25:20,timestamp_epoch:1700000000,timestamp:'2023-11-14T22:13:20Z',data_status:'LIVE'};
      const fresh={...old,pm25:90,timestamp_epoch:1700000900,timestamp:'2023-11-14T22:28:20Z'};
      let resolveOld;window.fetch=()=>new Promise(resolve=>resolveOld=resolve);
      const a=fetchTelemetry();window.fetch=async()=>({ok:true,json:async()=>fresh});await fetchTelemetry();
      const newest=valPm25.textContent;resolveOld({ok:true,json:async()=>old});await a;window.fetch=original;
      return {newest,afterOldResponse:valPm25.textContent,timestamp:latestTelemetry.timestamp};
    }'''))

    payloads['telemetry'] = telemetry(data_status='<img src=x onerror="window.auditXss=true">',vn_aqi=None)
    page.evaluate('fetchTelemetry()')
    record('injection_payload', page.evaluate('({literal:stationDataStatus.textContent,executed:!!window.auditXss,insertedImages:stationDataStatus.querySelectorAll("img").length})'))
    payloads['telemetry'] = telemetry(vn_aqi=None)
    page.evaluate('fetchTelemetry()')
    record('valid_pm_missing_aqi_sparklines', page.evaluate('({pm:valPm25.textContent,history:latestTelemetry.history.length,paths:sparklinePm25.querySelectorAll("path").length})'))

    payloads['telemetry'] = telemetry()
    page.evaluate('fetchTelemetry()')
    for status in ['NO_DATA','STALE','SENSOR_FAULT','LIVE','INFERENCE_ERROR']:
        payloads['telemetry'] = telemetry(data_status=status)
        page.evaluate('fetchTelemetry()')
        record('telemetry_status_'+status, page.locator('#stationDataStatus').inner_text())
    payloads['telemetry'] = telemetry()
    page.evaluate('fetchTelemetry()')
    record('timestamp_utc_formatting', page.locator('#telemetryTime').inner_text())

    record('classification_boundaries', page.evaluate('[12,12.01,25,25.01,37.5,50,50.01,80,80.01,150,150.01].map(v=>({pm:v,map:pm25ToRgb(v),hud:getPm25Classification(v).label}))'))
    record('sparkline_calculation', page.evaluate('(()=>{renderSparkline("sparklinePm25",[10,20,null,NaN,30],"#000");return Array.from(sparklinePm25.children,n=>n.getAttribute("d"))})()'))
    record('canvas_accessibility', page.evaluate('({tabindex:forecastChart.canvas.tabIndex,role:forecastChart.canvas.getAttribute("role"),label:forecastChart.canvas.getAttribute("aria-label"),fallback:forecastChart.canvas.innerText,describedby:forecastChart.canvas.getAttribute("aria-describedby"),tables:document.querySelectorAll("table").length,rangeControls:document.querySelectorAll("input[type=range],select").length})'))
    cdp = context.new_cdp_session(page)
    cdp.send('Accessibility.enable')
    nodes = cdp.send('Accessibility.getFullAXTree')['nodes']
    (ROOT/'accessibility-tree.json').write_text(json.dumps(nodes,ensure_ascii=False,indent=2),encoding='utf-8')
    record('canvas_ax_nodes', [{key:node.get(key) for key in ['role','name','description','ignored']} for node in nodes if node.get('role',{}).get('value') == 'Canvas'])
    page.locator('#btnThemeToggle').focus()
    tab_stops = []
    for i in range(22):
        page.keyboard.press('Tab')
        tab_stops.append(page.evaluate('({tag:document.activeElement.tagName,id:document.activeElement.id,text:(document.activeElement.textContent||"").trim().slice(0,50)})'))
    record('keyboard_tab_stops',tab_stops)

    for width in [320,390,768,1050,1280]:
        page.set_viewport_size(dict(width=width,height=900))
        page.wait_for_timeout(150)
        record('layout_'+str(width),page.evaluate('({viewport:innerWidth,scroll:document.documentElement.scrollWidth,main:document.querySelector("main").getBoundingClientRect().width,chart:forecastChart.canvas.getBoundingClientRect().width})'))
    page.set_viewport_size(dict(width=390,height=844))
    page.screenshot(path=str(ROOT/'mobile.png'),full_page=True)
    page.evaluate('cycleThemeMode()')
    record('theme_light',page.evaluate('({mode:currentThemeMode,resolved:document.documentElement.dataset.theme,unit:getComputedStyle(document.querySelector(".card-unit")).color,background:getComputedStyle(document.querySelector(".card")).backgroundColor})'))
    context.set_default_timeout(5000)
    failures['trigger_cycle'] = 401
    page.evaluate('triggerManualCycle()')
    record('manual_401',page.locator('#stationDataStatus').inner_text())
    failures['trigger_cycle'] = 'abort'
    page.evaluate('triggerManualCycle()')
    record('manual_network_error',page.locator('#stationDataStatus').inner_text())
    failures.clear()

    for status in ['INSUFFICIENT_HISTORY','MISSING_CHANNELS','STALE','NO_DATA','INFERENCE_ERROR']:
        payloads['forecast'] = forecast(status=status,pm25_pred=[],pm25_p10=[],pm25_p90=[])
        page.evaluate('fetchForecastData()')
        record('forecast_empty_'+status,page.evaluate('({points:forecastChart.data.datasets[0].data.length,hud:hudAqiPill.textContent,method:forecastMethodStatus.textContent})'))

    payloads['forecast'] = forecast()
    external['enabled'] = False
    page.reload(wait_until='networkidle')
    page.evaluate('for(let n=1;n<1000;n++)clearInterval(n)')
    record('blocked_cdn_forecast',page.evaluate('({chart:!!forecastChart,pm:valPm25.textContent,hud:hudPm25Val.textContent,method:forecastMethodStatus.textContent,emptyStatus:hudAqiPill.textContent})'))
    record('page_errors',page_errors,[])
    record('console_errors',console_errors)
    record('browser_version',browser.version)
    browser.close()
