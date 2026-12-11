#include "wokwi-api.h"
#include <stdlib.h>
#include <stdint.h>

typedef struct {
  uint32_t temp_attr;
  uint32_t rh_attr;
  uint8_t resp[6];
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

static void prepare_measurement(chip_state_t *chip) {
  float temp = attr_read_float(chip->temp_attr);
  float rh = attr_read_float(chip->rh_attr);

  float t_scaled = ((temp + 45.0f) * 65535.0f) / 175.0f;
  if (t_scaled < 0.0f) t_scaled = 0.0f;
  if (t_scaled > 65535.0f) t_scaled = 65535.0f;
  uint16_t t_raw = (uint16_t)(t_scaled + 0.5f);

  float rh_scaled = ((rh + 6.0f) * 65535.0f) / 125.0f;
  if (rh_scaled < 0.0f) rh_scaled = 0.0f;
  if (rh_scaled > 65535.0f) rh_scaled = 65535.0f;
  uint16_t rh_raw = (uint16_t)(rh_scaled + 0.5f);

  chip->resp[0] = (uint8_t)(t_raw >> 8);
  chip->resp[1] = (uint8_t)(t_raw & 0xFF);
  chip->resp[2] = sensirion_crc8(&chip->resp[0], 2);
  chip->resp[3] = (uint8_t)(rh_raw >> 8);
  chip->resp[4] = (uint8_t)(rh_raw & 0xFF);
  chip->resp[5] = sensirion_crc8(&chip->resp[3], 2);
}

static bool on_i2c_connect(void *user_data, uint32_t address, bool read) {
  chip_state_t *chip = (chip_state_t *)user_data;
  if (read) {
    chip->read_idx = 0;
  }
  return true;
}

static uint8_t on_i2c_read(void *user_data) {
  chip_state_t *chip = (chip_state_t *)user_data;
  if (chip->read_idx < sizeof(chip->resp)) {
    return chip->resp[chip->read_idx++];
  }
  return 0xFF;
}

static bool on_i2c_write(void *user_data, uint8_t data) {
  chip_state_t *chip = (chip_state_t *)user_data;
  if (data == 0xFD || data == 0xF6 || data == 0xE0) {
    prepare_measurement(chip);
  }
  return true;
}

void chip_init(void) {
  chip_state_t *chip = (chip_state_t *)malloc(sizeof(chip_state_t));
  chip->temp_attr = attr_init_float("temperature", 28.5f);
  chip->rh_attr = attr_init_float("humidity", 84.0f);
  chip->read_idx = 0;
  prepare_measurement(chip);

  i2c_config_t i2c_cfg = {
    .address = 0x44,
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
