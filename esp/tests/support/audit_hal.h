#pragma once
#include <cstdint>
#include <cstddef>
#include <ctime>
#include <cstring>
#include <deque>
#include <vector>
#include <string>
#include <cstdlib>
inline uint32_t audit_ms=0;
inline int audit_mode=0;
inline bool audit_wifi_available=true, audit_clock_sync=true;
inline unsigned audit_http_calls=0, audit_wifi_begins=0;
inline unsigned audit_http_delay_ms=0;
inline int audit_http_status=200;
inline std::string audit_http_response="{\"status\":\"TELEMETRY_INGESTED\",\"success\":true}";
inline std::string audit_http_url, audit_http_content_type;
inline std::string audit_http_authorization;
inline time_t audit_epoch=1731063600;
inline std::vector<std::string> audit_payloads;
inline uint64_t audit_timer_us=0;
inline unsigned audit_sleep_calls=0, audit_lcd_hold=0, audit_deep_hold=0;
inline unsigned audit_old_reads=0, audit_new_reads=0;
inline int audit_gpio[64]={};
inline bool audit_serial_started[3]={};
inline std::vector<int> audit_i2c_addresses;
inline bool audit_s8_present=false, audit_s8_leading_noise=false, audit_sgp41_present=false, audit_sgp41_bad_crc=false;
inline uint16_t audit_s8_co2_ppm=520, audit_sgp41_sraw_voc=28500, audit_sgp41_sraw_nox=14200;
inline unsigned audit_sgp41_cond_calls=0, audit_sgp41_heater_off_calls=0;
struct AuditSleep {};
inline uint32_t millis(){return audit_ms;}
inline void delay(unsigned ms){audit_ms+=ms;}
inline time_t audit_time(time_t *out){time_t value=audit_epoch+audit_ms/1000;if(out)*out=value;return value;}
inline void configTime(long,int,const char*){if(audit_clock_sync && audit_epoch<1700000000)audit_epoch=1731063600;}
constexpr int OUTPUT=1,HIGH=1,LOW=0,SERIAL_8N1=0,MSBFIRST=0,SPI_MODE0=0;
inline void pinMode(int,int){}
inline void digitalWrite(int pin,int value){audit_gpio[pin]=value;}
inline uint16_t audit_modbus_crc(const uint8_t* d,size_t n){uint16_t c=0xFFFF;for(size_t i=0;i<n;i++){c^=d[i];for(int b=0;b<8;b++)c=(c&1)?(c>>1)^0xA001:c>>1;}return c;}
class HardwareSerial {
 int id; int rx_pin = -1; uint32_t next=0; std::deque<uint8_t> bytes; std::deque<uint32_t> times;
 void pump(){
  if(id==0 || rx_pin==8)return;
  if(audit_mode==5||(audit_mode==1 && id==1)||(audit_mode==3 && id==2))return;
  while(next<=audit_ms){
   if(bytes.size()+32<=256){
    uint8_t frame[32]={0x42,0x4D,0,28};
    unsigned pm=(audit_mode==4 && next<30000)?250:120;
    frame[10]=0;frame[11]=80;frame[12]=pm>>8;frame[13]=pm;frame[14]=0;frame[15]=166;
    unsigned sum=0; for(int i=0;i<30;i++)sum+=frame[i]; frame[30]=sum>>8;frame[31]=sum;
    for(auto b:frame){bytes.push_back(b); times.push_back(next);}
   }
   next+=1000;
  }
 }
 public:
 explicit HardwareSerial(int port):id(port){}
 void end(){bytes.clear();times.clear();}
 void begin(int,int,int rx,int){rx_pin=rx;audit_serial_started[id]=true;bytes.clear();times.clear();next=audit_ms+1000;}
 size_t write(const uint8_t* data,size_t len){
  if(rx_pin==8 && audit_s8_present && data && len>=8 && data[0]==0xFE && data[1]==0x04){
   uint8_t resp[7]={0xFE,0x04,0x02,(uint8_t)(audit_s8_co2_ppm>>8),(uint8_t)(audit_s8_co2_ppm&0xFF),0,0};
   uint16_t crc=audit_modbus_crc(resp,5); resp[5]=crc&0xFF; resp[6]=crc>>8;
   if(audit_s8_leading_noise){bytes.push_back(0x00);times.push_back(audit_ms);bytes.push_back(0xFF);times.push_back(audit_ms);}
   for(auto b:resp){bytes.push_back(b); times.push_back(audit_ms);}
  }
  return len;
 }
 int available(){pump();return (int)bytes.size();}
 int peek(){pump();return bytes.empty()?-1:bytes.front();}
 int read(){pump();if(bytes.empty())return -1;auto b=bytes.front();bytes.pop_front();times.pop_front();return b;}
 size_t readBytes(uint8_t* out,size_t n){
  pump();if(!times.empty()){if(times.front()<30000)audit_old_reads++;else audit_new_reads++;}
  size_t count=0;while(count<n && !bytes.empty()){out[count++]=bytes.front();bytes.pop_front();times.pop_front();}return count;
 }
};
inline uint8_t audit_crc(const uint8_t* p,size_t n){uint8_t crc=255;for(size_t i=0;i<n;i++){crc^=p[i];for(int b=0;b<8;b++)crc=(crc&128)?(crc<<1)^0x31:crc<<1;}return crc;}
class AuditWire {
 uint8_t response[6]={};int index=0;int last_addr=0;uint8_t tx[8]={};size_t tx_len=0;
 public:
 void begin(int,int,int){}
 void beginTransmission(int address){last_addr=address;tx_len=0;audit_i2c_addresses.push_back(address);}
 void write(uint8_t b){if(tx_len<sizeof(tx))tx[tx_len++]=b;}
 size_t write(const uint8_t* d,size_t n){for(size_t i=0;i<n;i++)write(d[i]);return n;}
 int endTransmission(){
  if(last_addr==0x59){
   if(!audit_sgp41_present)return 2;
   if(tx_len>=2 && tx[0]==0x26 && tx[1]==0x12)audit_sgp41_cond_calls++;
   if(tx_len>=2 && tx[0]==0x36 && tx[1]==0x15)audit_sgp41_heater_off_calls++;
   return 0;
  }
  return audit_mode==2?1:0;
 }
 uint8_t requestFrom(uint8_t addr,uint8_t count){
  index=0;
  if(addr==0x59){
   if(!audit_sgp41_present)return 0;
   response[0]=audit_sgp41_sraw_voc>>8;response[1]=audit_sgp41_sraw_voc&0xFF;
   response[2]=audit_crc(response,2)^(audit_sgp41_bad_crc?0xFF:0);
   response[3]=audit_sgp41_sraw_nox>>8;response[4]=audit_sgp41_sraw_nox&0xFF;
   response[5]=audit_crc(response+3,2);
   return count<=6?count:6;
  }
  unsigned t=(unsigned)((22.0+45)*65535/175),rh=(unsigned)((95.0+6)*65535/125);
  response[0]=t>>8;response[1]=t;response[2]=audit_crc(response,2);
  response[3]=rh>>8;response[4]=rh;response[5]=audit_crc(response+3,2);return 6;
 }
 int read(){return response[index++];}
};
inline AuditWire Wire;
struct SPISettings {SPISettings(int,int,int){}};
class AuditSPI { public: void begin(int,int,int,int){} void beginTransaction(SPISettings){} uint8_t transfer(uint8_t){return 0;} };
inline AuditSPI SPI;
typedef int gpio_num_t;
struct gpio_config_t {int intr_type;int mode;uint64_t pin_bit_mask;int pull_down_en;int pull_up_en;};
constexpr int GPIO_INTR_DISABLE=0,GPIO_MODE_OUTPUT=1,GPIO_PULLDOWN_DISABLE=0,GPIO_PULLUP_DISABLE=0;
inline int gpio_config(gpio_config_t*){return 0;}
inline int gpio_set_level(gpio_num_t p,int l){audit_gpio[p]=l;return 0;}
inline int gpio_hold_en(gpio_num_t p){if(p==7)audit_lcd_hold++;return 0;}
inline int gpio_hold_dis(gpio_num_t){return 0;}
inline void gpio_deep_sleep_hold_en(){audit_deep_hold++;}
typedef enum {ESP_SLEEP_WAKEUP_UNDEFINED=0,ESP_SLEEP_WAKEUP_TIMER=4} esp_sleep_wakeup_cause_t;
inline esp_sleep_wakeup_cause_t esp_sleep_get_wakeup_cause(){return ESP_SLEEP_WAKEUP_UNDEFINED;}
inline void esp_sleep_enable_timer_wakeup(uint64_t n){audit_timer_us=n;}
[[noreturn]] inline void esp_deep_sleep_start(){audit_sleep_calls++;throw AuditSleep{};}
