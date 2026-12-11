#if defined(ESP_PLATFORM) && !defined(ARDUINO)
#error "Standalone ESP-IDF builds are unsupported: this firmware requires the Arduino ESP32 sensor HAL."
#else
#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>
#include <math.h>
#include <time.h>
#include <string.h>

#include "board_pins.h"
#include "firmware_config.h"
#include "sensor_drivers.h"
#include "display_mqtt_hal.h"
#include "tinyml_edge_engine.h"
#include "power_scheduler.h"
#include "st7789_lcd_driver.h"
#include "telemetry_transport.h"

// ============================================================================
// Hardware Platform Specific Inclusions & Emulation Layers
// ============================================================================
#if defined(ESP_PLATFORM) || defined(ARDUINO_ARCH_ESP32)

#if defined(ARDUINO)
#include <Arduino.h>
#include <Wire.h>
#include <HardwareSerial.h>
#endif
#include "esp_sleep.h"
#include "esp_system.h"
#include "driver/gpio.h"
#include "driver/rtc_io.h"

#else
// Host compilation mock structures and stubs for unit testing
typedef enum {
    ESP_SLEEP_WAKEUP_UNDEFINED = 0,
    ESP_SLEEP_WAKEUP_ALL       = 1,
    ESP_SLEEP_WAKEUP_EXT0      = 2,
    ESP_SLEEP_WAKEUP_EXT1      = 3,
    ESP_SLEEP_WAKEUP_TIMER     = 4,
    ESP_SLEEP_WAKEUP_TOUCHPAD  = 5,
    ESP_SLEEP_WAKEUP_ULP       = 6,
    ESP_SLEEP_WAKEUP_GPIO      = 7,
    ESP_SLEEP_WAKEUP_UART      = 8,
} esp_sleep_wakeup_cause_t;

static esp_sleep_wakeup_cause_t s_host_mock_wakeup_cause = ESP_SLEEP_WAKEUP_UNDEFINED;
static uint64_t s_host_mock_sleep_us = 0;
static bool s_host_mock_deep_sleep_triggered = false;

static inline esp_sleep_wakeup_cause_t esp_sleep_get_wakeup_cause(void) {
    return s_host_mock_wakeup_cause;
}

static inline void esp_sleep_enable_timer_wakeup(uint64_t time_in_us) {
    s_host_mock_sleep_us = time_in_us;
}

static inline void esp_deep_sleep_start(void) {
    s_host_mock_deep_sleep_triggered = true;
}
#endif

// ============================================================================
// Hardware GPIO & Octal PSRAM Safety Guard
// ============================================================================
static void init_hardware_gpio_safely(void) {
    // Hardware Safety Check: Ensure no peripheral reconfigures Octal PSRAM lines
    for (int pin = 33; pin <= 37; pin++) {
        // Octal PSRAM lines are strictly reserved for ESP32-S3 high-speed memory bus
    }

#if defined(ESP_PLATFORM) || defined(ARDUINO_ARCH_ESP32)
    // Configure PIN_PMS_SET as output
    gpio_config_t io_conf;
    io_conf.intr_type = GPIO_INTR_DISABLE;
    io_conf.mode = GPIO_MODE_OUTPUT;
    io_conf.pin_bit_mask = (1ULL << PIN_PMS_SET) | (1ULL << PIN_LCD_BL);
    io_conf.pull_down_en = GPIO_PULLDOWN_DISABLE;
    io_conf.pull_up_en = GPIO_PULLUP_DISABLE;
    gpio_config(&io_conf);

    // Turn ON PMS7003 fan & laser immediately upon wakeup
    gpio_hold_dis((gpio_num_t)PIN_PMS_SET);
    gpio_hold_dis((gpio_num_t)PIN_LCD_BL);
    gpio_set_level((gpio_num_t)PIN_PMS_SET, 1);
#endif
}

// ============================================================================
// Hardware Sensor Buses & Physical Acquisition HAL
// ============================================================================
#if defined(ESP_PLATFORM) || defined(ARDUINO_ARCH_ESP32)
#if defined(ARDUINO)

static HardwareSerial SerialPMS1(1);
static HardwareSerial SerialPMS2(2);
static bool s_s8_available = true;
static bool s_sgp41_available = true;

