/* power.h — button pins, and pin state across deep sleep. AGPL-3.0-or-later. */
#pragma once

#include <stdint.h>

extern const uint8_t BUTTON_PINS[4];        /* A, B, C, D */

/* Undo the pin state left by deep sleep. Call first. */
void power_begin(void);
/* Buttons that are up, as a GPIO mask; POWER_ALL_UP when none is pressed. */
uint64_t power_buttons_up(void);
#define POWER_ALL_UP ((1ULL << 1) | (1ULL << 2) | (1ULL << 3) | (1ULL << 4))
/* Hold the panel lines and let the buttons in `wake_mask` wake the chip. Call
 * right before esp_deep_sleep_start(). */
void power_prepare_sleep(uint64_t wake_mask);
