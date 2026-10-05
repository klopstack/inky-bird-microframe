/*
 * main.cpp — microframe firmware, XIAO ESP32-S3 (D-018: the display side).
 *
 * Current stage: M1 stage 1 — PANEL BRING-UP (bench, no radio, no ring).
 * Boots, logs the wakeup cause, renders the stripes parity pattern
 * (el133_show_pattern) on a slow cadence for visual inspection against
 * the preflight baseline photo. This loop is a deliberate stopgap; the
 * production state machine (DEEP_SLEEP ⇄ ULP/button wake → CONFIG →
 * WIFI → FETCH → VERIFY → STORE → RENDER → SLEEP) follows the layout in
 * fw/README.md and lands when the XIAO is on the bench.
 *
 * Licence: AGPL-3.0-or-later (see NOTICE.md).
 */
#include <Arduino.h>
#include "esp_sleep.h"   /* esp_sleep_get_wakeup_cause() — see log_wakeup_cause */

#include "el133.h"
#include "test_patterns.h"

/* Wakeup cause.
 * NOTE (why the "classic" API is gone): this build's core (arduino-esp32
 * 3.3.7, platformio `framework-arduinoespressif32`) no longer exposes
 * `ESP.getWakeupCause()` — Esp.h only carries `ESP.deepSleep(us)` — and the
 * underlying IDF (framework-espidf 3.50503 = IDF 5.5 series) renamed the
 * old `wakeup_cause_t`/`WAKU_CAUSE_*`/`WAKEUP_*` enum to
 * `esp_sleep_source_t` with `ESP_SLEEP_WAKEUP_*` members
 * (esp_hw_support/include/esp_sleep.h L104-123, typedef L136). Use the IDF
 * API directly. Citations are to the locally-installed packages
 * (~/.platformio/packages/…); the platform pins the versions in
 * platformio.ini. */
static void log_wakeup_cause(void)
{
    esp_sleep_wakeup_cause_t c = esp_sleep_get_wakeup_cause();
    const char *name = "other";
    switch (c) {
    case ESP_SLEEP_WAKEUP_UNDEFINED:  name = "undefined"; break;
    case ESP_SLEEP_WAKEUP_EXT0:       name = "ext0 (rtc io)"; break;
    case ESP_SLEEP_WAKEUP_EXT1:       name = "ext1"; break;
    case ESP_SLEEP_WAKEUP_TIMER:      name = "rtc timer"; break;
    case ESP_SLEEP_WAKEUP_TOUCHPAD:   name = "touch pad"; break;
    case ESP_SLEEP_WAKEUP_ULP:        name = "ulp coprocessor"; break;
    case ESP_SLEEP_WAKEUP_GPIO:       name = "gpio"; break;
    case ESP_SLEEP_WAKEUP_UART:       name = "uart0"; break;
    case ESP_SLEEP_WAKEUP_WIFI:       name = "wifi coexist"; break;
    case ESP_SLEEP_WAKEUP_VBAT_UNDER_VOLT: name = "vbat under-voltage"; break;
    default: break;
    }
    Serial.printf("[microframe] wakeup cause: %s (%d)\n", name, (int)c);
}

void setup()
{
    Serial.begin(115200);
    delay(500);
    Serial.println("\n[microframe] M1 stage 1: panel bring-up");
    log_wakeup_cause();
}

void loop()
{
    Serial.println("[microframe] rendering stripes pattern (expect ~35 s total)...");
    uint32_t t0 = millis();

    el133_show_pattern(stripes_row, nullptr);

    Serial.printf("[microframe] pattern rendered in %lu.%03lu s\n",
                  (unsigned long)((millis() - t0) / 1000),
                  (unsigned long)((millis() - t0) % 1000));

    /* Bench cadence: hold the frame, inspect, re-render on demand by
     * power cycle or this loop (60 s). Replaced by the scheduler stage. */
    delay(60000);
}
