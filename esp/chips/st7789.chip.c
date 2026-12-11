#include "wokwi-api.h"
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

#define LCD_W 320
#define LCD_H 240
#define SPI_BUF_SIZE 4096

typedef struct {
  spi_dev_t spi;
  pin_t cs_pin;
  pin_t dc_pin;
  pin_t rst_pin;
  pin_t bl_pin;
  buffer_t framebuffer;
  uint32_t width;
  uint32_t height;
  uint32_t fb[LCD_W * LCD_H];
  uint8_t spi_buf[SPI_BUF_SIZE];

  bool is_cmd;
  uint8_t current_cmd;
  uint8_t param_buf[4];
  uint8_t param_idx;

  uint16_t x0, y0, x1, y1;
  uint16_t cx, cy;
  uint8_t pixel_half;
  uint8_t hi_byte;
} chip_state_t;

static inline uint32_t rgb565_to_rgba(uint16_t c) {
  uint32_t r = (((c >> 11) & 0x1F) * 255u) / 31u;
  uint32_t g = (((c >> 5) & 0x3F) * 255u) / 63u;
  uint32_t b = ((c & 0x1F) * 255u) / 31u;
  return r | (g << 8) | (b << 16) | 0xFF000000u;
}

static void reset_window(chip_state_t *chip) {
  chip->x0 = 0;
  chip->y0 = 0;
  chip->x1 = LCD_W - 1;
  chip->y1 = LCD_H - 1;
  chip->cx = 0;
  chip->cy = 0;
  chip->pixel_half = 0;
}

static void on_spi_done(void *user_data, uint8_t *buffer, uint32_t count) {
  chip_state_t *chip = (chip_state_t *)user_data;
  if (count > 0) {
    if (chip->is_cmd) {
      for (uint32_t i = 0; i < count; ++i) {
        chip->current_cmd = buffer[i];
        chip->param_idx = 0;
        if (chip->current_cmd == 0x01) {
          reset_window(chip);
        } else if (chip->current_cmd == 0x2C) {
          chip->cx = chip->x0;
          chip->cy = chip->y0;
          chip->pixel_half = 0;
        }
      }
    } else if (chip->current_cmd == 0x2A || chip->current_cmd == 0x2B) {
      for (uint32_t i = 0; i < count; ++i) {
        if (chip->param_idx < 4) {
          chip->param_buf[chip->param_idx++] = buffer[i];
        }
        if (chip->param_idx == 4) {
          uint16_t s = ((uint16_t)chip->param_buf[0] << 8) | chip->param_buf[1];
          uint16_t e = ((uint16_t)chip->param_buf[2] << 8) | chip->param_buf[3];
          if (chip->current_cmd == 0x2A) {
            if (s >= LCD_W) s = LCD_W - 1;
            if (e >= LCD_W) e = LCD_W - 1;
            if (s > e) e = s;
            chip->x0 = s;
            chip->x1 = e;
            chip->cx = s;
          } else {
            if (s >= LCD_H) s = LCD_H - 1;
            if (e >= LCD_H) e = LCD_H - 1;
            if (s > e) e = s;
            chip->y0 = s;
            chip->y1 = e;
            chip->cy = s;
          }
        }
      }
    } else if (chip->current_cmd == 0x2C) {
      uint16_t dirty_y_min = LCD_H;
      uint16_t dirty_y_max = 0;
      for (uint32_t i = 0; i < count; ++i) {
        if (chip->pixel_half == 0) {
          chip->hi_byte = buffer[i];
          chip->pixel_half = 1;
        } else {
          uint16_t rgb565 = ((uint16_t)chip->hi_byte << 8) | buffer[i];
          chip->pixel_half = 0;
          if (chip->cx < LCD_W && chip->cy < LCD_H) {
            chip->fb[(uint32_t)chip->cy * LCD_W + chip->cx] = rgb565_to_rgba(rgb565);
            if (chip->cy < dirty_y_min) dirty_y_min = chip->cy;
            if (chip->cy > dirty_y_max) dirty_y_max = chip->cy;
          }
          chip->cx++;
          if (chip->cx > chip->x1) {
            chip->cx = chip->x0;
            chip->cy++;
            if (chip->cy > chip->y1) {
              chip->cy = chip->y0;
            }
          }
        }
      }
      if (dirty_y_min <= dirty_y_max && dirty_y_max < LCD_H) {
        uint32_t offset = (uint32_t)dirty_y_min * LCD_W * 4u;
        uint32_t len = (uint32_t)(dirty_y_max - dirty_y_min + 1u) * LCD_W * 4u;
        buffer_write(chip->framebuffer, offset, &chip->fb[(uint32_t)dirty_y_min * LCD_W], len);
      }
    }
  }

  if (pin_read(chip->cs_pin) == LOW) {
    spi_start(chip->spi, chip->spi_buf, sizeof(chip->spi_buf));
  }
}

static void on_cs_change(void *user_data, pin_t pin, uint32_t value) {
  chip_state_t *chip = (chip_state_t *)user_data;
  if (value == LOW) {
    chip->is_cmd = (pin_read(chip->dc_pin) == LOW);
    spi_start(chip->spi, chip->spi_buf, sizeof(chip->spi_buf));
  } else {
    spi_stop(chip->spi);
  }
}

void chip_init(void) {
  chip_state_t *chip = (chip_state_t *)malloc(sizeof(chip_state_t));
  memset(chip, 0, sizeof(chip_state_t));
  chip->framebuffer = framebuffer_init(&chip->width, &chip->height);
  for (uint32_t i = 0; i < LCD_W * LCD_H; ++i) {
    chip->fb[i] = 0xFF000000u;
  }
  buffer_write(chip->framebuffer, 0, chip->fb, sizeof(chip->fb));
  reset_window(chip);

  chip->cs_pin = pin_init("CS", INPUT);
  chip->dc_pin = pin_init("DC", INPUT);
  chip->rst_pin = pin_init("RST", INPUT);
  chip->bl_pin = pin_init("BL", INPUT);

  const spi_config_t spi_cfg = {
    .sck = pin_init("SCK", INPUT),
    .mosi = pin_init("MOSI", INPUT),
    .miso = NO_PIN,
    .mode = 0,
    .done = on_spi_done,
    .user_data = chip,
  };
  chip->spi = spi_init(&spi_cfg);

  const pin_watch_config_t cs_watch = {
    .edge = BOTH,
    .pin_change = on_cs_change,
    .user_data = chip,
  };
  pin_watch(chip->cs_pin, &cs_watch);
}
