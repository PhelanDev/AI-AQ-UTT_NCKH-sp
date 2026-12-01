from pathlib import Path
import urllib.request
out=Path(__file__).parent
sources={
 'idf5-startup.c':'https://raw.githubusercontent.com/espressif/esp-idf/v5.5.2/components/esp_system/startup.c',
 'arduino3-HardwareSerial.cpp':'https://raw.githubusercontent.com/espressif/arduino-esp32/3.3.12/cores/esp32/HardwareSerial.cpp',
 'arduino3-esp32-hal-uart.c':'https://raw.githubusercontent.com/espressif/arduino-esp32/3.3.12/cores/esp32/esp32-hal-uart.c'}
for name,url in sources.items():
    try:
        data=urllib.request.urlopen(url,timeout=20).read();(out/name).write_bytes(data);print(name,len(data))
    except Exception as e:print(name,str(e))
