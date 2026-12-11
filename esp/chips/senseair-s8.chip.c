#include "wokwi-api.h"
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

typedef struct {
  uart_dev_t uart;
  uint32_t co2_attr;
  uint8_t win[8];
  uint8_t win_count;
} chip_state_t;

static uint16_t modbus_crc16(const uint8_t *data, size_t len) {
  uint16_t crc = 0xFFFF;
  for (size_t i = 0; i < len; ++i) {
    crc ^= (uint16_t)data[i];
    for (int j = 0; j < 8; ++j) {
      if (crc & 0x0001) {
        crc = (crc >> 1) ^ 0xA001;
      } else {
        crc >>= 1;
      }
    }
  }
  return crc;
}

static void on_uart_rx(void *user_data, uint8_t byte) {
  chip_state_t *chip = (chip_state_t *)user_data;
  if (chip->win_count < 8) {
    chip->win[chip->win_count++] = byte;
  } else {
    memmove(chip->win, chip->win + 1, 7);
    chip->win[7] = byte;
  }
  if (chip->win_count < 8) {
    return;
  }

  const uint8_t *w = chip->win;
  if (w[0] == 0xFE && (w[1] == 0x04 || w[1] == 0x03) &&
      w[2] == 0x00 && w[3] == 0x03 && w[4] == 0x00 && w[5] == 0x01) {
    uint16_t expected_crc = modbus_crc16(w, 6);
    uint16_t got_crc = (uint16_t)w[6] | ((uint16_t)w[7] << 8);
    if (expected_crc == got_crc) {
      chip->win_count = 0;
      uint16_t co2 = (uint16_t)attr_read(chip->co2_attr);
      uint8_t resp[7];
      resp[0] = 0xFE;
      resp[1] = w[1];
      resp[2] = 0x02;
      resp[3] = (uint8_t)(co2 >> 8);
      resp[4] = (uint8_t)(co2 & 0xFF);
      uint16_t rcrc = modbus_crc16(resp, 5);
      resp[5] = (uint8_t)(rcrc & 0xFF);
      resp[6] = (uint8_t)(rcrc >> 8);
      uart_write(chip->uart, resp, sizeof(resp));
    }
  }
}

void chip_init(void) {
  chip_state_t *chip = (chip_state_t *)malloc(sizeof(chip_state_t));
  chip->win_count = 0;
  memset(chip->win, 0, sizeof(chip->win));
  chip->co2_attr = attr_init("co2", 520);

  const uart_config_t uart_cfg = {
    .rx = pin_init("RX", INPUT),
    .tx = pin_init("TX", OUTPUT),
    .baud_rate = 9600,
    .rx_data = on_uart_rx,
    .write_done = NULL,
    .user_data = chip,
  };
  chip->uart = uart_init(&uart_cfg);
}
