#ifndef FIRMWARE_CONFIG_H
#define FIRMWARE_CONFIG_H

// Supply these with private build flags. Unconfigured devices only buffer data.
#ifndef AQ_STATION_ID
#define AQ_STATION_ID ""
#endif
#ifndef AQ_WIFI_SSID
#define AQ_WIFI_SSID ""
#endif
#ifndef AQ_WIFI_PASSWORD
#define AQ_WIFI_PASSWORD ""
#endif
#ifndef AQ_GATEWAY_URL
#define AQ_GATEWAY_URL ""
#endif
#ifndef AQ_API_KEY
#define AQ_API_KEY ""
#endif
#ifndef AQ_NTP_SERVER
#define AQ_NTP_SERVER "pool.ntp.org"
#endif
#ifndef AQ_NETWORK_TIMEOUT_MS
#define AQ_NETWORK_TIMEOUT_MS 8000U
#endif
#ifndef AQ_HTTP_TIMEOUT_MS
#define AQ_HTTP_TIMEOUT_MS 3000U
#endif

// Reject uptime/1970 timestamps. Clock state survives timer deep sleep on ESP32.
#define AQ_MIN_VALID_EPOCH 1700000000UL
#define AQ_TELEMETRY_JSON_CAPACITY 768

#endif
