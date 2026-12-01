from pathlib import Path
import json, hashlib, shutil, subprocess, concurrent.futures
root=Path('D:/AQ'); out=Path(__file__).parent; snap=out/'snapshot'; snap.mkdir(exist_ok=True)
manifest=json.loads((out/'manifest-initial.json').read_text(encoding='utf-8-sig'))
for m in manifest:
    data=(root/m['path']).read_bytes()
    assert hashlib.sha256(data).hexdigest().upper()==m['sha256'],m['path']
    dst=snap/m['path']; dst.parent.mkdir(parents=True,exist_ok=True); dst.write_bytes(data)
compiler=shutil.which('g++'); results=[]
def command(tag,args,timeout=120):
    p=subprocess.run(args,cwd=snap,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout)
    text=p.stdout.decode('utf-8',errors='replace')
    (out/(tag+'.log')).write_text(text,encoding='utf-8')
    item=dict(tag=tag,command=args,cwd=str(snap),returncode=p.returncode,log=tag+'.log')
    results.append(item)
    print(tag,'exit',p.returncode,flush=True)
    return p.returncode
base=[compiler,'-std=c++17','-O3','-Wall','-Wextra','-Iesp/include']
core=['esp/src/sensor_drivers.cpp','esp/src/display_mqtt_hal.cpp','esp/src/power_scheduler.cpp','esp/src/tinyml_edge_engine.cpp','esp/src/st7789_lcd_driver.cpp','esp/src/telemetry_transport.cpp']
def native(name):
    exe=out/(name+'.exe')
    if command(name+'-build',base+['esp/tests/'+name+'.cpp']+core+['-o',str(exe)])==0: command(name+'-run',[str(exe)])
names=[p.stem for p in (snap/'esp/tests').glob('*.cpp') if p.stem!='test_firmware_audit_contracts']
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    list(pool.map(native,names))
cases=['null_sender','empty_burst','fifo','nonfinite','short_burst','missing_gas','fresh_frames','sleep_owner','warmup_boundary','burst_parity','burst_invalid_channel','ack_parser','http_no_authorization','http_errors','http_retry','clock_recovery','sleep_bounds','burst_bounds','scalar_burst_parity','sensor_pms2','sensor_sht40','sensor_both_pm','wifi_failure','sleep_overrun','transport_ack','transport_reject','clock_unsynced','hardware_fault','elapsed_network','sgp41_driver_protocol','gas_sensors_present','s8_only_fallback','sgp41_crc_fault']
for variant, flags, run_cases in [('configured',['-DAQ_STATION_ID="STATION_01"','-DAQ_WIFI_SSID="test-network"','-DAQ_GATEWAY_URL="http://127.0.0.1/api/telemetry"'],cases),('unset',[],['config_unset']),('auth',['-DAQ_STATION_ID="STATION_01"','-DAQ_WIFI_SSID="test-network"','-DAQ_GATEWAY_URL="http://127.0.0.1/api/telemetry"','-DAQ_API_KEY="firmware-contract-key"'],['http_authorization'])]:
    exe=out/('contracts-'+variant+'.exe')
    if command('contracts-'+variant+'-build',base+['-Iesp/tests/support','-DARDUINO','-DARDUINO_ARCH_ESP32','-DESP_PLATFORM']+flags+['esp/tests/test_firmware_audit_contracts.cpp']+core+['-o',str(exe)])==0:
        for case in run_cases: command('contracts-'+variant+'-'+case,[str(exe),case])
# Verify the exact README command without creating project artifacts.
command('README-cycle-command', [compiler,'-O3','-Wall','-Iesp/include','esp/tests/test_firmware_15min_cycle.cpp','esp/src/sensor_drivers.cpp','esp/src/display_mqtt_hal.cpp','esp/src/power_scheduler.cpp','esp/src/tinyml_edge_engine.cpp','-o',str(out/'readme-cycle.exe')])
(out/'test-results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
