import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parent
os.environ['TEMP']=os.environ['TMP']=str(ROOT)
payloads=json.loads((ROOT/'api-contract-captures.json').read_text(encoding='utf-8'))['after_smoke']
held=[]
api_calls=[]
errors=[]
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe',headless=True,args=['--disable-breakpad','--disable-crash-reporter'])
    page=browser.new_page(viewport=dict(width=1280,height=900))
    page.on('pageerror',lambda error:errors.append(str(error)))
    def handler(route):
        url=route.request.url
        if url=='http://aq.audit/':route.fulfill(body=(ROOT/'index.snapshot.html').read_bytes(),content_type='text/html; charset=utf-8')
        elif '/api/' in url:
            api_calls.append(url)
            route.fulfill(json=payloads[url.rsplit('/',1)[-1]])
        elif 'leaflet@1.9.4/dist/leaflet.js' in url:held.append(route)
        elif 'leaflet@1.9.4/dist/leaflet.css' in url:route.fulfill(body=(ROOT/'leaflet.css').read_bytes(),content_type='text/css',headers={'Access-Control-Allow-Origin':'*'})
        elif 'chart.umd.min.js' in url:route.fulfill(body=(ROOT/'chart.js').read_bytes(),content_type='application/javascript')
        else:route.abort()
    page.route('**/*',handler)
    page.goto('http://aq.audit/',wait_until='commit')
    page.wait_for_timeout(2000)
    stalled=page.evaluate('({ready:document.readyState,bodyPresent:!!document.body,measurementElementPresent:!!document.getElementById("valPm25")})')
    stalled['apiCalls']=len(api_calls)
    for route in held:route.abort()
    page.wait_for_load_state('domcontentloaded')
    page.wait_for_timeout(500)
    resumed=page.evaluate('({ready:document.readyState,measurement:valPm25.textContent,chartPresent:!!forecastChart})')
    resumed['apiCalls']=len(api_calls)
    result=dict(stall_seconds=2,while_leaflet_pending=stalled,after_leaflet_fails=resumed,page_errors=errors)
    (ROOT/'cdn-startup-probe.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2),flush=True)
    browser.close()
