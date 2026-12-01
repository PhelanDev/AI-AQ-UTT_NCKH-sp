from pathlib import Path
import subprocess,json,urllib.request
out=Path(__file__).parent; snap=out/'snapshot'; results=[]
def run(tag,cmd):
    p=subprocess.run(cmd,cwd=out,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120)
    text=p.stdout.decode('utf-8',errors='replace'); (out/(tag+'.log')).write_text(text,encoding='utf-8')
    results.append(dict(tag=tag,command=cmd,cwd=str(out),returncode=p.returncode,log=tag+'.log'))
    print(tag,'exit',p.returncode,flush=True)
    if 'run' in tag: print(text,flush=True)
    return p.returncode
cc='C:/msys64/ucrt64/bin/g++.exe'
incs=['-I'+str(snap/'esp/include'),'-I'+str(snap/'esp/tests/support')]
flags=['-std=c++17','-O3','-Wall','-Wextra']
defs=['-DARDUINO','-DARDUINO_ARCH_ESP32','-DESP_PLATFORM']
exe=str(out/'probes/rtc_constructor.exe')
if run('probe-rtc-build',[cc]+flags+incs+['-DARDUINO_ARCH_ESP32',str(out/'probes/rtc_constructor.cpp'),'-o',exe])==0: run('probe-rtc-run',[exe])
core=[str(snap/'esp/src'/s) for s in ['sensor_drivers.cpp','display_mqtt_hal.cpp','power_scheduler.cpp','tinyml_edge_engine.cpp','st7789_lcd_driver.cpp','telemetry_transport.cpp']]
exe=str(out/'probes/gas_and_malformed.exe')
if run('probe-gas-build',[cc]+flags+incs+defs+[str(out/'probes/gas_and_malformed.cpp')]+core+['-o',exe])==0: run('probe-gas-run',[exe])
run('probe-idf-build',[cc]+flags+incs+['-DESP_PLATFORM','-c',str(snap/'esp/src/main_firmware.cpp'),'-o',str(out/'probes/idf-main.o')])
xtensa='C:/Users/LEGION/.platformio/packages/toolchain-xtensa-esp32s3/bin/xtensa-esp32s3-elf-g++.exe'
run('probe-rtc-xtensa-assembly',[xtensa]+flags+incs+['-DARDUINO_ARCH_ESP32','-S',str(snap/'esp/src/display_mqtt_hal.cpp'),'-o',str(out/'probes/display_mqtt_hal-xtensa.s')])
# Save authoritative external provenance without touching workspace caches.
urls={
 'platform-registry.json':'https://api.registry.platformio.org/v3/packages/platformio/platform/espressif32',
 'idf-startup.c':'https://raw.githubusercontent.com/espressif/esp-idf/v4.4.7/components/esp_system/startup.c',
 'idf-startup.html':'https://docs.espressif.com/projects/esp-idf/en/v4.4.7/esp32s3/api-guides/startup.html'}
for name,url in urls.items():
    try:
        data=urllib.request.urlopen(url,timeout=20).read(); (out/name).write_bytes(data)
        print('download',name,len(data),flush=True)
    except Exception as e: print('download failed',name,str(e),flush=True)
(out/'probe-results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
