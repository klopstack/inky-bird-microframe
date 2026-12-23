/*
 * el133.c — EL133UF1 13.3" Spectra 6 driver, ESP32-S3 port.
 *
 * Base text: reference/el133-pico-driver/src/el133.c (dmellok, AGPL-3.0,
 * commit 8a1691c — NOTICE.md). Arbiter: Pimoroni inky, inky/inky
 * inky_el133uf1.py (@ 29e1af8 — D-019: on any value disagreement, inky
 * wins). Every non-obvious constant carries dual citations (D-019 rule 1).
 *
 * Changes vs the base text (D-019 rule 6, the permitted surface):
 *  - epd_io is the ESP32 port (src/epd_io.c);
 *  - CS pin numbers: Pico GP26/GP16 -> EPD_PIN_CS0/CS1 (epd_io.h) —
 *    on the PIM774 40-pin side the contract is unchanged (D-005);
 *  - SPI 4 MHz -> 10 MHz   (arbiter: inky L227 `max_speed_hz = 10000000`);
 *  - refresh wait 60 s -> 65 s (arbiter: inky L280-306, 65.0 s default);
 *  - epd_wait_ready status is checked (fault logged, not ignored);
 *  - added el133_show_halves() (station packer contract);
 *  - printf -> Serial.
 *
 * Licence: AGPL-3.0-or-later.
 */
#include "el133.h"
#include "epd_io.h"

#include "idf_hal.h"     /* delay, ets_printf (see epd_io.c) */
#define delay hal_delay
#include <string.h>

static const uint8_t cs_m      = EPD_PIN_CS0;   /* left half,  columns 0..599    */
static const uint8_t cs_s      = EPD_PIN_CS1;   /* right half, columns 600..1199 */
static const uint8_t cs_both[] = {EPD_PIN_CS0, EPD_PIN_CS1};
/* Base L14-16 used the PIM774-side GP numbers (26/16) directly on a Pico
 * wired the same way; here they are the XIAO GPIOs behind the same panel
 * pins (epd_io.h pin map, freeze at M1). */

#define S 300  /* Spectra 6 D/C-to-clock command setup (ms); shorter drops cmds
                * base L18; arbiter inky `_send_command` L418 (0.3 s) */

/* Reset + push the verified init sequence to the controllers.
 * All 21 init commands are byte-identical to the arbiter's setup()
 * inky_el133uf1.py L238-262 (per-command CS mask included); the mapping
 * is recorded in docs/hardware/el133-concordance.md. */
