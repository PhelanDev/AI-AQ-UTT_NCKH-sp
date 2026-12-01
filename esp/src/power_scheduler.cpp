#include "power_scheduler.h"
#include "st7789_lcd_driver.h"
#include <string.h>
#include <stdio.h>
#include <math.h>
#include "firmware_config.h"

#if defined(ESP_PLATFORM) || defined(ARDUINO_ARCH_ESP32)
#include "esp_sleep.h"
#include "driver/gpio.h"
#include "driver/rtc_io.h"
#endif

static EdgeFsmState s_current_fsm_state = EDGE_STATE_WAKEUP;

EdgeFsmState power_scheduler_get_state(void) {
    return s_current_fsm_state;
}

void power_scheduler_set_state(EdgeFsmState state) {
    s_current_fsm_state = state;
}

const char *power_scheduler_state_str(EdgeFsmState state) {
    switch (state) {
        case EDGE_STATE_WAKEUP:          return "EDGE_STATE_WAKEUP";
        case EDGE_STATE_WARMUP:          return "EDGE_STATE_WARMUP";
        case EDGE_STATE_ACQUIRE_INFER:   return "EDGE_STATE_ACQUIRE_INFER";
        case EDGE_STATE_DISPLAY_PUBLISH: return "EDGE_STATE_DISPLAY_PUBLISH";
        case EDGE_STATE_PREPARE_SLEEP:   return "EDGE_STATE_PREPARE_SLEEP";
        case EDGE_STATE_DEEP_SLEEP:      return "EDGE_STATE_DEEP_SLEEP";
        default:                         return "EDGE_STATE_UNKNOWN";
    }
}

static bool in_range(float value, float lo, float hi) {
    return isfinite(value) && value >= lo && value <= hi;
}

static uint16_t sample_faults(const RawSensorSample &s) {
    uint16_t faults = 0;
    if (!in_range(s.pm1_raw, 0, 65535)) faults |= SENSOR_FAULT_PMS1;
    if (!in_range(s.pm2_raw, 0, 65535)) faults |= SENSOR_FAULT_PMS2;
    if (!in_range(s.pm10_raw, 0, 65535)) faults |= SENSOR_FAULT_PMS1;
    if (!in_range(s.temp_c, -40, 125) || !in_range(s.rh_percent, 0, 100)) faults |= SENSOR_FAULT_SHT40;
    if (!in_range(s.co2_ppm, 1, 65535)) faults |= SENSOR_FAULT_CO2;
    if (!in_range(s.gas_proxy, 0, 65535)) faults |= SENSOR_FAULT_GAS;
    const float values[] = {s.pm1_raw, s.pm2_raw, s.pm10_raw, s.temp_c, s.rh_percent, s.co2_ppm, s.gas_proxy};
    const float lo[] = {0, 0, 0, -40, 0, 1, 0};
    const float hi[] = {65535, 65535, 65535, 125, 100, 65535, 65535};
    for (size_t i = 0; i < 7; ++i) {
        if (!isnan(values[i]) && !in_range(values[i], lo[i], hi[i])) faults |= SENSOR_FAULT_NUMBER;
    }
    if (s.timestamp < AQ_MIN_VALID_EPOCH) faults |= SENSOR_FAULT_CLOCK;
    return faults;
}

static RawSensorSample unavailable_sample(void) {
    return RawSensorSample{0, NAN, NAN, NAN, NAN, NAN, NAN, NAN};
}

