#include "power_scheduler.h"
#include "firmware_config.h"
#include <cmath>
#include <cstdio>
#include <cstring>
#include <limits>
static unsigned sends=0;
static bool capture(const char*,const char *json,size_t){
    ++sends;
    return !strstr(json,":nan")&&!strstr(json,":inf")&&!strstr(json,":-nan")&&!strstr(json,":-inf");
}
int main(){
    mqtt_set_transport_sender(capture);
    const float values[]={NAN,INFINITY,-INFINITY,-1e30f,1e30f,-1,65536};
    unsigned n=0,failures=0;
    for(int channel=0;channel<7;++channel) for(float value:values){
        RawSensorSample s={1731063600,120,120,166,22,95,520,110};
        float *p[]={&s.pm1_raw,&s.pm2_raw,&s.pm10_raw,&s.temp_c,&s.rh_percent,&s.co2_ppm,&s.gas_proxy};
        *p[channel]=value;
        const bool bad=!std::isfinite(value)||value<(channel==3?-40:channel==5?1:0)||value>(channel==3?125:channel==4?100:65535);
        tinyml_reset_drift_monitor();offline_ringbuf_clear();
        auto r=edge_execute_15min_duty_cycle(&s,30,true);
        if(bad && (r.anomaly_code!=TINYML_ANOMALY_SENSOR_FAULT||r.correction_mode!=EDGE_CORRECTION_RAW_DEGRADED||!r.telemetry_sent))++failures;
        ++n;
    }
    for(float warmup:{NAN,INFINITY,-INFINITY,29.999998f}){
        RawSensorSample s={1731063600,120,120,166,22,95,520,110};
        auto r=edge_execute_15min_duty_cycle(&s,warmup,true);
        if(r.anomaly_code!=TINYML_ANOMALY_WARMUP_INCOMPLETE||r.lcd_updated||r.telemetry_sent)++failures;
        ++n;
    }
    RawSensorSample s={1731063600,NAN,INFINITY,166,22,95,520,110};
    auto r=edge_execute_15min_duty_cycle(&s,30,true);
    if(r.sensor_valid||std::isfinite(r.pm25_calibrated)||r.vn_aqi!=-1||r.correction_mode!=EDGE_CORRECTION_UNAVAILABLE)++failures;
    ++n;
    printf("scheduler malformed/boundary cases=%u failures=%u JSON sends=%u\n",n,failures,sends);
    return failures?1:0;
}
