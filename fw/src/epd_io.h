/*
 * epd_io.h — SPI/GPIO transport for the Inky Impression 13.3" (EL133UF1).
 *
 * ESP32-S3 port of reference/el133-pico-driver/include/epd_io.h (dmellok,
 * AGPL-3.0, commit 8a1691c — see NOTICE.md). API names/signatures kept from
 * the base text so the port stays 1:1 diffable (D-019). Substrate: the
 * arduino-esp32 core's C-linkage HALs (pure C; see epd_io.c header).
 * The BUSY-wait
 * structure follows the ARBITER — Pimoroni inky, inky_el133uf1.py
 * `_refresh_wait` L280-306 (BUSY is active-LOW during a refresh; never send
 * POF mid-refresh — it can latch the panel into a fault recoverable only by
 * full power removal).
 *
 * License: AGPL-3.0-or-later.
 */
#pragma once

#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ---------------------------------------------------------------------
 * XIAO ESP32-S3 pin map — FROZEN 2026-11-03 (M1 stage 2).
 * Panel side: PIM774 40-pin header (local schematic copy, user-supplied;
 * each signal occupies the header position matching its BCM number —
 * confirmed for all seven signals; the inky source's "# PINxx" comments
 * do NOT apply to PIM774). Silkscreen spot-check pending (receipt).
 * XIAO side: the board breaks out eleven pads, D0..D10 =
 * GPIO 1,0,2,3,4,5,6,7,8,9,10 — G11 and up are NOT broken out (module
 * flash/PSRAM occupy 12-17), which voids the earlier tentative
 * SCLK=G12 / MOSI=G11. Constraints honoured: no strapping/boot pins
 * (G0, G3, G19/G20 USB), G8 avoided (RGB LED). Result: SCLK=D2, MOSI=D0;
 * GPSPI3 is pin-matrixed so the bus is unaffected.
 * ------------------------------------------------------------------- */
#define EPD_PIN_SCLK   2    /* D2 — SPI clock                        */
#define EPD_PIN_MOSI   1    /* D0 — SPI data (MISO unused)           */
#define EPD_PIN_CS0    10   /* left half,  portrait cols 0..599      */
                            /*   (PIM774 CS0_PIN = 26: inky L45)     */
#define EPD_PIN_CS1    9    /* right half, portrait cols 600..1199   */
                            /*   (PIM774 CS1_PIN = 16: inky L46)     */
#define EPD_PIN_DC     7    /* command/data    (PIM774 DC_PIN  = 22) */
#define EPD_PIN_RST    6    /* reset           (PIM774 RST_PIN = 27) */
#define EPD_PIN_BUSY   5    /* input, pull-up  (PIM774 BUSY_PIN= 17) */

/* Initialise SPI (blocking, `spi_hz`, mode 0, MSB first — base epd_io.c
 * L16-19; the clock value is set by the caller: el133.c uses 10 MHz per
 * the arbiter, inky_el133uf1.py L227 `max_speed_hz = 10000000`).
 * DC and RST default de-energising-safe (DC low, RST high — base L23-24);
 * BUSY is an input with internal pull-up (base L26-28). */
void epd_io_init(uint32_t spi_hz);

/* Prepare a chip-select pin: output, idle HIGH (deasserted).
 * Base epd_io.c L31-36. */
void epd_cs_init(uint8_t cs_pin);

/* Drive `pulses` reset pulses (LOW low_ms, HIGH high_ms each) then settle.
 * Base epd_io.c L38-45; called with (1, 30, 30, 300) matching the arbiter's
 * inky_el133uf1.py setup L230-235 (30 ms / 30 ms / 0.3 s). */
void epd_reset(int pulses, uint32_t low_ms, uint32_t high_ms, uint32_t settle_ms);

/* Two-phase BUSY wait, arbiter structure (inky `_refresh_wait` L280-306):
 *   phase 1: poll (~10 ms) until BUSY asserts LOW (refresh claimed);
 *   phase 2: poll (~100 ms) until BUSY clears HIGH (refresh done).
 * `timeout_ms` bounds the CUMULATIVE wait (callers pass 65000 — inky's
 * 65.0 s default, raised from the base text's 60 s, D-019 rule 2).
 * Returns 1 when cleared, 0 on timeout (base printed only; status returned
 * so the caller can record a fault — adaptation note, NOTICE.md). */
int epd_wait_ready(uint32_t timeout_ms);

/* One command: assert CS(es), DC=0 (command), settle `setup_ms`, TX the
 * command byte, DC=1 (data), TX `len` data bytes, release CS(es).
 * Base epd_io.c L68-80; the 300 ms post-D/C settle is the arbiter's
 * `time.sleep(0.3)` in inky_el133uf1.py `_send_command` L418
 * (base comment, el133.c L18: "shorter drops cmds"). */
void epd_command(const uint8_t *cs_pins, uint8_t n_cs, uint32_t setup_ms,
                 uint8_t cmd, const uint8_t *data, size_t len);

/* Begin a display-data transfer on one controller: assert CS, DC=0,
 * settle, TX `dtm_cmd` (0x10, inky constant EL133UF1_DTM), DC=1.
 * Base epd_io.c L82-90; the DTM data stream per half is 300 B x 1600 rows
 * (480,000 B) — base el133.c L89-95, inky `_update` L306-322 (buf_a→CS0,
 * buf_b→CS1). */
void epd_dtm_begin(uint8_t cs_pin, uint32_t setup_ms, uint8_t dtm_cmd);

/* Stream one chunk of display data (CS already asserted, DC=1).
 * Base epd_io.c L92-95. */
void epd_dtm_write(const uint8_t *data, size_t len);

/* End the transfer: deassert the DTM CS. Base epd_io.c L97-100. */
void epd_dtm_end(void);

#ifdef __cplusplus
}
#endif