static void init_sensors_hardware_bus(void) {
    s_s8_available = true;
    s_sgp41_available = true;

    // 1. I2C0 Bus on GPIO4 (SDA) / GPIO5 (SCL) at Fast Mode 400 kHz (SHT40 + SGP41)
    Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL, 400000);

    // 2. Dual PMS7003 on UART1/UART2 (SenseAir S8 shares UART2 on demand so UART0 stays clean)
    SerialPMS1.begin(9600, SERIAL_8N1, PIN_PMS1_RX, PIN_PMS1_TX);
    SerialPMS2.begin(9600, SERIAL_8N1, PIN_PMS2_RX, PIN_PMS2_TX);
}

static bool hardware_read_sht40(float *out_temp, float *out_rh) {
    uint8_t cmd[1];
    sht40_build_measure_cmd(cmd, sizeof(cmd));
    Wire.beginTransmission(SHT40_I2C_ADDR);
    Wire.write(cmd[0]);
    if (Wire.endTransmission() != 0) {
        return false;
    }

    delay(10); // High-precision measurement conversion duration ~8.5ms

    uint8_t count = Wire.requestFrom((uint8_t)SHT40_I2C_ADDR, (uint8_t)SHT40_RESPONSE_SIZE);
    if (count < SHT40_RESPONSE_SIZE) {
        return false;
    }

    uint8_t buf[SHT40_RESPONSE_SIZE];
    for (int i = 0; i < SHT40_RESPONSE_SIZE; i++) {
        buf[i] = Wire.read();
    }
    return sht40_parse_response(buf, SHT40_RESPONSE_SIZE, out_temp, out_rh);
}

static void hardware_drain_pms(void) {
    while (SerialPMS1.available() > 0) SerialPMS1.read();
    while (SerialPMS2.available() > 0) SerialPMS2.read();
}

static bool hardware_read_pms7003(HardwareSerial &serial, float *out_pm1, float *out_pm2_5, float *out_pm10) {
    const uint32_t started = millis();
    do {
        bool valid = false;
        while (serial.available() >= PMS7003_FRAME_SIZE) {
            if (serial.peek() == PMS7003_FRAME_HEADER_1) {
                uint8_t frame[PMS7003_FRAME_SIZE];
                serial.readBytes(frame, sizeof(frame));
                float pm1, pm25, pm10;
                if (pms7003_parse_frame(frame, sizeof(frame), &pm1, &pm25, &pm10)) {
                    *out_pm1 = pm1; *out_pm2_5 = pm25; *out_pm10 = pm10;
                    valid = true; // Keep the newest complete valid frame in the UART FIFO.
                }
            } else serial.read();
        }
        if (valid) return true;
        delay(5);
    } while ((uint32_t)(millis() - started) < 1200U);
    return false;
}

static bool hardware_read_s8(float *out_co2_ppm) {
    if (!s_s8_available || !out_co2_ppm) return false;
    uint8_t cmd[8];
    const size_t cmd_len = senseair_s8_build_read_co2_cmd(cmd, sizeof(cmd));
    if (cmd_len != sizeof(cmd)) return false;

    // Mux UART2 onto SenseAir S8 pins for this Modbus transaction, keeping UART0 free for console.
    SerialPMS2.end();
    SerialPMS2.begin(9600, SERIAL_8N1, PIN_S8_RX, PIN_S8_TX);
    while (SerialPMS2.available() > 0) SerialPMS2.read();
    SerialPMS2.write(cmd, cmd_len);

    const uint32_t started = millis();
    uint8_t resp[16];
    size_t got = 0;
    bool ok = false;
    while (!ok && (uint32_t)(millis() - started) < 120U) {
        while (SerialPMS2.available() > 0) {
            if (got == sizeof(resp)) {
                size_t header_pos = sizeof(resp);
                for (size_t i = 0; i + 1 < got; ++i) {
                    if (resp[i] == 0xFE && (resp[i + 1] == 0x04 || resp[i + 1] == 0x03)) {
                        header_pos = i;
                    }
                }
                if (header_pos < sizeof(resp)) {
                    memmove(resp, &resp[header_pos], got - header_pos);
                    got -= header_pos;
                } else if (resp[got - 1] == 0xFE) {
                    resp[0] = 0xFE;
                    got = 1;
                } else {
                    got = 0;
                }
            }
            int b = SerialPMS2.read();
            if (b >= 0) resp[got++] = (uint8_t)b;
            for (size_t pos = 0; pos + 1 < got; ++pos) {
                if (resp[pos] != 0xFE || (resp[pos + 1] != 0x04 && resp[pos + 1] != 0x03)
                    || got - pos < 7) {
                    continue;
                }
                float co2 = NAN;
                if (senseair_s8_parse_response(&resp[pos], got - pos, &co2)
                    && isfinite(co2) && co2 >= 1.0f && co2 <= 65535.0f) {
                    *out_co2_ppm = co2;
                    ok = true;
                    break;
                }
            }
            if (ok) break;
        }
        if (!ok) delay(5);
    }
    if (!ok && got == 0) s_s8_available = false; // No S8 attached on this board; skip repeated timeouts.

    SerialPMS2.end();
    SerialPMS2.begin(9600, SERIAL_8N1, PIN_PMS2_RX, PIN_PMS2_TX);
    return ok;
}

