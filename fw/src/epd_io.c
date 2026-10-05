/*
 * epd_io.c — SPI/GPIO transport for the Inky panel, ESP32-S3 edition.
 *
 * Port of reference/el133-pico-driver/src/epd_io.c (dmellok, AGPL-3.0,
 * commit 8a1691c — NOTICE.md). Sequencing semantics are VERBATIM from the
 * base text; the BUSY wait follows the arbiter's structure (see epd_io.h).
 *
 * Substrate: PURE C against the arduino-esp32 core's C-linkage HALs —
 * esp32-hal.h (GPIO/delay/millis; extern "C" guarded) and esp32-hal-spi.h
 * (GPSPI C HAL: spiStartBus, spiAttachSCK/MOSI, spiWriteNL). This keeps
 * the file
 * diffable against the base text (D-019) and avoids dragging C++ headers
 * into the driver.
 *   - spiWriteNL = non-transactional: no per-call mutex. Safe here because
 *     exactly one task ever touches the panel bus (the main loop); the
 *     base text's spi_write_blocking is equivalent in this regime.
 *   - Bus HSPI (=1, GPSPI3 on ESP32-S3): "normally attached to pins 12-15,
 *     but can be matrixed to any pins" (esp32-hal-spi.h); flash sits on
 *     SPI1, so GPSPI3 is free. MISO is deliberately not attached (the
 *     panel presents no MISO line).
 *   - Logging via ets_printf (free-standing, C-safe; Serial is a C++
 *     object).
 *
 * Licence: AGPL-3.0-or-later.
 */
#include "epd_io.h"

#include "esp32-hal.h"      /* C-linkage core HAL: pinMode/digitalWrite/
                               digitalRead/INPUT_PULLUP, delay, millis,
                               esp_system (ets_printf), esp_sleep */
#include "esp32-hal-spi.h"  /* C-linkage GPSPI HAL (spiStartBus, …) */

static spi_t    *s_bus;
static uint8_t   s_dtm_cs;   /* CS held during the current epd_dtm_* sequence (base L9) */

/* 4-wire standard SPI, mode 0, MSB first — base epd_io.c L19
 * (SPI_CPOL_0, SPI_CPHA_0, 8 bit, MSB_FIRST); corroborated by the
 * independent ESP32 driver for this panel (reference/esp32-el133 README:
 * "Standard 4-wire SPI"). */
static inline void spi_tx(const uint8_t *data, size_t len)
{
    spiWriteNL(s_bus, data, (uint32_t)len);
}

void epd_io_init(uint32_t spi_hz)
{
    s_bus = spiStartBus(HSPI, 8 /* provisional div */, SPI_MODE0, SPI_MSBFIRST);
    spiSetClockDiv(s_bus, spiFrequencyToClockDiv(s_bus, spi_hz));
    spiAttachSCK(s_bus, (int8_t)EPD_PIN_SCLK);
    spiAttachMOSI(s_bus, (int8_t)EPD_PIN_MOSI);
    /* MISO unused (panel has none) */

    pinMode(EPD_PIN_DC, OUTPUT);   digitalWrite(EPD_PIN_DC, LOW);    /* base L23 */
    pinMode(EPD_PIN_RST, OUTPUT);  digitalWrite(EPD_PIN_RST, HIGH);  /* base L24 */

    pinMode(EPD_PIN_BUSY, INPUT_PULLUP);          /* base L26-28 */
}

void epd_cs_init(uint8_t cs_pin)
{
    pinMode(cs_pin, OUTPUT);
    digitalWrite(cs_pin, HIGH);                   /* idle high (deasserted) — base L35 */
}

void epd_reset(int pulses, uint32_t low_ms, uint32_t high_ms, uint32_t settle_ms)
{
    for (int i = 0; i < pulses; i++) {
        digitalWrite(EPD_PIN_RST, LOW);  delay(low_ms);
        digitalWrite(EPD_PIN_RST, HIGH); delay(high_ms);
    }
    delay(settle_ms);
}

/* Arbiter structure: inky_el133uf1.py `_refresh_wait` L280-306.
 * Phase 1 (L295-299): await BUSY asserting LOW — 10 ms period.
 * Phase 2 (L302-306): await BUSY clearing HIGH — 100 ms period.
 * Cumulative timeout (inky: single t_start spanning both phases).
 * Base equivalent: epd_io.c L47-56 (2 s grace, single phase, 60 s cap). */
int epd_wait_ready(uint32_t timeout_ms)
{
    uint32_t t0 = millis();

    while (digitalRead(EPD_PIN_BUSY) == HIGH) {   /* phase 1: wait for the panel to claim */
        if (millis() - t0 > timeout_ms) {
            ets_printf("epd: WAIT TIMEOUT waiting for busy assert (%lu ms)\n",
                       (unsigned long)(millis() - t0));
            return 0;
        }
        delay(10);
    }
    while (digitalRead(EPD_PIN_BUSY) == LOW) {    /* phase 2: wait for refresh completion */
        if (millis() - t0 > timeout_ms) {
            ets_printf("epd: WAIT TIMEOUT waiting for busy clear (%lu ms)\n",
                       (unsigned long)(millis() - t0));
            return 0;
        }
        delay(100);
    }
    ets_printf("epd: ready after %lu ms\n", (unsigned long)(millis() - t0));
    return 1;
}

static inline void cs_assert(const uint8_t *cs_pins, uint8_t n)
{
    for (uint8_t i = 0; i < n; i++) digitalWrite(cs_pins[i], LOW);   /* base L58-61 */
}

static inline void cs_release(const uint8_t *cs_pins, uint8_t n)
{
    for (uint8_t i = 0; i < n; i++) digitalWrite(cs_pins[i], HIGH);  /* base L63-66 */
}

void epd_command(const uint8_t *cs_pins, uint8_t n_cs, uint32_t setup_ms,
                 uint8_t cmd, const uint8_t *data, size_t len)
{
    cs_assert(cs_pins, n_cs);
    digitalWrite(EPD_PIN_DC, LOW);                /* command          — base L72 */
    delay(setup_ms);                              /* 300 ms D/C→clock settle — base L73,
                                                     inky `_send_command` L418 */
    spi_tx(&cmd, 1);
    if (data != NULL && len > 0) {
        digitalWrite(EPD_PIN_DC, HIGH);           /* data             — base L76 */
        spi_tx(data, len);
    }
    cs_release(cs_pins, n_cs);
    digitalWrite(EPD_PIN_DC, LOW);                /* DC rests low, as inky (L427) and
                                                     base (L23 default) */
}

void epd_dtm_begin(uint8_t cs_pin, uint32_t setup_ms, uint8_t dtm_cmd)
{
    s_dtm_cs = cs_pin;
    digitalWrite(cs_pin, LOW);
    digitalWrite(EPD_PIN_DC, LOW);
    delay(setup_ms);
    spi_tx(&dtm_cmd, 1);
    digitalWrite(EPD_PIN_DC, HIGH);               /* data follows     — base L84-89 */
}

void epd_dtm_write(const uint8_t *data, size_t len)
{
    spi_tx(data, len);                            /* CS held, DC high (set in dtm_begin) */
}

void epd_dtm_end(void)
{
    digitalWrite(s_dtm_cs, HIGH);                 /* base L97-100 */
}