static void el133_init_panel(void)
{
    epd_io_init(10 * 1000 * 1000);   /* 10 MHz: inky L227 (base used 4 MHz, L23) */
    epd_cs_init(cs_m);
    epd_cs_init(cs_s);
    epd_reset(1, 30, 30, 300);       /* inky setup L230-235 (30/30/0.3) */

    static const uint8_t ANTM[]  = {0x00, 0x0C, 0x0C, 0xD9, 0xDD, 0xDD, 0x15, 0x15, 0x55};
    static const uint8_t CMD66[] = {0x49, 0x55, 0x13, 0x5D, 0x05, 0x10};
    static const uint8_t PSR[]   = {0xDF, 0x6B};
    static const uint8_t DCDC[]  = {0x44, 0x54, 0x00};
    static const uint8_t PLL[]   = {0x08};
    static const uint8_t CDI[]   = {0x37};
    static const uint8_t TCON[]  = {0x03, 0x03};
    static const uint8_t POFS0[] = {0x00, 0xC0, 0x03, 0xA8};
    static const uint8_t POFS1[] = {0x00, 0xC0, 0x03, 0x9A};
    static const uint8_t AGID[]  = {0x10};
    static const uint8_t PWS[]   = {0x22};
    static const uint8_t CCSET[] = {0x01};
    static const uint8_t TRES[]  = {0x04, 0xB0, 0x03, 0x20};   /* 1200 x 800 per controller */
    static const uint8_t CMDA4[] = {0x03, 0x00, 0x01, 0x03, 0x00, 0x03, 0x00, 0x00, 0x00};
    static const uint8_t PWR[]   = {0x0F, 0x00, 0x28, 0x2C, 0x28, 0x38};
    static const uint8_t ENBUF[] = {0x07};
    static const uint8_t BTSTP[] = {0xE0, 0x20};
    static const uint8_t BVDDP[] = {0x01};
    static const uint8_t BTSTN[] = {0xE0, 0x20};
    static const uint8_t BBVDN[] = {0x01};
    static const uint8_t VCOMP[] = {0x02};

    epd_command(&cs_m,   1, S, 0x74, ANTM,  sizeof ANTM);   /* inky L238 */
    epd_command(cs_both, 2, S, 0xF0, CMD66, sizeof CMD66);  /* inky L240 */
    epd_command(cs_both, 2, S, 0x00, PSR,   sizeof PSR);    /* inky L241 */
    epd_command(&cs_m,   1, S, 0xA5, DCDC,  sizeof DCDC);   /* inky L242 */
    epd_command(cs_both, 2, S, 0x30, PLL,   sizeof PLL);    /* inky L243 */
    epd_command(cs_both, 2, S, 0x50, CDI,   sizeof CDI);    /* inky L244 */
    epd_command(cs_both, 2, S, 0x60, TCON,  sizeof TCON);   /* inky L245 */
    epd_command(&cs_m,   1, S, 0x03, POFS0, sizeof POFS0);  /* inky L247 */
    epd_command(&cs_s,   1, S, 0x03, POFS1, sizeof POFS1);  /* inky L248 */
    epd_command(cs_both, 2, S, 0x86, AGID,  sizeof AGID);   /* inky L250 */
    epd_command(cs_both, 2, S, 0xE3, PWS,   sizeof PWS);    /* inky L251 */
    epd_command(cs_both, 2, S, 0xE0, CCSET, sizeof CCSET);  /* inky L252 */
    epd_command(cs_both, 2, S, 0x61, TRES,  sizeof TRES);   /* inky L253 */
    epd_command(&cs_m,   1, S, 0xA4, CMDA4, sizeof CMDA4);  /* inky L255 */
    epd_command(&cs_m,   1, S, 0x01, PWR,   sizeof PWR);    /* inky L256 */
    epd_command(&cs_m,   1, S, 0xB6, ENBUF, sizeof ENBUF);  /* inky L257 */
    epd_command(&cs_m,   1, S, 0x06, BTSTP, sizeof BTSTP);  /* inky L258 */
    epd_command(&cs_m,   1, S, 0xB7, BVDDP, sizeof BVDDP);  /* inky L259 */
    epd_command(&cs_m,   1, S, 0x05, BTSTN, sizeof BTSTN);  /* inky L260 */
    epd_command(&cs_m,   1, S, 0xB0, BBVDN, sizeof BBVDN);  /* inky L261 */
    epd_command(&cs_m,   1, S, 0xB1, VCOMP, sizeof VCOMP);  /* inky L262 */
    ets_printf("el133: init complete\n");
}

/* Power on, trigger the display refresh, wait for BUSY to release, power off.
 * Arbiter: inky `_update` L306-324 (PON no-data L320, DRF [0x00] L323,
 * POF [0x00] L326); base el133.c L75-82. */
/* Returns 1 when BUSY confirmed the refresh, 0 on timeout. */
static int el133_refresh(void)
{
    static const uint8_t z = 0x00;
    epd_command(cs_both, 2, S, 0x04, NULL, 0);   /* PON (no data) — inky L315 */
    delay(300);                                  /* inky _busy_wait(0.2) L316;
                                                   * base sleeps 300 ms (kept:
                                                   * >= inky 200 ms) */
    epd_command(cs_both, 2, S, 0x12, &z, 1);     /* DRF [0x00] — inky L318 */
    int ok = epd_wait_ready(65000);
    if (!ok) {                /* inky _refresh_wait(65.0)
                                                   * L319 / L280-306 (base 60 s) */
        ets_printf("el133: WARNING refresh wait timed out (65 s)\n");
    }
    epd_command(cs_both, 2, S, 0x02, &z, 1);     /* POF [0x00] — inky L321; the
                                                   * no-POF-before-rise guard is
                                                   * the two-phase wait itself */
    delay(300);                                  /* inky _busy_wait(0.2) L322 */
    ets_printf("el133: refresh %s\n", ok ? "done" : "FAILED");
    return ok;
}