static EdgeCycleResult execute_cycle(const RawSensorSample *raw_sample,
                                    float warmup_elapsed_sec, bool connected,
                                    uint16_t extra_faults) {
    EdgeCycleResult res{};
    res.pm25_calibrated = NAN;
    res.vn_aqi = -1;
    if (!isfinite(warmup_elapsed_sec) || warmup_elapsed_sec < PMS7003_WARMUP_SECONDS) {
        s_current_fsm_state = EDGE_STATE_WARMUP;
        res.anomaly_code = TINYML_ANOMALY_WARMUP_INCOMPLETE;
        res.pms_set_pin_level = true;
        return res;
    }
    RawSensorSample s = raw_sample ? *raw_sample : unavailable_sample();
    uint16_t faults = sample_faults(s) | extra_faults;
    // Invalid channels must remain unavailable in inference, the display and JSON.
    if (!in_range(s.pm1_raw, 0, 65535)) s.pm1_raw = NAN;
    if (!in_range(s.pm2_raw, 0, 65535)) s.pm2_raw = NAN;
    if (!in_range(s.pm10_raw, 0, 65535)) s.pm10_raw = NAN;
    if (!in_range(s.temp_c, -40, 125)) s.temp_c = NAN;
    if (!in_range(s.rh_percent, 0, 100)) s.rh_percent = NAN;
    if (!in_range(s.co2_ppm, 1, 65535)) s.co2_ppm = NAN;
    if (!in_range(s.gas_proxy, 0, 65535)) s.gas_proxy = NAN;

    s_current_fsm_state = EDGE_STATE_ACQUIRE_INFER;
    tinyml_increment_boot_cycle_count();
    const bool pm1_ok = isfinite(s.pm1_raw), pm2_ok = isfinite(s.pm2_raw);
    bool spike = false;
    float raw_pm = NAN;
    TinyML_AnomalyCode drift = TINYML_ANOMALY_OK;
    if (pm1_ok && pm2_ok) {
        raw_pm = tinyml_filter_dual_pm(s.pm1_raw, s.pm2_raw, &spike);
        drift = tinyml_update_drift_monitor(s.pm1_raw, s.pm2_raw, nullptr);
    } else if (pm1_ok || pm2_ok) {
        raw_pm = pm1_ok ? s.pm1_raw : s.pm2_raw;
    }
    EdgeCorrectionMode mode = EDGE_CORRECTION_UNAVAILABLE;
    if (isfinite(raw_pm)) {
        mode = EDGE_CORRECTION_RAW_DEGRADED;
        res.pm25_calibrated = raw_pm;
        // Never invent missing gases or feed missing channels into the model.
        if ((faults & ~SENSOR_FAULT_CLOCK) == 0 &&
            tinyml_inputs_in_trained_domain(s.pm1_raw, s.pm2_raw, s.pm10_raw,
                s.temp_c, s.rh_percent, s.co2_ppm, s.gas_proxy)) {
            float predicted = tinyml_predict_pm25_multisensor(s.pm1_raw, s.pm2_raw, s.pm10_raw,
                s.temp_c, s.rh_percent, s.co2_ppm, s.gas_proxy, &spike);
            if (in_range(predicted, 0, 65535)) {
                res.pm25_calibrated = predicted;
                mode = EDGE_CORRECTION_TINYML;
            } else faults |= SENSOR_FAULT_NUMBER;
        }
        res.vn_aqi = tinyml_compute_vn_aqi(res.pm25_calibrated);
    }
    res.anomaly_code = (faults & ~SENSOR_FAULT_CLOCK) ? TINYML_ANOMALY_SENSOR_FAULT :
        (drift == TINYML_ANOMALY_CHAMBER_DRIFT ? drift :
         (spike ? TINYML_ANOMALY_TRANSIENT_SPIKE : TINYML_ANOMALY_OK));
    res.sensor_faults = faults;
    res.sensor_valid = isfinite(res.pm25_calibrated);
    res.correction_mode = (uint8_t)mode;

    s_current_fsm_state = EDGE_STATE_DISPLAY_PUBLISH;
    EdgeDisplayPayload display_payload{};
    display_payload.pm25_calibrated = res.pm25_calibrated;
    display_payload.pm25_raw = raw_pm;
    display_payload.aqi = res.vn_aqi;
    display_payload.temp_c = s.temp_c;
    display_payload.rh_percent = s.rh_percent;
    display_payload.co2_ppm = s.co2_ppm;
    display_payload.gas_proxy = s.gas_proxy;
    display_payload.boot_cycle = tinyml_get_boot_cycle_count();
    display_payload.status_msg = !res.sensor_valid ? "SENSOR FAULT" :
        (mode == EDGE_CORRECTION_RAW_DEGRADED ? "DEGRADED" :
         (res.anomaly_code == TINYML_ANOMALY_OK ? "HEALTHY" : "ANOMALY"));
    st7789_render_dashboard(&display_payload);
    res.lcd_updated = true;

    EdgeTelemetryPacket pkt;
    edge_telemetry_packet_init(&pkt);
    pkt.timestamp = s.timestamp;
    pkt.pm1_raw = s.pm1_raw;
    pkt.pm2_raw = s.pm2_raw;
    pkt.pm25_calibrated = res.pm25_calibrated;
    pkt.pm10_raw = s.pm10_raw;
    pkt.temp_c = s.temp_c;
    pkt.rh_percent = s.rh_percent;
    pkt.co2_ppm = s.co2_ppm;
    pkt.gas_proxy = s.gas_proxy;
    pkt.aqi = res.vn_aqi < 0 ? UINT16_MAX : (uint16_t)res.vn_aqi;
    pkt.anomaly_code = (uint8_t)res.anomaly_code;
    pkt.sensor_faults = faults;
    pkt.correction_mode = (uint8_t)mode;
    pkt.flags = connected ? TELEMETRY_FLAG_REALTIME : 0;
    if (connected) {
    EdgeTelemetryPacket queued;
    edge_telemetry_packet_init(&queued);
        while (offline_ringbuf_peek(&queued)) {
            queued.flags = (queued.flags & ~TELEMETRY_FLAG_REALTIME) | TELEMETRY_FLAG_BACKFILL;
            if (!mqtt_send_telemetry_packet(&queued, "aq/telemetry")) break;
            offline_ringbuf_pop(&queued); // ACK received; the head can now be removed.
            ++res.offline_backfilled_count;
        }
        if (offline_ringbuf_is_empty()) res.telemetry_sent = mqtt_send_telemetry_packet(&pkt, "aq/telemetry");
    }
    if (!res.telemetry_sent) offline_ringbuf_push_overwrite(&pkt);
    res.offline_buffered_count = (uint16_t)offline_ringbuf_count();
    s_current_fsm_state = EDGE_STATE_PREPARE_SLEEP;
    res.pms_set_pin_level = false;
    st7789_enter_sleep();
    // setup() alone measures the complete awake interval and enters deep sleep.
    return res;
}

