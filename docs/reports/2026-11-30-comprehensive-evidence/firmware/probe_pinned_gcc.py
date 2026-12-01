from pathlib import Path
import subprocess,json
out=Path(__file__).parent
cc=out/'pio-core/packages/toolchain-xtensa-esp-elf/bin/xtensa-esp32s3-elf-g++.exe'
if not cc.exists():
    cc=out/'pio-core/packages/toolchain-xtensa-esp-elf/bin/xtensa-esp-elf-g++.exe'
print('COMPILER',cc)
results=[]
for tag,flags in [('pinned-gcc-psram-flag',['-mfix-esp32-psram-cache-issue']),('pinned-gcc-rtc-assembly',[])]:
    cmd=[str(cc),'-std=gnu++17','-O3','-DARDUINO_ARCH_ESP32','-I'+str(out/'snapshot/esp/include'),'-I'+str(out/'snapshot/esp/tests/support'),'-S',str(out/'snapshot/esp/src/display_mqtt_hal.cpp'),'-o',str(out/'probes'/(tag+'.s'))]+flags
    p=subprocess.run(cmd,cwd=out,capture_output=True,text=True,timeout=60)
    (out/(tag+'.log')).write_text(p.stdout+p.stderr,encoding='utf-8');results.append(dict(tag=tag,command=cmd,returncode=p.returncode))
    print(tag,p.returncode,p.stdout+p.stderr)
(out/'pinned-gcc-results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
