#pragma once
#include "audit_hal.h"
constexpr int WIFI_STA=1, WL_CONNECTED=3;
class WiFiClient {};
class AuditWiFi {
public:
 void mode(int){}
 void begin(const char*,const char*){audit_wifi_begins++;}
 int status(){return audit_wifi_available?WL_CONNECTED:0;}
 void disconnect(bool=false){}
};
inline AuditWiFi WiFi;