/* Power on -> stream both controllers -> refresh, for a procedural pattern.
 * (base L84-99; DTM cmd 0x10 = inky EL133UF1_DTM, constants block L59) */
int el133_show_pattern(el133_row_fn fn, void *ctx)
{
    el133_init_panel();
    uint8_t row[EL133_ROW_BYTES];

    epd_dtm_begin(cs_m, S, 0x10);
    for (int i = 0; i < EL133_PROWS; i++) { fn(i, 0, row, ctx); epd_dtm_write(row, EL133_ROW_BYTES); }
    epd_dtm_end();

    epd_dtm_begin(cs_s, S, 0x10);
    for (int i = 0; i < EL133_PROWS; i++) { fn(i, 1, row, ctx); epd_dtm_write(row, EL133_ROW_BYTES); }
    epd_dtm_end();

    ets_printf("el133: streamed, refreshing (panel repaint ~20 s)...\n");
    return el133_refresh();
}

/* Row generator that rotates a landscape 1600x1200 frame 90 deg CW into
 * portrait, per the arbiter (numpy rot90(region, -1), inky `show()`
 * L345-346) and the base text (el133.c L101-117): portrait pixel (i,j) maps
 * to landscape (row = base - j, col = i); base is 1199 for the left
 * controller, 599 for the right. Packed frame layout: row-major 1200 rows x
 * 800 bytes, high nibble = even column. VERBATIM from the base. */
static void frame_row(int prow, int half, uint8_t out[EL133_ROW_BYTES], void *ctx)
{
    const uint8_t *frame = (const uint8_t *)ctx;
    const uint8_t shift = (prow & 1) ? 0 : 4;       /* nibble for portrait column */
    const size_t  col   = (size_t)(prow >> 1);
    const int     base  = (half == 0) ? 1199 : 599;

    for (int k = 0; k < EL133_ROW_BYTES; k++) {
        uint8_t hb = frame[(size_t)(base     - 2 * k) * 800 + col];
        uint8_t lb = frame[(size_t)(base - 1 - 2 * k) * 800 + col];
        out[k] = (uint8_t)((((hb >> shift) & 0x0F) << 4) | ((lb >> shift) & 0x0F));
    }
}

void el133_show_frame(const uint8_t *frame)
{
    el133_show_pattern(frame_row, (void *)frame);
}

/* Production path: the station packer already delivers the final rotated /
 * split / packed halves (960,000-B blob = left | right, each 480,000 B —
 * docs/architecture.md "Frame buffer format"). Left -> CS0, right -> CS1,
 * matching inky `_update` (buf_a -> CS0_SEL, buf_b -> CS1_SEL, L312-313)
 * and the base text's half order (el133.c L89-95). */
int el133_show_halves(const uint8_t *left, const uint8_t *right)
{
    el133_init_panel();

    epd_dtm_begin(cs_m, S, 0x10);
    for (int i = 0; i < EL133_PROWS; i++)
        epd_dtm_write(left + (size_t)i * EL133_ROW_BYTES, EL133_ROW_BYTES);
    epd_dtm_end();

    epd_dtm_begin(cs_s, S, 0x10);
    for (int i = 0; i < EL133_PROWS; i++)
        epd_dtm_write(right + (size_t)i * EL133_ROW_BYTES, EL133_ROW_BYTES);
    epd_dtm_end();

    ets_printf("el133: streamed halves, refreshing (panel repaint ~20 s)...\n");
    return el133_refresh();
}
