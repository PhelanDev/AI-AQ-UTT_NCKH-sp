#ifndef TELEMETRY_TRANSPORT_H
#define TELEMETRY_TRANSPORT_H
#include <stdbool.h>
#include <stddef.h>

// Installs the acknowledged HTTP transport; returns true only with WiFi + UTC.
bool telemetry_transport_begin(void);
// Validates the complete JSON acknowledgement, including a top-level boolean.
bool telemetry_acknowledged(const char *json, size_t length);
#endif
