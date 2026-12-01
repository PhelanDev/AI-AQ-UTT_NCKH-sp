#include "display_mqtt_hal.h"
#include "firmware_config.h"
#include <stdio.h>
#include <string.h>
#include <math.h>

void edge_telemetry_packet_init(EdgeTelemetryPacket *pkt) {
    if (!pkt) return;
    memset(pkt, 0, sizeof(*pkt));
    pkt->pm10_raw = NAN;
    pkt->gas_proxy = NAN;
    pkt->sensor_faults = 0;
    pkt->correction_mode = EDGE_CORRECTION_TINYML;
    pkt->schema_version = 1;
}

// ============================================================================
// VN-AQI Calculation (QCVN 05:2023 / Decision 1459/QD-TCMT)
// ============================================================================

struct AQIBreakpoint {
    float c_lo, c_hi;
    float i_lo, i_hi;
};

static const AQIBreakpoint QCVN_BREAKPOINTS[] = {
    {0.0f,    25.0f,   0.0f,   50.0f},  // Tốt (Good)
    {25.0f,   50.0f,  50.0f,  100.0f},  // Trung bình (Moderate)
    {50.0f,   80.0f, 100.0f,  150.0f},  // Kém (Unhealthy for sensitive)
    {80.0f,  150.0f, 150.0f,  200.0f},  // Xấu (Unhealthy)
    {150.0f, 250.0f, 200.0f,  300.0f},  // Rất xấu (Very Unhealthy)
    {250.0f, 350.0f, 300.0f,  400.0f},  // Nguy hại (Hazardous)
    {350.0f, 500.0f, 400.0f,  500.0f}   // Nguy hại (Hazardous)
};

int tinyml_compute_vn_aqi(float pm25_ugm3) {
    if (!isfinite(pm25_ugm3) || pm25_ugm3 < 0.0f) return -1;
    if (pm25_ugm3 <= 0.0f) {
        return 0;
    }
    if (pm25_ugm3 >= 500.0f) {
        return 500;
    }

    size_t num_bp = sizeof(QCVN_BREAKPOINTS) / sizeof(QCVN_BREAKPOINTS[0]);
    for (size_t i = 0; i < num_bp; ++i) {
        if (pm25_ugm3 <= QCVN_BREAKPOINTS[i].c_hi) {
            float c_lo = QCVN_BREAKPOINTS[i].c_lo;
            float c_hi = QCVN_BREAKPOINTS[i].c_hi;
            float i_lo = QCVN_BREAKPOINTS[i].i_lo;
            float i_hi = QCVN_BREAKPOINTS[i].i_hi;

            float aqi = ((i_hi - i_lo) / (c_hi - c_lo)) * (pm25_ugm3 - c_lo) + i_lo;
            int aqi_int = (int)roundf(aqi);
            if (aqi_int < 0) aqi_int = 0;
            if (aqi_int > 500) aqi_int = 500;
            return aqi_int;
        }
    }

    return 500;
}

const char *tinyml_get_aqi_category(int aqi) {
    if (aqi < 0) return "Unavailable";
    if (aqi <= 50)  return "Good";
    if (aqi <= 100) return "Moderate";
    if (aqi <= 150) return "Unhealthy for Sensitive";
    if (aqi <= 200) return "Unhealthy";
    if (aqi <= 300) return "Very Unhealthy";
    return "Hazardous";
}

// ============================================================================
// LCD SPI Screen Buffer Formatter
// ============================================================================

void lcd_format_screen_buffer(const EdgeDisplayPayload *payload, char *out_buf, size_t buf_capacity) {
    if (!out_buf || buf_capacity == 0) {
        return;
    }

    if (!payload) {
        snprintf(out_buf, buf_capacity, "[LCD] NO PAYLOAD");
        return;
    }

    const char *cat = tinyml_get_aqi_category(payload->aqi);
    const char *st = (payload->status_msg && payload->status_msg[0] != '\0')
                     ? payload->status_msg : "NORMAL";

    snprintf(out_buf, buf_capacity,
        "=== AIR QUALITY NODE ===\n"
        "Cycle: #%u | Status: %s\n"
        "PM2.5 Calib: %.1f ug/m3 (Raw: %.1f)\n"
        "VN-AQI: %d [%s]\n"
        "Temp: %.1f C | RH: %.1f %%\n"
        "CO2: %.0f ppm | Gas: %.0f\n",
        (unsigned int)payload->boot_cycle,
        st,
        payload->pm25_calibrated,
        payload->pm25_raw,
        payload->aqi,
        cat,
        payload->temp_c,
        payload->rh_percent,
        payload->co2_ppm,
        payload->gas_proxy
    );
}

