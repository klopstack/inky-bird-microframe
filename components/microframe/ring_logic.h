/*
 * ring_logic.h — plate ring bookkeeping, free of hardware so it can be tested
 * on the host (test/ring_logic_test.cpp). AGPL-3.0-or-later; original work.
 */
#pragma once

#include <cstdio>
#include <stdint.h>
#include <string.h>

#define RING_SLOTS 4
#define RING_MAGIC 0x4D465234u /* "MFR4" */

struct RingSlot {
    uint32_t order;      /* acquisition order; 0 = empty */
    uint8_t  sha[32];
    char     title[64];
};

struct RingIndex {
    uint32_t magic;
    uint32_t next_order;
    int32_t  shown;      /* slot on the panel; -1 = unknown */
    uint32_t drawn_seq;  /* last controller offer drawn; 0 = none */
    RingSlot slots[RING_SLOTS];
};

static inline void ring_reset(RingIndex &r)
{
    memset(&r, 0, sizeof r);
    r.magic = RING_MAGIC;
    r.next_order = 1;
    r.shown = -1;
}

static inline bool ring_valid(const RingIndex &r)
{
    return r.magic == RING_MAGIC && r.next_order > 0 && r.shown >= -1 &&
           r.shown < RING_SLOTS && (r.shown < 0 || r.slots[r.shown].order > 0);
}

static inline int ring_find(const RingIndex &r, const uint8_t sha[32])
{
    for (int i = 0; i < RING_SLOTS; i++)
        if (r.slots[i].order && memcmp(r.slots[i].sha, sha, 32) == 0) return i;
    return -1;
}

static inline int ring_newest(const RingIndex &r)
{
    int best = -1;
    for (int i = 0; i < RING_SLOTS; i++)
        if (r.slots[i].order && (best < 0 || r.slots[i].order > r.slots[best].order)) best = i;
    return best;
}

/* Neighbour of the plate on the panel: dir > 0 newer, dir < 0 older. -1 at the
 * end of the ring; the newest plate when the panel content is unknown. */
static inline int ring_step(const RingIndex &r, int dir)
{
    if (r.shown < 0) return ring_newest(r);
    const uint32_t from = r.slots[r.shown].order;
    int best = -1;
    for (int i = 0; i < RING_SLOTS; i++) {
        const uint32_t o = r.slots[i].order;
        if (!o || (dir > 0 ? o <= from : o >= from)) continue;
        if (best < 0 || (dir > 0 ? o < r.slots[best].order : o > r.slots[best].order)) best = i;
    }
    return best;
}

/* Slot to overwrite: an empty one, else the oldest that is not on the panel. */
static inline int ring_victim(const RingIndex &r)
{
    int best = -1;
    for (int i = 0; i < RING_SLOTS; i++) {
        if (i == r.shown) continue;
        if (!r.slots[i].order) return i;
        if (best < 0 || r.slots[i].order < r.slots[best].order) best = i;
    }
    return best;
}

static inline void ring_drop(RingIndex &r, int slot)
{
    r.slots[slot].order = 0;
    if (r.shown == slot) r.shown = -1;
}

static inline void ring_put(RingIndex &r, int slot, const uint8_t sha[32], const char *title)
{
    memcpy(r.slots[slot].sha, sha, 32);
    strncpy(r.slots[slot].title, title, sizeof r.slots[slot].title - 1);
    r.slots[slot].title[sizeof r.slots[slot].title - 1] = 0;
    r.slots[slot].order = r.next_order++;
}

/* Minutes to the next poll: doubles after the third straight failure, max 4 h
 * (or the interval itself when that is longer). */
static inline uint32_t poll_delay_min(uint32_t interval_min, uint32_t failures)
{
    uint32_t cap = interval_min > 240 ? interval_min : 240;
    uint32_t delay = interval_min;
    for (uint32_t i = 3; i <= failures && delay < cap; i++) delay *= 2;
    return delay < cap ? delay : cap;
}

/* Minute of the day in "22:00" or "22:00:00", or -1. */
static inline int parse_day_minute(const char *text)
{
    int h, m;
    if (sscanf(text, "%2d:%2d", &h, &m) != 2 || h < 0 || h > 23 || m < 0 || m > 59) return -1;
    return h * 60 + m;
}

/* Seconds from `second_of_day` to the end of the quiet hours it falls in, or 0.
 * They may span midnight; equal start and end means none. */
static inline uint32_t quiet_left_s(uint32_t second_of_day, uint32_t start_min, uint32_t end_min)
{
    const uint32_t day = 86400, start = start_min * 60, end = end_min * 60;
    const uint32_t length = (end + day - start) % day;
    const uint32_t into = (second_of_day + day - start) % day;
    return into < length ? length - into : 0;
}
