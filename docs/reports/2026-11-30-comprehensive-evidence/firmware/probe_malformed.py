from pathlib import Path
import subprocess,json
out=Path(__file__).parent; snap=out/'snapshot'
exe=out/'probes/malformed_scheduler.exe'
cmd=['C:/msys64/ucrt64/bin/g++.exe','-std=c++17','-O3','-include','initializer_list','-I'+str(snap/'esp/include'),str(out/'probes/malformed_scheduler.cpp')]+[str(snap/'esp/src'/f) for f in ['display_mqtt_hal.cpp','tinyml_edge_engine.cpp','power_scheduler.cpp','st7789_lcd_driver.cpp']]+['-o',str(exe)]
results=[]
for tag,args in [('probe-malformed-build',cmd),('probe-malformed-run',[str(exe)])]:
    p=subprocess.run(args,capture_output=True,text=True,cwd=out,timeout=90)
    (out/(tag+'.log')).write_text(p.stdout+p.stderr,encoding='utf-8');results.append(dict(tag=tag,command=args,returncode=p.returncode));print(tag,p.returncode,p.stdout+p.stderr)
    if p.returncode:break
(out/'malformed-probe-results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