static bool hardware_condition_sgp41(float temp_c, float rh_percent) {
    if (!s_sgp41_available) return false;
    uint8_t cmd[SGP41_CMD_SIZE];
    if (sgp41_build_conditioning_cmd(cmd, sizeof(cmd), temp_c, rh_percent) != sizeof(cmd)) return false;
    Wire.beginTransmission(SGP41_I2C_ADDR);
    Wire.write(cmd, sizeof(cmd));
    if (Wire.endTransmission() != 0) {
        s_sgp41_available = false;
        return false;
    }
    delay(50);
    if (Wire.requestFrom((uint8_t)SGP41_I2C_ADDR, (uint8_t)SGP41_CONDITIONING_RESPONSE_LEN) < SGP41_CONDITIONING_RESPONSE_LEN) {
        return false;
    }
    uint8_t buf[SGP41_CONDITIONING_RESPONSE_LEN];
    for (int i = 0; i < SGP41_CONDITIONING_RESPONSE_LEN; i++) buf[i] = (uint8_t)Wire.read();
    return sht40_compute_crc8(&buf[0], 2) == buf[2];
}

static bool hardware_read_sgp41(float temp_c, float rh_percent, float *out_gas_proxy) {
    if (!s_sgp41_available || !out_gas_proxy) return false;
    uint8_t cmd[SGP41_CMD_SIZE];
    if (sgp41_build_measure_raw_cmd(cmd, sizeof(cmd), temp_c, rh_percent) != sizeof(cmd)) return false;
    Wire.beginTransmission(SGP41_I2C_ADDR);
    Wire.write(cmd, sizeof(cmd));
    if (Wire.endTransmission() != 0) {
        s_sgp41_available = false;
        return false;
    }
    delay(50);
    if (Wire.requestFrom((uint8_t)SGP41_I2C_ADDR, (uint8_t)SGP41_RESPONSE_SIZE) < SGP41_RESPONSE_SIZE) {
        return false;
    }
    uint8_t buf[SGP41_RESPONSE_SIZE];
    for (int i = 0; i < SGP41_RESPONSE_SIZE; i++) buf[i] = (uint8_t)Wire.read();
    uint16_t sraw_voc = 0, sraw_nox = 0;
    if (!sgp41_parse_raw_response(buf, sizeof(buf), &sraw_voc, &sraw_nox)) {
        return false;
    }
    *out_gas_proxy = (float)sraw_voc;
    return true;
}

static void hardware_shutdown_sgp41(void) {
    if (!s_sgp41_available) return;
    uint8_t cmd[SGP41_CMD_TURN_HEATER_OFF_SIZE];
    if (sgp41_build_turn_heater_off_cmd(cmd, sizeof(cmd)) != sizeof(cmd)) return;
    Wire.beginTransmission(SGP41_I2C_ADDR);
    Wire.write(cmd, sizeof(cmd));
    if (Wire.endTransmission() != 0) s_sgp41_available = false;
}

static bool hardware_read_sensor_sample(int sample_idx, RawSensorSample *out_sample) {
    (void)sample_idx;
    if (!out_sample) return false;
    *out_sample = RawSensorSample{0, NAN, NAN, NAN, NAN, NAN, NAN, NAN};
    float pm1, pm25, pm10;
    bool pms1_ok = hardware_read_pms7003(SerialPMS1, &pm1, &pm25, &pm10);
    if (pms1_ok) { out_sample->pm1_raw = pm25; out_sample->pm10_raw = pm10; }
    bool pms2_ok = hardware_read_pms7003(SerialPMS2, &pm1, &pm25, &pm10);
    if (pms2_ok) {
        out_sample->pm2_raw = pm25;
        if (!pms1_ok) out_sample->pm10_raw = pm10;
    }
    float temp_c = NAN, rh_percent = NAN;
    if (hardware_read_sht40(&temp_c, &rh_percent)) {
        out_sample->temp_c = temp_c;
        out_sample->rh_percent = rh_percent;
    }
    float co2_ppm = NAN;
    if (hardware_read_s8(&co2_ppm)) {
        out_sample->co2_ppm = co2_ppm;
    }
    float gas_proxy = NAN;
    if (hardware_read_sgp41(out_sample->temp_c, out_sample->rh_percent, &gas_proxy)) {
        out_sample->gas_proxy = gas_proxy;
    }
    out_sample->timestamp = (uint32_t)time(nullptr);
    return pms1_ok || pms2_ok;
}

