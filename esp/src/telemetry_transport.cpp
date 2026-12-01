#include "telemetry_transport.h"
#include "firmware_config.h"
#include "display_mqtt_hal.h"
#include <string.h>
#include <time.h>

namespace {
// Small bounded JSON reader for ACKs. It validates the whole envelope, so nested,
// quoted, duplicate or malformed "success" values cannot acknowledge a packet.
class AckReader {
    const char *p;
    const char *end;
    bool seen = false;
    bool accepted = false;
    void ws() { while (p < end && (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n')) ++p; }
    bool take(char c) { ws(); if (p == end || *p != c) return false; ++p; return true; }
    bool literal(const char *s) {
        const size_t n = strlen(s);
        if ((size_t)(end - p) < n || memcmp(p, s, n)) return false;
        p += n; return true;
    }
    bool string(bool *success_key = nullptr) {
        if (!take('"')) return false;
        char key[7]; size_t key_length = 0;
        while (p < end) {
            unsigned char c = (unsigned char)*p++;
            if (c == '"') {
                if (success_key) *success_key = key_length == 7 && memcmp(key, "success", 7) == 0;
                return true;
            }
            if (c < 32) return false;
            if (c == '\\') {
                if (p == end) return false;
                char e = *p++;
                if (e == 'u') {
                    unsigned code = 0;
                    for (int i = 0; i < 4; ++i) {
                        if (p == end) return false;
                        char h = *p++;
                        if (!((h >= '0' && h <= '9') || (h >= 'a' && h <= 'f') || (h >= 'A' && h <= 'F'))) return false;
                        code = code * 16U + (h <= '9' ? h - '0' : (h <= 'F' ? h - 'A' + 10 : h - 'a' + 10));
                    }
                    c = code <= 127 ? (unsigned char)code : 255;
                } else {
                    if (e == '\0' || !strchr("\"\\/bfnrt", e)) return false;
                    c = (unsigned char)e;
                }
            }
            if (key_length < sizeof(key)) key[key_length] = (char)c;
            ++key_length;
        }
        return false;
    }
    bool number() {
        const char *start = p;
        if (p < end && *p == '-') ++p;
        if (p == end) return false;
        if (*p == '0') ++p;
        else {
            if (*p < '1' || *p > '9') return false;
            while (p < end && *p >= '0' && *p <= '9') ++p;
        }
        if (p < end && *p == '.') {
            ++p; const char *digits = p;
            while (p < end && *p >= '0' && *p <= '9') ++p;
            if (p == digits) return false;
        }
        if (p < end && (*p == 'e' || *p == 'E')) {
            ++p; if (p < end && (*p == '+' || *p == '-')) ++p;
            const char *digits = p;
            while (p < end && *p >= '0' && *p <= '9') ++p;
            if (p == digits) return false;
        }
        return p != start;
    }
    bool object(unsigned depth) {
        if (!take('{')) return false;
        if (take('}')) return true;
        do {
            bool key = false;
            if (!string(&key) || !take(':')) return false;
            ws();
            if (depth == 0 && key) {
                if (seen) return false;
                seen = true;
                if (literal("true")) accepted = true;
                else if (!value(depth + 1)) return false;
            } else if (!value(depth + 1)) return false;
            if (take('}')) return true;
        } while (take(','));
        return false;
    }
    bool value(unsigned depth) {
        ws(); if (depth > 8 || p == end) return false;
        if (*p == '{') return object(depth);
        if (*p == '[') {
            ++p; if (take(']')) return true;
            do { if (!value(depth + 1)) return false; if (take(']')) return true; } while (take(','));
            return false;
        }
        if (*p == '"') return string();
        if (*p == 't') return literal("true");
        if (*p == 'f') return literal("false");
        if (*p == 'n') return literal("null");
        return number();
    }
public:
    AckReader(const char *json, size_t length) : p(json), end(json + length) {}
    bool read() { if (!object(0)) return false; ws(); return p == end && seen && accepted; }
};
}

bool telemetry_acknowledged(const char *json, size_t length) {
    if (!json || !length || length > 2048) return false;
    return AckReader(json, length).read();
}

#if defined(ARDUINO) && defined(ARDUINO_ARCH_ESP32)
#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>

static bool http_send(const char *, const char *json, size_t length) {
    if (WiFi.status() != WL_CONNECTED || (uint32_t)time(nullptr) < AQ_MIN_VALID_EPOCH) return false;
    WiFiClient client;
    HTTPClient http;
    http.setConnectTimeout(AQ_HTTP_TIMEOUT_MS);
    http.setTimeout(AQ_HTTP_TIMEOUT_MS);
    if (!http.begin(client, AQ_GATEWAY_URL)) return false;
    http.addHeader("Content-Type", "application/json");
    if (AQ_API_KEY[0]) {
        const String authorization = String("Bearer ") + AQ_API_KEY;
        http.addHeader("Authorization", authorization.c_str());
    }
    const int status = http.POST((uint8_t *)json, length);
    bool ok = false;
    // The gateway includes Content-Length. Bound ACK allocation, reject unknown/chunked bodies.
    if (status >= 200 && status < 300 && http.getSize() > 0 && http.getSize() <= 2048) {
        String body = http.getString();
        ok = telemetry_acknowledged(body.c_str(), body.length());
    }
    http.end();
    return ok;
}

bool telemetry_transport_begin(void) {
    mqtt_set_transport_sender(nullptr);
    // Deliberately support configured LAN HTTP only; never downgrade HTTPS security.
    if (!AQ_STATION_ID[0] || strlen(AQ_STATION_ID) > 63 || !AQ_WIFI_SSID[0] ||
        strncmp(AQ_GATEWAY_URL, "http://", 7) != 0 || !AQ_GATEWAY_URL[7]) return false;
    WiFi.mode(WIFI_STA);
    WiFi.begin(AQ_WIFI_SSID, AQ_WIFI_PASSWORD);
    uint32_t started = millis();
    while (WiFi.status() != WL_CONNECTED && (uint32_t)(millis() - started) < AQ_NETWORK_TIMEOUT_MS) delay(25);
    if (WiFi.status() != WL_CONNECTED) return false;
    const uint32_t before = (uint32_t)time(nullptr);
    started = millis();
    if (before < AQ_MIN_VALID_EPOCH) {
        configTime(0, 0, AQ_NTP_SERVER);
        while ((uint32_t)time(nullptr) < AQ_MIN_VALID_EPOCH &&
               (uint32_t)(millis() - started) < AQ_NETWORK_TIMEOUT_MS) delay(25);
    }
    const uint32_t after = (uint32_t)time(nullptr);
    if (after < AQ_MIN_VALID_EPOCH) return false;
    offline_ringbuf_sync_clock(before + (uint32_t)(millis() - started) / 1000U, after);
    mqtt_set_transport_sender(http_send);
    return true;
}
#else
bool telemetry_transport_begin(void) {
    mqtt_set_transport_sender(nullptr);
    return false;
}
#endif
