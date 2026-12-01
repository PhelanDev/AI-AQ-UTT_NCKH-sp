from pathlib import Path
import os,subprocess,json
out=Path(__file__).parent
scratch=out/'compiler-temp';scratch.mkdir(exist_ok=True)
env=os.environ.copy();env.update(PLATFORMIO_CORE_DIR=str(out/'pio-core'),PLATFORMIO_CACHE_DIR=str(out/'pio-cache'),PLATFORMIO_GLOBALLIB_DIR=str(out/'pio-global'),TEMP=str(scratch),TMP=str(scratch),PLATFORMIO_SETTING_ENABLE_TELEMETRY='no')
cmd=['C:/Users/LEGION/.platformio/penv/Scripts/platformio.exe','run','--project-dir',str(out/'snapshot/esp'),'--environment','esp32s3_n16r8','--jobs','2']
(out/'hardware-build-command.json').write_text(json.dumps(dict(command=cmd,env_overrides={k:env[k] for k in env if k.startswith('PLATFORMIO_')},cwd=str(out)),indent=2),encoding='utf-8')
with (out/'hardware-build.log').open('w',encoding='utf-8') as log:
    p=subprocess.run(cmd,cwd=out,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=600)
(out/'hardware-build-result.json').write_text(json.dumps(dict(returncode=p.returncode)),encoding='utf-8')
print('hardware build exit',p.returncode)
