/* power.cpp — see power.h. AGPL-3.0-or-later; original work. */
#include "power.h"

#include "driver/rtc_io.h"
#include "esp_sleep.h"

#include "epd_io.h"
#include "idf_hal.h"

const uint8_t BUTTON_PINS[4] = {BTN_PIN_NEXT, BTN_PIN_MENU, BTN_PIN_BACK, BTN_PIN_PREV};
static_assert(POWER_ALL_UP == ((1ULL << BTN_PIN_NEXT) | (1ULL << BTN_PIN_MENU) |
                               (1ULL << BTN_PIN_BACK) | (1ULL << BTN_PIN_PREV)), "button mask");

/* Idle panel levels held during sleep so its inputs do not float. */
static const struct { uint8_t pin, level; } PANEL_IDLE[] = {
    {EPD_PIN_CS0, 1}, {EPD_PIN_CS1, 1},  {EPD_PIN_RST, 1},
    {EPD_PIN_DC, 0},  {EPD_PIN_SCLK, 0}, {EPD_PIN_MOSI, 0},
};

void power_begin(void)
{
    gpio_deep_sleep_hold_dis();
    for (auto &p : PANEL_IDLE) {
        hal_output(p.pin, p.level);         /* same level, so releasing the hold is quiet */
        gpio_hold_dis((gpio_num_t)p.pin);
    }
    for (uint8_t pin : BUTTON_PINS) {
        rtc_gpio_hold_dis((gpio_num_t)pin);
        rtc_gpio_deinit((gpio_num_t)pin);
        hal_input_pullup(pin);
    }
}

uint64_t power_buttons_up(void)
{
    uint64_t mask = 0;
    for (uint8_t pin : BUTTON_PINS)
        if (hal_read(pin)) mask |= 1ULL << pin;
    return mask;
}

void power_prepare_sleep(uint64_t wake_mask)
{
    for (auto &p : PANEL_IDLE) {
        hal_output(p.pin, p.level);
        gpio_hold_en((gpio_num_t)p.pin);
    }
    gpio_deep_sleep_hold_en();              /* the non-RTC pads 43/44 need this too */

    /* The internal pull-ups only work while the RTC peripherals stay powered. */
    esp_sleep_pd_config(ESP_PD_DOMAIN_RTC_PERIPH, ESP_PD_OPTION_ON);
    for (uint8_t pin : BUTTON_PINS) {
        rtc_gpio_init((gpio_num_t)pin);
        rtc_gpio_set_direction((gpio_num_t)pin, RTC_GPIO_MODE_INPUT_ONLY);
        rtc_gpio_pulldown_dis((gpio_num_t)pin);
        rtc_gpio_pullup_en((gpio_num_t)pin);
    }
    if (wake_mask) esp_sleep_enable_ext1_wakeup_io(wake_mask, ESP_EXT1_WAKEUP_ANY_LOW);
}
