import json
import os
from pathlib import Path
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parent
os.environ['TEMP'] = os.environ['TMP'] = str(ROOT)
os.environ.pop('AQ_API_KEY',None)
sys.dont_write_bytecode = True
sys.path.insert(0,r'D:\AQ')
blocked = []

def check_path(raw):
    if raw is None or isinstance(raw,int) or str(raw)==':memory:': return
    path = Path(raw).resolve()
    if path != ROOT and ROOT not in path.parents:
        blocked.append(str(path))
        raise PermissionError('Read-only audit blocked write outside evidence: '+str(path))

def audit(event,args):
    if event=='open':
        path,mode,flags=args
        if (mode and any(c in mode for c in 'wax+')) or flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC): check_path(path)
    elif event in ('os.mkdir','os.remove','os.rmdir','sqlite3.connect'): check_path(args[0])
    elif event in ('os.rename','os.replace'):
        check_path(args[0]); check_path(args[1])
sys.addaudithook(audit)

results=[]
def record(name,observed,expected=None):
    entry=dict(name=name,observed=observed)
    if expected is not None: entry.update(expected=expected,pass_=observed==expected)
    results.append(entry)
    (ROOT/'additional-probes.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(entry,ensure_ascii=False),flush=True)

from pi.web_server import run_server_in_thread,stop_server
server,port=run_server_in_thread(port=0)
def get(route):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/{route}',timeout=30) as response: return json.load(response)
def post(packet):
    request=urllib.request.Request(f'http://127.0.0.1:{port}/api/telemetry',data=json.dumps(packet).encode(),headers={'Content-Type':'application/json'},method='POST')
    with urllib.request.urlopen(request,timeout=30) as response: return json.load(response)
try:
    packet=dict(station_id='STATION_01',timestamp=int(time.time()),pm25=151.,pm10=180.,temp_c=26.,rh_percent=70.,co2_ppm=None,gas_proxy=None)
    post(packet)
    warmup={key:get(key) for key in ['telemetry','forecast','map']}
    (ROOT/'api-warmup-contract.json').write_text(json.dumps(warmup,ensure_ascii=False,indent=2),encoding='utf-8')
    record('real_warmup_map',dict(status=warmup['map']['web_map']['status'],horizons=list(warmup['map']['web_map']['horizons'])))
    record('real_pm151_aqi',dict(pm25=warmup['telemetry']['pm25'],aqi=warmup['telemetry']['vn_aqi'],quality=warmup['telemetry']['measurement_quality']))
finally:
    stop_server(server)

from playwright.sync_api import sync_playwright
captures=json.loads((ROOT/'api-contract-captures.json').read_text(encoding='utf-8'))
payloads={key:captures['after_smoke'][key] for key in ['telemetry','forecast','map']}
failures={}
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe',headless=True,args=['--disable-breakpad','--disable-crash-reporter'])
    context=browser.new_context(viewport=dict(width=1280,height=900),timezone_id='Asia/Ho_Chi_Minh',color_scheme='dark')
    page=context.new_page()
    def handler(route):
        url=route.request.url
        if url=='http://aq.audit/':route.fulfill(body=(ROOT/'index.snapshot.html').read_bytes(),content_type='text/html; charset=utf-8')
        elif '/api/' in url:
            name=url.rsplit('/',1)[-1]
            if name in failures: route.fulfill(status=failures[name],json={})
            else:route.fulfill(json=payloads.get(name,{'success':True}))
        elif 'leaflet@1.9.4/dist/leaflet.js' in url:route.fulfill(body=(ROOT/'leaflet.js').read_bytes(),content_type='application/javascript',headers={'Access-Control-Allow-Origin':'*'})
        elif 'leaflet@1.9.4/dist/leaflet.css' in url:route.fulfill(body=(ROOT/'leaflet.css').read_bytes(),content_type='text/css',headers={'Access-Control-Allow-Origin':'*'})
        elif 'chart.umd.min.js' in url:route.fulfill(body=(ROOT/'chart.js').read_bytes(),content_type='application/javascript')
        else:route.abort()
    page.route('**/*',handler)
    page.goto('http://aq.audit/',wait_until='networkidle')
    page.evaluate('for(let n=1;n<1000;n++)clearInterval(n)')
    record('real_contract_render',page.evaluate('({pm:valPm25.textContent,aqi:valVnAqi.textContent,clock:telemetryTime.textContent,points:forecastChart.data.datasets[0].data.length,intervals:latestP10Arr.length,hud:forecastHudBar.innerText,map:!!heatmapOverlay})'))
    record('actual_horizon_timestamps_ignored',dict(api_measured_at=payloads['forecast']['measured_at'],api_reference=payloads['forecast']['history_reference_timestamp'],api_first=payloads['forecast']['horizon_timestamps'][0],ui=page.locator('#hudHourChip').inner_text(),labels=page.evaluate('forecastChart.data.labels.slice(0,3)')))
    page.evaluate('updateForecastHud(24,forecastChart.data.datasets[0].data[24])')
    record('real_last_horizon_interval',page.locator('#forecastHudBar').inner_text())
    record('real_pm151_classification_disagreement',page.evaluate('(aqi)=>({card:getAqiCategory(aqi).title,hud:getPm25Classification(151).label})',warmup['telemetry']['vn_aqi']))
    record('recenter_on_map_poll',page.evaluate('async()=>{leafletMap.setView([21.01,105.82],16,{animate:false});const before=leafletMap.getCenter();await fetchMapData();return {before:{lat:before.lat,lng:before.lng},after:leafletMap.getCenter()}}'))
    payloads['map']=warmup['map']
    page.evaluate('fetchMapData()')
    record('real_warmup_missing_horizon',page.evaluate('(()=>{switchHorizon("+24h");return {available:Object.keys(webMapData.horizons),selected:currentHorizon,overlayVisible:!!heatmapOverlay&&leafletMap.hasLayer(heatmapOverlay)}})()'))
    page.evaluate('applyThemeMode("light",true)')
    page.wait_for_timeout(500)
    record('light_units_after_transition',page.evaluate('({theme:document.documentElement.dataset.theme,color:getComputedStyle(document.querySelectorAll(".card-unit")[1]).color,background:getComputedStyle(document.querySelectorAll(".card")[1]).backgroundColor})'))
    page.screenshot(path=str(ROOT/'light-units.png'),full_page=True)
    # Browser OS theme tracking and denied storage are separate startup paths.
    page.evaluate('applyThemeMode("system",false);currentThemeMode="system"')
    page.emulate_media(color_scheme='light')
    page.wait_for_function('document.documentElement.dataset.theme === "light"')
    record('system_theme_change',page.evaluate('document.documentElement.dataset.theme'),'light')
    page.emulate_media(color_scheme='dark')
    page.wait_for_function('document.documentElement.dataset.theme === "dark"')
    record('system_theme_change_back',page.evaluate('document.documentElement.dataset.theme'),'dark')
    record('fresh_response_race',page.evaluate('''async()=>{
      const original=window.fetch;const t=Math.floor(Date.now()/1000);
      const old={...latestTelemetry,pm25:20,vn_aqi:40,timestamp_epoch:t-15,timestamp:new Date((t-15)*1000).toISOString(),data_status:'LIVE'};
      const fresh={...old,pm25:90,vn_aqi:157,timestamp_epoch:t,timestamp:new Date(t*1000).toISOString()};
      let resolveOld;window.fetch=()=>new Promise(resolve=>resolveOld=resolve);const a=fetchTelemetry();
      window.fetch=async()=>({ok:true,json:async()=>fresh});await fetchTelemetry();const newest=valPm25.textContent;
      resolveOld({ok:true,json:async()=>old});await a;window.fetch=original;
      return {newest,afterOld:valPm25.textContent,status:latestTelemetry.data_status,oldAgeSeconds:Math.round(Date.now()/1000-latestTelemetry.timestamp_epoch)};
    }'''))
    page.evaluate('centerMapOnStation()')
    page.wait_for_timeout(400)
    record('center_button',page.evaluate('({center:leafletMap.getCenter(),popup:stationMarker.isPopupOpen()})'))
    page.evaluate('forecastChart.options.onHover(null,[{index:12}])')
    record('forecast_hover_index12',page.locator('#forecastHudBar').inner_text())
    page.set_viewport_size(dict(width=390,height=844))
    page.wait_for_timeout(300)
    record('forecast_touch_index12',page.evaluate('''()=>{
      const canvas=forecastChart.canvas,area=forecastChart.chartArea,rect=canvas.getBoundingClientRect();
      const ev=new Event('touchstart');Object.defineProperty(ev,'touches',{value:[{clientX:rect.left+(area.left+area.right)/2}]});canvas.dispatchEvent(ev);
      return {hour:hudHourChip.textContent,pm:hudPm25Val.textContent,range:hudRangeVal.textContent};
    }'''))
    record('heatmap_color_alpha_tolerance',page.evaluate('''()=>{
      webMapData.bounds={lat_min:20.98,lat_max:20.99,lon_min:105.79,lon_max:105.80};
      currentHorizon='current';webMapData.horizons.current={pm25_grid:Array.from({length:25},()=>Array(25).fill(151)),opacity_grid:Array.from({length:25},()=>Array(25).fill(1))};
      renderHeatmapOverlay();const rgba=Array.from(offscreenHeatmapCanvas.getContext('2d').getImageData(0,0,1,1).data);
      return {rgba,alphaCorrect:rgba[3]===Math.floor(.7*255),colorWithinOne:rgba.slice(0,3).every((v,i)=>Math.abs(v-[127,29,29][i])<=1)};
    }'''))
    page.add_init_script('Object.defineProperty(window,"localStorage",{get(){throw new DOMException("denied","SecurityError")}})')
    page.reload(wait_until='networkidle')
    page.evaluate('for(let n=1;n<1000;n++)clearInterval(n)')
    record('denied_storage_fallback',page.evaluate('({mode:currentThemeMode,resolved:document.documentElement.dataset.theme,pm:valPm25.textContent})'))
    # Empty responses preserve no-data and unavailable-channel distinctions.
    payloads.update({key:captures['initial'][key] for key in ['telemetry','forecast','map']})
    page.evaluate('Promise.all([fetchTelemetry(),fetchMapData(),fetchForecastData()])')
    record('real_empty_contract_render',page.evaluate('({pm:valPm25.textContent,aqi:valVnAqi.textContent,clock:telemetryTime.textContent,status:stationDataStatus.textContent,hud:hudAqiPill.textContent,points:forecastChart.data.datasets[0].data.length,map:!!heatmapOverlay})'))
    browser.close()

(ROOT/'additional-blocked-writes.json').write_text(json.dumps(blocked,indent=2))