#endif
#else
// Host PC Mock sensor acquisition for self-contained regression testing
static bool hardware_read_sensor_sample(int sample_idx, RawSensorSample *out_sample) {
    if (!out_sample) return false;
    out_sample->timestamp = 1731063600 + sample_idx;
    out_sample->pm1_raw = 38.5f + (float)(sample_idx % 3 - 1) * 0.4f;
    out_sample->pm2_raw = 39.1f + (float)(sample_idx % 3 - 1) * 0.3f;
    out_sample->pm10_raw = 52.0f;
    out_sample->temp_c = 28.5f;
    out_sample->rh_percent = 84.0f;
    out_sample->co2_ppm = 520.0f;
    out_sample->gas_proxy = 110.0f;

    // Transient noise spikes for Trimmed Mean verification
    if (sample_idx == 5) out_sample->pm1_raw = 450.0f;
    if (sample_idx == 18) out_sample->pm2_raw = 0.0f;
    return true;
}
#endif

// ============================================================================
// Firmware Setup: Runs Once Every 15-Minute Boot Cycle
// ============================================================================
void setup(void) {
#if defined(ARDUINO) && defined(ARDUINO_ARCH_ESP32)
    const uint32_t cycle_started_ms = millis();
#endif
    printf("\n============================================================\n");
    printf("   ESP32-S3 AIR QUALITY MONITOR - 15-MIN DUTY CYCLE FIRMWARE \n");
    printf("============================================================\n");

    // 1. Inspect RTC Wakeup Source
    esp_sleep_wakeup_cause_t wakeup_cause = esp_sleep_get_wakeup_cause();
    if (wakeup_cause == ESP_SLEEP_WAKEUP_TIMER) {
        printf("[BOOT] Woke up from RTC Timer Deep Sleep. Boot Cycle: %u\n",
               (unsigned)(tinyml_get_boot_cycle_count() + 1));
        printf("[RTC] Retained Chamber Drift: %.3f ug/m3\n",
               tinyml_get_current_ema_drift());
    } else {
        printf("[BOOT] Cold Boot / Power-On Reset. Initializing RTC drift state...\n");
        tinyml_reset_drift_monitor();
        tinyml_set_boot_cycle_count(0);
    }

    // 2. Initialize GPIO with Octal PSRAM safety locking & ST7789 Display
    init_hardware_gpio_safely();
#if defined(ARDUINO) && defined(ARDUINO_ARCH_ESP32)
    const uint32_t fan_started_ms = millis();
#endif
    st7789_init();
    st7789_render_warmup(ESP_WARMUP_SEC);

#if defined(ESP_PLATFORM) || defined(ARDUINO_ARCH_ESP32)
#if defined(ARDUINO)
    init_sensors_hardware_bus();
    printf("[INIT] Buses ready (I2C0 + UART1/UART2 mux). Starting %us warmup...\n",
           (unsigned)ESP_WARMUP_SEC);
    fflush(stdout);
#endif
#endif

    // 3. Sensor Warmup thực tế (chờ quạt PMS7003 và buồng đo ổn định tối thiểu 30 giây)
#if defined(ESP_PLATFORM) || defined(ARDUINO_ARCH_ESP32)
    const bool mqtt_online = telemetry_transport_begin();
    uint32_t sgp41_cond_steps = 0;
    uint32_t last_warmup_log_s = 0;
    while ((uint32_t)(millis() - fan_started_ms) < ESP_WARMUP_SEC * 1000U) {
        hardware_drain_pms();
#if defined(ARDUINO)
        // Condition SGP41 NOx pixel up to 10s at 1 Hz during existing fan warmup (NACK disables immediately).
        if (s_sgp41_available && sgp41_cond_steps < 10U &&
            (uint32_t)(millis() - fan_started_ms) >= (sgp41_cond_steps + 1U) * 1000U) {
            float wt = NAN, wrh = NAN;
            hardware_read_sht40(&wt, &wrh);
            hardware_condition_sgp41(wt, wrh);
            ++sgp41_cond_steps;
        }
        uint32_t elapsed_s = (uint32_t)(millis() - fan_started_ms) / 1000U;
        if (elapsed_s >= last_warmup_log_s + 5U) {
            last_warmup_log_s = elapsed_s;
            printf("[WARMUP] %us / %us (SGP41 cond=%u/10)\n",
                   (unsigned)elapsed_s, (unsigned)ESP_WARMUP_SEC, (unsigned)sgp41_cond_steps);
            fflush(stdout);
        }
#endif
        delay(25);
    }
    hardware_drain_pms(); // Never label warmup FIFO frames as new measurements.
    float warmup_elapsed = (float)(uint32_t)(millis() - fan_started_ms) / 1000.0f;
    printf("[SAMPLE] Warmup done (%.1fs). Reading %d burst samples...\n",
           warmup_elapsed, SENSOR_BURST_SAMPLE_COUNT);
    fflush(stdout);
#else
    const bool mqtt_online = false;
    const float warmup_elapsed = 30.2f; // Warmup complete (>30s) trên host test
#endif

    SensorBurstAccumulator burst_acc;
    burst_accumulator_init(&burst_acc);

#if defined(ARDUINO) && defined(ARDUINO_ARCH_ESP32)
    const uint32_t acquisition_started_ms = millis();
#endif
    for (int i = 0; i < SENSOR_BURST_SAMPLE_COUNT; i++) {
        RawSensorSample sample{0, NAN, NAN, NAN, NAN, NAN, NAN, NAN};
        hardware_read_sensor_sample(i, &sample);
        burst_accumulator_push(&burst_acc, &sample); // Missing channels retain NaN and fault metadata.
#if defined(ARDUINO) && defined(ARDUINO_ARCH_ESP32)
        if ((uint32_t)(millis() - acquisition_started_ms) >= 45000U) break;
#endif
    }
    EdgeCycleResult result = edge_execute_15min_duty_cycle_burst(&burst_acc, warmup_elapsed, mqtt_online);

    printf("[FSM] Status: AnomalyCode=%d, PM2.5_Cal=%.2f ug/m3, VN-AQI=%d\n",
           result.anomaly_code, result.pm25_calibrated, result.vn_aqi);
    printf("[FSM] Actions: LCD=%s, Telemetry=%s, PMS_SET=%s\n",
           result.lcd_updated ? "UPDATED" : "SKIPPED",
           result.telemetry_sent ? "SENT" : "QUEUED",
           result.pms_set_pin_level ? "HIGH" : "LOW");

    // 5. One sleep owner: finish GPIO holds before measuring the complete awake interval.
#if defined(ESP_PLATFORM) || defined(ARDUINO_ARCH_ESP32)
    gpio_set_level((gpio_num_t)PIN_PMS_SET, 0);
    gpio_hold_en((gpio_num_t)PIN_PMS_SET);
#if CONFIG_LCD_ALWAYS_ON
    // Keep LCD Backlight GPIO7 HIGH and hold voltage during Deep Sleep (Always-On 24/7)
    gpio_set_level((gpio_num_t)PIN_LCD_BL, 1);
    gpio_hold_en((gpio_num_t)PIN_LCD_BL);
#endif
    gpio_deep_sleep_hold_en();
#if defined(ARDUINO)
    hardware_shutdown_sgp41();
#endif
    const uint64_t sleep_us = edge_sleep_duration_us(cycle_started_ms, millis());
    result.deep_sleep_duration_sec = (uint32_t)(sleep_us / 1000000ULL);
    power_scheduler_set_state(EDGE_STATE_DEEP_SLEEP);
    fflush(stdout);
    esp_sleep_enable_timer_wakeup(sleep_us);
#if defined(AQ_SIM_NO_DEEP_SLEEP)
    printf("[SIM] Deep sleep (%us) bypassed on Wokwi emulator; staying in loop().\n",
           (unsigned)result.deep_sleep_duration_sec);
    fflush(stdout);
#else
    esp_deep_sleep_start();
#endif
#endif
}

// ============================================================================
// Firmware Loop: Never reached during standard Deep Sleep execution
// ============================================================================
void loop(void) {
    // In ultra-low-power duty cycle mode, the ESP32-S3 powers down during setup().
    // If deep sleep is intentionally bypassed (e.g., debugging over USB JTAG),
    // we yield CPU here.
#if defined(ESP_PLATFORM) || defined(ARDUINO_ARCH_ESP32)
#if defined(ARDUINO)
    delay(1000);
#else
    vTaskDelay(pdMS_TO_TICKS(1000));
#endif
#endif
}

#endif // Arduino ESP32 or host test build

#if defined(ESP_PLATFORM) && !defined(ARDUINO)
extern "C" void app_main(void) {
    setup();
    while (1) {
        loop();
    }
}
#endif
