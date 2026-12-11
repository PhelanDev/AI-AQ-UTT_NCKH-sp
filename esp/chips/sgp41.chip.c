#include "wokwi-api.h"
#include <stdlib.h>
#include <stdint.h>

typedef struct {
  uint32_t voc_attr;
  uint32_t nox_attr;
  uint8_t cmd_buf[8];
  uint8_t cmd_len;
  uint8_t resp[6];
  uint8_t resp_len;
  uint8_t read_idx;
} chip_state_t;

static uint8_t sensirion_crc8(const uint8_t *data, size_t len) {
  uint8_t crc = 0xFF;
  for (size_t i = 0; i < len; ++i) {
    crc ^= data[i];
    for (int bit = 8; bit > 0; --bit) {
      if (crc & 0x80) {
        crc = (crc << 1) ^ 0x31;
      } else {
        crc = (crc << 1);
      }
    }
  }
  return crc;
}

static bool on_i2c_connect(void *user_data, uint32_t address, bool read) {
  chip_state_t *chip = (chip_state_t *)user_data;
  if (!read) {
    chip->cmd_len = 0;
    return true;
  }

  uint16_t voc = (uint16_t)attr_read(chip->voc_attr);
  uint16_t nox = (uint16_t)attr_read(chip->nox_attr);

  if (chip->cmd_len >= 2 && chip->cmd_buf[0] == 0x26 && chip->cmd_buf[1] == 0x12) {
    // Conditioning response: 3 bytes (VOC + CRC8)
    chip->resp[0] = (uint8_t)(voc >> 8);
    chip->resp[1] = (uint8_t)(voc & 0xFF);
    chip->resp[2] = sensirion_crc8(&chip->resp[0], 2);
    chip->resp_len = 3;
  } else {
    // Measure raw signals response: 6 bytes (VOC + CRC8, NOx + CRC8)
    chip->resp[0] = (uint8_t)(voc >> 8);
    chip->resp[1] = (uint8_t)(voc & 0xFF);
    chip->resp[2] = sensirion_crc8(&chip->resp[0], 2);
    chip->resp[3] = (uint8_t)(nox >> 8);
    chip->resp[4] = (uint8_t)(nox & 0xFF);
    chip->resp[5] = sensirion_crc8(&chip->resp[3], 2);
    chip->resp_len = 6;
  }
  chip->read_idx = 0;
  return true;
}

static uint8_t on_i2c_read(void *user_data) {
  chip_state_t *chip = (chip_state_t *)user_data;
  if (chip->read_idx < chip->resp_len) {
    return chip->resp[chip->read_idx++];
  }
  return 0xFF;
}

static bool on_i2c_write(void *user_data, uint8_t data) {
  chip_state_t *chip = (chip_state_t *)user_data;
  if (chip->cmd_len < sizeof(chip->cmd_buf)) {
    chip->cmd_buf[chip->cmd_len++] = data;
  }
  return true;
}

void chip_init(void) {
  chip_state_t *chip = (chip_state_t *)malloc(sizeof(chip_state_t));
  chip->voc_attr = attr_init("sraw_voc", 110);
  chip->nox_attr = attr_init("sraw_nox", 50);
  chip->cmd_len = 0;
  chip->resp_len = 6;
  chip->read_idx = 0;

  i2c_config_t i2c_cfg = {
    .address = 0x59,
    .scl = pin_init("SCL", INPUT),
    .sda = pin_init("SDA", INPUT),
    .connect = on_i2c_connect,
    .read = on_i2c_read,
    .write = on_i2c_write,
    .disconnect = NULL,
    .user_data = chip,
  };
  i2c_init(&i2c_cfg);
}
