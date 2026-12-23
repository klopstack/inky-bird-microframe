/*
 * epd_io.c — SPI/GPIO transport for the Inky panel, ESP32-S3 edition.
 *
 * Port of reference/el133-pico-driver/src/epd_io.c (dmellok, AGPL-3.0,
 * commit 8a1691c — NOTICE.md). Sequencing semantics are VERBATIM from the
 * base text; the BUSY wait follows the arbiter's structure (see epd_io.h).
 *
 * Substrate: PURE C on ESP-IDF (D-031; previously the arduino-esp32 HAL).
 *   - spi_master with no driver-managed CS: chip selects stay manual, as in
 *     the base text. Polling transactions; one task touches the bus.
 *   - Data is copied through an internal DMA buffer because plates are
 *     memory-mapped flash, which SPI DMA cannot read.
 *   - MISO is not attached (the panel presents no MISO line).
 *   - ets_printf logs to the USB/ROM console only.
 *
 * Licence: AGPL-3.0-or-later.
 */
#include "epd_io.h"

#include <string.h>
#include "driver/spi_master.h"
#include "esp_attr.h"
#include "esp_err.h"
#include "idf_hal.h"

#define TX_CHUNK 4000

static spi_device_handle_t s_dev;
DMA_ATTR static uint8_t s_tx[TX_CHUNK];
static uint8_t   s_dtm_cs;   /* CS held during the current epd_dtm_* sequence (base L9) */

/* 4-wire standard SPI, mode 0, MSB first — base epd_io.c L19
 * (SPI_CPOL_0, SPI_CPHA_0, 8 bit, MSB_FIRST); corroborated by the
 * independent ESP32 driver for this panel (reference/esp32-el133 README:
 * "Standard 4-wire SPI"). */
static void spi_tx(const uint8_t *data, size_t len)
{
    while (len > 0) {
        size_t n = len < TX_CHUNK ? len : TX_CHUNK;
        memcpy(s_tx, data, n);
        spi_transaction_t t = {0};
        t.length = n * 8;
        t.tx_buffer = s_tx;
        ESP_ERROR_CHECK(spi_device_polling_transmit(s_dev, &t));
        data += n;
        len -= n;
    }
}

void epd_io_init(uint32_t spi_hz)
{
    if (s_dev == NULL) {                          /* runs before every render */
        spi_bus_config_t bus = {
            .mosi_io_num = EPD_PIN_MOSI, .miso_io_num = -1, .sclk_io_num = EPD_PIN_SCLK,
            .quadwp_io_num = -1, .quadhd_io_num = -1, .max_transfer_sz = TX_CHUNK,
        };
        spi_device_interface_config_t dev = {
            .mode = 0, .clock_speed_hz = (int)spi_hz, .spics_io_num = -1, .queue_size = 1,
        };
        ESP_ERROR_CHECK(spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO));
        ESP_ERROR_CHECK(spi_bus_add_device(SPI2_HOST, &dev, &s_dev));
    }
    /* MISO unused (panel has none) */

    hal_output(EPD_PIN_DC, 0);    /* base L23 */
    hal_output(EPD_PIN_RST, 1);  /* base L24 */

    hal_input_pullup(EPD_PIN_BUSY);          /* base L26-28 */
}

void epd_cs_init(uint8_t cs_pin)
{
    hal_output(cs_pin, 1);                   /* idle high (deasserted) — base L35 */
}

void epd_reset(int pulses, uint32_t low_ms, uint32_t high_ms, uint32_t settle_ms)
{
    for (int i = 0; i < pulses; i++) {
        hal_write(EPD_PIN_RST, 0);  hal_delay(low_ms);
        hal_write(EPD_PIN_RST, 1); hal_delay(high_ms);
    }
    hal_delay(settle_ms);
}

/* Arbiter structure: inky_el133uf1.py `_refresh_wait` L280-306.
 * Phase 1 (L295-299): await BUSY asserting LOW — 10 ms period.
 * Phase 2 (L302-306): await BUSY clearing HIGH — 100 ms period.
 * Cumulative timeout (inky: single t_start spanning both phases).
 * Base equivalent: epd_io.c L47-56 (2 s grace, single phase, 60 s cap). */
int epd_wait_ready(uint32_t timeout_ms)
{
    uint32_t t0 = hal_millis();

    while (hal_read(EPD_PIN_BUSY) == 1) {   /* phase 1: wait for the panel to claim */
        if (hal_millis() - t0 > timeout_ms) {
            ets_printf("epd: WAIT TIMEOUT waiting for busy assert (%lu ms)\n",
                       (unsigned long)(hal_millis() - t0));
            return 0;
        }
        hal_delay(10);
    }
    while (hal_read(EPD_PIN_BUSY) == 0) {    /* phase 2: wait for refresh completion */
        if (hal_millis() - t0 > timeout_ms) {
            ets_printf("epd: WAIT TIMEOUT waiting for busy clear (%lu ms)\n",
                       (unsigned long)(hal_millis() - t0));
            return 0;
        }
        hal_delay(100);
    }
    ets_printf("epd: ready after %lu ms\n", (unsigned long)(hal_millis() - t0));
    return 1;
}

static inline void cs_assert(const uint8_t *cs_pins, uint8_t n)
{
    for (uint8_t i = 0; i < n; i++) hal_write(cs_pins[i], 0);   /* base L58-61 */
}

static inline void cs_release(const uint8_t *cs_pins, uint8_t n)
{
    for (uint8_t i = 0; i < n; i++) hal_write(cs_pins[i], 1);  /* base L63-66 */
}

void epd_command(const uint8_t *cs_pins, uint8_t n_cs, uint32_t setup_ms,
                 uint8_t cmd, const uint8_t *data, size_t len)
{
    cs_assert(cs_pins, n_cs);
    hal_write(EPD_PIN_DC, 0);                /* command          — base L72 */
    hal_delay(setup_ms);                              /* 300 ms D/C→clock settle — base L73,
                                                     inky `_send_command` L418 */
    spi_tx(&cmd, 1);
    if (data != NULL && len > 0) {
        hal_write(EPD_PIN_DC, 1);           /* data             — base L76 */
        spi_tx(data, len);
    }
    cs_release(cs_pins, n_cs);
    hal_write(EPD_PIN_DC, 0);                /* DC rests low, as inky (L427) and
                                                     base (L23 default) */
}

void epd_dtm_begin(uint8_t cs_pin, uint32_t setup_ms, uint8_t dtm_cmd)
{
    s_dtm_cs = cs_pin;
    hal_write(cs_pin, 0);
    hal_write(EPD_PIN_DC, 0);
    hal_delay(setup_ms);
    spi_tx(&dtm_cmd, 1);
    hal_write(EPD_PIN_DC, 1);               /* data follows     — base L84-89 */
}

void epd_dtm_write(const uint8_t *data, size_t len)
{
    spi_tx(data, len);                            /* CS held, DC high (set in dtm_begin) */
}

void epd_dtm_end(void)
{
    hal_write(s_dtm_cs, 1);                 /* base L97-100 */
}
