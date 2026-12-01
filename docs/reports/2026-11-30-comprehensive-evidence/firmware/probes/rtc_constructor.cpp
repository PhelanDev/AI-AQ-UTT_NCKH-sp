#include "../snapshot/esp/src/display_mqtt_hal.cpp"
#include <cstdio>
extern "C" void repeat_ctor() asm("_GLOBAL__sub_I_tinyml_compute_vn_aqi");
int main() {
    offline_ringbuf_clear();
    EdgeTelemetryPacket packet{};
    packet.timestamp=1731063600; packet.pm1_raw=120; packet.pm2_raw=120;
    packet.pm25_calibrated=120; packet.pm10_raw=166; packet.temp_c=22;
    packet.rh_percent=95; packet.co2_ppm=520; packet.gas_proxy=28500;
    packet.sensor_faults=SENSOR_FAULT_GAS; packet.correction_mode=EDGE_CORRECTION_RAW_DEGRADED;
    packet.aqi=179; offline_ringbuf_push(&packet);
    EdgeTelemetryPacket before{}; offline_ringbuf_peek(&before);
    char json[768]; mqtt_format_telemetry_json(&before,json,sizeof json); printf("BEFORE count=%zu %s\n",offline_ringbuf_count(),json);
    repeat_ctor();
    EdgeTelemetryPacket after{}; offline_ringbuf_peek(&after);
    mqtt_format_telemetry_json(&after,json,sizeof json); printf("AFTER count=%zu %s\n",offline_ringbuf_count(),json);
    return after.timestamp==before.timestamp && isnan(after.pm10_raw) && isnan(after.gas_proxy) && after.sensor_faults==0 && after.correction_mode==EDGE_CORRECTION_TINYML ? 0 : 1;
}