// ============================================================================
// MQTT Telemetry JSON Formatter
// ============================================================================

static void json_number(float value, float lo, float hi, char *out, size_t size) {
    if (!isfinite(value) || value < lo || value > hi) snprintf(out, size, "null");
    else snprintf(out, size, "%.2f", value);
}

int mqtt_format_telemetry_json(const EdgeTelemetryPacket *pkt, char *out_json, size_t max_len) {
    if (!pkt || !out_json || max_len == 0) {
        return -1;
    }

    const bool is_backfill = (pkt->flags & TELEMETRY_FLAG_BACKFILL) != 0;
    const bool valid = isfinite(pkt->pm25_calibrated) && pkt->pm25_calibrated >= 0 &&
                       pkt->pm25_calibrated <= 65535 &&
                       pkt->correction_mode != EDGE_CORRECTION_UNAVAILABLE;
    char values[9][32];
    const float channels[] = {pkt->pm1_raw, pkt->pm2_raw, pkt->pm25_calibrated,
        pkt->pm10_raw, pkt->temp_c, pkt->rh_percent, pkt->co2_ppm, pkt->gas_proxy};
    const float lo[] = {0, 0, 0, 0, -40, 0, 1, 0};
    const float hi[] = {65535, 65535, 65535, 65535, 125, 100, 65535, 65535};
    for (size_t i = 0; i < 8; ++i) json_number(channels[i], lo[i], hi[i], values[i], sizeof(values[i]));
    if (!valid) snprintf(values[2], sizeof(values[2]), "null");
    if (valid && pkt->aqi <= 500) snprintf(values[8], sizeof(values[8]), "%u", (unsigned)pkt->aqi);
    else snprintf(values[8], sizeof(values[8]), "null");
    const char *mode = !valid ? "unavailable" :
        (pkt->correction_mode == EDGE_CORRECTION_TINYML ? "tinyml" : "raw_degraded");
    // Configuration is not trusted to contain JSON-safe characters.
    char station[385]; size_t used = 0;
    const unsigned char *id = (const unsigned char *)AQ_STATION_ID;
    if (strlen((const char *)id) > 63) return -1;
    while (*id) {
        if (*id < 32) used += (size_t)snprintf(station + used, sizeof(station) - used, "\\u%04x", *id);
        else { if (*id == '"' || *id == '\\') station[used++] = '\\'; station[used++] = (char)*id; }
        ++id;
    }
    station[used] = '\0';
    int json_chars_written = snprintf(out_json, max_len,
        "{\"station_id\":\"%s\","
        "\"timestamp\":%u,"
        "\"pm1_raw\":%s,\"pm2_raw\":%s,\"pm25_calibrated\":%s,"
        "\"pm10_raw\":%s,\"temp_c\":%s,\"rh_percent\":%s,"
        "\"co2_ppm\":%s,\"gas_proxy\":%s,\"aqi\":%s,"
        "\"sensor_valid\":%s,\"sensor_faults\":%u,\"correction_mode\":\"%s\","
        "\"anomaly_code\":%u,"
        "\"flags\":%u,"
        "\"is_backfill\":%s}",
        station,
        (unsigned int)pkt->timestamp,
        values[0], values[1], values[2], values[3], values[4], values[5], values[6], values[7], values[8],
        valid ? "true" : "false", (unsigned)pkt->sensor_faults, mode,
        (unsigned int)pkt->anomaly_code,
        (unsigned int)pkt->flags,
        is_backfill ? "true" : "false"
    );

    if (json_chars_written < 0 || (size_t)json_chars_written >= max_len) {
        return -1;
    }

    return json_chars_written;
}

// ============================================================================
// Offline Circular Ring Buffer (Fault-Tolerant RTC Slow Memory Storage)
// ============================================================================

#if defined(ESP_PLATFORM) || defined(ARDUINO_ARCH_ESP32)
#include "esp_attr.h"
#define RTC_PERSISTENT_ATTR RTC_DATA_ATTR
#else
#define RTC_PERSISTENT_ATTR
#endif

static mqtt_transport_send_fn s_transport_sender = NULL;

void mqtt_set_transport_sender(mqtt_transport_send_fn fn) {
    s_transport_sender = fn;
}