EdgeCycleResult edge_execute_15min_duty_cycle(const RawSensorSample *raw_sample,
                                             float warmup_elapsed_sec, bool connected) {
    return execute_cycle(raw_sample, warmup_elapsed_sec, connected, 0);
}

uint64_t edge_sleep_duration_us(uint32_t start_ms, uint32_t now_ms) {
    const uint32_t elapsed_ms = now_ms - start_ms; // unsigned subtraction handles millis wrap
    const uint32_t period_ms = ESP_CYCLE_TOTAL_SEC * 1000U;
    return elapsed_ms < period_ms ? (uint64_t)(period_ms - elapsed_ms) * 1000ULL : 1000000ULL;
}


// ============================================================================
// Burst Sampling & Robust Trimmed Mean Outlier Filter (30 Samples)
// ============================================================================

void burst_accumulator_init(SensorBurstAccumulator *acc) {
    if (!acc) return;
    memset(acc, 0, sizeof(*acc));
    acc->count = 0;
    acc->is_full = false;
}

bool burst_accumulator_push(SensorBurstAccumulator *acc, const RawSensorSample *sample) {
    if (!acc || !sample) return false;
    if (acc->count < SENSOR_BURST_SAMPLE_COUNT) {
        acc->samples[acc->count++] = *sample;
        if (acc->count >= SENSOR_BURST_SAMPLE_COUNT) {
            acc->is_full = true;
        }

    }
    return acc->is_full;
}

static void sort_floats_insertion(float *arr, size_t n) {
    for (size_t i = 1; i < n; i++) {
        float key = arr[i];
        int j = (int)i - 1;
        while (j >= 0 && arr[j] > key) {
            arr[j + 1] = arr[j];
            j--;
        }

        arr[j + 1] = key;
    }
}

static float compute_trimmed_mean(const float *raw_vals, size_t n, uint8_t trim_count) {
    if (n <= (size_t)(2 * trim_count)) return NAN;

    float sorted[SENSOR_BURST_SAMPLE_COUNT];
    size_t count = 0;
    for (size_t i = 0; i < n && i < SENSOR_BURST_SAMPLE_COUNT; i++) {
        if (isfinite(raw_vals[i])) sorted[count++] = raw_vals[i];
    }
    if (count <= 2U * trim_count) return NAN;
    sort_floats_insertion(sorted, count);

    size_t first_core_index = trim_count;
    size_t core_end = count - trim_count;
    float sum = 0.0f;
    for (size_t i = first_core_index; i < core_end; i++) {
        sum += sorted[i];
    }
    return sum / (float)(core_end - first_core_index);
}

