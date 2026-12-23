/* idf_hal.h — the few Arduino-style calls the panel driver uses, on ESP-IDF.
 * Keeps el133.c and epd_io.c diffable against the base text (D-019).
 * AGPL-3.0-or-later; original work. */
#pragma once

#include <stdint.h>
#include "driver/gpio.h"
#include "esp_rom_sys.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define ets_printf esp_rom_printf

static inline uint32_t hal_millis(void) { return (uint32_t)(esp_timer_get_time() / 1000); }
/* One extra tick: vTaskDelay may return up to a tick early, and these are minimums. */
static inline void hal_delay(uint32_t ms) { if (ms) vTaskDelay(pdMS_TO_TICKS(ms) + 1); }
static inline void hal_output(int pin, int level)
{
    gpio_reset_pin((gpio_num_t)pin);
    gpio_set_level((gpio_num_t)pin, level);
    gpio_set_direction((gpio_num_t)pin, GPIO_MODE_OUTPUT);
}
static inline void hal_input_pullup(int pin)
{
    gpio_reset_pin((gpio_num_t)pin);      /* leaves the pull-up on */
    gpio_set_direction((gpio_num_t)pin, GPIO_MODE_INPUT);
    gpio_pullup_en((gpio_num_t)pin);
}
static inline void hal_write(int pin, int level) { gpio_set_level((gpio_num_t)pin, level); }
static inline int hal_read(int pin) { return gpio_get_level((gpio_num_t)pin); }
