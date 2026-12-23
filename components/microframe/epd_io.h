/*
 * epd_io.h — SPI/GPIO transport for the Inky Impression 13.3" (EL133UF1).
 *
 * ESP32-S3 port of reference/el133-pico-driver/include/epd_io.h (dmellok,
 * AGPL-3.0, commit 8a1691c — see NOTICE.md). API names/signatures kept from
 * the base text so the port stays 1:1 diffable (D-019). Substrate: ESP-IDF
 * (pure C; see epd_io.c header).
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
 * XIAO ESP32-S3 pin map — CORRECTED 2026-12-23 (D-029).
 * Supersedes the 2026-11-03 map, which was wrong on both sides:
 *  - XIAO pads are D0..D10 = GPIO 1,2,3,4,5,6,43,44,7,8,9 (arduino-esp32
 *    variants/XIAO_ESP32S3/pins_arduino.h). GPIO0 and GPIO10 are not on
 *    header pads, so the old CS0=G10 could not be wired at all.
 *  - PIM774 is a standard Raspberry Pi 40-pin header. The numbers in the
 *    inky source are BCM GPIO numbers, NOT physical pin numbers (BCM10 =
 *    physical 19, ...; inky L39-41 "# PINxx" comments and
 *    examples/spectra6/buttons.py both give the physical pins).
 * GPIO43/44 are not RTC GPIOs and cannot wake the chip from deep sleep, so
 * they carry DC/RST; all four buttons sit on RTC-capable GPIO1-4. GPIO43
 * emits ROM boot chatter, harmless on DC (no clock edges accompany it).
 *                               XIAO pad   panel BCM  physical header pin */
#define EPD_PIN_SCLK   7    /* D8         BCM11      23                  */
#define EPD_PIN_MOSI   9    /* D10        BCM10      19                  */
#define EPD_PIN_CS0    5    /* D4         BCM26      37   left half      */
#define EPD_PIN_CS1    6    /* D5         BCM16      36   right half     */
#define EPD_PIN_DC     43   /* D6         BCM22      15                  */
#define EPD_PIN_RST    44   /* D7         BCM27      13                  */
#define EPD_PIN_BUSY   8    /* D9         BCM17      11   input, pull-up */

/* Panel buttons SWA-SWD: press shorts to GND, internal pull-ups. */
#define BTN_PIN_NEXT   1    /* D0  SWA    BCM5       29                  */
#define BTN_PIN_MENU   2    /* D1  SWB    BCM6       31                  */
#define BTN_PIN_BACK   3    /* D2  SWC    BCM25      22                  */
#define BTN_PIN_PREV   4    /* D3  SWD    BCM24      18                  */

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