bool burst_filter_trimmed_mean(const SensorBurstAccumulator *acc,
                               uint8_t trim_count,
                               RawSensorSample *filtered_sample_out) {
    if (!acc || !filtered_sample_out || acc->count > SENSOR_BURST_SAMPLE_COUNT ||
        acc->count <= 2U * trim_count) {
        return false;
    }

    size_t n = acc->count;
    float channel_buf[SENSOR_BURST_SAMPLE_COUNT];

    memset(filtered_sample_out, 0, sizeof(*filtered_sample_out));
    filtered_sample_out->timestamp = acc->samples[n / 2].timestamp;

    // 1. pm1_raw
    for (size_t i = 0; i < n; i++) { float v = acc->samples[i].pm1_raw; channel_buf[i] = in_range(v, 0, 65535) ? v : NAN; }
    filtered_sample_out->pm1_raw = compute_trimmed_mean(channel_buf, n, trim_count);

    // 2. pm2_raw
    for (size_t i = 0; i < n; i++) { float v = acc->samples[i].pm2_raw; channel_buf[i] = in_range(v, 0, 65535) ? v : NAN; }
    filtered_sample_out->pm2_raw = compute_trimmed_mean(channel_buf, n, trim_count);

    // 3. pm10_raw
    for (size_t i = 0; i < n; i++) { float v = acc->samples[i].pm10_raw; channel_buf[i] = in_range(v, 0, 65535) ? v : NAN; }
    filtered_sample_out->pm10_raw = compute_trimmed_mean(channel_buf, n, trim_count);

    // 4. temp_c
    for (size_t i = 0; i < n; i++) { float v = acc->samples[i].temp_c; channel_buf[i] = in_range(v, -40, 125) ? v : NAN; }
    filtered_sample_out->temp_c = compute_trimmed_mean(channel_buf, n, trim_count);

    // 5. rh_percent
    for (size_t i = 0; i < n; i++) { float v = acc->samples[i].rh_percent; channel_buf[i] = in_range(v, 0, 100) ? v : NAN; }
    filtered_sample_out->rh_percent = compute_trimmed_mean(channel_buf, n, trim_count);

    // 6. co2_ppm
    for (size_t i = 0; i < n; i++) { float v = acc->samples[i].co2_ppm; channel_buf[i] = in_range(v, 1, 65535) ? v : NAN; }
    filtered_sample_out->co2_ppm = compute_trimmed_mean(channel_buf, n, trim_count);

    // 7. gas_proxy
    for (size_t i = 0; i < n; i++) { float v = acc->samples[i].gas_proxy; channel_buf[i] = in_range(v, 0, 65535) ? v : NAN; }
    filtered_sample_out->gas_proxy = compute_trimmed_mean(channel_buf, n, trim_count);

    return true;
}

EdgeCycleResult edge_execute_15min_duty_cycle_burst(const SensorBurstAccumulator *burst_acc,
                                                    float warmup_elapsed_sec,
                                                    bool mqtt_connected) {
    if (!burst_acc || burst_acc->count == 0 || burst_acc->count > SENSOR_BURST_SAMPLE_COUNT) {
        return execute_cycle(nullptr, warmup_elapsed_sec, mqtt_connected, SENSOR_FAULT_BURST);
    }

    RawSensorSample clean_sample;
    uint16_t faults = burst_acc->count == SENSOR_BURST_SAMPLE_COUNT ? 0 : SENSOR_FAULT_BURST;
    for (size_t i = 0; i < burst_acc->count; ++i) faults |= sample_faults(burst_acc->samples[i]);
    if (!burst_filter_trimmed_mean(burst_acc, SENSOR_BURST_TRIM_COUNT, &clean_sample)) {
        return execute_cycle(nullptr, warmup_elapsed_sec, mqtt_connected, faults | SENSOR_FAULT_BURST);
    }
    return execute_cycle(&clean_sample, warmup_elapsed_sec, mqtt_connected, faults);
}