bool mqtt_send_telemetry_packet(const EdgeTelemetryPacket *pkt, const char *topic) {
    if (!pkt || !topic || !s_transport_sender || pkt->timestamp < AQ_MIN_VALID_EPOCH ||
        (pkt->sensor_faults & SENSOR_FAULT_CLOCK)) return false;
    char json_buf[AQ_TELEMETRY_JSON_CAPACITY];
    int json_len = mqtt_format_telemetry_json(pkt, json_buf, sizeof(json_buf));
    if (json_len <= 0) return false;

    return s_transport_sender(topic, json_buf, (size_t)json_len);
}

RTC_PERSISTENT_ATTR static EdgeTelemetryPacket s_ringbuf[OFFLINE_RINGBUF_CAPACITY];
RTC_PERSISTENT_ATTR static size_t s_head = 0;
RTC_PERSISTENT_ATTR static size_t s_tail = 0;
RTC_PERSISTENT_ATTR static size_t s_count = 0;
RTC_PERSISTENT_ATTR static size_t s_dropped_count = 0;

bool offline_ringbuf_push(const EdgeTelemetryPacket *pkt) {
    if (!pkt || s_count >= OFFLINE_RINGBUF_CAPACITY) {
        return false;
    }
    s_ringbuf[s_head] = *pkt;
    s_head = (s_head + 1) % OFFLINE_RINGBUF_CAPACITY;
    s_count++;
    return true;
}

bool offline_ringbuf_push_overwrite(const EdgeTelemetryPacket *pkt) {
    if (!pkt) {
        return false;
    }

    if (s_count >= OFFLINE_RINGBUF_CAPACITY) {
        // Buffer full: drop oldest sample to maintain latest telemetry stream
        s_tail = (s_tail + 1) % OFFLINE_RINGBUF_CAPACITY;
        s_dropped_count++;
        s_count--;
    }

    s_ringbuf[s_head] = *pkt;
    if (s_dropped_count > 0) {
        s_ringbuf[s_head].flags |= TELEMETRY_FLAG_OVERFLOW_DROP;
    }
    s_head = (s_head + 1) % OFFLINE_RINGBUF_CAPACITY;
    s_count++;
    return true;
}

bool offline_ringbuf_pop(EdgeTelemetryPacket *out_pkt) {
    if (!out_pkt || s_count == 0) {
        return false;
    }
    *out_pkt = s_ringbuf[s_tail];
    s_tail = (s_tail + 1) % OFFLINE_RINGBUF_CAPACITY;
    s_count--;
    return true;
}

bool offline_ringbuf_peek(EdgeTelemetryPacket *out_pkt) {
    if (!out_pkt || s_count == 0) return false;
    *out_pkt = s_ringbuf[s_tail];
    return true;
}

void offline_ringbuf_sync_clock(uint32_t before_sync, uint32_t after_sync) {
    if (before_sync >= AQ_MIN_VALID_EPOCH || after_sync < AQ_MIN_VALID_EPOCH) return;
    const int64_t offset = (int64_t)after_sync - before_sync;
    for (size_t i = 0; i < s_count; ++i) {
        EdgeTelemetryPacket &pkt = s_ringbuf[(s_tail + i) % OFFLINE_RINGBUF_CAPACITY];
        if (pkt.timestamp < AQ_MIN_VALID_EPOCH) {
            const int64_t epoch = pkt.timestamp + offset;
            if (epoch >= AQ_MIN_VALID_EPOCH && epoch <= UINT32_MAX) {
                pkt.timestamp = (uint32_t)epoch;
                pkt.sensor_faults &= (uint16_t)~SENSOR_FAULT_CLOCK;
            }
        }
    }
}

size_t offline_ringbuf_count(void) {
    return s_count;
}

size_t offline_ringbuf_capacity(void) {
    return OFFLINE_RINGBUF_CAPACITY;
}

bool offline_ringbuf_is_empty(void) {
    return (s_count == 0);
}

bool offline_ringbuf_is_full(void) {
    return (s_count >= OFFLINE_RINGBUF_CAPACITY);
}

void offline_ringbuf_clear(void) {
    s_head = 0;
    s_tail = 0;
    s_count = 0;
    s_dropped_count = 0;
}

size_t offline_ringbuf_dropped_count(void) {
    return s_dropped_count;
}

void offline_ringbuf_reset_dropped(void) {
    s_dropped_count = 0;
}
