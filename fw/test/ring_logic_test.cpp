/* Host test: g++ -Wall -Wextra -Werror -o /tmp/ring_test fw/test/ring_logic_test.cpp && /tmp/ring_test */
#undef NDEBUG
#include "../../components/microframe/ring_logic.h"
#include <assert.h>
#include <stdio.h>

static void sha(uint8_t out[32], int v) { memset(out, v, 32); }

int main()
{
    RingIndex r;
    uint8_t s[32];
    ring_reset(r);
    assert(ring_valid(r) && ring_newest(r) == -1 && ring_step(r, 1) == -1);

    for (int i = 1; i <= 4; i++) {
        int v = ring_victim(r);
        assert(v == i - 1);
        sha(s, i);
        ring_put(r, v, s, "Bird");
        assert(ring_find(r, s) == v && ring_newest(r) == v);
    }
    r.shown = 0;                       /* the oldest plate is on the panel */
    assert(ring_victim(r) == 1);       /* never overwrite the shown plate */
    assert(ring_step(r, -1) == -1 && ring_step(r, 1) == 1);
    r.shown = 3;
    assert(ring_step(r, 1) == -1 && ring_step(r, -1) == 2);

    sha(s, 5);
    int v = ring_victim(r);
    assert(v == 0);
    ring_drop(r, v);
    assert(ring_valid(r) && ring_step(r, -1) == 2);
    ring_put(r, v, s, "Bird");
    assert(ring_step(r, 1) == 0);      /* order wraps around the slots */

    char longer[100];
    memset(longer, 'x', 99);
    longer[99] = 0;
    ring_put(r, 1, s, longer);
    assert(strlen(r.slots[1].title) == 63);   /* truncated, still terminated */
    r.slots[1].order = 2;

    ring_drop(r, 3);
    assert(r.shown == -1 && ring_step(r, -1) == 0);
    r.shown = 3;
    assert(!ring_valid(r));            /* shown slot must hold a plate */
    r.magic = 0;
    assert(!ring_valid(r));

    assert(poll_delay_min(60, 0) == 60 && poll_delay_min(60, 2) == 60);
    assert(poll_delay_min(60, 3) == 120 && poll_delay_min(60, 4) == 240);
    assert(poll_delay_min(60, 4000000000u) == 240);
    assert(poll_delay_min(1440, 9) == 1440);
    puts("ring_logic: all passed");
}
