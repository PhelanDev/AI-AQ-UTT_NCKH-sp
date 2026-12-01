from pathlib import Path
import urllib.request,json
out=Path(__file__).parent
url='https://raw.githubusercontent.com/platformio/platform-espressif32/v8.0.0/platform.json'
data=urllib.request.urlopen(url,timeout=20).read(); (out/'platform-8.0.0.json').write_bytes(data)
j=json.loads(data); print(json.dumps({k:j[k] for k in ['version','packages']},indent=2))
