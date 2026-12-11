#include "audit_hal.h"
#include "../src/main_firmware.cpp"
#include "firmware_config.h"
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <string>
#include <vector>

static std::vector<unsigned> attempted;
static int fail_send = 0;
static bool capture(const char *, const char *json, size_t len) {
    audit_payloads.emplace_back(json, len);
    const char *at = strstr(json, "\"timestamp\":");
    attempted.push_back(at ? (unsigned)strtoul(at + 12, nullptr, 10) : 0);
    return fail_send == 0 || (int)attempted.size() != fail_send;
}
#define REQUIRE(condition) do { if (!(condition)) { \
    printf("FAIL line %d: %s\n", __LINE__, #condition); return 1; } } while (0)

static RawSensorSample nominal() {
    return RawSensorSample{1731063600, 120, 120, 166, 22, 95, 520, 110};
}
static bool compute(const RawSensorSample *s, EdgeCycleResult *out) {
    try { *out = edge_execute_15min_duty_cycle(s, 30, true); return true; }
    catch (const AuditSleep &) { return false; }
}
int main(int argc, char **argv) {
    if (argc != 2) return 2;
    std::string name(argv[1]);
    mqtt_set_transport_sender(capture);
    offline_ringbuf_clear();
    RawSensorSample s = nominal();
    if (name == "rtc_retention") {
        REQUIRE(std::is_trivially_default_constructible<EdgeTelemetryPacket>::value);
        EdgeTelemetryPacket initialized;
        edge_telemetry_packet_init(&initialized);
        REQUIRE(initialized.timestamp == 0 && initialized.pm1_raw == 0 && initialized.pm2_raw == 0);
        REQUIRE(initialized.pm25_calibrated == 0 && initialized.temp_c == 0 && initialized.rh_percent == 0);
        REQUIRE(initialized.co2_ppm == 0 && initialized.aqi == 0 && initialized.anomaly_code == 0);
        REQUIRE(initialized.flags == 0 && std::isnan(initialized.pm10_raw) && std::isnan(initialized.gas_proxy));
        REQUIRE(initialized.sensor_faults == 0 && initialized.correction_mode == EDGE_CORRECTION_TINYML);
        REQUIRE(initialized.schema_version == 1);
        EdgeTelemetryPacket retained;
        edge_telemetry_packet_init(&retained);
        retained.timestamp=1731063600; retained.pm1_raw=12.5f; retained.pm2_raw=25.5f;
        retained.pm25_calibrated=18.25f; retained.temp_c=21.5f; retained.rh_percent=63.25f;
        retained.co2_ppm=510.5f; retained.aqi=37; retained.anomaly_code=4; retained.flags=5;
        retained.pm10_raw=45.75f; retained.gas_proxy=1089.0f; retained.sensor_faults=0x1234;
        retained.correction_mode=EDGE_CORRECTION_RAW_DEGRADED; retained.schema_version=7;
        unsigned char expected[sizeof(retained)];
        memcpy(expected, &retained, sizeof(retained));
        REQUIRE(sizeof(retained) == 44 && offline_ringbuf_push(&retained));
        // New per-boot objects may be initialized; retained RTC records may not.
        EdgeTelemetryPacket wake_local;
        edge_telemetry_packet_init(&wake_local);
        EdgeTelemetryPacket restored;
        edge_telemetry_packet_init(&restored);
        REQUIRE(offline_ringbuf_pop(&restored));
        REQUIRE(memcmp(expected, &restored, sizeof(restored)) == 0);
    } else if (name == "null_sender") {
        mqtt_set_transport_sender(nullptr);
        EdgeTelemetryPacket p; edge_telemetry_packet_init(&p); p.timestamp = s.timestamp;
        REQUIRE(!mqtt_send_telemetry_packet(&p, "test"));
    } else if (name == "empty_burst") {
        SensorBurstAccumulator a{}; EdgeCycleResult r{};
        try { r = edge_execute_15min_duty_cycle_burst(&a, 30, true); }
        catch (const AuditSleep &) { /* old implementation sleeps before returning */ }
        REQUIRE(r.anomaly_code == TINYML_ANOMALY_SENSOR_FAULT);
        REQUIRE(!std::isfinite(r.pm25_calibrated));
    } else if (name == "fifo") {
        for (unsigned i=1;i<=3;i++) { EdgeTelemetryPacket p; edge_telemetry_packet_init(&p); p.timestamp=s.timestamp+i; offline_ringbuf_push(&p); }
        s.timestamp += 4; fail_send=2; EdgeCycleResult r{};
        compute(&s, &r);
        REQUIRE(attempted.size() == 2);
        REQUIRE(attempted[0] == s.timestamp-3);
        REQUIRE(attempted[1] == s.timestamp-2);
        EdgeTelemetryPacket p; edge_telemetry_packet_init(&p); REQUIRE(offline_ringbuf_pop(&p));
        REQUIRE(p.timestamp == s.timestamp-2);
    } else if (name == "nonfinite") {
        s.pm1_raw = std::numeric_limits<float>::quiet_NaN();
        s.pm2_raw = std::numeric_limits<float>::infinity(); EdgeCycleResult r{};
        compute(&s, &r);
        REQUIRE(r.anomaly_code == TINYML_ANOMALY_SENSOR_FAULT);
        REQUIRE(!std::isfinite(r.pm25_calibrated));
        REQUIRE(audit_payloads.empty() || audit_payloads.back().find(":nan") == std::string::npos);
    } else if (name == "short_burst") {
        SensorBurstAccumulator a{}; RawSensorSample clean{};
        for (int i=0;i<6;i++) burst_accumulator_push(&a,&s);
        REQUIRE(!burst_filter_trimmed_mean(&a,3,&clean));
    } else if (name == "missing_gas") {
        init_sensors_hardware_bus(); audit_ms=31000;
        REQUIRE(hardware_read_sensor_sample(0,&s));
        REQUIRE(!std::isfinite(s.co2_ppm)); REQUIRE(!std::isfinite(s.gas_proxy));
        REQUIRE(audit_sgp41_heater_off_calls == 0);
    } else if (name == "s8_leading_noise_resync") {
        audit_s8_present = true;
        audit_s8_leading_noise = true;
        try { setup(); } catch (const AuditSleep &) {}
        REQUIRE(audit_http_calls == 1);
        REQUIRE(audit_sleep_calls == 1);
        REQUIRE(audit_sgp41_heater_off_calls == 0);
        REQUIRE(audit_payloads.back().find("\"co2_ppm\":520.00") != std::string::npos);
        REQUIRE(audit_payloads.back().find("\"gas_proxy\":null") != std::string::npos);
        printf("PAYLOAD %s\n", audit_payloads.back().c_str());
    } else if (name == "fresh_frames") {
        audit_mode=4;
        try { setup(); } catch (const AuditSleep &) {}
        REQUIRE(!audit_payloads.empty());
        REQUIRE(audit_payloads.back().find("\"pm1_raw\":120.00") != std::string::npos);
        REQUIRE(audit_old_reads == 0);
    } else if (name == "sleep_owner") {
        EdgeCycleResult r{}; REQUIRE(compute(&s,&r));
        REQUIRE(audit_sleep_calls == 0);
        try { setup(); } catch (const AuditSleep &) {}
        REQUIRE(audit_sleep_calls == 1);
        REQUIRE(audit_timer_us + uint64_t(audit_ms)*1000 == 900000000ULL);
        REQUIRE(audit_lcd_hold == 1);
    } else if (name == "warmup_boundary") {
        auto r=edge_execute_15min_duty_cycle(&s,std::nextafter(30.0f,0.0f),true);
        REQUIRE(r.anomaly_code == TINYML_ANOMALY_WARMUP_INCOMPLETE);
        REQUIRE(audit_payloads.empty());
    } else if (name == "burst_parity") {
        SensorBurstAccumulator a{}; RawSensorSample clean{};
        for (int i=0;i<30;i++) burst_accumulator_push(&a,&s);
        REQUIRE(burst_filter_trimmed_mean(&a,3,&clean));
        REQUIRE(fabsf(clean.pm1_raw-s.pm1_raw)<1e-6f);
    } else if (name == "burst_invalid_channel") {
        SensorBurstAccumulator a{}; RawSensorSample clean{};
        for (int i=0;i<30;i++) { auto value=s; if(i<4)value.pm1_raw=-1; burst_accumulator_push(&a,&value); }
        REQUIRE(burst_filter_trimmed_mean(&a,3,&clean));
        REQUIRE(fabsf(clean.pm1_raw-120)<1e-6f);
    } else if (name == "ack_parser") {
        const char *accepted[]={"{\"success\":true}", " \n{\"success\" : true,\"status\":\"TELEMETRY_INGESTED\"}\t",
            "{\"n\":-1.2e+3,\"data\":[null,false,{\"success\":false}],\"success\":true}"};
        const char *rejected[]={"", "{}", "true", "[]", "{\"success\":false}", "{\"success\":1}",
            "{\"success\":\"true\"}", "{\"data\":{\"success\":true}}", "{\"success\":true}junk",
            "{\"success\":true,\"success\":false}", "{\"success\":false,\"success\":true}",
            "{\"success\":true,}", "{\"success\":trueX}", "{\"success\":true,\"n\":NaN}",
            "{\"success\":true,\"n\":01}", "{\"success\":true,\"n\":1.}",
            "{\"success\":true,\"x\":\"\\q\"}", "{\"success\":true,\"x\":[1,]}",
            "{\"success\":true,\"\\u0073uccess\":false}"};
        for(const char *body:accepted) REQUIRE(telemetry_acknowledged(body,strlen(body)));
        for(const char *body:rejected) REQUIRE(!telemetry_acknowledged(body,strlen(body)));
        REQUIRE(!telemetry_acknowledged(nullptr,1));
        printf("ACK accepted=%zu rejected=%zu\n",std::size(accepted),std::size(rejected)+1);
    } else if (name == "http_authorization" || name == "http_no_authorization") {
        REQUIRE(telemetry_transport_begin());
        EdgeTelemetryPacket p; edge_telemetry_packet_init(&p); p.timestamp=s.timestamp;
        REQUIRE(mqtt_send_telemetry_packet(&p,"test"));
        REQUIRE(audit_http_authorization==(name=="http_authorization"?"Bearer firmware-contract-key":""));
    } else if (name == "http_errors") {
        REQUIRE(telemetry_transport_begin());
        EdgeTelemetryPacket p; edge_telemetry_packet_init(&p); p.timestamp=s.timestamp;
        for(int status:{-1,199,301,400,500}) {
            audit_http_status=status; REQUIRE(!mqtt_send_telemetry_packet(&p,"test"));
        }
        audit_http_status=200;
        for(const char *body:{"", "{\"data\":{\"success\":true}}", "{\"success\":true}junk", "{\"success\":false}"}) {
            audit_http_response=body; REQUIRE(!mqtt_send_telemetry_packet(&p,"test"));
        }
        audit_http_response="{\"success\":true}";
        for(int status:{200,201,202}) {audit_http_status=status;REQUIRE(mqtt_send_telemetry_packet(&p,"test"));}
    } else if (name == "http_retry") {
        REQUIRE(telemetry_transport_begin());
        for(unsigned i=1;i<=3;i++){EdgeTelemetryPacket p; edge_telemetry_packet_init(&p);p.timestamp=s.timestamp+i;offline_ringbuf_push(&p);}
        audit_http_status=503; s.timestamp+=4; EdgeCycleResult r{}; compute(&s,&r);
        REQUIRE(offline_ringbuf_count()==4); REQUIRE(!r.telemetry_sent);
        EdgeTelemetryPacket head; edge_telemetry_packet_init(&head); REQUIRE(offline_ringbuf_peek(&head)); REQUIRE(head.timestamp==s.timestamp-3);
        audit_http_status=200; audit_payloads.clear(); ++s.timestamp; compute(&s,&r);
        REQUIRE(r.telemetry_sent); REQUIRE(r.offline_backfilled_count==4); REQUIRE(offline_ringbuf_is_empty());
        REQUIRE(audit_payloads.size()==5);
        for(unsigned i=0;i<5;i++) {
            const char *at=strstr(audit_payloads[i].c_str(),"\"timestamp\":");
            REQUIRE(at && strtoul(at+12,nullptr,10)==s.timestamp-4+i);
            REQUIRE(audit_payloads[i].find(i<4?"\"is_backfill\":true":"\"is_backfill\":false")!=std::string::npos);
        }
    } else if (name == "clock_recovery") {
        audit_epoch=0; audit_clock_sync=false;
        try {setup();} catch(const AuditSleep &){}
        REQUIRE(audit_http_calls==0); REQUIRE(offline_ringbuf_count()==1);
        EdgeTelemetryPacket p; edge_telemetry_packet_init(&p); REQUIRE(offline_ringbuf_peek(&p)); REQUIRE(p.sensor_faults&SENSOR_FAULT_CLOCK);
        audit_clock_sync=true;
        try {setup();} catch(const AuditSleep &){}
        REQUIRE(audit_http_calls==2); REQUIRE(offline_ringbuf_is_empty());
        REQUIRE(audit_payloads[0].find("\"is_backfill\":true")!=std::string::npos);
        for(const auto &body:audit_payloads) {
            const char *at=strstr(body.c_str(),"\"timestamp\":");
            REQUIRE(at && strtoul(at+12,nullptr,10)>=AQ_MIN_VALID_EPOCH);
            printf("PAYLOAD %s\n",body.c_str());
        }
    } else if (name == "sleep_bounds") {
        REQUIRE(edge_sleep_duration_us(0,61007)==838993000ULL);
        const uint32_t start=UINT32_MAX-15000;
        REQUIRE(edge_sleep_duration_us(start,start+61007U)==838993000ULL);
        REQUIRE(edge_sleep_duration_us(0,900000)==1000000ULL);
        REQUIRE(edge_sleep_duration_us(0,950000)==1000000ULL);
    } else if (name == "burst_bounds") {
        SensorBurstAccumulator a{}; RawSensorSample clean{};
        for(int i=0;i<7;i++)burst_accumulator_push(&a,&s);
        REQUIRE(burst_filter_trimmed_mean(&a,3,&clean)); REQUIRE(clean.pm1_raw==120);
        REQUIRE(!burst_filter_trimmed_mean(&a,4,&clean));
        a.count=31; REQUIRE(!burst_filter_trimmed_mean(&a,0,&clean));
        auto r=edge_execute_15min_duty_cycle_burst(&a,30,true);
        REQUIRE(r.anomaly_code==TINYML_ANOMALY_SENSOR_FAULT && !r.sensor_valid);
    } else if (name == "scalar_burst_parity") {
        SensorBurstAccumulator a{};
        for(int i=0;i<30;i++)burst_accumulator_push(&a,&s);
        auto scalar=edge_execute_15min_duty_cycle(&s,30,true);
        auto burst=edge_execute_15min_duty_cycle_burst(&a,30,true);
        REQUIRE(scalar.pm25_calibrated==burst.pm25_calibrated);
        REQUIRE(scalar.vn_aqi==burst.vn_aqi && scalar.correction_mode==EDGE_CORRECTION_TINYML);
        REQUIRE(scalar.sensor_faults==0 && burst.sensor_faults==0);
    } else if (name=="sensor_pms2" || name=="sensor_sht40" || name=="sensor_both_pm" || name=="wifi_failure" || name=="sleep_overrun") {
        if(name=="sensor_pms2")audit_mode=3;
        if(name=="sensor_sht40")audit_mode=2;
        if(name=="sensor_both_pm")audit_mode=5;
        if(name=="wifi_failure")audit_wifi_available=false;
        if(name=="sleep_overrun")audit_http_delay_ms=901000;
        try {setup();} catch(const AuditSleep &){}
        REQUIRE(audit_sleep_calls==1);
        if(name=="wifi_failure") {
            REQUIRE(audit_http_calls==0 && offline_ringbuf_count()==1);
        } else {
            REQUIRE(audit_http_calls==1); const auto &body=audit_payloads.back();
            if(name=="sensor_pms2")REQUIRE(body.find("\"pm2_raw\":null")!=std::string::npos);
            if(name=="sensor_sht40")REQUIRE(body.find("\"temp_c\":null,\"rh_percent\":null")!=std::string::npos);
            if(name=="sensor_both_pm") {
                REQUIRE(body.find("\"pm25_calibrated\":null")!=std::string::npos);
                REQUIRE(body.find("\"aqi\":null")!=std::string::npos);
                REQUIRE(body.find("\"sensor_valid\":false")!=std::string::npos);
                REQUIRE(body.find("\"correction_mode\":\"unavailable\"")!=std::string::npos);
            }
            if(name=="sleep_overrun") REQUIRE(audit_timer_us==1000000ULL);
            printf("PAYLOAD %s\n",body.c_str());
        }
    } else if (name == "transport_ack" || name == "transport_reject" ||
               name == "clock_unsynced" || name == "config_unset" ||
               name == "hardware_fault" || name == "elapsed_network") {
        if (name == "transport_reject") audit_http_response="{\"success\":false}";
        if (name == "clock_unsynced") { audit_epoch=0; audit_clock_sync=false; }
        if (name == "hardware_fault") audit_mode=1;
        if (name == "elapsed_network") audit_http_delay_ms=5123;
        try { setup(); } catch (const AuditSleep &) {}
        if (name == "config_unset" || name == "clock_unsynced") {
            REQUIRE(audit_http_calls==0);
            REQUIRE(offline_ringbuf_count()==1);
        } else {
            REQUIRE(audit_http_calls==1);
            REQUIRE(audit_http_url=="http://127.0.0.1/api/telemetry");
            REQUIRE(audit_http_content_type=="application/json");
            REQUIRE(offline_ringbuf_count()==(name=="transport_reject"?1:0));
            const auto &body=audit_payloads.back();
            REQUIRE(body.find("\"station_id\":\"STATION_01\"")!=std::string::npos);
            REQUIRE(body.find("\"co2_ppm\":null")!=std::string::npos);
            REQUIRE(body.find("\"gas_proxy\":null")!=std::string::npos);
            REQUIRE(body.find("\"correction_mode\":\"raw_degraded\"")!=std::string::npos);
            REQUIRE(body.find("\"pm10_raw\":166.00")!=std::string::npos);
            if (name=="hardware_fault") {
                REQUIRE(body.find("\"pm1_raw\":null")!=std::string::npos);
                REQUIRE(body.find("\"pm2_raw\":120.00")!=std::string::npos);
                REQUIRE(body.find("\"anomaly_code\":4")!=std::string::npos);
            }
        }
        REQUIRE(audit_sleep_calls==1);
        REQUIRE(audit_timer_us+uint64_t(audit_ms)*1000==900000000ULL);
        for(const auto &body:audit_payloads) printf("PAYLOAD %s\n",body.c_str());
    } else if (name == "sgp41_driver_protocol") {
        uint8_t cmd[8]={};
        REQUIRE(sgp41_build_conditioning_cmd(cmd, sizeof(cmd), NAN, NAN) == 8);
        REQUIRE(cmd[0]==0x26 && cmd[1]==0x12 && cmd[2]==0x80 && cmd[3]==0x00 && cmd[4]==0xA2);
        REQUIRE(cmd[5]==0x66 && cmd[6]==0x66 && cmd[7]==0x93);
        REQUIRE(sgp41_build_measure_raw_cmd(cmd, sizeof(cmd), 25.0f, 50.0f) == 8);
        REQUIRE(cmd[0]==0x26 && cmd[1]==0x19);
        REQUIRE(cmd[4]==sht40_compute_crc8(&cmd[2], 2));
        REQUIRE(cmd[7]==sht40_compute_crc8(&cmd[5], 2));
        uint8_t heater_off[2]={};
        REQUIRE(sgp41_build_turn_heater_off_cmd(heater_off, sizeof(heater_off)) == 2);
        REQUIRE(heater_off[0]==0x36 && heater_off[1]==0x15);
        uint8_t resp[6]={0x6F, 0x54, 0, 0x37, 0x78, 0};
        resp[2]=sht40_compute_crc8(&resp[0], 2);
        resp[5]=sht40_compute_crc8(&resp[3], 2);
        uint16_t voc=0, nox=0;
        REQUIRE(sgp41_parse_raw_response(resp, sizeof(resp), &voc, &nox));
        REQUIRE(voc==28500 && nox==14200);
        resp[2]^=0x01;
        REQUIRE(!sgp41_parse_raw_response(resp, sizeof(resp), &voc, &nox));
        REQUIRE(!sgp41_parse_raw_response(resp, 5, &voc, &nox));
    } else if (name == "gas_sensors_present" || name == "gas_sensors_in_domain" ||
               name == "s8_only_fallback" || name == "sgp41_crc_fault") {
        audit_s8_present = true;
        audit_sgp41_present = (name != "s8_only_fallback");
        audit_sgp41_bad_crc = (name == "sgp41_crc_fault");
        audit_sgp41_sraw_voc = name == "gas_sensors_in_domain" ? 110 : 28500;
        try { setup(); } catch (const AuditSleep &) {}
        REQUIRE(audit_http_calls == 1);
        REQUIRE(audit_sleep_calls == 1);
        REQUIRE(audit_timer_us + uint64_t(audit_ms)*1000 == 900000000ULL);
        const auto &body = audit_payloads.back();
        REQUIRE(body.find("\"co2_ppm\":520.00") != std::string::npos);
        if (name == "gas_sensors_present" || name == "gas_sensors_in_domain") {
            REQUIRE(audit_sgp41_cond_calls >= 1);
            REQUIRE(audit_sgp41_heater_off_calls == 1);
            REQUIRE(body.find("\"sensor_faults\":0") != std::string::npos);
            REQUIRE(body.find(name == "gas_sensors_in_domain" ?
                "\"gas_proxy\":110.00" : "\"gas_proxy\":28500.00") != std::string::npos);
            REQUIRE(body.find(name == "gas_sensors_in_domain" ?
                "\"correction_mode\":\"tinyml\"" : "\"correction_mode\":\"raw_degraded\"") != std::string::npos);
        } else {
            if (name == "s8_only_fallback") REQUIRE(audit_sgp41_heater_off_calls == 0);
            REQUIRE(body.find("\"gas_proxy\":null") != std::string::npos);
            REQUIRE(body.find("\"correction_mode\":\"raw_degraded\"") != std::string::npos);
        }
        printf("PAYLOAD %s\n", body.c_str());
    } else return 2;
    printf("PASS %s\n", name.c_str()); return 0;
}
