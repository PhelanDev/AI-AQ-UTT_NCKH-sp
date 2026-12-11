#include "wokwi-api.h"
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

typedef struct {
  uart_dev_t uart;
  pin_t set_pin;
  uint32_t pm1_attr;
  uint32_t pm25_attr;
  uint32_t pm10_attr;
} chip_state_t;

static void on_timer(void *user_data) {
  chip_state_t *chip = (chip_state_t *)user_data;
  if (pin_read(chip->set_pin) == LOW) {
    return;
  }

  uint16_t pm1 = (uint16_t)attr_read(chip->pm1_attr);
  uint16_t pm25 = (uint16_t)attr_read(chip->pm25_attr);
  uint16_t pm10 = (uint16_t)attr_read(chip->pm10_attr);

  uint8_t frame[32];
  memset(frame, 0, sizeof(frame));
  frame[0] = 0x42;
  frame[1] = 0x4D;
  frame[2] = 0x00;
  frame[3] = 0x1C; // 28-byte payload

  // CF=1 standard particle values
  frame[4] = (uint8_t)(pm1 >> 8);
  frame[5] = (uint8_t)(pm1 & 0xFF);
  frame[6] = (uint8_t)(pm25 >> 8);
  frame[7] = (uint8_t)(pm25 & 0xFF);
  frame[8] = (uint8_t)(pm10 >> 8);
  frame[9] = (uint8_t)(pm10 & 0xFF);

  // Atmospheric environment values (parsed by pms7003_parse_frame)
  frame[10] = (uint8_t)(pm1 >> 8);
  frame[11] = (uint8_t)(pm1 & 0xFF);
  frame[12] = (uint8_t)(pm25 >> 8);
  frame[13] = (uint8_t)(pm25 & 0xFF);
  frame[14] = (uint8_t)(pm10 >> 8);
  frame[15] = (uint8_t)(pm10 & 0xFF);

  uint16_t csum = 0;
  for (int i = 0; i < 30; ++i) {
    csum += frame[i];
  }
  frame[30] = (uint8_t)(csum >> 8);
  frame[31] = (uint8_t)(csum & 0xFF);

  uart_write(chip->uart, frame, sizeof(frame));
}

void chip_init(void) {
  chip_state_t *chip = (chip_state_t *)malloc(sizeof(chip_state_t));
  chip->set_pin = pin_init("SET", INPUT_PULLUP);
  chip->pm1_attr = attr_init("pm1_0", 26);
  chip->pm25_attr = attr_init("pm2_5", 38);
  chip->pm10_attr = attr_init("pm10", 52);

  const uart_config_t uart_cfg = {
    .rx = pin_init("RX", INPUT),
    .tx = pin_init("TX", OUTPUT),
    .baud_rate = 9600,
    .rx_data = NULL,
    .write_done = NULL,
    .user_data = chip,
  };
  chip->uart = uart_init(&uart_cfg);

  const timer_config_t timer_cfg = {
    .callback = on_timer,
    .user_data = chip,
  };
  timer_t t = timer_init(&timer_cfg);
  timer_start(t, 300000, true);
}
