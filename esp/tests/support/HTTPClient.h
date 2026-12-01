#pragma once
#include "WiFi.h"
using String=std::string;
class HTTPClient {
public:
 bool begin(WiFiClient&,const char* url){audit_http_url=url;return true;}
 void setConnectTimeout(int32_t){}
 void setTimeout(uint16_t){}
 void addHeader(const char* name,const char* value){
  if(std::string(name)=="Authorization")audit_http_authorization=value;
  if(std::string(name)=="Content-Type")audit_http_content_type=value;
 }
 int POST(uint8_t* payload,size_t length){audit_http_calls++;audit_payloads.emplace_back(reinterpret_cast<char*>(payload),length);delay(audit_http_delay_ms);return audit_http_status;}
 int getSize(){return static_cast<int>(audit_http_response.size());}
 String getString(){return audit_http_response;}
 void end(){}
};
