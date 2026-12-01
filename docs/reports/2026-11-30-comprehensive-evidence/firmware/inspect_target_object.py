from pathlib import Path
import subprocess,json,hashlib
out=Path(__file__).parent
obj=out/'snapshot/esp/.pio/build/esp32s3_n16r8/src/display_mqtt_hal.cpp.o'
tool=out/'pio-core/packages/toolchain-xtensa-esp-elf/bin/xtensa-esp32s3-elf-objdump.exe'
cmd=[str(tool),'-drC',str(obj)]
p=subprocess.run(cmd,cwd=out,capture_output=True,text=True,timeout=60)
(out/'target-display-object-disassembly.txt').write_text(p.stdout+p.stderr,encoding='utf-8')
lines=p.stdout.splitlines();emit=False
for line in lines:
    if 'Disassembly of section ' in line:emit='_GLOBAL__sub_I' in line
    if emit:print(line)
p2=subprocess.run([str(tool),'-r','-j','.ctors',str(obj)],capture_output=True,text=True,timeout=60)
(out/'target-display-object-ctors.txt').write_text(p2.stdout+p2.stderr,encoding='utf-8');print(p2.stdout+p2.stderr)
(out/'target-display-object-provenance.json').write_text(json.dumps(dict(object=str(obj),sha256=hashlib.sha256(obj.read_bytes()).hexdigest(),command=cmd,returncode=p.returncode),indent=2),encoding='utf-8')
